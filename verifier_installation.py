"""
Auto-test a lancer apres l'installation, pour verifier que les briques de
base fonctionnent chez vous : caviardage reel, verification automatique, et
mode lot (recherche par mots). L'OCR est teste a part, separement, car il
depend d'un logiciel externe optionnel (voir tester_ocr() plus bas).

Usage : python verifier_installation.py
"""
import os
import pymupdf

from redaction_core import (
    appliquer_caviardage,
    verifier_resultat,
    caviarder_fichier_par_mots,
    ocr_disponible,
    diagnostiquer_ocr,
)

DOSSIER = os.path.dirname(os.path.abspath(__file__))
PDF_TEST = os.path.join(DOSSIER, "_test_avant.pdf")
PDF_RESULTAT = os.path.join(DOSSIER, "_test_apres.pdf")
PDF_RESULTAT_LOT = os.path.join(DOSSIER, "_test_apres_lot.pdf")
SECRET = "INFORMATIONSECRETE123"


def creer_pdf_test():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), f"Ceci est un texte public. {SECRET} Fin du texte.")
    doc.save(PDF_TEST)
    doc.close()
    doc = pymupdf.open(PDF_TEST)
    zones = doc[0].search_for(SECRET)
    doc.close()
    return zones


def tester_caviardage_et_verification():
    print("1) Creation d'un PDF de test contenant :", SECRET)
    zones = creer_pdf_test()
    assert zones, "Le texte de test n'a pas ete trouve juste apres sa creation (probleme inattendu)."

    print("2) Application du caviardage sur la zone correspondante...")
    appliquer_caviardage(PDF_TEST, PDF_RESULTAT, {0: zones})

    print("3) Verification automatique (fonction verifier_resultat)...")
    restants = verifier_resultat(PDF_RESULTAT, [SECRET])
    if restants:
        print("ECHEC : le texte secret est toujours detecte comme extractible.")
        return False
    print("OK : verifier_resultat confirme que le texte secret n'est plus extractible.")

    print("4) Verification manuelle complementaire (relecture directe du texte)...")
    doc = pymupdf.open(PDF_RESULTAT)
    texte_extrait = doc[0].get_text()
    doc.close()
    if SECRET in texte_extrait:
        print("ECHEC : le texte secret est toujours present dans le texte extrait.")
        return False
    if "texte public" not in texte_extrait:
        print("ATTENTION : le texte non concerne a aussi disparu, ce qui n'est pas attendu.")
        return False
    print("OK : le texte non concerne est conserve, le texte secret a disparu.")
    return True


def tester_mode_lot():
    print("5) Test du mode lot (caviarder_fichier_par_mots) sur le meme fichier...")
    rapport = caviarder_fichier_par_mots(PDF_TEST, PDF_RESULTAT_LOT, [SECRET])
    if rapport["occurrences"] == 0:
        print("ECHEC : le mode lot n'a trouve aucune occurrence alors qu'il devrait en trouver une.")
        return False
    if rapport["restants"]:
        print("ECHEC : le mode lot signale un texte encore extractible apres caviardage.")
        return False
    print(f"OK : mode lot -> {rapport['occurrences']} occurrence(s) caviardee(s), verification reussie.")
    return True


def tester_ocr():
    print("6) Verification de la disponibilite de l'OCR (optionnel)...")
    if ocr_disponible():
        print("OCR disponible : le double-clic sur un mot fonctionnera aussi sur les pages scannees.")
    else:
        print("OCR NON disponible sur ce systeme (normal si vous n'avez pas installe Tesseract, ou")
        print("s'il est installe mais pas trouve automatiquement - cas frequent sous Windows).")
        print("Consultez INSTALLATION.md si vous souhaitez l'activer ; ce n'est pas bloquant pour")
        print("le reste de l'outil (rectangle a la main toujours possible sur les pages scannees).")
        print()
        print("--- Diagnostic detaille ---")
        print(diagnostiquer_ocr())
    return True  # ne fait jamais echouer le test global, c'est informatif


if __name__ == "__main__":
    resultat_1 = tester_caviardage_et_verification()
    print()
    resultat_2 = tester_mode_lot()
    print()
    tester_ocr()
    print()
    succes = resultat_1 and resultat_2
    print("RESULTAT GLOBAL :", "SUCCES" if succes else "ECHEC")
    if succes:
        print(f"Fichiers de test crees dans {DOSSIER} (vous pouvez les supprimer).")
