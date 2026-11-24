"""
Interface graphique de caviardage de PDF (version 2).

- Fonctionne entierement en local : rien n'est envoye sur le reseau.
- Selection des zones a masquer : dessiner un rectangle a la souris,
  ou double-cliquer sur un mot (texte natif, ou via OCR si Tesseract est
  installe sur le systeme et detecte).
- Le caviardage supprime reellement le contenu (texte et pixels d'image
  sous le rectangle) : voir redaction_core.py pour le detail.
- Zoom reglable, annuler/retablir, raccourcis clavier.
- Bouton "Verifier le resultat" apres enregistrement.

Limites connues :
- Le double-clic OCR ne fonctionne que si Tesseract OCR est installe sur le
  systeme (voir INSTALLATION.md). Sans lui, seul le rectangle dessine a la
  main fonctionne sur les pages scannees.
- L'OCR peut manquer un mot ou mal le decouper : toujours verifier visuellement.
- La verification integree ne peut confirmer l'absence de TEXTE extractible ;
  pour une zone d'image (scan), elle ne peut pas "lire" ce qu'il y avait dans
  la photo, donc une relecture visuelle du PDF produit reste recommandee.
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
import pymupdf

from redaction_core import (
    appliquer_caviardage,
    type_page,
    mots_de_la_page,
    texte_dans_zone,
    verifier_resultat,
    ocr_disponible,
    mots_ocr_de_la_page,
)

ZOOM_MIN = 0.6
ZOOM_MAX = 4.0
ZOOM_PAS = 0.2


class ApplicationCaviardage:
    def __init__(self, root):
        self.root = root
        self.root.title("Caviardage PDF (local)")

        self.doc = None
        self.chemin_pdf = None
        self.chemin_sortie_dernier = None
        self.page_courante = 0
        self.zoom = 1.6

        # zones_par_page : {num_page: [pymupdf.Rect, ...]}
        self.zones_par_page = {}
        # pile d'actions pour annuler/retablir : chaque action = (num_page, index)
        self.pile_annuler = []
        self.pile_retablir = []

        self.rect_en_cours = None
        self.debut_rect = None
        self.photo = None  # reference gardee pour eviter le garbage collection tkinter

        self._cache_mots_ocr = {}  # {num_page: [(x0,y0,x1,y1,mot), ...]}

        self._construire_interface()
        self._lier_raccourcis()

    # ------------------------------------------------------------------
    # Construction de l'interface
    # ------------------------------------------------------------------
    def _construire_interface(self):
        barre = tk.Frame(self.root)
        barre.pack(fill="x")

        tk.Button(barre, text="Ouvrir un PDF...", command=self.ouvrir_pdf).pack(side="left", padx=4, pady=4)
        tk.Button(barre, text="< Page", command=self.page_precedente).pack(side="left", padx=2)
        tk.Button(barre, text="Page >", command=self.page_suivante).pack(side="left", padx=2)
        tk.Button(barre, text="Zoom -", command=self.zoom_arriere).pack(side="left", padx=(10, 2))
        tk.Button(barre, text="Zoom +", command=self.zoom_avant).pack(side="left", padx=2)
        tk.Button(barre, text="Annuler (Ctrl+Z)", command=self.annuler).pack(side="left", padx=(10, 2))
        tk.Button(barre, text="Retablir (Ctrl+Y)", command=self.retablir).pack(side="left", padx=2)
        tk.Button(barre, text="Enregistrer (Ctrl+S)", command=self.enregistrer).pack(side="left", padx=(10, 2))
        tk.Button(barre, text="Verifier le resultat", command=self.verifier_dernier_resultat).pack(side="left", padx=2)

        self.label_info = tk.Label(barre, text="Aucun fichier ouvert")
        self.label_info.pack(side="left", padx=10)

        cadre_canevas = tk.Frame(self.root)
        cadre_canevas.pack(fill="both", expand=True)

        barre_h = tk.Scrollbar(cadre_canevas, orient="horizontal")
        barre_v = tk.Scrollbar(cadre_canevas, orient="vertical")
        self.canvas = tk.Canvas(
            cadre_canevas, bg="grey", width=900, height=700,
            xscrollcommand=barre_h.set, yscrollcommand=barre_v.set,
        )
        barre_h.config(command=self.canvas.xview)
        barre_v.config(command=self.canvas.yview)
        barre_v.pack(side="right", fill="y")
        barre_h.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.canvas.bind("<ButtonPress-1>", self.debut_dessin)
        self.canvas.bind("<B1-Motion>", self.pendant_dessin)
        self.canvas.bind("<ButtonRelease-1>", self.fin_dessin)
        self.canvas.bind("<Double-Button-1>", self.double_clic_mot)

    def _lier_raccourcis(self):
        self.root.bind("<Control-z>", lambda e: self.annuler())
        self.root.bind("<Control-y>", lambda e: self.retablir())
        self.root.bind("<Control-Shift-Z>", lambda e: self.retablir())
        self.root.bind("<Control-s>", lambda e: self.enregistrer())
        self.root.bind("<Control-o>", lambda e: self.ouvrir_pdf())
        self.root.bind("<Prior>", lambda e: self.page_precedente())   # Page Up
        self.root.bind("<Next>", lambda e: self.page_suivante())      # Page Down
        self.root.bind("<plus>", lambda e: self.zoom_avant())
        self.root.bind("<minus>", lambda e: self.zoom_arriere())

    # ------------------------------------------------------------------
    # Ouverture / navigation / zoom
    # ------------------------------------------------------------------
    def ouvrir_pdf(self):
        chemin = filedialog.askopenfilename(filetypes=[("Fichiers PDF", "*.pdf")])
        if not chemin:
            return
        self.doc = pymupdf.open(chemin)
        self.chemin_pdf = chemin
        self.page_courante = 0
        self.zones_par_page = {}
        self.pile_annuler = []
        self.pile_retablir = []
        self._cache_mots_ocr = {}
        self.afficher_page()

    def afficher_page(self):
        if self.doc is None:
            return
        page = self.doc[self.page_courante]
        matrice = pymupdf.Matrix(self.zoom, self.zoom)
        pixmap = page.get_pixmap(matrix=matrice)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        self.photo = ImageTk.PhotoImage(image)

        self.canvas.delete("all")
        self.canvas.config(scrollregion=(0, 0, pixmap.width, pixmap.height))
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)

        for rect in self.zones_par_page.get(self.page_courante, []):
            self._dessiner_zone_ecran(rect)

        type_p = type_page(self.doc, self.page_courante)
        info = f"Page {self.page_courante + 1}/{len(self.doc)} - type detecte : {type_p} - zoom {int(self.zoom * 100)}%"
        if type_p == "image":
            info += " - OCR disponible" if ocr_disponible() else " - OCR non installe (rectangle uniquement)"
        self.label_info.config(text=info)

    def zoom_avant(self):
        self.zoom = min(ZOOM_MAX, round(self.zoom + ZOOM_PAS, 2))
        self.afficher_page()

    def zoom_arriere(self):
        self.zoom = max(ZOOM_MIN, round(self.zoom - ZOOM_PAS, 2))
        self.afficher_page()

    def page_precedente(self):
        if self.doc and self.page_courante > 0:
            self.page_courante -= 1
            self.afficher_page()

    def page_suivante(self):
        if self.doc and self.page_courante < len(self.doc) - 1:
            self.page_courante += 1
            self.afficher_page()

    # ------------------------------------------------------------------
    # Conversion de coordonnees
    # ------------------------------------------------------------------
    def _pdf_vers_ecran(self, rect):
        return (rect.x0 * self.zoom, rect.y0 * self.zoom, rect.x1 * self.zoom, rect.y1 * self.zoom)

    def _ecran_vers_pdf(self, x0, y0, x1, y1):
        return pymupdf.Rect(x0 / self.zoom, y0 / self.zoom, x1 / self.zoom, y1 / self.zoom)

    def _dessiner_zone_ecran(self, rect_pdf):
        x0, y0, x1, y1 = self._pdf_vers_ecran(rect_pdf)
        self.canvas.create_rectangle(x0, y0, x1, y1, outline="red", fill="black", stipple="gray50")

    # ------------------------------------------------------------------
    # Ajout / suppression de zones (avec historique pour annuler/retablir)
    # ------------------------------------------------------------------
    def _ajouter_zone(self, num_page, rect_pdf, enregistrer_historique=True):
        self.zones_par_page.setdefault(num_page, []).append(rect_pdf)
        if enregistrer_historique:
            self.pile_annuler.append(num_page)
            self.pile_retablir.clear()

    def annuler(self):
        if not self.pile_annuler:
            return
        num_page = self.pile_annuler.pop()
        zones = self.zones_par_page.get(num_page, [])
        if zones:
            derniere = zones.pop()
            self.pile_retablir.append((num_page, derniere))
        if num_page == self.page_courante:
            self.afficher_page()

    def retablir(self):
        if not self.pile_retablir:
            return
        num_page, rect_pdf = self.pile_retablir.pop()
        self._ajouter_zone(num_page, rect_pdf, enregistrer_historique=False)
        self.pile_annuler.append(num_page)
        if num_page == self.page_courante:
            self.afficher_page()

    # ------------------------------------------------------------------
    # Dessin de rectangle a la souris
    # ------------------------------------------------------------------
    def debut_dessin(self, event):
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        self.debut_rect = (x, y)
        self.rect_en_cours = self.canvas.create_rectangle(x, y, x, y, outline="red", width=2)

    def pendant_dessin(self, event):
        if self.rect_en_cours is None:
            return
        x0, y0 = self.debut_rect
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        self.canvas.coords(self.rect_en_cours, x0, y0, x, y)

    def fin_dessin(self, event):
        if self.rect_en_cours is None or self.doc is None:
            return
        x0, y0 = self.debut_rect
        x1 = self.canvas.canvasx(event.x)
        y1 = self.canvas.canvasy(event.y)
        self.canvas.delete(self.rect_en_cours)
        self.rect_en_cours = None

        if abs(x1 - x0) < 3 or abs(y1 - y0) < 3:
            return  # evite d'ajouter un rectangle involontaire (simple clic)

        rect_pdf = self._ecran_vers_pdf(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        self._ajouter_zone(self.page_courante, rect_pdf)
        self._dessiner_zone_ecran(rect_pdf)

    # ------------------------------------------------------------------
    # Double-clic sur un mot (texte natif, puis OCR en repli)
    # ------------------------------------------------------------------
    def double_clic_mot(self, event):
        if self.doc is None:
            return
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        x_pdf, y_pdf = x / self.zoom, y / self.zoom

        for (x0, y0, x1, y1, mot) in mots_de_la_page(self.doc, self.page_courante):
            if x0 <= x_pdf <= x1 and y0 <= y_pdf <= y1:
                rect_pdf = pymupdf.Rect(x0, y0, x1, y1)
                self._ajouter_zone(self.page_courante, rect_pdf)
                self._dessiner_zone_ecran(rect_pdf)
                return

        # Rien trouve en texte natif : on tente l'OCR si disponible.
        if ocr_disponible():
            mots = self._obtenir_mots_ocr(self.page_courante)
            for (x0, y0, x1, y1, mot) in mots:
                if x0 <= x_pdf <= x1 and y0 <= y_pdf <= y1:
                    rect_pdf = pymupdf.Rect(x0, y0, x1, y1)
                    self._ajouter_zone(self.page_courante, rect_pdf)
                    self._dessiner_zone_ecran(rect_pdf)
                    return
            messagebox.showinfo(
                "Aucun mot detecte",
                "L'OCR n'a detecte aucun mot a cet endroit precis.\n"
                "Vous pouvez dessiner un rectangle a la main a la place."
            )
        else:
            messagebox.showinfo(
                "Aucun mot detecte",
                "Aucun texte selectionnable a cet endroit (page probablement scannee).\n"
                "L'OCR n'est pas installe sur ce systeme : dessinez un rectangle a la main, "
                "ou consultez INSTALLATION.md pour activer l'OCR."
            )

    def _obtenir_mots_ocr(self, num_page):
        if num_page not in self._cache_mots_ocr:
            self.label_info.config(text="Reconnaissance de texte (OCR) en cours sur cette page...")
            self.root.update_idletasks()
            try:
                self._cache_mots_ocr[num_page] = mots_ocr_de_la_page(self.doc, num_page)
            except Exception as e:
                messagebox.showerror("Erreur OCR", f"L'OCR a echoue sur cette page :\n{e}")
                self._cache_mots_ocr[num_page] = []
            self.afficher_page()
        return self._cache_mots_ocr[num_page]

    # ------------------------------------------------------------------
    # Enregistrement et verification
    # ------------------------------------------------------------------
    def enregistrer(self):
        if self.doc is None:
            messagebox.showwarning("Aucun fichier", "Ouvrez d'abord un PDF.")
            return
        total_zones = sum(len(z) for z in self.zones_par_page.values())
        if total_zones == 0:
            if not messagebox.askyesno("Aucune zone", "Aucune zone n'a ete selectionnee. Enregistrer quand meme ?"):
                return

        chemin_sortie = filedialog.asksaveasfilename(
            defaultextension=".pdf", filetypes=[("Fichiers PDF", "*.pdf")]
        )
        if not chemin_sortie:
            return

        # texte des zones AVANT caviardage, pour pouvoir verifier ensuite
        textes_avant = []
        for num_page, zones in self.zones_par_page.items():
            for zone in zones:
                textes_avant.append(texte_dans_zone(self.doc, num_page, zone))

        try:
            appliquer_caviardage(self.chemin_pdf, chemin_sortie, self.zones_par_page)
        except Exception as e:
            messagebox.showerror("Erreur", str(e))
            return

        self.chemin_sortie_dernier = chemin_sortie
        self._derniers_textes_avant = textes_avant

        restants = verifier_resultat(chemin_sortie, textes_avant)
        if restants:
            messagebox.showwarning(
                "Enregistre, mais verification en echec",
                f"PDF enregistre :\n{chemin_sortie}\n\n"
                f"ATTENTION : {len(restants)} texte(s) cible(s) semblent encore "
                "extractibles dans le fichier produit. Verifiez manuellement avant "
                "de diffuser ce document."
            )
        else:
            messagebox.showinfo(
                "Termine",
                f"PDF caviarde enregistre :\n{chemin_sortie}\n\n"
                "Verification automatique : aucun des textes caviardes n'est "
                "extractible dans le resultat (voir limites concernant les zones "
                "d'image dans INSTALLATION.md)."
            )

    def verifier_dernier_resultat(self):
        if not self.chemin_sortie_dernier or not os.path.exists(self.chemin_sortie_dernier):
            messagebox.showwarning(
                "Rien a verifier",
                "Enregistrez d'abord un PDF caviarde (Ctrl+S) avant de le verifier."
            )
            return
        restants = verifier_resultat(self.chemin_sortie_dernier, getattr(self, "_derniers_textes_avant", []))
        if restants:
            messagebox.showwarning(
                "Verification en echec",
                f"{len(restants)} texte(s) cible(s) sont encore extractibles dans :\n"
                f"{self.chemin_sortie_dernier}"
            )
        else:
            messagebox.showinfo(
                "Verification reussie",
                f"Aucun texte cible n'est extractible dans :\n{self.chemin_sortie_dernier}\n\n"
                "Rappel : pour une zone d'image (scan), pensez a une verification "
                "visuelle en plus de ce controle automatique."
            )


if __name__ == "__main__":
    root = tk.Tk()
    ApplicationCaviardage(root)
    root.mainloop()
