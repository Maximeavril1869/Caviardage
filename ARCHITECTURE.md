# Architecture — Caviardage

```
Caviardage/
├── app_caviardage.py      PC : application Streamlit (v3.5.0, un PDF + mode lot, port 8503)
├── lancer_caviardage.bat  PC : lanceur Windows
├── requirements.txt, .streamlit/config.toml
├── redaction_core.py      PC : caviardage PyMuPDF, OCR Tesseract, vérification (+ fonctions Streamlit)
├── redaction_gui.py       PC : ancienne interface Tkinter
├── caviardage_lot.py      PC : mode lot en ligne de commande
├── verifier_installation.py
└── ipad/                  PWA (dossier à servir tel quel)
    ├── index.html, style.css      interface
    ├── app.js                     interface : pages, zones (tableau à cocher, filtres), recherche texte/conditions, même mot partout, annuler groupé, vérification détaillée, lot, sorties
    ├── outils.js                  fonctions pures : conditions, lignes, mêmes mots, filtre de pages (même logique que la version PC)
    ├── moteur.js                  moteur : MuPDF, mots, recherche, OCR, caviardage, vérification
    ├── sw.js, manifest.webmanifest  hors ligne / installation
    ├── icons/
    └── vendor/
        ├── mupdf/                 MuPDF WASM (AGPL)
        └── tesseract/             Tesseract.js, cœur WASM, données fra + eng
```

Flux : PDF ouvert → rendu en canvas → zones en points PDF → copie du document → annotations « Redact » + `applyRedactions` (texte supprimé, pixels noircis) → enregistrement → relecture : plus aucun mot sous les zones.
Pages scannées : OCR (Tesseract.js) pour obtenir des mots et leurs positions ; les pixels sont noircis, à vérifier à l'œil.
