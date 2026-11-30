# Carnet de bord — Caviardage

## 24/11/2026 — Version PC (existant)
Dépôt créé avec 4 modules Python : `redaction_core.py`, `redaction_gui.py`, `caviardage_lot.py`, `verifier_installation.py`. Non exécutés lors de la reprise.

## 24/11/2026 — Version iPad 1.0.0 (branche `ipad-pwa`)
- Nouvelle PWA dans `ipad/` : rectangle au doigt/Pencil, toucher d'un mot, annuler/rétablir, zoom, OCR de page, mode lot (mots à masquer sur plusieurs PDF), vérification après caviardage, partage vers Fichiers.
- Moteur : MuPDF WebAssembly (caviardage réel : texte supprimé, pixels d'image noircis). OCR : Tesseract.js (fra+eng), hors ligne.
- Haut d'écran réglé comme Alcoolémie (safe-area + 28 px, barre d'état « default »).
- Nettoyage : `__pycache__` et PDF de test retirés du dépôt, `.gitignore` ajouté, README rédigé.
- Tests (Chromium, faux PDF) : texte supprimé, scan noirci après OCR, lot OK. **Pas encore testé sur un vrai iPad.**

## 29/11/2026 — Version PC Streamlit 3.0.0
- Demande : Tkinter peu ergonomique ; difficulté à trouver les mots ; vérification imprécise quand moins de textes cachés que de caviardages.
- `app_caviardage.py` : recherche de mots (cases à cocher par occurrence, contexte), clic sur un mot, rectangle en deux clics, OCR de page optionnel, caviardage, téléchargement.
- Vérification détaillée : par zone (confirmé / texte encore présent / à regarder à l'œil, avec page, texte et aperçu) et contre-vérification par expression (toute occurrence non couverte est listée avec page et contexte).
- Ajouts dans `redaction_core.py` ; `requirements.txt`, `.streamlit/config.toml` (thème sombre, serveur local seulement, pas de télémétrie), `lancer_caviardage.bat`.
- Testé (Streamlit 1.67, Python 3.13, faux PDF, navigateur). **Pas encore testé sur le PC du boulot (Python 3.14).**

## 29/11/2026 — Streamlit 3.1.0
- Mode lot intégré à l'app (plusieurs PDF, mêmes mots, OCR optionnel, ZIP de sortie, même vérification détaillée par fichier).
- Port forcé sur 8503, adresse 127.0.0.1 (config.toml + lanceur .bat).
- Testé (faux PDF texte et scan, OCR compris) ; le chemin Tesseract Windows de `chemin_tesseract.txt` n'existe que sur le PC du boulot.

## 29/11/2026 — Streamlit 3.2.0
- « Tout sélectionner » (cette page / tout le document, par mots ou par lignes) : on décoche ensuite en cliquant sur une zone rouge (outil Mot) ou dans la liste. « Désélectionner cette page » ajouté.
- Rechargement automatique de l'app à chaque modification du code (`runOnSave = true` dans config.toml).

## 29/11/2026 — Streamlit 3.3.0
- Cochage multiple dans les deux tableaux (résultats de recherche, zones) : Tout cocher / Tout décocher / Inverser, et « Cocher / Décocher le filtre » (texte contient, page, plage de lignes). Raison : le tableau de Streamlit ne permet de cocher qu'une case à la fois.

## 29/11/2026 — Streamlit 3.4.0
- Filtres d'affichage dans les tableaux (texte, pages, origine) ; les boutons Cocher / Décocher / Inverser agissent sur les lignes affichées. Remplace les filtres de la 3.3.0 (plage de lignes retirée).
- Colonne « Origine » = comment la zone a été créée : recherche, mot (clic), rectangle, tout (tout sélectionner).

## 29/11/2026 — Streamlit 3.5.0
- Tableaux à sélection multiple native (comme RangeTout : `st.dataframe` en `multi-row`) : clic, Maj+clic pour une plage, case d'en-tête pour tout. Remplace les cases à cocher du `data_editor` (3.3.0/3.4.0), où l'on ne pouvait cocher qu'une case à la fois.
- Résultats de recherche : tout est sélectionné au départ ; zones : rien. Boutons Sélectionner / Désélectionner / Inverser sur les lignes affichées, filtres d'affichage conservés.
- Testé dans un navigateur : clic = 1 ligne, Maj+clic = 4 lignes.

## 30/11/2026 — iPad 1.0.1 (main)
- Correctif : impossible de faire défiler la page au doigt (le calque de dessin bloquait tous les gestes). Désormais le doigt fait défiler et le Pencil dessine ; le bouton « Doigt » permet de dessiner au doigt. En mode Mot, un simple toucher sélectionne le mot.
- Constat : les fonctions ajoutées ce jour-là à la version PC (Streamlit 3.5 à 3.7) n'existent pas sur l'iPad.

## 30/11/2026 — iPad 1.1.0 (main)
- Reprise sur l'iPad des fonctions de la version PC : « Même mot partout » (case dans la barre d'outils, un second toucher retire), recherche par texte ou par conditions (commence par, se termine par, contient, ne contient pas, est exactement ; ET/OU ; mots ou lignes), tableau des zones à cocher avec filtres pages/texte/origine, tout cocher, inverser, retirer, tout effacer, vérification détaillée au caviardage (zone par zone + contre-vérification des expressions et conditions).
- Annuler / rétablir agit sur l'opération entière (tous les mots d'un « même mot partout » d'un coup).
- Nouveau fichier `outils.js` (fonctions pures). Testé sous Chromium (toucher, défilement tactile, conditions, rapport) ; pas encore sur un vrai iPad.
- Limites : les pages scannées ne sont prises en compte par « même mot partout » que si elles ont déjà été lues par OCR ; la contre-vérification des conditions est ignorée si une condition est négative (« ne contient pas »).

## À faire
- Tester sur l'iPad (Safari, installation écran d'accueil, partage vers Fichiers, gros PDF).
- Activer GitHub Pages, puis fusionner `ipad-pwa` dans `main` après validation.
- Dépôt rendu public pour GitHub Pages ; mention « Tous droits réservés » retirée (25/11/2026). Les moteurs gardent leur licence (MuPDF AGPL).
