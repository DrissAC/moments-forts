"""Crée une vidéo de démonstration de 3 minutes pour tester l'outil sans rushes.

Fond animé + bruit d'ambiance, avec deux « moments forts » simulés
(son fort + flash à l'image) à 0:45 et 2:10.

Usage : python scripts/generer_video_demo.py  → demo/soiree_demo.mp4
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from moments_forts.export import trouver_ffmpeg  # noqa: E402

SORTIE = Path(__file__).resolve().parent.parent / "demo" / "soiree_demo.mp4"
MOMENTS = [(45, 49), (130, 134)]  # secondes


def main() -> None:
    ffmpeg = trouver_ffmpeg()
    if not ffmpeg:
        sys.exit("ffmpeg introuvable : installe-le (ou pip install imageio-ffmpeg).")
    SORTIE.parent.mkdir(exist_ok=True)
    fenetres = "+".join(f"between(t,{a},{b})" for a, b in MOMENTS)
    filtre = (
        f"[2:a]volume='if({fenetres},0.8,0)':eval=frame[s];"
        "[1:a][s]amix=inputs=2:normalize=0[a];"
        f"[0:v]drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='{fenetres}'[v]"
    )
    subprocess.run([
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=180",
        "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.05:duration=180:sample_rate=44100",
        "-f", "lavfi", "-i", "sine=frequency=1500:duration=180:sample_rate=44100",
        "-filter_complex", filtre, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(SORTIE),
    ], check=True)
    print(f"✓ {SORTIE}  (moments forts attendus vers 0:45 et 2:10)")


if __name__ == "__main__":
    main()
