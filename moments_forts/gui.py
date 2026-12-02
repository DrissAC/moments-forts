"""Interface graphique (customtkinter) : choix des dossiers, réglages, progression, journal."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .traitement import REGLAGES_DEFAUT, traiter_dossier

try:
    import customtkinter as ctk
    import cv2  # noqa: F401
    import librosa  # noqa: F401
    DEPENDANCES_OK = True
except ImportError:
    DEPENDANCES_OK = False

FICHIER_REGLAGES = Path.home() / ".extracteur_moments_forts.json"


def travailler(cfg, q: queue.Queue, stop: threading.Event):
    """Lance le traitement dans un thread et renvoie journal et progression via la file."""
    total = traiter_dossier(
        cfg,
        log=lambda texte: q.put(("log", texte)),
        stop=stop,
        progression=lambda fait, n, nom: q.put(("progress", fait, n, nom)),
    )
    q.put(("fin", total))


# Palette de l'interface
BG = "#12141a"          # fond de la fenêtre
CARTE = "#1b1e26"       # fond des cartes
BORD = "#2a2f3b"        # bordures et boutons discrets
BORD_H = "#3a4150"      # survol des boutons discrets
ACCENT = "#7c5cff"      # couleur principale
ACCENT_H = "#6847f0"
TEXTE_DOUX = "#9aa3b2"  # texte secondaire
ROUGE = "#ef4444"


class Application:
    def __init__(self, racine):
        self.racine = racine
        racine.title("Moments Forts")
        racine.geometry("1040x700")
        racine.minsize(940, 600)
        racine.configure(fg_color=BG)

        self.q = queue.Queue()
        self.stop = threading.Event()
        self.thread = None

        reglages = dict(REGLAGES_DEFAUT)
        try:
            reglages.update(json.loads(FICHIER_REGLAGES.read_text()))
        except Exception:
            pass

        # Variables liées aux champs
        self.v_source = tk.StringVar(value=reglages["source"])
        self.v_sortie = tk.StringVar(value=reglages["sortie"])
        self.v_formats = tk.StringVar(value=reglages["formats"])
        self.v_avant = tk.StringVar(value=str(reglages["avant"]))
        self.v_apres = tk.StringVar(value=str(reglages["apres"]))
        self.v_sensi = tk.DoubleVar(value=float(reglages["sensibilite"]))
        self.v_distance = tk.StringVar(value=str(reglages["distance"]))
        self.v_max = tk.StringVar(value=str(reglages["max_clips"]))
        self.v_mouvement = tk.BooleanVar(value=bool(reglages["mouvement"]))
        self.v_visages = tk.BooleanVar(value=bool(reglages["visages"]))
        self.v_rapide = tk.BooleanVar(value=bool(reglages["rapide"]))
        self.v_veille = tk.BooleanVar(value=bool(reglages["veille"]))

        self.construire()
        racine.protocol("WM_DELETE_WINDOW", self.fermer)

    # ---------- construction de la fenêtre ----------
    def construire(self):
        r = self.racine
        r.grid_columnconfigure(0, weight=0, minsize=440)
        r.grid_columnconfigure(1, weight=1)
        r.grid_rowconfigure(1, weight=1)

        # En-tête
        entete = ctk.CTkFrame(r, fg_color="transparent")
        entete.grid(row=0, column=0, columnspan=2, sticky="ew",
                    padx=26, pady=(20, 8))
        ctk.CTkLabel(entete, text="🎬  Moments Forts",
                     font=ctk.CTkFont(size=28, weight="bold")).pack(side="left")
        ctk.CTkLabel(entete, text="Trouve tout seul les meilleurs moments "
                                  "de tes rushes (son + image)",
                     text_color=TEXTE_DOUX).pack(side="left", padx=16,
                                                 pady=(10, 0))

        # Colonne de gauche : réglages (défilante au cas où l'écran est petit)
        gauche = ctk.CTkScrollableFrame(r, fg_color="transparent", width=400)
        gauche.grid(row=1, column=0, sticky="nsew", padx=(20, 8), pady=(0, 20))

        # Colonne de droite : lancement, progression, journal
        droite = ctk.CTkFrame(r, fg_color="transparent")
        droite.grid(row=1, column=1, sticky="nsew", padx=(8, 26), pady=(0, 20))

        # --- Carte Dossiers ---
        c = self.carte(gauche, "📁  Dossiers")
        self.champ_dossier(c, "Vidéos à analyser", self.v_source)
        self.champ_dossier(c, "Clips exportés dans", self.v_sortie)
        ctk.CTkLabel(c, text="Formats acceptés",
                     text_color=TEXTE_DOUX).pack(anchor="w", padx=16)
        ctk.CTkEntry(c, textvariable=self.v_formats, height=34, fg_color=BG,
                     border_color=BORD).pack(fill="x", padx=16, pady=(2, 16))

        # --- Carte Réglages ---
        c = self.carte(gauche, "🎚️  Réglages")
        ligne = ctk.CTkFrame(c, fg_color="transparent")
        ligne.pack(fill="x", padx=16)
        ctk.CTkLabel(ligne, text="Sensibilité",
                     text_color=TEXTE_DOUX).pack(side="left")
        self.l_sensi = ctk.CTkLabel(ligne, text="", text_color=ACCENT,
                                    font=ctk.CTkFont(weight="bold"))
        self.l_sensi.pack(side="right")
        ctk.CTkSlider(c, from_=1, to=10, number_of_steps=18,
                      variable=self.v_sensi,
                      command=lambda _: self.maj_sensi(),
                      progress_color=ACCENT, button_color=ACCENT,
                      button_hover_color=ACCENT_H).pack(fill="x", padx=16,
                                                        pady=(6, 14))
        self.maj_sensi()

        grille = ctk.CTkFrame(c, fg_color="transparent")
        grille.pack(fill="x", padx=16)
        grille.grid_columnconfigure((0, 1), weight=1)
        self.stepper(grille, 0, 0, "Secondes avant le pic", self.v_avant, 5, 0)
        self.stepper(grille, 0, 1, "Secondes après le pic", self.v_apres, 5, 0)
        self.stepper(grille, 1, 0, "Écart min. entre clips (s)",
                     self.v_distance, 5, 1)
        self.stepper(grille, 1, 1, "Max clips par vidéo (0 = ∞)",
                     self.v_max, 1, 0)

        options = [
            (self.v_mouvement, "Changements d'image",
             "Compte les mouvements de caméra et les changements de plan."),
            (self.v_visages, "Bonus visages",
             "Favorise les moments où des visages sont visibles."),
            (self.v_rapide, "Mode rapide",
             "Coupe sans réencodage : très rapide, début précis à 1-2 s près."),
            (self.v_veille, "Garder l'ordinateur éveillé",
             "Empêche la veille pendant le traitement (laisse-le branché)."),
        ]
        for variable, titre, description in options:
            ctk.CTkSwitch(c, text=titre, variable=variable,
                          progress_color=ACCENT).pack(anchor="w", padx=16,
                                                      pady=(6, 0))
            ctk.CTkLabel(c, text=description, text_color=TEXTE_DOUX,
                         font=ctk.CTkFont(size=11), wraplength=340,
                         justify="left").pack(anchor="w", padx=62, pady=(0, 4))
        ctk.CTkFrame(c, height=10, fg_color="transparent").pack()

        # --- Colonne de droite ---
        boutons = ctk.CTkFrame(droite, fg_color="transparent")
        boutons.pack(fill="x")
        self.bouton_lancer = ctk.CTkButton(
            boutons, text="▶  Lancer l'analyse", height=48, corner_radius=12,
            font=ctk.CTkFont(size=15, weight="bold"), fg_color=ACCENT,
            hover_color=ACCENT_H, command=self.lancer)
        self.bouton_lancer.pack(side="left", fill="x", expand=True)
        self.bouton_stop = ctk.CTkButton(
            boutons, text="⏹  Arrêter", width=120, height=48, corner_radius=12,
            fg_color="transparent", border_width=1, border_color=ROUGE,
            text_color=ROUGE, hover_color="#2a1a1d", state="disabled",
            command=self.arreter)
        self.bouton_stop.pack(side="left", padx=(10, 0))
        ctk.CTkButton(boutons, text="📂", width=48, height=48, corner_radius=12,
                      fg_color=BORD, hover_color=BORD_H,
                      command=self.ouvrir_sortie).pack(side="left",
                                                       padx=(10, 0))

        self.barre = ctk.CTkProgressBar(droite, height=10, fg_color=BORD,
                                        progress_color=ACCENT)
        self.barre.set(0)
        self.barre.pack(fill="x", pady=(18, 6))
        self.l_etat = ctk.CTkLabel(droite, text="Prêt.", anchor="w",
                                   text_color=TEXTE_DOUX)
        self.l_etat.pack(fill="x")

        police = "Consolas" if sys.platform.startswith("win") else "Menlo"
        self.journal = ctk.CTkTextbox(
            droite, fg_color=CARTE, border_width=1, border_color=BORD,
            corner_radius=12, wrap="word",
            font=ctk.CTkFont(family=police, size=12))
        self.journal.pack(fill="both", expand=True, pady=(12, 0))
        self.ecrire("Choisis le dossier de tes vidéos, règle la sensibilité "
                    "puis clique sur « Lancer l'analyse ».\n"
                    "Les clips seront rangés dans un sous-dossier par vidéo.")

    # ---------- petits composants ----------
    def carte(self, parent, titre):
        c = ctk.CTkFrame(parent, fg_color=CARTE, corner_radius=14,
                         border_width=1, border_color=BORD)
        c.pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(c, text=titre,
                     font=ctk.CTkFont(size=15, weight="bold")).pack(
            anchor="w", padx=16, pady=(14, 8))
        return c

    def champ_dossier(self, parent, texte, variable):
        ctk.CTkLabel(parent, text=texte,
                     text_color=TEXTE_DOUX).pack(anchor="w", padx=16)
        ligne = ctk.CTkFrame(parent, fg_color="transparent")
        ligne.pack(fill="x", padx=16, pady=(2, 12))
        ctk.CTkEntry(ligne, textvariable=variable, height=34, fg_color=BG,
                     border_color=BORD).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(ligne, text="Parcourir", width=88, height=34,
                      fg_color=BORD, hover_color=BORD_H,
                      command=lambda: self.choisir_dossier(variable)
                      ).pack(side="left", padx=(8, 0))

    def stepper(self, parent, ligne, col, texte, variable, pas, mini):
        """Champ numérique avec boutons − et +."""
        bloc = ctk.CTkFrame(parent, fg_color="transparent")
        bloc.grid(row=ligne, column=col, sticky="w", pady=(0, 12), padx=(0, 8))
        ctk.CTkLabel(bloc, text=texte, text_color=TEXTE_DOUX,
                     font=ctk.CTkFont(size=12)).pack(anchor="w")
        rang = ctk.CTkFrame(bloc, fg_color="transparent")
        rang.pack(anchor="w", pady=(3, 0))

        def bouger(sens):
            valeur = self.entier(variable, mini, mini)
            variable.set(str(max(mini, valeur + sens * pas)))

        ctk.CTkButton(rang, text="−", width=32, height=32, fg_color=BORD,
                      hover_color=BORD_H,
                      command=lambda: bouger(-1)).pack(side="left")
        ctk.CTkEntry(rang, textvariable=variable, width=56, height=32,
                     justify="center", fg_color=BG,
                     border_color=BORD).pack(side="left", padx=4)
        ctk.CTkButton(rang, text="+", width=32, height=32, fg_color=BORD,
                      hover_color=BORD_H,
                      command=lambda: bouger(1)).pack(side="left")

    # ---------- actions ----------
    def choisir_dossier(self, variable):
        dossier = filedialog.askdirectory(initialdir=variable.get() or "~")
        if dossier:
            variable.set(dossier)

    def ouvrir_sortie(self):
        dossier = Path(self.v_sortie.get().strip())
        if not dossier.is_dir():
            messagebox.showinfo("Dossier introuvable",
                                "Le dossier de sortie n'existe pas encore : "
                                "il sera créé au premier lancement.")
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(dossier))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(dossier)])
            else:
                subprocess.Popen(["xdg-open", str(dossier)])
        except Exception as e:
            messagebox.showerror("Impossible d'ouvrir le dossier", str(e))

    def maj_sensi(self):
        v = round(self.v_sensi.get(), 1)
        if v <= 3:
            texte = "strict (peu de clips)"
        elif v <= 7:
            texte = "équilibré"
        else:
            texte = "permissif (beaucoup)"
        self.l_sensi.configure(text=f"{v:.1f} · {texte}")

    def ecrire(self, texte):
        self.journal.configure(state="normal")
        self.journal.insert("end", texte + "\n")
        self.journal.see("end")
        self.journal.configure(state="disabled")

    @staticmethod
    def entier(variable, defaut, minimum=0):
        try:
            return max(minimum, int(float(variable.get())))
        except (ValueError, tk.TclError):
            return defaut

    def lire_reglages(self):
        return {
            "source": self.v_source.get().strip(),
            "sortie": self.v_sortie.get().strip(),
            "formats": self.v_formats.get(),
            "avant": self.entier(self.v_avant, 30),
            "apres": self.entier(self.v_apres, 30),
            "sensibilite": round(self.v_sensi.get(), 1),
            "distance": self.entier(self.v_distance, 30, minimum=1),
            "max_clips": self.entier(self.v_max, 8),
            "mouvement": self.v_mouvement.get(),
            "visages": self.v_visages.get(),
            "rapide": self.v_rapide.get(),
            "veille": self.v_veille.get(),
        }

    def lancer(self):
        cfg = self.lire_reglages()
        if not cfg["source"] or not Path(cfg["source"]).is_dir():
            messagebox.showwarning("Dossier manquant",
                                   "Choisis le dossier contenant tes vidéos.")
            return
        if not cfg["sortie"]:
            messagebox.showwarning("Dossier manquant",
                                   "Choisis un dossier de sortie.")
            return
        try:
            FICHIER_REGLAGES.write_text(json.dumps(cfg, indent=2))
        except OSError:
            pass

        self.stop.clear()
        self.bouton_lancer.configure(state="disabled")
        self.bouton_stop.configure(state="normal")
        self.barre.set(0)
        self.journal.configure(state="normal")
        self.journal.delete("1.0", "end")
        self.journal.configure(state="disabled")

        self.thread = threading.Thread(target=travailler,
                                       args=(cfg, self.q, self.stop),
                                       daemon=True)
        self.thread.start()
        self.racine.after(100, self.surveiller)

    def arreter(self):
        self.stop.set()
        self.bouton_stop.configure(state="disabled")
        self.l_etat.configure(
            text="Arrêt en cours (fin de l'opération en cours)…")

    def surveiller(self):
        """Vide la file de messages envoyés par le thread de traitement."""
        try:
            while True:
                type_msg, *donnees = self.q.get_nowait()
                if type_msg == "log":
                    self.ecrire(donnees[0])
                elif type_msg == "progress":
                    fait, total, nom = donnees
                    self.barre.set(fait / total if total else 0)
                    self.l_etat.configure(
                        text=f"{fait}/{total} vidéos terminées — {nom}")
                elif type_msg == "fin":
                    self.terminer(donnees[0])
                    return
        except queue.Empty:
            pass
        self.racine.after(100, self.surveiller)

    def terminer(self, total):
        self.bouton_lancer.configure(state="normal")
        self.bouton_stop.configure(state="disabled")
        self.l_etat.configure(text=f"Terminé — {total} clip(s) exporté(s).")
        self.ecrire(f"✨ Terminé : {total} clip(s) dans {self.v_sortie.get()}")

    def fermer(self):
        if self.thread and self.thread.is_alive():
            if not messagebox.askyesno("Traitement en cours",
                                       "Un traitement est en cours. Quitter ?"):
                return
            self.stop.set()
        self.racine.destroy()


PAQUETS = ["moviepy", "librosa", "numpy", "scipy", "opencv-python",
           "imageio-ffmpeg", "customtkinter"]


def ecran_installation(racine: tk.Tk):
    """
    Première ouverture : installe tout seul les composants manquants,
    puis relance le programme. Rien à taper dans un terminal.
    """
    racine.title("Première installation")
    racine.geometry("520x260")
    cadre = ttk.Frame(racine, padding=18)
    cadre.pack(fill="both", expand=True)
    ttk.Label(cadre, text="Installation des composants (une seule fois)",
              font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
    ttk.Label(cadre, text="Ça prend 2 à 5 minutes. Ne ferme pas cette fenêtre.",
              ).pack(anchor="w", pady=(4, 10))
    barre = ttk.Progressbar(cadre, mode="indeterminate")
    barre.pack(fill="x")
    barre.start(12)
    etat = ttk.Label(cadre, text="Démarrage…", wraplength=480, justify="left")
    etat.pack(anchor="w", pady=(10, 0))

    messages = queue.Queue()

    def travail():
        python = sys.executable
        if python.lower().endswith("pythonw.exe"):       # Windows sans console
            python = python[:-len("pythonw.exe")] + "python.exe"
        cmd = [python, "-m", "pip", "install", *PAQUETS]
        drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True,
                                    creationflags=drapeaux)
            fin = []
            for ligne in proc.stdout:
                ligne = ligne.strip()
                if ligne:
                    fin = (fin + [ligne])[-6:]
                    messages.put(("ligne", ligne[:90]))
            proc.wait()
            if proc.returncode == 0:
                messages.put(("ok", ""))
            else:
                messages.put(("erreur", "\n".join(fin)))
        except Exception as e:
            messages.put(("erreur", str(e)))

    def surveiller():
        try:
            while True:
                type_msg, texte = messages.get_nowait()
                if type_msg == "ligne":
                    etat.config(text=texte)
                elif type_msg == "ok":
                    barre.stop()
                    racine.destroy()
                    # Relance le programme maintenant que tout est installé
                    subprocess.Popen([sys.executable, "-m", "moments_forts"],
                                     cwd=str(Path(__file__).resolve().parent.parent))
                    return
                elif type_msg == "erreur":
                    barre.stop()
                    messagebox.showerror(
                        "Installation impossible",
                        "L'installation automatique a échoué.\n\n" + texte +
                        "\n\nSi ton Python est très récent (3.13 ou plus), "
                        "installe Python 3.12 depuis python.org.")
                    racine.destroy()
                    return
        except queue.Empty:
            pass
        racine.after(200, surveiller)

    threading.Thread(target=travail, daemon=True).start()
    racine.after(200, surveiller)


def lancer_interface():
    if DEPENDANCES_OK:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        racine = ctk.CTk()
        Application(racine)
    else:
        racine = tk.Tk()
        ecran_installation(racine)
    racine.mainloop()
