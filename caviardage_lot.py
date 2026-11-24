"""
Traitement en lot : caviarde automatiquement une liste de mots/expressions
dans plusieurs fichiers PDF a la fois.

Fonctionne UNIQUEMENT par recherche de texte natif (pas par coordonnees, et
pas par OCR pour l'instant) : chaque expression exacte que vous indiquez est
recherchee sur chaque page de chaque fichier, et la zone trouvee est caviardee.

Limites importantes :
- Ne fonctionne que sur les PDF avec texte selectionnable. Un fichier
  entierement scanne (image) ne sera pas traite par ce mode (0 occurrence
  trouvee) : utilisez redact_gui.py au cas par cas pour ces fichiers-la.
- La recherche est litterale (le mot ou la phrase exacte, insensible aux
  majuscules/minuscules) : "Jean Dupont" ne trouvera pas "J. Dupont" ni
  "Jean  Dupont" (double espace). Verifiez le rapport produit pour chaque
  fichier, et completez a la main si necessaire.
- Comme pour l'outil principal, la suppression est reelle (le texte est
  retire du PDF), pas seulement un recouvrement visuel.
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

from redaction_core import caviarder_fichier_par_mots


class ApplicationLot:
    def __init__(self, root):
        self.root = root
        self.root.title("Caviardage PDF - Traitement en lot")

        self.fichiers = []
        self.dossier_sortie = None

        cadre_haut = tk.Frame(root)
        cadre_haut.pack(fill="x", padx=8, pady=6)

        tk.Button(cadre_haut, text="Choisir les fichiers PDF...", command=self.choisir_fichiers).pack(side="left")
        tk.Button(cadre_haut, text="Choisir le dossier de sortie...", command=self.choisir_dossier_sortie).pack(side="left", padx=6)

        self.label_fichiers = tk.Label(root, text="Aucun fichier choisi", anchor="w", justify="left")
        self.label_fichiers.pack(fill="x", padx=8)

        self.label_sortie = tk.Label(root, text="Dossier de sortie : (aucun)", anchor="w")
        self.label_sortie.pack(fill="x", padx=8)

        tk.Label(root, text="Mots ou expressions a caviarder (un par ligne) :").pack(anchor="w", padx=8, pady=(10, 0))
        self.zone_expressions = scrolledtext.ScrolledText(root, height=6, width=60)
        self.zone_expressions.pack(fill="x", padx=8)

        tk.Button(root, text="Lancer le caviardage en lot", command=self.lancer).pack(pady=8)

        tk.Label(root, text="Journal :").pack(anchor="w", padx=8)
        self.zone_journal = scrolledtext.ScrolledText(root, height=15, width=80, state="disabled")
        self.zone_journal.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def choisir_fichiers(self):
        fichiers = filedialog.askopenfilenames(filetypes=[("Fichiers PDF", "*.pdf")])
        if fichiers:
            self.fichiers = list(fichiers)
            noms = "\n".join(os.path.basename(f) for f in self.fichiers)
            self.label_fichiers.config(text=f"{len(self.fichiers)} fichier(s) choisi(s) :\n{noms}")

    def choisir_dossier_sortie(self):
        dossier = filedialog.askdirectory()
        if dossier:
            self.dossier_sortie = dossier
            self.label_sortie.config(text=f"Dossier de sortie : {dossier}")

    def _log(self, texte):
        self.zone_journal.config(state="normal")
        self.zone_journal.insert("end", texte + "\n")
        self.zone_journal.see("end")
        self.zone_journal.config(state="disabled")
        self.root.update_idletasks()

    def lancer(self):
        if not self.fichiers:
            messagebox.showwarning("Aucun fichier", "Choisissez d'abord un ou plusieurs fichiers PDF.")
            return
        if not self.dossier_sortie:
            messagebox.showwarning("Aucun dossier de sortie", "Choisissez un dossier ou enregistrer les fichiers caviardes.")
            return

        expressions = [l.strip() for l in self.zone_expressions.get("1.0", "end").splitlines() if l.strip()]
        if not expressions:
            messagebox.showwarning("Aucune expression", "Indiquez au moins un mot ou une expression a caviarder.")
            return

        self._log(f"--- Debut du traitement de {len(self.fichiers)} fichier(s) ---")
        self._log("Expressions recherchees : " + ", ".join(expressions))

        nb_ok = 0
        nb_alertes = 0
        for chemin in self.fichiers:
            nom = os.path.basename(chemin)
            chemin_sortie = os.path.join(self.dossier_sortie, os.path.splitext(nom)[0] + "_caviarde.pdf")
            try:
                rapport = caviarder_fichier_par_mots(chemin, chemin_sortie, expressions)
            except Exception as e:
                self._log(f"[ERREUR] {nom} : {e}")
                nb_alertes += 1
                continue

            if rapport["occurrences"] == 0:
                self._log(f"[AUCUNE OCCURRENCE] {nom} : aucune des expressions n'a ete trouvee "
                           "(fichier peut-etre scanne, ou expressions absentes).")
                continue

            if rapport["restants"]:
                self._log(f"[ALERTE] {nom} : {rapport['occurrences']} occurrence(s) caviardee(s) sur "
                           f"{rapport['pages_concernees']} page(s), MAIS {len(rapport['restants'])} "
                           "texte(s) semblent encore extractibles -> a verifier manuellement -> " + chemin_sortie)
                nb_alertes += 1
            else:
                self._log(f"[OK] {nom} : {rapport['occurrences']} occurrence(s) caviardee(s) sur "
                           f"{rapport['pages_concernees']} page(s), verification automatique reussie -> " + chemin_sortie)
                nb_ok += 1

        self._log(f"--- Termine : {nb_ok} fichier(s) OK, {nb_alertes} a verifier manuellement ---")
        messagebox.showinfo("Traitement termine", f"{nb_ok} fichier(s) traites avec succes.\n{nb_alertes} a verifier manuellement (voir le journal).")


if __name__ == "__main__":
    root = tk.Tk()
    ApplicationLot(root)
    root.mainloop()
