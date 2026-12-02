"""Lanceur de l'interface : double-cliquer sur ce fichier (Windows) ouvre l'application sans console."""

import sys
from pathlib import Path

# Lancé via pythonw (Windows, sans console) : stdout/stderr n'existent pas.
# On les redirige vers un fichier journal pour ne rien perdre en cas d'erreur.
if sys.stdout is None or sys.stderr is None:
    _journal = open(Path.home() / ".moments_forts.log", "a", encoding="utf-8")
    sys.stdout = sys.stdout or _journal
    sys.stderr = sys.stderr or _journal

sys.path.insert(0, str(Path(__file__).resolve().parent))

from moments_forts.gui import lancer_interface  # noqa: E402

lancer_interface()
