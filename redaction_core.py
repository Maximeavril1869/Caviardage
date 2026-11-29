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


# ---------------------------------------------------------------------------
# Fonctions pour l'application Streamlit (app_caviardage.py)
# Une "zone" est un dict : {"page": int (0-based), "rect": (x0,y0,x1,y1),
# "source": "recherche" | "mot" | "rectangle", "libelle": texte, "expr": str}
# ---------------------------------------------------------------------------

def _mots_dans(mots, rect, marge=0.5):
    """Mots (x0,y0,x1,y1,texte) qui chevauchent rect (rect reduit de 'marge' pour ignorer les simples frottements)."""
    r = pymupdf.Rect(rect)
    r = pymupdf.Rect(r.x0 + marge, r.y0 + marge, r.x1 - marge, r.y1 - marge)
    return [m for m in mots if pymupdf.Rect(m[:4]).intersects(r)]


def texte_zone(doc, num_page, rect):
    """Texte natif present dans une zone (vide pour une zone d'image)."""
    mots = mots_de_la_page(doc, num_page)
    return " ".join(m[4] for m in _mots_dans(mots, rect))


def contexte_zone(doc, num_page, rect, nb_mots=4):
    """Quelques mots autour de la zone, pour reconnaitre l'occurrence dans une liste."""
    mots = mots_de_la_page(doc, num_page)
    r = pymupdf.Rect(rect)
    meme_ligne = [m for m in mots if abs((m[1] + m[3]) / 2 - (r.y0 + r.y1) / 2) < (r.y1 - r.y0)]
    meme_ligne.sort(key=lambda m: m[0])
    centre = [i for i, m in enumerate(meme_ligne) if pymupdf.Rect(m[:4]).intersects(r)]
    if not centre:
        return ""
    a, b = max(0, centre[0] - nb_mots), min(len(meme_ligne), centre[-1] + nb_mots + 1)
    return " ".join(m[4] for m in meme_ligne[a:b])


def zones_par_expressions(doc, expressions, mots_ocr_par_page=None):
    """Cherche chaque expression sur chaque page. Renvoie une liste de zones (source 'recherche').
    mots_ocr_par_page : {num_page: [(x0,y0,x1,y1,mot), ...]} pour les pages scannees deja lues par OCR."""
    zones = []
    for num_page in range(len(doc)):
        page = doc[num_page]
        for expr in expressions:
            e = expr.strip()
            if not e:
                continue
            if mots_ocr_par_page and num_page in mots_ocr_par_page:
                rects = _recherche_dans_mots(mots_ocr_par_page[num_page], e)
            else:
                rects = page.search_for(e, flags=pymupdf.TEXT_DEHYPHENATE)
            for r in rects:
                zones.append({
                    "page": num_page, "rect": tuple(r), "source": "recherche", "expr": e,
                    "libelle": texte_zone(doc, num_page, r) or e,
                    "contexte": contexte_zone(doc, num_page, r),
                })
    return zones


def _recherche_dans_mots(mots, expr):
    """Recherche d'une expression (plusieurs mots possibles) dans une liste de mots OCR."""
    def norm(s):
        return "".join(c for c in s.lower() if c.isalnum())
    jetons = [norm(j) for j in expr.split() if norm(j)]
    res = []
    if not jetons:
        return res
    for i in range(len(mots) - len(jetons) + 1):
        if all((jetons[j] in norm(mots[i + j][4])) if len(jetons) == 1 else (norm(mots[i + j][4]) == jetons[j])
               for j in range(len(jetons))):
            r = pymupdf.Rect(mots[i][:4])
            for j in range(1, len(jetons)):
                r |= pymupdf.Rect(mots[i + j][:4])
            res.append(r)
    return res


def mot_au_point(mots, x, y, tolerance=3.0):
    """Mot le plus proche du point (x,y) en points PDF, ou None si plus loin que 'tolerance'."""
    meilleur, dist = None, 1e9
    for m in mots:
        dx = max(m[0] - x, 0, x - m[2])
        dy = max(m[1] - y, 0, y - m[3])
        d = (dx * dx + dy * dy) ** 0.5
        if d < dist:
            meilleur, dist = m, d
    return meilleur if dist <= tolerance else None


def image_page(doc, num_page, zoom=1.5, zones=None, mots=None, zone_en_cours=None, propositions=None):
    """Image PIL de la page, avec les zones en rouge et, si fourni, les cadres des mots (bleu)."""
    from PIL import Image, ImageDraw
    page = doc[num_page]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA")
    calque = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(calque)
    for m in mots or []:
        d.rectangle([m[0] * zoom, m[1] * zoom, m[2] * zoom, m[3] * zoom], outline=(91, 157, 255, 150))
    for z in zones or []:
        if z["page"] == num_page:
            x0, y0, x1, y1 = [v * zoom for v in z["rect"]]
            d.rectangle([x0, y0, x1, y1], fill=(239, 83, 80, 110), outline=(239, 83, 80, 255), width=2)
    for z in propositions or []:
        if z["page"] == num_page:
            x0, y0, x1, y1 = [v * zoom for v in z["rect"]]
            d.rectangle([x0, y0, x1, y1], fill=(255, 170, 0, 90), outline=(255, 170, 0, 255), width=2)
    if zone_en_cours:
        x, y = zone_en_cours
        d.ellipse([x * zoom - 5, y * zoom - 5, x * zoom + 5, y * zoom + 5], fill=(255, 200, 0, 255))
    return Image.alpha_composite(img, calque).convert("RGB")


def apercu_zone(chemin_pdf, num_page, rect, zoom=3.0, marge=25):
    """Image PIL d'un extrait de page autour de rect (pour verifier a l'oeil apres caviardage)."""
    from PIL import Image
    doc = pymupdf.open(chemin_pdf)
    try:
        page = doc[num_page]
        r = pymupdf.Rect(rect)
        clip = pymupdf.Rect(r.x0 - marge, r.y0 - marge / 2, r.x1 + marge, r.y1 + marge / 2) & page.rect
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    finally:
        doc.close()


def verifier_zones_detail(chemin_entree, chemin_sortie, zones, expressions=(), regles=None):
    """
    Verification precise, zone par zone, puis par expression.
    Renvoie {"zones": [ {zone, avant, apres, statut} ... ], "expressions": [ {expr, page, rect} ... ]}
    statut : "ok"       texte natif present avant, plus rien apres
             "residuel" du texte est encore extractible dans la zone (a regarder)
             "image"    aucun texte natif dans la zone (scan, image ou zone vide) : verification visuelle
    "expressions" liste les occurrences encore trouvables dans le PDF produit
    (contre-verification : une occurrence oubliee par les zones apparait ici).
    """
    avant_doc = pymupdf.open(chemin_entree)
    apres_doc = pymupdf.open(chemin_sortie)
    try:
        lignes = []
        for z in zones:
            avant = texte_zone(avant_doc, z["page"], z["rect"])
            apres = texte_zone(apres_doc, z["page"], z["rect"])
            if apres.strip():
                statut = "residuel"
            elif avant.strip():
                statut = "ok"
            else:
                statut = "image"
            lignes.append({"zone": z, "avant": avant, "apres": apres, "statut": statut})
        restes = []
        for expr in expressions:
            e = expr.strip()
            if not e:
                continue
            for num_page in range(len(apres_doc)):
                for r in apres_doc[num_page].search_for(e, flags=pymupdf.TEXT_DEHYPHENATE):
                    restes.append({"expr": e, "page": num_page, "rect": tuple(r),
                                   "contexte": contexte_zone(apres_doc, num_page, r)})
        if regles:
            for z in zones_par_conditions(apres_doc, regles):
                restes.append({"expr": z["expr"], "page": z["page"], "rect": z["rect"], "contexte": z["libelle"]})
        return {"zones": lignes, "expressions": restes}
    finally:
        avant_doc.close()
        apres_doc.close()


def traiter_fichier_lot(chemin_entree, chemin_sortie, expressions, avec_ocr=False):
    """
    Mode lot sur un fichier : cherche les expressions (OCR pour les pages scannees si demande),
    caviarde, puis verifie en detail. Renvoie
    {"zones": [...], "verif": {...} ou None, "notes": [...], "produit": bool}.
    """
    notes = []
    mots_ocr = {}
    doc = pymupdf.open(chemin_entree)
    try:
        for n in range(len(doc)):
            if type_page(doc, n) == "image":
                if avec_ocr and ocr_disponible():
                    try:
                        mots_ocr[n] = mots_ocr_de_la_page(doc, n)
                        notes.append(f"p.{n + 1} : page scannee lue par OCR (a verifier a l'oeil)")
                    except Exception as e:
                        notes.append(f"p.{n + 1} : OCR impossible ({e})")
                elif avec_ocr:
                    notes.append(f"p.{n + 1} : page scannee ignoree (OCR indisponible sur ce poste)")
                else:
                    notes.append(f"p.{n + 1} : page scannee ignoree (OCR desactive)")
        zones = zones_par_expressions(doc, expressions, mots_ocr)
    finally:
        doc.close()
    if not zones:
        return {"zones": [], "verif": None, "notes": notes, "produit": False}
    par_page = {}
    for z in zones:
        par_page.setdefault(z["page"], []).append(z["rect"])
    appliquer_caviardage(chemin_entree, chemin_sortie, par_page)
    verif = verifier_zones_detail(chemin_entree, chemin_sortie, zones, expressions)
    return {"zones": zones, "verif": verif, "notes": notes, "produit": True}


def regrouper_en_lignes(mots):
    """Regroupe des mots (x0,y0,x1,y1,texte) en lignes : renvoie des tuples (x0,y0,x1,y1,texte de la ligne)."""
    triés = sorted(mots, key=lambda m: ((m[1] + m[3]) / 2, m[0]))
    lignes = []
    for m in triés:
        cy, h = (m[1] + m[3]) / 2, max(m[3] - m[1], 1)
        for lig in lignes:
            if abs(lig["cy"] - cy) < 0.6 * max(h, lig["h"]):
                lig["mots"].append(m)
                break
        else:
            lignes.append({"cy": cy, "h": h, "mots": [m]})
    res = []
    for lig in lignes:
        ms = sorted(lig["mots"], key=lambda m: m[0])
        res.append((min(m[0] for m in ms), min(m[1] for m in ms), max(m[2] for m in ms),
                    max(m[3] for m in ms), " ".join(m[4] for m in ms)))
    return res


def normaliser_mot(texte):
    """Forme comparable d'un mot : minuscules, sans ponctuation autour (« Dupont, » = « dupont »)."""
    return texte.lower().strip(".,;:!?()[]{}«»\"'’ \u00a0")


def occurrences_du_mot(mots_par_page, mot):
    """Toutes les occurrences d'un mot (mot entier, casse et ponctuation ignorées).
    mots_par_page : {num_page: [(x0,y0,x1,y1,texte), ...]}. Renvoie [(num_page, (x0,y0,x1,y1)), ...]."""
    cible = normaliser_mot(mot)
    if not cible:
        return []
    return [(n, tuple(w[:4])) for n, mots in mots_par_page.items() for w in mots
            if normaliser_mot(w[4]) == cible]


# ---------------------------------------------------------------------------
# Conditions : commence par, se termine par, contient, ne contient pas...
# regles = {"conditions": [(operateur, valeur), ...], "combinaison": "OU" | "ET",
#           "portee": "Mots" | "Lignes", "ignorer_casse": bool}
# ---------------------------------------------------------------------------

OPERATEURS = ["contient", "ne contient pas", "commence par", "ne commence pas par",
              "se termine par", "ne se termine pas par", "est exactement"]


def _preparer(texte, portee, ignorer_casse):
    if portee == "Mots":
        t = texte.strip(".,;:!?()[]{}«»\"'’ \u00a0")
    else:
        t = " ".join(texte.split())
    return t.lower() if ignorer_casse else t


def tester_condition(texte, operateur, valeur, portee="Lignes", ignorer_casse=True):
    t = _preparer(texte, portee, ignorer_casse)
    v = valeur.strip().lower() if ignorer_casse else valeur.strip()
    if operateur == "contient":
        return v in t
    if operateur == "ne contient pas":
        return v not in t
    if operateur == "commence par":
        return t.startswith(v)
    if operateur == "ne commence pas par":
        return not t.startswith(v)
    if operateur == "se termine par":
        return t.endswith(v)
    if operateur == "ne se termine pas par":
        return not t.endswith(v)
    if operateur == "est exactement":
        return t == v
    raise ValueError(f"Operateur inconnu : {operateur}")


def correspond(texte, regles):
    conditions = [(o, v) for o, v in regles["conditions"] if v.strip()]
    if not conditions:
        return False
    res = [tester_condition(texte, o, v, regles["portee"], regles["ignorer_casse"]) for o, v in conditions]
    return all(res) if regles["combinaison"] == "ET" else any(res)


def decrire_regles(regles):
    sep = f" {regles['combinaison']} "
    return sep.join(f"{o} « {v.strip()} »" for o, v in regles["conditions"] if v.strip())


def elements_de_page(doc, num_page, portee, mots_ocr_par_page=None):
    """Elements testables d'une page : mots ou lignes, [(rect, texte)]. OCR si la page a ete lue par OCR."""
    if mots_ocr_par_page and num_page in mots_ocr_par_page:
        mots = mots_ocr_par_page[num_page]
    else:
        mots = mots_de_la_page(doc, num_page)
    elements = regrouper_en_lignes(mots) if portee == "Lignes" else mots
    return [((e[0], e[1], e[2], e[3]), e[4]) for e in elements]


def zones_par_conditions(doc, regles, mots_ocr_par_page=None, pages=None):
    """Zones (source 'recherche') des elements qui satisfont les conditions."""
    zones = []
    desc = decrire_regles(regles)
    for n in (pages if pages is not None else range(len(doc))):
        trouves = [(r, t) for r, t in elements_de_page(doc, n, regles["portee"], mots_ocr_par_page)
                   if correspond(t, regles)]
        for r, t in trouves:
            ctx = t if regles["portee"] == "Lignes" or len(trouves) > 300 else contexte_zone(doc, n, r)
            zones.append({"page": n, "rect": tuple(r), "source": "recherche", "expr": desc,
                          "libelle": t, "contexte": ctx})
    return zones
