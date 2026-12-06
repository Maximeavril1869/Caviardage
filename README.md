# Caviardage PDF

Outil de caviardage **réel** de PDF (le texte et les pixels sont supprimés, pas seulement recouverts), 100 % local.

- **PC (recommandé)** : application Streamlit `app_caviardage.py` (**v3.7.2**), lancée par `lancer_caviardage.bat`. Recherche de mots, clic sur un mot, rectangle en deux clics, mode lot, recherche par conditions (commence par, contient, ne contient pas…), « tout sélectionner » (mots ou lignes), vérification détaillée.
- **PC (ancienne version)** : `redaction_gui.py` et `caviardage_lot.py` (Tkinter), conservés.
- **iPad / iPhone** : PWA dans `ipad/` (MuPDF et Tesseract.js en WebAssembly), installable sur l'écran d'accueil, fonctionne hors ligne. **Version actuelle : 1.1.0.** Même mot partout, recherche par conditions, tableau des zones (cases, filtres, tout cocher), vérification détaillée ; le doigt fait défiler, le Pencil dessine.

## Lancer la version PC
```
pip install --user -r requirements.txt
lancer_caviardage.bat
```
(ou `python -m streamlit run app_caviardage.py`). Adresse fixe : http://localhost:8503 (port forcé ; le serveur n'écoute que sur ta machine).

Voir `CARNET_DE_BORD.md` (historique) et `ARCHITECTURE.md` (structure).

## Licences
Les moteurs embarqués dans `ipad/vendor/` gardent leur licence : MuPDF (AGPL-3.0, Artifex), Tesseract.js (Apache-2.0) et ses données de langue.
