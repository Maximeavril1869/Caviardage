# Caviardage PDF

Outil de caviardage **réel** de PDF (le texte et les pixels sont supprimés, pas seulement recouverts), 100 % local.

- **PC** : scripts Python (`redaction_gui.py`, `caviardage_lot.py`, PyMuPDF, Tkinter, Tesseract optionnel).
- **iPad / iPhone** : PWA dans `ipad/` (MuPDF et Tesseract.js en WebAssembly), installable sur l'écran d'accueil, fonctionne hors ligne. **Version actuelle : 1.0.0.**

Voir `CARNET_DE_BORD.md` (historique) et `ARCHITECTURE.md` (structure).

## Licences
Le code des scripts et de l'app est la propriété de son auteur. Les moteurs embarqués dans `ipad/vendor/` gardent leur licence : MuPDF (AGPL-3.0, Artifex), Tesseract.js (Apache-2.0) et ses données de langue.
