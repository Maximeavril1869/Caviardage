"""
Fonctions de caviardage reel de PDF (texte + pixels d'image), via PyMuPDF,
plus les fonctions de verification et de recherche par mots (pour le mode lot).
Separe de l'interface graphique pour pouvoir etre teste seul.
"""
import os
import pymupdf  # PyMuPDF


# ---------------------------------------------------------------------------
# Caviardage
# ---------------------------------------------------------------------------

def appliquer_caviardage(chemin_entree, chemin_sortie, zones_par_page):
    """
    zones_par_page : dict {numero_page (int, 0-based): [pymupdf.Rect ou tuple(x0,y0,x1,y1), ...]}
    Les coordonnees sont en points PDF (celles renvoyees par PyMuPDF), pas en pixels ecran.
    """
    doc = pymupdf.open(chemin_entree)
    try:
        for num_page, zones in zones_par_page.items():
            if not zones:
                continue
            page = doc[num_page]
            for zone in zones:
                rect = pymupdf.Rect(zone)
                # add_redact_annot marque la zone : a l'application, le texte de ce
                # rectangle est supprime du flux de contenu (pas seulement masque
                # visuellement), et pas seulement recouvert par un rectangle noir.
                page.add_redact_annot(rect, fill=(0, 0, 0))
            # images=pymupdf.PDF_REDACT_IMAGE_PIXELS (comportement par defaut) : noircit
            # aussi les pixels des images situees sous les rectangles. C'est ce qui
            # permet de traiter le cas des PDF scannes, ou la page entiere est une image.
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        # garbage=4 : nettoie les objets PDF devenus orphelins (dont des restes de
        # donnees qui ne devraient plus etre referencees apres le caviardage).
        doc.save(chemin_sortie, garbage=4, deflate=True)
    finally:
        doc.close()


def type_page(doc, num_page, seuil_caracteres=10):
    """Renvoie 'texte' si la page contient du texte selectionnable, sinon 'image'."""
    texte = doc[num_page].get_text().strip()
    return "texte" if len(texte) >= seuil_caracteres else "image"


def mots_de_la_page(doc, num_page):
    """Renvoie la liste des mots natifs avec leur position (PDF texte selectionnable).
    Chaque element : (x0, y0, x1, y1, mot)."""
    return [(w[0], w[1], w[2], w[3], w[4]) for w in doc[num_page].get_text("words")]


def texte_dans_zone(doc, num_page, zone):
    """Renvoie le texte natif contenu dans une zone, pour verification ulterieure."""
    return doc[num_page].get_text("text", clip=pymupdf.Rect(zone)).strip()


# ---------------------------------------------------------------------------
# OCR pour les pages scannees (necessite le logiciel Tesseract OCR installe
# separement sur le systeme, en plus du paquet pip "pytesseract" ci-dessous).
# ---------------------------------------------------------------------------

_OCR_DISPONIBLE = None  # cache : None = pas encore teste, True/False = resultat
_DERNIERE_ERREUR_OCR = None  # message d'erreur de la derniere tentative, pour diagnostic

_NOM_FICHIER_CHEMIN_TESSERACT = "chemin_tesseract.txt"


def _configurer_chemin_tesseract_si_fourni():
    """
    Si un fichier chemin_tesseract.txt existe a cote de ce script et contient
    le chemin complet vers tesseract.exe (ou l'executable tesseract), on
    l'indique explicitement a pytesseract. Utile quand Tesseract est installe
    mais pas accessible via le PATH systeme (cas frequent sous Windows).
    """
    import pytesseract
    dossier = os.path.dirname(os.path.abspath(__file__))
    fichier = os.path.join(dossier, _NOM_FICHIER_CHEMIN_TESSERACT)
    if os.path.exists(fichier):
        with open(fichier, "r", encoding="utf-8") as f:
            chemin = f.read().strip()
        if chemin:
            pytesseract.pytesseract.tesseract_cmd = chemin


def ocr_disponible():
    """Teste une seule fois si pytesseract + le logiciel Tesseract sont utilisables."""
    global _OCR_DISPONIBLE, _DERNIERE_ERREUR_OCR
    if _OCR_DISPONIBLE is not None:
        return _OCR_DISPONIBLE
    try:
        import pytesseract
        _configurer_chemin_tesseract_si_fourni()
        pytesseract.get_tesseract_version()
        _OCR_DISPONIBLE = True
    except Exception as e:
        _OCR_DISPONIBLE = False
        _DERNIERE_ERREUR_OCR = str(e)
    return _OCR_DISPONIBLE


def diagnostiquer_ocr():
    """Renvoie un texte explicatif detaille sur l'etat de l'OCR, pour aider au depannage."""
    import shutil
    lignes = []
    try:
        import pytesseract
        lignes.append(f"pytesseract importe (version du paquet : {getattr(pytesseract, '__version__', 'inconnue')})")
    except Exception as e:
        return f"Le paquet Python 'pytesseract' n'est pas installe ou ne s'importe pas : {e}\nSolution : pip install pytesseract"

    dossier = os.path.dirname(os.path.abspath(__file__))
    fichier_chemin = os.path.join(dossier, _NOM_FICHIER_CHEMIN_TESSERACT)
    if os.path.exists(fichier_chemin):
        with open(fichier_chemin, "r", encoding="utf-8") as f:
            chemin = f.read().strip()
        lignes.append(f"Fichier {_NOM_FICHIER_CHEMIN_TESSERACT} trouve, chemin indique : {chemin}")
        lignes.append(f"Ce chemin existe sur le disque : {os.path.exists(chemin)}")
    else:
        lignes.append(f"Pas de fichier {_NOM_FICHIER_CHEMIN_TESSERACT} : Tesseract est cherche via le PATH systeme.")
        trouve = shutil.which("tesseract")
        lignes.append(f"Recherche de 'tesseract' dans le PATH : {trouve or 'INTROUVABLE'}")

    ok = ocr_disponible()
    lignes.append(f"Resultat final ocr_disponible() : {ok}")
    if not ok and _DERNIERE_ERREUR_OCR:
        lignes.append(f"Derniere erreur rencontree : {_DERNIERE_ERREUR_OCR}")
    return "\n".join(lignes)


def mots_ocr_de_la_page(doc, num_page, zoom_ocr=2.0, langue="fra+eng"):
    """
    Renvoie la liste des mots detectes par OCR sur une page scannee, avec leur
    position en points PDF : [(x0, y0, x1, y1, mot), ...].
    Leve une exception si l'OCR n'est pas disponible (voir ocr_disponible()).

    Limite importante : l'OCR peut manquer des mots, mal les decouper, ou se
    tromper sur des caracteres proches (0/O, 1/l, etc.). Une verification
    visuelle du resultat reste necessaire.
    """
    import pytesseract
    from PIL import Image

    page = doc[num_page]
    matrice = pymupdf.Matrix(zoom_ocr, zoom_ocr)
    pixmap = page.get_pixmap(matrix=matrice)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)

    donnees = pytesseract.image_to_data(image, lang=langue, output_type=pytesseract.Output.DICT)
    mots = []
    for i in range(len(donnees["text"])):
        mot = donnees["text"][i].strip()
        if not mot:
            continue
        x, y, w, h = (donnees["left"][i], donnees["top"][i],
                      donnees["width"][i], donnees["height"][i])
        # les coordonnees OCR sont en pixels de l'image rendue a zoom_ocr ; on
        # les reconvertit en points PDF en divisant par ce meme zoom.
        mots.append((x / zoom_ocr, y / zoom_ocr, (x + w) / zoom_ocr, (y + h) / zoom_ocr, mot))
    return mots


# ---------------------------------------------------------------------------
# Verification apres caviardage
# ---------------------------------------------------------------------------

def verifier_resultat(chemin_sortie, textes_a_verifier):
    """
    Relit le PDF produit et cherche si l'un des textes fournis (extraits AVANT
    caviardage depuis les zones concernees) est encore present et extractible.
    Renvoie la liste des textes qui posent probleme (vide = tout est OK cote texte).

    Ne couvre pas les pixels d'image : une zone d'image caviardee ne "contient"
    pas de texte extractible par nature, donc cette fonction ne peut pas prouver
    qu'une photo/scan a bien ete noircie. Pour ca, une verification visuelle du
    PDF produit reste necessaire.
    """
    textes_non_vides = [t for t in textes_a_verifier if t and t.strip()]
    if not textes_non_vides:
        return []
    doc = pymupdf.open(chemin_sortie)
    try:
        texte_total = ""
        for page in doc:
            texte_total += page.get_text()
    finally:
        doc.close()
    return [t for t in textes_non_vides if t in texte_total]


# ---------------------------------------------------------------------------
# Mode lot : recherche automatique d'expressions dans le texte natif, sur
# un ou plusieurs fichiers. Ne fonctionne que sur les PDF avec texte
# selectionnable (pas sur les pages scannees, sauf si l'OCR est active et
# integre separement).
# ---------------------------------------------------------------------------

def zones_par_recherche(doc, expressions, sensible_a_la_casse=False):
    """
    Cherche chaque expression sur chaque page du document.
    Renvoie {numero_page: [pymupdf.Rect, ...]} pour toutes les occurrences trouvees.
    """
    zones_par_page = {}
    drapeaux = 0 if sensible_a_la_casse else pymupdf.TEXT_DEHYPHENATE
    for num_page in range(len(doc)):
        page = doc[num_page]
        zones = []
        for expr in expressions:
            expr = expr.strip()
            if not expr:
                continue
            trouves = page.search_for(expr, flags=drapeaux)
            zones.extend(trouves)
        if zones:
            zones_par_page[num_page] = zones
    return zones_par_page


def caviarder_fichier_par_mots(chemin_entree, chemin_sortie, expressions):
    """
    Fonction de haut niveau pour le mode lot : ouvre le fichier, cherche les
    expressions, caviarde, enregistre, et renvoie un petit rapport.
    """
    doc = pymupdf.open(chemin_entree)
    try:
        zones_par_page = zones_par_recherche(doc, expressions)
        textes_avant = []
        for num_page, zones in zones_par_page.items():
            for zone in zones:
                textes_avant.append(texte_dans_zone(doc, num_page, zone))
        nb_occurrences = sum(len(z) for z in zones_par_page.values())
    finally:
        doc.close()

    if nb_occurrences == 0:
        return {"occurrences": 0, "pages_concernees": 0, "restants": []}

    appliquer_caviardage(chemin_entree, chemin_sortie, zones_par_page)
    restants = verifier_resultat(chemin_sortie, textes_avant)

    return {
        "occurrences": nb_occurrences,
        "pages_concernees": len(zones_par_page),
        "restants": restants,
    }
