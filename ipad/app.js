import * as M from './moteur.js';

const VERSION = '1.0.1';
const $ = (id) => document.getElementById(id);

const etat = { doc: null, octets: null, nom: 'document.pdf', page: 0, nbPages: 0, zoom: 1, mode: 'rect',
  zones: {}, annuler: [], retablir: [], mots: {}, rendu: 0, rect: null, debut: null };

$('version').textContent = VERSION;

function dire(texte, type) {
  const e = $('etat');
  e.textContent = texte;
  e.className = 'etat' + (type ? ' ' + type : '');
}

function afficherRapport(texte) {
  const r = $('rapport');
  r.textContent = texte;
  r.classList.toggle('cache', !texte);
}

// ---------------------------------------------------------------------------
// Démarrage
// ---------------------------------------------------------------------------
(async function demarrer() {
  try {
    await M.chargerMupdf();
    $('chargement').classList.add('cache');
    $('appli').classList.remove('cache');
    majBoutons();
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
  } catch (e) {
    $('chargement').textContent = 'Le moteur PDF n’a pas pu se charger : ' + (e && e.message || e);
  }
})();

// ---------------------------------------------------------------------------
// Ouverture et affichage
// ---------------------------------------------------------------------------
$('fichier').addEventListener('change', async (ev) => {
  const f = ev.target.files[0];
  if (!f) return;
  try {
    const octets = new Uint8Array(await f.arrayBuffer());
    const doc = M.ouvrir(octets);
    if (doc.needsPassword && doc.needsPassword()) throw new Error('PDF protégé par mot de passe');
    etat.doc?.destroy?.();
    Object.assign(etat, { doc, octets, nom: f.name, page: 0, nbPages: doc.countPages(), zones: {}, annuler: [], retablir: [], mots: {} });
    $('sorties')?.classList.add('cache');
    afficherRapport('');
    const b = doc.loadPage(0).getBounds();
    etat.zoom = Math.max(0.3, ($('zoneVue').clientWidth - 24) / (b[2] - b[0]));
    await afficherPage();
    dire(`« ${f.name} » ouvert, ${etat.nbPages} page${etat.nbPages > 1 ? 's' : ''}.`);
  } catch (e) {
    dire('Impossible d’ouvrir ce PDF : ' + (e && e.message || e), 'alerte');
  }
  ev.target.value = '';
});

async function afficherPage() {
  if (!etat.doc) return;
  const jeton = ++etat.rendu;
  const page = etat.doc.loadPage(etat.page);
  const b = page.getBounds();
  const lPt = b[2] - b[0];
  const hPt = b[3] - b[1];
  const cadre = $('cadrePage');
  cadre.style.width = lPt * etat.zoom + 'px';
  cadre.style.height = hPt * etat.zoom + 'px';
  // Safari limite la taille d'un canvas : on plafonne la définition
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  let s = etat.zoom * dpr;
  const maxPixels = 12e6;
  if (lPt * s * hPt * s > maxPixels) s = Math.sqrt(maxPixels / (lPt * hPt));
  const r = M.rendre(page, s);
  const img = await createImageBitmap(new Blob([r.png], { type: 'image/png' }));
  if (jeton !== etat.rendu) return;
  const cv = $('cvPage');
  cv.width = r.largeur; cv.height = r.hauteur;
  cv.getContext('2d').drawImage(img, 0, 0);
  $('doigt').onclick = () => {
  etat.doigt = !etat.doigt;
  $('zoneVue').classList.toggle('doigt', etat.doigt);
  $('doigt').textContent = etat.doigt ? '☝︎ Doigt : dessine' : '☝︎ Doigt : défile';
};
const cz = $('cvZones');
  cz.width = Math.round(lPt * etat.zoom * dpr); cz.height = Math.round(hPt * etat.zoom * dpr);
  etat.dpr = dpr;
  dessinerZones();
  $('infoPage').textContent = `${etat.page + 1} / ${etat.nbPages}`;
  $('infoZoom').textContent = Math.round(etat.zoom * 100) + ' %';
  majBoutons();
}

function dessinerZones() {
  const cz = $('cvZones');
  const g = cz.getContext('2d');
  g.clearRect(0, 0, cz.width, cz.height);
  if (!etat.doc) return;
  const b = etat.doc.loadPage(etat.page).getBounds();
  const k = etat.zoom * etat.dpr;
  const px = (r) => [(r[0] - b[0]) * k, (r[1] - b[1]) * k, (r[2] - r[0]) * k, (r[3] - r[1]) * k];
  const m = etat.mots[etat.page];
  if (m && m.source === 'ocr') {
    g.strokeStyle = 'rgba(91,157,255,.55)'; g.lineWidth = 1;
    for (const w of m.liste) g.strokeRect(...px(w.r));
  }
  for (const z of etat.zones[etat.page] || []) {
    g.fillStyle = 'rgba(239,83,80,.45)'; g.strokeStyle = '#ef5350'; g.lineWidth = 2;
    g.fillRect(...px(z)); g.strokeRect(...px(z));
  }
  if (etat.rect) {
    g.fillStyle = 'rgba(239,83,80,.25)'; g.strokeStyle = '#ef5350'; g.setLineDash([6, 4]); g.lineWidth = 2;
    g.fillRect(...px(etat.rect)); g.strokeRect(...px(etat.rect)); g.setLineDash([]);
  }
  const total = Object.values(etat.zones).reduce((a, l) => a + l.length, 0);
  $('infoZones').textContent = total + (total > 1 ? ' zones' : ' zone');
}

function majBoutons() {
  const ouvert = !!etat.doc;
  $('prec').disabled = !ouvert || etat.page === 0;
  $('suiv').disabled = !ouvert || etat.page >= etat.nbPages - 1;
  $('zoomMoins').disabled = !ouvert; $('zoomPlus').disabled = !ouvert;
  $('annuler').disabled = !etat.annuler.length;
  $('retablir').disabled = !etat.retablir.length;
  $('ocrPage').disabled = !ouvert;
  const total = Object.values(etat.zones).reduce((a, l) => a + l.length, 0);
  $('enregistrer').disabled = !ouvert || total === 0;
}

$('prec').onclick = () => { if (etat.page > 0) { etat.page--; afficherPage(); } };
$('suiv').onclick = () => { if (etat.page < etat.nbPages - 1) { etat.page++; afficherPage(); } };
$('zoomMoins').onclick = () => { etat.zoom = Math.max(0.3, etat.zoom / 1.25); afficherPage(); };
$('zoomPlus').onclick = () => { etat.zoom = Math.min(5, etat.zoom * 1.25); afficherPage(); };

for (const [id, mode] of [['modeRect', 'rect'], ['modeMot', 'mot'], ['modeMain', 'main']]) {
  $(id).onclick = () => {
    etat.mode = mode;
    for (const [i] of [['modeRect'], ['modeMot'], ['modeMain']]) $(i).classList.toggle('actif', i === id);
    $('zoneVue').classList.toggle('defiler', mode === 'main');
    dire(mode === 'rect' ? 'Dessine un rectangle avec le doigt ou l’Apple Pencil.'
      : mode === 'mot' ? 'Touche un mot pour le masquer.' : 'Fais défiler la page avec le doigt.');
  };
}

// ---------------------------------------------------------------------------
// Zones : dessin, mots, annuler / rétablir
// ---------------------------------------------------------------------------
function pointPdf(ev) {
  const cz = $('cvZones');
  const r = cz.getBoundingClientRect();
  const b = etat.doc.loadPage(etat.page).getBounds();
  return [(ev.clientX - r.left) / etat.zoom + b[0], (ev.clientY - r.top) / etat.zoom + b[1]];
}

function ajouterZone(z) {
  (etat.zones[etat.page] ||= []).push(z);
  etat.annuler.push({ page: etat.page, zone: z });
  etat.retablir = [];
  dessinerZones(); majBoutons();
}

$('annuler').onclick = () => {
  const a = etat.annuler.pop();
  if (!a) return;
  const l = etat.zones[a.page];
  const i = l.indexOf(a.zone);
  if (i >= 0) l.splice(i, 1);
  etat.retablir.push(a);
  if (a.page !== etat.page) { etat.page = a.page; afficherPage(); } else { dessinerZones(); majBoutons(); }
};
$('retablir').onclick = () => {
  const a = etat.retablir.pop();
  if (!a) return;
  (etat.zones[a.page] ||= []).push(a.zone);
  etat.annuler.push(a);
  if (a.page !== etat.page) { etat.page = a.page; afficherPage(); } else { dessinerZones(); majBoutons(); }
};

const cz = $('cvZones');
cz.addEventListener('pointerdown', (ev) => {
  if (!etat.doc || etat.mode === 'main') return;
  if (etat.mode === 'rect' && ev.pointerType === 'touch' && !etat.doigt) return;
  if (ev.pointerType !== 'touch' || etat.doigt) ev.preventDefault();
  cz.setPointerCapture(ev.pointerId);
  etat.debut = pointPdf(ev);
  etat.rect = null;
});
cz.addEventListener('pointermove', (ev) => {
  if (!etat.debut || etat.mode !== 'rect') return;
  const p = pointPdf(ev);
  const d = etat.debut;
  etat.rect = [Math.min(d[0], p[0]), Math.min(d[1], p[1]), Math.max(d[0], p[0]), Math.max(d[1], p[1])];
  dessinerZones();
});
cz.addEventListener('pointerup', async (ev) => {
  if (!etat.debut) return;
  const d = etat.debut; etat.debut = null;
  const p = pointPdf(ev);
  const r = etat.rect; etat.rect = null;
  if (etat.mode === 'rect') {
    if (r && (r[2] - r[0]) > 2 && (r[3] - r[1]) > 2) ajouterZone(r);
    else dessinerZones();
  } else if (etat.mode === 'mot' && Math.hypot(p[0] - d[0], p[1] - d[1]) < 6 / etat.zoom + 3) {
    await toucherMot(p);
  }
});
cz.addEventListener('pointercancel', () => { etat.debut = null; etat.rect = null; dessinerZones(); });

async function motsDeLaPage(auto) {
  const n = etat.page;
  if (etat.mots[n]) return etat.mots[n];
  const page = etat.doc.loadPage(n);
  const natifs = M.motsNatifs(page);
  if (natifs.map((m) => m.t).join('').length >= 10) return (etat.mots[n] = { source: 'natif', liste: natifs });
  if (!auto) return null;
  return lancerOcrPage();
}

async function lancerOcrPage() {
  const n = etat.page;
  dire('OCR en cours… (la première fois, le chargement du moteur prend quelques secondes)');
  try {
    const liste = await M.motsOcr(etat.doc.loadPage(n), 2, (m) => {
      if (m.status === 'recognizing text') dire(`OCR en cours… ${Math.round((m.progress || 0) * 100)} %`);
    });
    etat.mots[n] = { source: 'ocr', liste };
    dire(`OCR terminé : ${liste.length} mots reconnus (cadres bleus). L’OCR peut se tromper : vérifie à l’œil.`, 'ok');
    if (n === etat.page) dessinerZones();
    return etat.mots[n];
  } catch (e) {
    dire('OCR impossible : ' + (e && e.message || e), 'alerte');
    return null;
  }
}
$('ocrPage').onclick = () => { if (etat.doc) { delete etat.mots[etat.page]; lancerOcrPage(); } };

async function toucherMot(p) {
  const m = await motsDeLaPage(true);
  if (!m) return;
  let meilleur = null; let dist = 1e9;
  const tol = 6 / etat.zoom;
  for (const w of m.liste) {
    const dx = Math.max(w.r[0] - p[0], 0, p[0] - w.r[2]);
    const dy = Math.max(w.r[1] - p[1], 0, p[1] - w.r[3]);
    const d = Math.hypot(dx, dy);
    if (d < dist) { dist = d; meilleur = w; }
  }
  if (!meilleur || dist > tol) { dire('Aucun mot à cet endroit.'); return; }
  const r = meilleur.r;
  ajouterZone([r[0] - 0.5, r[1] - 0.5, r[2] + 0.5, r[3] + 0.5]);
  dire(`Mot masqué : « ${meilleur.t} »`);
}

// ---------------------------------------------------------------------------
// Enregistrement
// ---------------------------------------------------------------------------
function nomSortie(nom) { return nom.replace(/\.pdf$/i, '') + '_caviarde.pdf'; }

$('enregistrer').onclick = async () => {
  if (!etat.doc) return;
  try {
    dire('Caviardage en cours…');
    const zones = {};
    for (const [k, l] of Object.entries(etat.zones)) if (l.length) zones[k] = l;
    const copie = M.ouvrir(etat.octets); // le document affiché reste intact
    const sortie = M.appliquer(copie, zones);
    copie.destroy?.();
    // vérification : texte natif encore extractible sous une zone ?
    const natives = {};
    for (const k of Object.keys(zones)) {
      const m = M.motsNatifs(etat.doc.loadPage(Number(k)));
      if (m.map((w) => w.t).join('').length >= 10) natives[k] = zones[k];
    }
    const restants = M.verifierSortie(sortie, natives);
    const nbScans = Object.keys(zones).length - Object.keys(natives).length;
    let rapport = `Fichier : ${nomSortie(etat.nom)}\nZones appliquées : ${Object.values(zones).reduce((a, l) => a + l.length, 0)} sur ${Object.keys(zones).length} page(s).\n`;
    if (restants.length) rapport += `⚠ Texte encore extractible dans une zone :\n  ${restants.join('\n  ')}\n`;
    else rapport += 'Vérification : plus aucun texte extractible sous les zones des pages texte.\n';
    if (nbScans) rapport += `${nbScans} page(s) scannée(s) : les pixels sont noircis, mais relis le PDF à l’œil.\n`;
    afficherRapport(rapport.trim());
    proposerSorties([{ nom: nomSortie(etat.nom), octets: sortie }]);
    dire(restants.length ? 'Enregistrement prêt, mais vérifie l’alerte ci-dessous.' : 'PDF caviardé prêt : utilise les boutons ci-dessous.', restants.length ? 'alerte' : 'ok');
  } catch (e) {
    dire('Échec du caviardage : ' + (e && e.message || e), 'alerte');
  }
};

let sortiesCourantes = [];
function proposerSorties(fichiers) {
  sortiesCourantes = fichiers;
  let conteneur = $('sorties');
  if (!conteneur) {
    conteneur = document.createElement('div');
    conteneur.id = 'sorties';
    conteneur.className = 'barre carte';
    $('rapport').after(conteneur);
  }
  conteneur.classList.remove('cache');
  conteneur.innerHTML = '';
  const files = fichiers.map((f) => new File([f.octets], f.nom, { type: 'application/pdf' }));
  if (navigator.canShare && navigator.canShare({ files })) {
    const b = document.createElement('button');
    b.className = 'principal';
    b.textContent = fichiers.length > 1 ? `Partager / Enregistrer dans Fichiers (${fichiers.length})` : 'Partager / Enregistrer dans Fichiers';
    b.onclick = async () => { try { await navigator.share({ files }); } catch (e) { if (e.name !== 'AbortError') dire('Partage impossible : ' + e.message, 'alerte'); } };
    conteneur.appendChild(b);
  }
  fichiers.forEach((f, i) => {
    const b = document.createElement('button');
    b.textContent = 'Télécharger ' + f.nom;
    b.onclick = () => {
      const url = URL.createObjectURL(files[i]);
      const a = document.createElement('a');
      a.href = url; a.download = f.nom; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    };
    conteneur.appendChild(b);
  });
}

// ---------------------------------------------------------------------------
// Mode lot
// ---------------------------------------------------------------------------
let fichiersLot = [];
$('fichiersLot').addEventListener('change', (ev) => {
  fichiersLot = [...ev.target.files];
  $('infoLot').textContent = fichiersLot.length ? `${fichiersLot.length} fichier(s)` : 'Aucun fichier';
  $('lancerLot').disabled = !fichiersLot.length;
  ev.target.value = '';
});

$('lancerLot').onclick = async () => {
  const expressions = $('mots').value.split('\n').map((s) => s.trim()).filter(Boolean);
  if (!expressions.length) { dire('Écris au moins un mot à masquer.', 'alerte'); return; }
  const sorties = [];
  let rapport = `Expressions : ${expressions.join(' | ')}\n`;
  $('lancerLot').disabled = true;
  try {
    for (const f of fichiersLot) {
      dire(`Traitement de ${f.name}…`);
      try {
        const octets = new Uint8Array(await f.arrayBuffer());
        const r = await M.caviarderParMots(octets, expressions, {
          ocr: $('lotOcr').checked,
          progression: (i, n) => dire(`${f.name} : page ${i}/${n}`),
        });
        rapport += `\n${f.name}\n`;
        if (!r.occurrences) rapport += '  aucune occurrence trouvée, fichier non produit\n';
        else {
          rapport += `  ${r.occurrences} occurrence(s) sur ${r.pages} page(s)\n`;
          if (r.restants.length) rapport += `  ⚠ texte encore extractible : ${r.restants.join(', ')}\n`;
          sorties.push({ nom: nomSortie(f.name), octets: r.octets });
        }
        for (const n of r.notes) rapport += '  ' + n + '\n';
      } catch (e) {
        rapport += `\n${f.name}\n  erreur : ${e && e.message || e}\n`;
      }
    }
    afficherRapport(rapport.trim());
    if (sorties.length) proposerSorties(sorties);
    dire(`Lot terminé : ${sorties.length} fichier(s) produit(s).`, 'ok');
  } finally {
    $('lancerLot').disabled = !fichiersLot.length;
  }
};

// pour les tests automatisés
window.__caviardage = { etat, M };
