# Carnet de bord — Caviardage

## 24/11/2026 — Version PC (existant)
Dépôt créé avec 4 modules Python : `redaction_core.py`, `redaction_gui.py`, `caviardage_lot.py`, `verifier_installation.py`. Non exécutés lors de la reprise.

## 24/11/2026 — Version iPad 1.0.0 (branche `ipad-pwa`)
- Nouvelle PWA dans `ipad/` : rectangle au doigt/Pencil, toucher d'un mot, annuler/rétablir, zoom, OCR de page, mode lot (mots à masquer sur plusieurs PDF), vérification après caviardage, partage vers Fichiers.
- Moteur : MuPDF WebAssembly (caviardage réel : texte supprimé, pixels d'image noircis). OCR : Tesseract.js (fra+eng), hors ligne.
- Haut d'écran réglé comme Alcoolémie (safe-area + 28 px, barre d'état « default »).
- Nettoyage : `__pycache__` et PDF de test retirés du dépôt, `.gitignore` ajouté, README rédigé.
- Tests (Chromium, faux PDF) : texte supprimé, scan noirci après OCR, lot OK. **Pas encore testé sur un vrai iPad.**

## À faire
- Tester sur l'iPad (Safari, installation écran d'accueil, partage vers Fichiers, gros PDF).
- Activer GitHub Pages, puis fusionner `ipad-pwa` dans `main` après validation.
- Dépôt rendu public pour GitHub Pages ; mention « Tous droits réservés » retirée (25/11/2026). Les moteurs gardent leur licence (MuPDF AGPL).
