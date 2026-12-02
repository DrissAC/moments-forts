"""Traitement d'un dossier de vidéos, indépendant de l'interface.

Utilisé à la fois par l'interface graphique (dans un thread) et par la ligne de commande.
"""

from __future__ import annotations

import traceback
from pathlib import Path

from .analyse import (
    SR_ANALYSE, analyse_visuelle, bande_vocale, calculer_score, charger_audio,
    choisir_pics, rms_par_seconde, seuil_depuis_sensibilite,
)
from .export import empecher_veille, exporter_clips, fmt_temps, rendre_veille

REGLAGES_DEFAUT = {
    "source": "",
    "sortie": str(Path.home() / "Documents" / "derush" / "moments_forts"),
    "formats": "mp4, mov, avi, mkv",
    "avant": 30,          # secondes gardées avant le pic
    "apres": 30,          # secondes gardées après le pic
    "sensibilite": 6.0,   # 1 (strict) à 10 (très permissif)
    "distance": 30,       # écart minimal entre deux pics retenus (secondes)
    "max_clips": 8,       # nombre max de clips par vidéo (0 = illimité)
    "mouvement": True,    # tenir compte des changements d'image
    "visages": True,      # petit bonus quand des visages sont visibles
    "rapide": True,       # découpe sans réencodage (ffmpeg)
    "veille": True,       # empêcher la mise en veille pendant le traitement
}


def lister_videos(source: Path, formats: str) -> list[Path]:
    extensions = {"." + f.strip().lower().lstrip(".") for f in formats.split(",") if f.strip()}
    return sorted(
        f for f in source.iterdir()
        if f.is_file() and f.suffix.lower() in extensions
        and not f.name.startswith("._")  # fichiers parasites créés par macOS sur disques NTFS
    )


def traiter_video(chemin: Path, dossier_sortie: Path, cfg, log, stop) -> int:
    """Analyse une vidéo et exporte ses moments forts. Retourne le nombre de clips."""
    audio = charger_audio(chemin)
    if audio is None:
        log("  ⏭️  Pas de piste audio exploitable, vidéo ignorée.")
        return 0

    duree = len(audio) // SR_ANALYSE
    log(f"  ⏱️  Durée : {duree // 60} min {duree % 60} s")

    rms = rms_par_seconde(audio)
    voix = rms_par_seconde(bande_vocale(audio))
    del audio  # libère la RAM tout de suite

    if stop.is_set():
        return 0

    log("  👁️  Analyse visuelle…")
    mouvement, visages = analyse_visuelle(chemin, duree, cfg["visages"], stop, log)
    if stop.is_set():
        return 0

    score = calculer_score(rms, voix, mouvement, visages, cfg["mouvement"], cfg["visages"])
    seuil = seuil_depuis_sensibilite(cfg["sensibilite"])
    pics = choisir_pics(score, seuil, cfg["distance"], cfg["max_clips"])

    log(f"  🎯 {len(pics)} moment(s) retenu(s)" + (" : " + ", ".join(fmt_temps(p) for p in pics) if pics else ""))
    if not pics:
        log(f"     (score max {score.max():.2f} < seuil {seuil:.2f} — augmente la sensibilité)")
        return 0

    dossier = dossier_sortie / chemin.stem
    dossier.mkdir(parents=True, exist_ok=True)
    return exporter_clips(chemin, pics, duree, dossier, cfg, log, stop)


def traiter_dossier(cfg, log, stop, progression=None) -> int:
    """Parcourt toutes les vidéos du dossier source. Retourne le nombre total de clips."""
    total = 0
    try:
        if cfg["veille"]:
            empecher_veille(log)

        source, sortie = Path(cfg["source"]), Path(cfg["sortie"])
        try:
            sortie.mkdir(parents=True, exist_ok=True)
            test = sortie / ".test_ecriture"
            test.write_text("ok")
            test.unlink()
        except OSError as e:
            log(f"❌ Impossible d'écrire dans le dossier de sortie : {e}")
            log("   Choisis un autre dossier (un disque NTFS est en lecture seule sous macOS).")
            return 0

        videos = lister_videos(source, cfg["formats"])
        if not videos:
            log(f"❌ Aucune vidéo ({cfg['formats']}) dans {source}")
            return 0

        log(f"🗂️  {len(videos)} vidéo(s) à traiter\n")
        for i, chemin in enumerate(videos, start=1):
            if stop.is_set():
                log("\n⏹️  Arrêt demandé.")
                break
            if progression:
                progression(i - 1, len(videos), chemin.name)
            log(f"─── [{i}/{len(videos)}] {chemin.name}")
            try:
                total += traiter_video(chemin, sortie, cfg, log, stop)
            except Exception as e:  # une vidéo en échec ne bloque pas les suivantes
                log(f"  ❌ Erreur sur cette vidéo : {e}")
                log("     " + traceback.format_exc().strip().splitlines()[-1])
            if progression:
                progression(i, len(videos), chemin.name)
            log("")
    except Exception as e:
        log(f"❌ Erreur inattendue : {e}")
    finally:
        rendre_veille()
    return total
