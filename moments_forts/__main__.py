"""Point d'entrée.

Sans argument : ouvre l'interface graphique.
    python -m moments_forts

Avec un dossier : traitement en ligne de commande (pratique pour automatiser).
    python -m moments_forts rushes/ -o clips/ --sensibilite 7 --max-clips 5
"""

from __future__ import annotations

import argparse
import sys
import threading

from .traitement import REGLAGES_DEFAUT


def main() -> int:
    if len(sys.argv) == 1:
        from .gui import lancer_interface

        lancer_interface()
        return 0

    d = REGLAGES_DEFAUT
    p = argparse.ArgumentParser(prog="moments_forts", description="Extrait automatiquement les moments forts de vidéos.")
    p.add_argument("source", help="Dossier contenant les vidéos")
    p.add_argument("-o", "--sortie", default=d["sortie"], help="Dossier où ranger les clips")
    p.add_argument("--formats", default=d["formats"], help="Extensions acceptées (défaut : %(default)s)")
    p.add_argument("--avant", type=int, default=d["avant"], help="Secondes gardées avant le pic (défaut : %(default)s)")
    p.add_argument("--apres", type=int, default=d["apres"], help="Secondes gardées après le pic (défaut : %(default)s)")
    p.add_argument("--sensibilite", type=float, default=d["sensibilite"], help="1 strict → 10 permissif (défaut : %(default)s)")
    p.add_argument("--distance", type=int, default=d["distance"], help="Écart minimal entre deux clips, en s (défaut : %(default)s)")
    p.add_argument("--max-clips", type=int, default=d["max_clips"], help="Clips max par vidéo, 0 = illimité (défaut : %(default)s)")
    p.add_argument("--sans-mouvement", action="store_true", help="Ignorer les changements d'image")
    p.add_argument("--sans-visages", action="store_true", help="Pas de bonus visages")
    p.add_argument("--reencoder", action="store_true", help="Réencoder les clips (plus lent, coupe à l'image près)")
    a = p.parse_args()

    cfg = {
        "source": a.source, "sortie": a.sortie, "formats": a.formats, "avant": a.avant, "apres": a.apres,
        "sensibilite": a.sensibilite, "distance": max(1, a.distance), "max_clips": a.max_clips,
        "mouvement": not a.sans_mouvement, "visages": not a.sans_visages, "rapide": not a.reencoder,
        "veille": True,
    }

    from .traitement import traiter_dossier

    total = traiter_dossier(cfg, log=print, stop=threading.Event())
    print(f"✨ Terminé : {total} clip(s) dans {cfg['sortie']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
