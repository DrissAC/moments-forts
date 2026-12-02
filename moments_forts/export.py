"""Découpe et export des clips, et gestion de la mise en veille."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def trouver_ffmpeg() -> str | None:
    """Cherche ffmpeg : PATH, Homebrew (Apple Silicon / Intel), puis imageio-ffmpeg."""
    chemin = shutil.which("ffmpeg")
    if chemin:
        return chemin
    for candidat in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.exists(candidat):
            return candidat
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def fmt_temps(sec: int) -> str:
    return f"{sec // 60:02d}m{sec % 60:02d}s"


def couper_rapide(ffmpeg: str, source: Path, debut: float, duree: float, dest: Path) -> tuple[bool, str]:
    """Découpe sans réencodage. On ne garde que la vidéo et la 1re piste audio
    (évite les pistes de données des caméras DJI/GoPro qui bloquent le mp4)."""
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-ss", f"{debut:.2f}", "-i", str(source),
        "-t", f"{duree:.2f}", "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy",
        "-avoid_negative_ts", "make_zero", str(dest),
    ]
    drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows : pas de fenêtre noire
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=drapeaux)
    return r.returncode == 0, r.stderr.strip()


def _decouper_clip(video, debut, fin):
    """Compatible moviepy 1.x (subclip) et 2.x (subclipped)."""
    if hasattr(video, "subclipped"):
        return video.subclipped(debut, fin)
    return video.subclip(debut, fin)


def exporter_clips(chemin: Path, pics, duree_totale, dossier: Path, cfg, log, stop) -> int:
    """Exporte tous les clips d'une vidéo. Retourne le nombre de clips créés."""
    exportes = 0
    ffmpeg = trouver_ffmpeg() if cfg["rapide"] else None
    if cfg["rapide"] and not ffmpeg:
        log("  ⚠️  ffmpeg introuvable → bascule en mode réencodage (plus lent)")

    video = None
    try:
        for i, pic in enumerate(pics, start=1):
            if stop.is_set():
                break
            debut = max(0, pic - cfg["avant"])
            fin = min(duree_totale, pic + cfg["apres"])
            if fin - debut < 2:
                continue

            if ffmpeg:
                nom = f"{chemin.stem}_moment_{i:02d}_{fmt_temps(pic)}{chemin.suffix.lower()}"
                ok, err = couper_rapide(ffmpeg, chemin, debut, fin - debut, dossier / nom)
                if ok:
                    exportes += 1
                    log(f"  ✅ {nom}  ({fin - debut:.0f}s)")
                else:
                    log(f"  ❌ Clip #{i} : {err[:200]}")
            else:
                try:
                    from moviepy.editor import VideoFileClip  # moviepy 1.x
                except ImportError:
                    from moviepy import VideoFileClip  # moviepy 2.x
                if video is None:
                    video = VideoFileClip(str(chemin))
                nom = f"{chemin.stem}_moment_{i:02d}_{fmt_temps(pic)}.mp4"
                clip = None
                try:
                    clip = _decouper_clip(video, debut, min(video.duration, fin))
                    clip.write_videofile(str(dossier / nom), codec="libx264", audio_codec="aac",
                                         preset="veryfast", threads=6, logger=None)
                    exportes += 1
                    log(f"  ✅ {nom}  ({fin - debut:.0f}s)")
                except Exception as e:
                    log(f"  ❌ Clip #{i} : {e}")
                finally:
                    if clip is not None:
                        try:
                            clip.close()
                        except Exception:
                            pass
    finally:
        if video is not None:
            try:
                video.close()
            except Exception:
                pass
    return exportes


def empecher_veille(log) -> None:
    """Empêche la mise en veille pendant le traitement (Mac et Windows)."""
    if sys.platform == "darwin":
        # -w : caffeinate s'arrête tout seul quand ce programme se ferme
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        log("☕ Mise en veille bloquée pendant le traitement (laisse le capot ouvert).")
    elif sys.platform.startswith("win"):
        import ctypes

        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        log("☕ Mise en veille bloquée pendant le traitement (branche le PC sur secteur).")


def rendre_veille() -> None:
    """Windows : rend au PC le droit de se mettre en veille."""
    if sys.platform.startswith("win"):
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
