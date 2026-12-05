# Moments Forts

Un outil Python qui parcourt un dossier de vidéos, repère tout seul les meilleurs moments de chacune (son + image) et les exporte en clips courts.

Je l'ai écrit pour trier des heures de rushes : au lieu de tout regarder pour retrouver les passages intéressants, on lance l'analyse sur le dossier et on récupère quelques clips par vidéo, rangés dans un sous-dossier.

![Score d'intensité et clips retenus](docs/score_demo.png)

## Comment il repère les moments forts

Chaque vidéo reçoit un score d'intensité, seconde par seconde, qui combine :

- **le volume sonore** ;
- **l'énergie dans la bande des voix** (800-4000 Hz), pour les rires, les cris et les conversations animées ;
- **le mouvement à l'image**, mesuré sur une image par seconde réduite à 320 px pour aller vite ;
- **la présence de visages**, en petit bonus.

Chaque signal est comparé à l'ambiance de la vidéo elle-même (médiane et écart absolu médian), pas à une valeur fixe. Une vidéo de soirée bruyante et une vidéo de plage calme sont donc jugées chacune selon leur propre niveau normal.

Ensuite, l'outil prend les secondes au score le plus haut, en imposant un écart minimal entre deux clips : on obtient plusieurs moments différents par vidéo, et pas cinq clips de la même scène.

## Installation

```bash
git clone https://github.com/DrissAC/moments-forts.git
cd moments-forts
pip install -r requirements.txt
```

Il faut aussi **ffmpeg** pour la découpe rapide (`brew install ffmpeg` sur Mac, `winget install Gyan.FFmpeg` sur Windows). Sans lui, l'outil réencode les clips avec moviepy, ce qui marche mais prend plus de temps.

## Utilisation

**Avec l'interface :** `python -m moments_forts`, ou double-clic sur `Moments Forts.pyw` sous Windows. Au premier lancement, si des composants manquent, l'application les installe toute seule.

On choisit le dossier des vidéos et le dossier de sortie, on règle la sensibilité, puis on lance. La progression et le journal s'affichent en direct, et on peut arrêter à tout moment. Les réglages sont mémorisés d'une fois sur l'autre.

**En ligne de commande**, pratique pour automatiser :

```bash
python -m moments_forts rushes/ -o clips/ --sensibilite 7 --max-clips 5
```

```
🗂️  1 vidéo(s) à traiter

─── [1/1] soiree_demo.mp4
  ⏱️  Durée : 3 min 0 s
  👁️  Analyse visuelle…
  🎯 2 moment(s) retenu(s) : 00m46s, 02m11s
  ✅ soiree_demo_moment_01_00m46s.mp4  (15s)
  ✅ soiree_demo_moment_02_02m11s.mp4  (15s)

✨ Terminé : 2 clip(s) dans clips/
```

Les réglages principaux :

| Réglage | Rôle | Défaut |
|---|---|---|
| Sensibilité | De 1 (strict, peu de clips) à 10 (permissif) | 6 |
| Avant / après | Secondes gardées autour du pic | 30 / 30 |
| Écart minimal | Distance minimale entre deux clips, en secondes | 30 |
| Clips max | Nombre maximum de clips par vidéo (0 = illimité) | 8 |
| Mode rapide | Découpe sans réencodage avec ffmpeg : quasi instantané, précis à 1-2 s près | activé |

`python -m moments_forts --help` liste toutes les options.

## Tester sans avoir de rushes

```bash
python scripts/generer_video_demo.py
python -m moments_forts demo/ -o clips/ --max-clips 2 --avant 5 --apres 10
```

Le script crée une vidéo de 3 minutes avec deux moments forts simulés (son fort et flash à l'image) vers 0:45 et 2:10. L'outil doit les retrouver. Le graphique en haut de cette page vient de cette vidéo.

Les tests (`pytest`) vérifient la logique de détection sur des signaux synthétiques.

## Quelques détails pratiques

- Les clips sont coupés sans réencodage quand c'est possible, donc en quelques secondes même sur un disque externe.
- Seules la vidéo et la première piste audio sont gardées : les pistes de données des caméras DJI ou GoPro bloquent sinon certains exports.
- Les fichiers parasites `._xxx.mp4` que macOS crée sur les disques NTFS sont ignorés.
- L'ordinateur est empêché de se mettre en veille pendant le traitement (Mac et Windows).
- Une vidéo en erreur n'arrête pas le traitement des suivantes.
- Si la version de librosa ne sait pas lire l'audio d'un mp4, il est décodé directement avec ffmpeg ; si la version d'OpenCV ne fournit pas le détecteur de visages, le bonus est simplement ignoré.

## Organisation du code

```
moments_forts/
  analyse.py      signaux audio et vidéo, score, choix des pics
  export.py       découpe ffmpeg ou moviepy, mise en veille
  traitement.py   traitement d'un dossier (commun à l'interface et à la ligne de commande)
  gui.py          interface graphique (customtkinter)
  __main__.py     point d'entrée : interface ou ligne de commande
scripts/
  generer_video_demo.py
tests/
```

## Limites

La détection repose sur le son et le mouvement : un moment calme mais important (un beau paysage, un silence) ne sera pas repéré. Le détecteur de visages est simple et ne reconnaît que les visages de face.

---

Projet réalisé par Driss Ait-Chaite, développeur freelance en automatisation et IA. Contact : [Malt](https://www.malt.fr/profile/drissaitchaite) · [LinkedIn](https://www.linkedin.com/in/drissaitchaite)
