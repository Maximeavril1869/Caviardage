"""
Caviardage PDF - application Streamlit (version PC).

Tout reste en local : le serveur n'ecoute que sur cette machine et rien n'est
envoye sur Internet. Lancement : double-clic sur lancer_caviardage.bat, ou
    python -m streamlit run app_caviardage.py
"""
import io
import os
import tempfile
import zipfile

import pymupdf
import pandas as pd
import streamlit as st
from streamlit_image_coordinates import streamlit_image_coordinates

import redaction_core as core

APP_VERSION = "3.7.1"

st.set_page_config(page_title="Caviardage PDF", page_icon="▮", layout="wide")


# ---------------------------------------------------------------------------
# Etat de la session
# ---------------------------------------------------------------------------
def init_etat():
    defauts = {
        "chemin": None, "nom": None, "zones": [], "propositions": [], "mots_ocr": {},
        "coin": None, "dernier_clic": None, "resultat": None, "prochain_id": 1,
        "expressions": [], "regles": None, "message": None, "page_ap_attente": None,
    }
    for k, v in defauts.items():
        st.session_state.setdefault(k, v)


init_etat()
S = st.session_state


def nouvelle_zone(page, rect, source, libelle, expr="", contexte=""):
    r = tuple(round(v, 2) for v in rect)
    for z in S.zones:
        if z["page"] == page and all(abs(a - b) < 1 for a, b in zip(z["rect"], r)):
            return False  # deja presente
    S.zones.append({"id": S.prochain_id, "page": page, "rect": r, "source": source,
                    "libelle": libelle, "expr": expr, "contexte": contexte})
    S.prochain_id += 1
    S.resultat = None
    return True


def tableau_cochable(nom, lignes, colonne, defaut, signature):
    """Tableau à sélection multiple native (cases à gauche, clic, Maj+clic, case d'en-tête pour tout
    sélectionner), avec filtres d'affichage (texte, pages, origine) et boutons sur les lignes affichées.
    Renvoie la liste des lignes sélectionnées (bool), alignée sur 'lignes' (toutes, filtrées ou non).
    'colonne' et 'defaut' : défaut True = tout est sélectionné au départ."""
    cle_sel, cle_sig, cle_ver, cle_der = f"sel_{nom}", f"sig_{nom}", f"ver_{nom}", f"der_{nom}"
    cle_w = f"tab_{nom}"
    n = len(lignes)
    if S.get(cle_sig) != signature:
        S[cle_sel] = set(range(n)) if defaut else set()
        S[cle_sig] = signature
        S[cle_ver] = S.get(cle_ver, 0) + 1
    sel = S[cle_sel]

    # --- filtres d'affichage ---
    f1, f2, f3 = st.columns([2, 2, 1.5])
    texte = f1.text_input("Filtrer par texte", key=f"txt_{nom}", placeholder="ex. Dupont")
    pages = sorted({l["Page"] for l in lignes})
    choix_pages = f2.multiselect("Filtrer par page (vide = toutes)", pages, key=f"pg_{nom}_{n}")
    if "Origine" in lignes[0]:
        origines = sorted({l["Origine"] for l in lignes})
        choix_orig = f3.multiselect("Origine", origines, key=f"or_{nom}_{n}")
    else:
        choix_orig = []
    idx = [i for i, l in enumerate(lignes)
           if (not texte or texte.lower() in " ".join(str(v) for v in l.values()).lower())
           and (not choix_pages or l["Page"] in choix_pages)
           and (not choix_orig or l["Origine"] in choix_orig)]
    filtre_actif = len(idx) != n
    if not idx:
        st.info("Aucune ligne ne correspond aux filtres.")
        return [i in sel for i in range(n)]

    # --- tableau : on (ré)impose la sélection seulement quand les lignes affichées ou une action ont changé ---
    etat_aff = (S[cle_ver], tuple(idx))
    if S.get(cle_der) != etat_aff:
        S[cle_w] = {"selection": {"rows": [k for k, i in enumerate(idx) if i in sel], "columns": []}}
        S[cle_der] = etat_aff
    ev = st.dataframe(pd.DataFrame([lignes[i] for i in idx]), key=cle_w, hide_index=True, width="stretch",
                      on_select="rerun", selection_mode="multi-row")
    choisies = {idx[k] for k in ev.selection.rows if k < len(idx)}
    for k, i in enumerate(idx):
        if i in choisies:
            sel.add(i)
        else:
            sel.discard(i)
    st.caption(f"{len(idx)} ligne(s) affichée(s) sur {n} · {len(sel)} sélectionnée(s) au total."
               + (" Les boutons ci-dessous ne touchent que les lignes affichées." if filtre_actif else "")
               + " Clic = sélectionner, Maj+clic = plage, case d'en-tête = tout.")

    # --- actions en bloc sur les lignes affichées ---
    b1, b2, b3 = st.columns(3)
    action = None
    if b1.button("Sélectionner les lignes affichées", key=f"b1_{nom}"):
        action = sel | set(idx)
    if b2.button("Désélectionner les lignes affichées", key=f"b2_{nom}"):
        action = sel - set(idx)
    if b3.button("Inverser les lignes affichées", key=f"b3_{nom}"):
        action = (sel - set(idx)) | (set(idx) - sel)
    if action is not None:
        S[cle_sel] = action
        S[cle_ver] += 1
        st.rerun()
    return [i in sel for i in range(n)]


def ouvrir_pdf(fichier):
    dossier = tempfile.mkdtemp(prefix="caviardage_")
    chemin = os.path.join(dossier, "entree.pdf")
    with open(chemin, "wb") as f:
        f.write(fichier.getvalue())
    try:
        d = pymupdf.open(chemin)
        if d.needs_pass:
            st.error("Ce PDF est protégé par un mot de passe.")
            return
        d.close()
    except Exception as e:
        st.error(f"Impossible d'ouvrir ce PDF : {e}")
        return
    S.update(chemin=chemin, nom=fichier.name, zones=[], propositions=[], mots_ocr={}, coin=None,
             dernier_clic=None, resultat=None, expressions=[], regles=None, message=None)


def mots_page(doc, num_page):
    """Mots utilisables pour le clic : OCR si la page a ete lue par OCR, sinon texte natif."""
    if num_page in S.mots_ocr:
        return S.mots_ocr[num_page], "ocr"
    return core.mots_de_la_page(doc, num_page), "natif"


def selectionner_tout(doc, pages, granularite):
    """Ajoute comme zones tous les mots (ou toutes les lignes) des pages données."""
    ajoutes, ignorees = 0, []
    for n in pages:
        mots, _ = mots_page(doc, n)
        if not mots:
            ignorees.append(n + 1)
            continue
        elements = core.regrouper_en_lignes(mots) if granularite == "Lignes" else mots
        for m in elements:
            ajoutes += nouvelle_zone(n, (m[0] - 0.5, m[1] - 0.5, m[2] + 0.5, m[3] + 0.5), "tout", m[4])
    msg = f"{ajoutes} zone(s) ajoutée(s). Pour garder un mot visible : clique dessus (outil Mot) ou retire-le dans la liste du 3."
    if ignorees:
        msg += f" Pages sans texte ignorées (scan, lance l'OCR) : {', '.join(map(str, ignorees))}."
    S.message = msg


def lire_ocr(doc, num_page):
    if not core.ocr_disponible():
        st.warning("L'OCR n'est pas disponible sur ce poste.")
        with st.expander("Diagnostic OCR"):
            st.code(core.diagnostiquer_ocr())
        return False
    with st.spinner(f"OCR de la page {num_page + 1}…"):
        S.mots_ocr[num_page] = core.mots_ocr_de_la_page(doc, num_page)
    return True


# ---------------------------------------------------------------------------
# Mode lot : plusieurs PDF, une meme liste de mots
# ---------------------------------------------------------------------------
def page_lot():
    st.subheader("Mode lot : masquer les mêmes mots dans plusieurs PDF")
    fichiers = st.file_uploader("PDF à traiter", type=["pdf"], accept_multiple_files=True, key="lot_fichiers")
    saisie = st.text_area("Mots ou expressions à masquer (un par ligne)", height=110, key="lot_mots",
                          placeholder="Dupont\n12 rue des Lilas\nFR76 3000")
    avec_ocr = st.checkbox("Lire aussi les pages scannées avec l'OCR (plus lent, à vérifier à l'œil)",
                           value=False, key="lot_ocr")
    expressions = [l.strip() for l in saisie.splitlines() if l.strip()]
    if st.button("Caviarder le lot", type="primary", disabled=not (fichiers and expressions)):
        dossier = tempfile.mkdtemp(prefix="caviardage_lot_")
        resultats = []
        barre = st.progress(0.0)
        for i, f in enumerate(fichiers):
            entree = os.path.join(dossier, f"{i}_entree.pdf")
            sortie = os.path.join(dossier, f"{i}_sortie.pdf")
            with open(entree, "wb") as fh:
                fh.write(f.getvalue())
            try:
                r = core.traiter_fichier_lot(entree, sortie, expressions, avec_ocr)
                r["octets"] = open(sortie, "rb").read() if r["produit"] else None
                r["erreur"] = None
            except Exception as e:
                r = {"zones": [], "verif": None, "notes": [], "produit": False, "octets": None, "erreur": str(e)}
            r.update(nom=f.name, sortie=sortie)
            resultats.append(r)
            barre.progress((i + 1) / len(fichiers))
        S.lot = {"resultats": resultats, "expressions": expressions}

    lot = S.get("lot")
    if not lot:
        return
    resultats = lot["resultats"]
    produits = [r for r in resultats if r["produit"]]
    st.markdown(f"**{len(produits)} fichier(s) produit(s) sur {len(resultats)}**")
    if produits:
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
            for r in produits:
                z.writestr(os.path.splitext(r["nom"])[0] + "_caviarde.pdf", r["octets"])
        st.download_button("Télécharger tout (ZIP)", tampon.getvalue(), file_name="pdf_caviardes.zip",
                           mime="application/zip", type="primary")
    for r in resultats:
        if r["erreur"]:
            st.error(f"**{r['nom']}** : erreur : {r['erreur']}")
            continue
        if not r["produit"]:
            st.warning(f"**{r['nom']}** : aucune occurrence trouvée, fichier non produit."
                       + ("  \n" + "  \n".join(r["notes"]) if r["notes"] else ""))
            continue
        lignes, restes = r["verif"]["zones"], r["verif"]["expressions"]
        n_res = sum(l["statut"] == "residuel" for l in lignes)
        n_img = sum(l["statut"] == "image" for l in lignes)
        ok = n_res == 0 and not restes
        titre = f"{'✅' if ok else '⚠️'} {r['nom']} : {len(lignes)} zone(s), {n_res} avec texte encore présent, " \
                f"{len(restes)} occurrence(s) non couverte(s), {n_img} à regarder à l'œil"
        with st.expander(titre, expanded=not ok):
            st.download_button("Télécharger ce PDF", r["octets"], key=f"dl_{r['nom']}_{id(r)}",
                               file_name=os.path.splitext(r["nom"])[0] + "_caviarde.pdf", mime="application/pdf")
            for n in r["notes"]:
                st.caption(n)
            details = [("Texte encore présent", [l for l in lignes if l["statut"] == "residuel"]),
                       ("Zones à vérifier à l'œil", [l for l in lignes if l["statut"] == "image"])]
            for nom_liste, liste in details:
                for l in liste:
                    z = l["zone"]
                    c_txt, c_img = st.columns([2, 3])
                    c_txt.markdown(f"**{nom_liste}** · page {z['page'] + 1}")
                    c_txt.code(l["apres"] or z["libelle"])
                    c_img.image(core.apercu_zone(r["sortie"], z["page"], z["rect"]),
                                caption=f"Page {z['page'] + 1}, après caviardage")
            for e in restes:
                c_txt, c_img = st.columns([2, 3])
                c_txt.markdown(f"**Occurrence non couverte** · page {e['page'] + 1} · « {e['expr']} »")
                c_txt.code(e["contexte"])
                c_img.image(core.apercu_zone(r["sortie"], e["page"], e["rect"]),
                            caption=f"Page {e['page'] + 1}, après caviardage")


# ---------------------------------------------------------------------------
# En-tete et ouverture
# ---------------------------------------------------------------------------
st.title("Caviardage PDF")
st.caption(f"100 % local · version {APP_VERSION}")

mode_app = st.radio("Mode", ["Un PDF", "Lot de PDF"], horizontal=True, label_visibility="collapsed")
if mode_app == "Lot de PDF":
    page_lot()
    st.stop()

fichier = st.file_uploader("1. Ouvre un PDF", type=["pdf"])
if fichier is not None and (S.nom != fichier.name or S.chemin is None):
    ouvrir_pdf(fichier)

if not S.chemin:
    st.info("Choisis un PDF pour commencer.")
    st.stop()

doc = pymupdf.open(S.chemin)
nb_pages = len(doc)
st.write(f"**{S.nom}** · {nb_pages} page{'s' if nb_pages > 1 else ''}")

# ---------------------------------------------------------------------------
# 2. Reperer ce qu'il faut masquer
# ---------------------------------------------------------------------------
st.subheader("2. Repère ce qu'il faut masquer")
onglet_mots, onglet_clic = st.tabs(["Chercher des mots", "Cliquer sur la page"])

with onglet_mots:
    # --- aperçu du document, comme dans l'onglet « Cliquer sur la page » ---
    if S.get("page_ap_attente") is not None:
        S["page_ap"] = S.page_ap_attente + 1
        S.page_ap_attente = None
    a1, a2 = st.columns([1, 2])
    page_ap = a1.number_input("Page", 1, nb_pages, 1, key="page_ap") - 1
    zoom_ap = a2.slider("Zoom", 1.0, 3.0, 1.6, 0.1, key="zoom_ap")
    st.caption("Orange = occurrences trouvées par la recherche. Rouge = zones déjà choisies.")
    st.image(core.image_page(doc, page_ap, zoom_ap, S.zones, propositions=S.propositions))

    type_recherche = st.radio("Type de recherche", ["Texte à trouver", "Conditions (commence par, contient…)"],
                              horizontal=True, key="type_recherche")
    par_conditions = type_recherche.startswith("Conditions")
    if not par_conditions:
        saisie = st.text_area("Mots ou expressions à masquer (un par ligne)", height=110,
                              placeholder="Dupont\n12 rue des Lilas\nFR76 3000")
    else:
        S.setdefault("nb_cond", 1)
        st.caption("Chaque condition est testée sur chaque mot ou chaque ligne du document.")
        for i in range(S.nb_cond):
            cc1, cc2 = st.columns([1, 2])
            cc1.selectbox(f"Condition {i + 1}", core.OPERATEURS, key=f"cond_op_{i}")
            cc2.text_input("Texte", key=f"cond_val_{i}", label_visibility="collapsed" if i else "visible",
                           placeholder="ex. FR76")
        bc1, bc2, _ = st.columns([1, 1, 4])
        if bc1.button("+ Condition"):
            S.nb_cond += 1
            st.rerun()
        if bc2.button("− Condition", disabled=S.nb_cond <= 1):
            S.nb_cond -= 1
            st.rerun()
        r1, r2, r3 = st.columns(3)
        combinaison = r1.radio("Combiner les conditions", ["OU", "ET"], horizontal=True,
                               help="OU : au moins une condition vraie. ET : toutes vraies.")
        portee = r2.radio("Tester chaque", ["Lignes", "Mots"], horizontal=True)
        ignorer_casse = r3.checkbox("Ignorer majuscules/minuscules", value=True)
    avec_ocr = st.checkbox("Lire aussi les pages scannées avec l'OCR (plus lent)", value=False)
    if st.button("Chercher", type="primary"):
        if par_conditions:
            regles = {"conditions": [(S.get(f"cond_op_{i}", core.OPERATEURS[0]), S.get(f"cond_val_{i}", ""))
                                     for i in range(S.nb_cond)],
                      "combinaison": combinaison, "portee": portee, "ignorer_casse": ignorer_casse}
            expressions = None if any(v.strip() for _, v in regles["conditions"]) else []
        else:
            regles = None
            expressions = [l.strip() for l in saisie.splitlines() if l.strip()]
        if expressions == []:
            st.warning("Écris au moins un mot ou une condition.")
        else:
            S.expressions = expressions or []
            S.regles = regles
            if avec_ocr:
                for n in range(nb_pages):
                    if core.type_page(doc, n) == "image" and n not in S.mots_ocr:
                        lire_ocr(doc, n)
            S.propositions = (core.zones_par_conditions(doc, regles, S.mots_ocr) if regles
                              else core.zones_par_expressions(doc, expressions, S.mots_ocr))
            if not S.propositions:
                S.message = "Aucune occurrence trouvée."
            else:
                S.page_ap_attente = min(p["page"] for p in S.propositions)
            st.rerun()
    if S.propositions:
        st.write(f"**{len(S.propositions)} occurrence(s) trouvée(s)** : sélectionne celles à masquer (par défaut toutes) et désélectionne celles à garder visibles.")
        tableau = [{"Page": p["page"] + 1, "Recherché": p["expr"], "Contexte": p["contexte"]}
                   for p in S.propositions]
        coches = tableau_cochable("props", tableau, "Masquer", True,
                                  tuple((p["page"], p["rect"]) for p in S.propositions))
        if st.button("Ajouter les occurrences sélectionnées aux zones", type="primary"):
            ajoutes = 0
            for p, coche in zip(S.propositions, coches):
                if coche:
                    ajoutes += nouvelle_zone(p["page"], p["rect"], "recherche", p["libelle"],
                                             p["expr"], p["contexte"])
            S.propositions = []
            st.rerun()

with onglet_clic:
    c1, c2, c3 = st.columns([1, 1, 2])
    page_clic = c1.number_input("Page", 1, nb_pages, 1) - 1
    zoom = c2.slider("Zoom", 1.0, 3.0, 1.6, 0.1)
    mode = c3.radio("Outil", ["Mot (un clic)", "Rectangle (deux clics : coin haut-gauche puis bas-droite)"],
                    horizontal=True)
    meme_partout = st.checkbox("Outil Mot : sélectionner le même mot partout dans le document", value=True,
                               key="meme_partout",
                               help="Un clic sur un mot sélectionne toutes ses occurrences (mot entier, casse ignorée). "
                                    "Un clic sur un mot déjà sélectionné les désélectionne toutes.")
    mots, source_mots = mots_page(doc, page_clic)
    if not mots:
        st.warning("Cette page n'a pas de texte sélectionnable (scan). Lance l'OCR pour pouvoir cliquer sur les mots, "
                   "ou utilise le rectangle.")
    if core.type_page(doc, page_clic) == "image" and page_clic not in S.mots_ocr:
        if st.button("Lire cette page avec l'OCR"):
            if lire_ocr(doc, page_clic):
                st.rerun()
    st.caption("Cadres bleus = mots reconnus (OCR). Rouge = zones déjà choisies. "
               "Point jaune = premier coin du rectangle." if source_mots == "ocr" else
               "Rouge = zones déjà choisies. Point jaune = premier coin du rectangle.")
    g1, g2, g3, g4 = st.columns([1.2, 1.4, 1.6, 1.2])
    granularite = g1.radio("Par", ["Mots", "Lignes"], horizontal=True, label_visibility="collapsed")
    if g2.button("Tout sélectionner (cette page)"):
        selectionner_tout(doc, [page_clic], granularite)
        st.rerun()
    if g3.button("Tout sélectionner (tout le document)"):
        selectionner_tout(doc, range(nb_pages), granularite)
        st.rerun()
    if g4.button("Désélectionner cette page"):
        S.zones = [z for z in S.zones if z["page"] != page_clic]
        S.resultat = None
        st.rerun()
    img = core.image_page(doc, page_clic, zoom, S.zones,
                          mots if source_mots == "ocr" else None,
                          S.coin[1] if S.coin and S.coin[0] == page_clic else None)
    clic = streamlit_image_coordinates(img, key=f"clic_{page_clic}_{zoom}_{len(S.zones)}_{S.coin}")
    if clic and clic.get("x") is not None:
        marque = (page_clic, clic["x"], clic["y"], clic.get("unix_time"))
        if marque != S.dernier_clic:
            S.dernier_clic = marque
            echelle = img.width / clic["width"] / zoom
            x, y = clic["x"] * echelle, clic["y"] * echelle
            if mode.startswith("Mot"):
                dedans = [z for z in S.zones if z["page"] == page_clic and
                          z["rect"][0] <= x <= z["rect"][2] and z["rect"][1] <= y <= z["rect"][3]]
                m = core.mot_au_point(mots, x, y, tolerance=4)
                if meme_partout and (m or dedans):
                    mot_cible = m[4] if m else dedans[0]["libelle"]
                    tous = {n: mots_page(doc, n)[0] for n in range(nb_pages)}
                    occ = core.occurrences_du_mot(tous, mot_cible)
                    sans_texte = [n + 1 for n, ms in tous.items() if not ms]
                    note = f" Pages sans texte lu ignorées : {', '.join(map(str, sans_texte))}." if sans_texte else ""
                    rects = {(n, tuple(round(v, 2) for v in (r[0] - 0.5, r[1] - 0.5, r[2] + 0.5, r[3] + 0.5))) for n, r in occ}
                    deja = [z for z in S.zones if (z["page"], z["rect"]) in rects]
                    if dedans and deja:
                        S.zones = [z for z in S.zones if z not in deja]
                        S.resultat = None
                        S.message = f"« {mot_cible} » désélectionné partout ({len(deja)} occurrence(s))." + note
                    else:
                        ajoutes = sum(nouvelle_zone(n, (r[0] - 0.5, r[1] - 0.5, r[2] + 0.5, r[3] + 0.5), "mot", mot_cible)
                                      for n, r in occ)
                        pages_touchees = len({n for n, _ in occ})
                        S.message = f"« {mot_cible} » : {ajoutes} occurrence(s) ajoutée(s) sur {pages_touchees} page(s)." + note
                elif dedans:
                    # un clic sur une zone déjà choisie la retire (pratique après « tout sélectionner »)
                    S.zones = [z for z in S.zones if z not in dedans]
                    S.resultat = None
                    S.message = "Zone retirée."
                elif m:
                    nouvelle_zone(page_clic, (m[0] - 0.5, m[1] - 0.5, m[2] + 0.5, m[3] + 0.5), "mot", m[4])
                else:
                    S.message = "Aucun mot à cet endroit."
            else:
                if S.coin and S.coin[0] == page_clic:
                    (_, (x0, y0)) = S.coin
                    rect = (min(x0, x), min(y0, y), max(x0, x), max(y0, y))
                    S.coin = None
                    if rect[2] - rect[0] > 2 and rect[3] - rect[1] > 2:
                        nouvelle_zone(page_clic, rect, "rectangle",
                                      core.texte_zone(doc, page_clic, rect) or "(zone dessinée)")
                else:
                    S.coin = (page_clic, (x, y))
            st.rerun()

if S.message:
    st.info(S.message)
    S.message = None

# ---------------------------------------------------------------------------
# 3. Zones choisies
# ---------------------------------------------------------------------------
st.subheader(f"3. Zones à caviarder ({len(S.zones)})")
if not S.zones:
    st.caption("Aucune zone pour l'instant.")
else:
    lignes = [{"Page": z["page"] + 1, "Origine": z["source"], "Texte": z["libelle"]} for z in S.zones]
    coches = tableau_cochable("zones", lignes, "Supprimer", False, tuple(z["id"] for z in S.zones))
    c1, c2 = st.columns(2)
    if c1.button("Retirer les zones sélectionnées"):
        S.zones = [z for z, c in zip(S.zones, coches) if not c]
        S.resultat = None
        st.rerun()
    if c2.button("Tout effacer"):
        S.zones, S.resultat = [], None
        st.rerun()

# ---------------------------------------------------------------------------
# 4. Appliquer et verifier
# ---------------------------------------------------------------------------
st.subheader("4. Caviarder et vérifier")
if st.button("Caviarder", type="primary", disabled=not S.zones):
    sortie = os.path.join(os.path.dirname(S.chemin), "sortie.pdf")
    par_page = {}
    for z in S.zones:
        par_page.setdefault(z["page"], []).append(z["rect"])
    with st.spinner("Caviardage et vérification…"):
        core.appliquer_caviardage(S.chemin, sortie, par_page)
        verif = core.verifier_zones_detail(S.chemin, sortie, S.zones, S.expressions, S.get("regles"))
    with open(sortie, "rb") as f:
        S.resultat = {"octets": f.read(), "verif": verif, "chemin": sortie}

res = S.resultat
if res:
    lignes = res["verif"]["zones"]
    restes = res["verif"]["expressions"]
    n_ok = sum(l["statut"] == "ok" for l in lignes)
    n_res = sum(l["statut"] == "residuel" for l in lignes)
    n_img = sum(l["statut"] == "image" for l in lignes)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Zones", len(lignes))
    m2.metric("Texte supprimé (confirmé)", n_ok)
    m3.metric("Texte encore présent", n_res)
    m4.metric("À regarder à l'œil", n_img)

    if n_res == 0 and not restes:
        st.success("Aucun texte extractible sous les zones et plus aucune occurrence des mots cherchés. "
                   + (f"{n_img} zone(s) sans texte natif : regarde-les ci-dessous." if n_img else ""))
    else:
        st.error("Tout n'est pas confirmé caché : voir le détail ci-dessous.")

    nom_sortie = os.path.splitext(S.nom)[0] + "_caviarde.pdf"
    st.download_button("Télécharger le PDF caviardé", res["octets"], file_name=nom_sortie,
                       mime="application/pdf", type="primary")

    def montrer(titre, items, afficher):
        if not items:
            return
        with st.expander(f"{titre} ({len(items)})", expanded=True):
            for it in items:
                col_txt, col_img = st.columns([2, 3])
                afficher(col_txt, it)
                page, rect = it["page"], it["rect"]
                col_img.image(core.apercu_zone(res["chemin"], page, rect),
                              caption=f"Page {page + 1}, après caviardage")

    for l in lignes:
        l["page"], l["rect"] = l["zone"]["page"], l["zone"]["rect"]

    def aff_residuel(col, l):
        col.markdown(f"**Page {l['page'] + 1}** · texte encore extractible :")
        col.code(l["apres"])
        col.caption(f"Avant : {l['avant']}")

    def aff_reste(col, e):
        col.markdown(f"**Page {e['page'] + 1}** · « {e['expr']} » est encore trouvable dans le PDF produit :")
        col.code(e["contexte"])
        col.caption("Cette occurrence n'avait pas de zone : ajoute-la ou vérifie-la.")

    def aff_image(col, l):
        col.markdown(f"**Page {l['page'] + 1}** · zone sans texte natif")
        col.caption(f"Origine : {l['zone']['source']} · {l['zone']['libelle']}")

    montrer("Texte encore présent dans une zone", [l for l in lignes if l["statut"] == "residuel"], aff_residuel)
    montrer("Occurrences non couvertes par une zone", restes, aff_reste)
    montrer("Zones à vérifier à l'œil (scan ou image)", [l for l in lignes if l["statut"] == "image"], aff_image)
