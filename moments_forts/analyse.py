"""Analyse d'une vidéo : un score « intensité » par seconde, puis choix des pics.

Le score combine quatre signaux, chacun comparé à l'ambiance de la vidéo
elle-même (z-score robuste) :
  - le volume sonore,
  - l'énergie dans la bande des voix (800-4000 Hz : rires, cris, conversations),
  - le mouvement à l'image (différence entre deux images successives),
  - la présence de visages (petit bonus).
"""

from __future__ import annotations

import threading

import numpy as np

SR_ANALYSE = 16000  # l'audio est analysé à 16 kHz : léger, et suffisant pour les voix


# --- Audio ---------------------------------------------------------------

def charger_audio(chemin):
    """Charge l'audio en mono 16 kHz. Retourne None si pas de piste audio.

    librosa ne sait pas toujours lire l'audio d'un mp4 (selon sa version) :
    dans ce cas, on le décode directement avec ffmpeg.
    """
    audio = None
    try:
        import librosa

        audio, _ = librosa.load(str(chemin), sr=SR_ANALYSE, mono=True)
    except Exception:
        audio = _audio_via_ffmpeg(chemin)
    if audio is None or len(audio) < SR_ANALYSE:
        return None
    return audio


def _audio_via_ffmpeg(chemin):
    """Décode la 1re piste audio en PCM mono 16 kHz via ffmpeg."""
    import subprocess

    from .export import trouver_ffmpeg

    ffmpeg = trouver_ffmpeg()
    if not ffmpeg:
        return None
    cmd = [ffmpeg, "-loglevel", "error", "-i", str(chemin), "-map", "0:a:0", "-vn",
           "-ac", "1", "-ar", str(SR_ANALYSE), "-f", "f32le", "-"]
    drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run(cmd, capture_output=True, creationflags=drapeaux)
    if r.returncode != 0 or not r.stdout:
        return None
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def rms_par_seconde(signal: np.ndarray) -> np.ndarray:
    """Volume (RMS) seconde par seconde, calcul vectorisé."""
    n = len(signal) // SR_ANALYSE
    blocs = signal[: n * SR_ANALYSE].reshape(n, SR_ANALYSE)
    return np.sqrt(np.mean(blocs**2, axis=1))


def bande_vocale(audio: np.ndarray) -> np.ndarray:
    """Filtre passe-bande 800-4000 Hz : rires, cris, conversations."""
    try:
        from scipy.signal import butter, sosfilt

        sos = butter(4, [800, 4000], btype="band", fs=SR_ANALYSE, output="sos")
        return sosfilt(sos, audio)
    except ImportError:
        import librosa

        return librosa.effects.preemphasis(audio)


# --- Image ---------------------------------------------------------------

def analyse_visuelle(chemin, duree: int, avec_visages: bool, stop: threading.Event | None = None, log=None):
    """Lit la vidéo en ne décodant qu'une image par seconde.

    Retourne (mouvement, visages) : deux tableaux d'une valeur par seconde.
    """
    import cv2

    mouvement = np.zeros(duree)
    visages = np.zeros(duree)

    cap = cv2.VideoCapture(str(chemin))
    if not cap.isOpened():
        return mouvement, visages

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    pas = max(1, int(round(fps)))
    classifieur = None
    if avec_visages:
        classifieur = _charger_detecteur_visages(cv2)
        if classifieur is None and log:
            log("  ⚠️  Détecteur de visages indisponible avec cette version d'OpenCV : bonus visages ignoré")

    precedente = None
    idx = 0
    try:
        while cap.grab():  # grab = avance sans décoder l'image
            if idx % pas == 0:
                ok, frame = cap.retrieve()
                if not ok:
                    break
                sec = int(idx / fps)
                if sec >= duree:
                    break
                # Réduction à 320 px de large : analyse bien plus rapide
                h, w = frame.shape[:2]
                petite = cv2.resize(frame, (320, max(1, int(h * 320 / w))))
                gris = cv2.cvtColor(petite, cv2.COLOR_BGR2GRAY)

                if precedente is not None:
                    mouvement[sec] = max(mouvement[sec], float(np.mean(cv2.absdiff(gris, precedente))))
                precedente = gris

                if classifieur is not None:
                    trouves = classifieur.detectMultiScale(gris, scaleFactor=1.2, minNeighbors=5, minSize=(24, 24))
                    visages[sec] = max(visages[sec], len(trouves))
            idx += 1
            if stop is not None and idx % 600 == 0 and stop.is_set():
                break
    finally:
        cap.release()

    return mouvement, visages


def _charger_detecteur_visages(cv2):
    """Charge le détecteur de visages d'OpenCV, ou None s'il n'est pas disponible
    (certaines versions récentes ne fournissent plus le fichier du modèle)."""
    try:
        chemin = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        classifieur = cv2.CascadeClassifier(chemin)
        return None if classifieur.empty() else classifieur
    except Exception:
        return None


# --- Score et sélection --------------------------------------------------

def zscore_robuste(x: np.ndarray) -> np.ndarray:
    """Écart à la normale de CETTE vidéo (médiane + MAD), borné entre 0 et 10.

    C'est ce qui rend le seuil dynamique : une vidéo de soirée et une vidéo
    de plage sont jugées chacune par rapport à leur propre ambiance.
    """
    mediane = np.median(x)
    mad = np.median(np.abs(x - mediane)) * 1.4826
    z = (x - mediane) / (mad + 1e-9)
    return np.clip(z, 0, 10)


def calculer_score(rms, voix, mouvement, visages, avec_mouvement=True, avec_visages=True) -> np.ndarray:
    """Score continu par seconde : plus il est haut, plus le moment est fort."""
    n = min(len(rms), len(voix), len(mouvement), len(visages))
    score = zscore_robuste(rms[:n]) + zscore_robuste(voix[:n])
    if avec_mouvement:
        score = score + 0.5 * zscore_robuste(mouvement[:n])
    if avec_visages:
        score = score + 0.3 * (visages[:n] > 0)
    # Lissage sur 3 s pour ne pas réagir à un bruit isolé d'une seconde
    return np.convolve(score, np.ones(3) / 3, mode="same")


def choisir_pics(score: np.ndarray, seuil: float, distance_min: int, max_clips: int) -> list[int]:
    """Prend les secondes les plus fortes d'abord, et n'accepte un pic que s'il
    est à au moins `distance_min` secondes de ceux déjà retenus.

    Résultat : plusieurs clips par vidéo, sans doublon de la même scène.
    """
    retenus: list[int] = []
    for sec in np.argsort(score)[::-1]:
        if score[sec] < seuil:
            break
        if all(abs(int(sec) - r) >= distance_min for r in retenus):
            retenus.append(int(sec))
            if max_clips and len(retenus) >= max_clips:
                break
    return sorted(retenus)


def seuil_depuis_sensibilite(sensibilite: float) -> float:
    """Sensibilité 1 → seuil 3,65 (strict) ; 10 → seuil 0,5 (permissif)."""
    return 4.0 - 0.35 * sensibilite
