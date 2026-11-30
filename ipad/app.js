import * as M from './moteur.js';
import * as O from './outils.js';

const VERSION = '1.1.0';
const $ = (id) => document.getElementById(id);

const etat = { doc: null, octets: null, nom: 'document.pdf', page: 0, nbPages: 0, zoom: 1, mode: 'rect',
  zones: {}, annuler: [], retablir: [], mots: {}, rendu: 0, rect: null, debut: null, doigt: false };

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
    rafraichir(); tabRech.setLignes([]); $('rechAjouter').classList.add('cache');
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

let compteurZone = 0;
function creerZone(r, source, libelle, expr, contexte, cond) {
  const z = [r[0], r[1], r[2], r[3]];
  Object.assign(z, { id: ++compteurZone, source, libelle: libelle || '', expr: expr || '', contexte: contexte || '', cond: cond || null });
  return z;
}

function toutesLesZones() {
  const l = [];
  for (const [n, zs] of Object.entries(etat.zones)) for (const z of zs) l.push({ page: Number(n), zone: z });
  return l.sort((x, y) => x.page - y.page || x.zone[1] - y.zone[1] || x.zone[0] - y.zone[0]);
}

function rafraichir() { dessinerZones(); majBoutons(); majTableZones(); }

/** Applique (ou annule) une opération groupée : {sens: 'ajout'|'retrait', items: [{page, zone}]}. */
function jouer(op, inverse) {
  const ajout = (op.sens === 'ajout') !== !!inverse;
  for (const it of op.items) {
    const l = (etat.zones[it.page] ||= []);
    const i = l.indexOf(it.zone);
    if (ajout) { if (i < 0) l.push(it.zone); } else if (i >= 0) l.splice(i, 1);
  }
}
function faire(op) {
  jouer(op, false);
  etat.annuler.push(op);
  etat.retablir = [];
  rafraichir();
}
function ajouterZones(items) { if (items.length) faire({ sens: 'ajout', items }); }
function retirerZones(items) { if (items.length) faire({ sens: 'retrait', items }); }

function ajouterZone(z) {
  if (z.id === undefined) {
    const mots = motsPage(etat.page);
    z = creerZone(z, 'rectangle', mots ? M.texteDansZone(mots.liste, rognee(z)) : '');
  }
  ajouterZones([{ page: etat.page, zone: z }]);
}

function rognee(r) { return [r[0] + 0.5, r[1] + 0.5, r[2] - 0.5, r[3] - 0.5]; }

function sauterA(op) {
  const p = op.items[0] && op.items[0].page;
  if (p !== undefined && p !== etat.page) { etat.page = p; afficherPage(); }
}

$('annuler').onclick = () => {
  const op = etat.annuler.pop();
  if (!op) return;
  jouer(op, true);
  etat.retablir.push(op);
  rafraichir(); sauterA(op);
};
$('retablir').onclick = () => {
  const op = etat.retablir.pop();
  if (!op) return;
  jouer(op, false);
  etat.annuler.push(op);
  rafraichir(); sauterA(op);
};

$('doigt').onclick = () => {
  etat.doigt = !etat.doigt;
  $('zoneVue').classList.toggle('doigt', etat.doigt);
  $('doigt').textContent = etat.doigt ? '☝︎ Doigt : dessine' : '☝︎ Doigt : défile';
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

/** Mots d'une page, sans rien lancer : texte natif, ou OCR déjà fait. null si page scannée non lue. */
function motsPage(n) {
  if (etat.mots[n]) return etat.mots[n];
  const natifs = M.motsNatifs(etat.doc.loadPage(n));
  if (natifs.map((m) => m.t).join('').length >= 10) return (etat.mots[n] = { source: 'natif', liste: natifs });
  return null;
}

async function motsDeLaPage(auto) {
  const m = motsPage(etat.page);
  if (m || !auto) return m;
  return lancerOcrPage(etat.page);
}

async function lancerOcrPage(n = etat.page) {
  dire(`OCR de la page ${n + 1}… (la première fois, le chargement du moteur prend quelques secondes)`);
  try {
    const liste = await M.motsOcr(etat.doc.loadPage(n), 2, (m) => {
      if (m.status === 'recognizing text') dire(`OCR page ${n + 1}… ${Math.round((m.progress || 0) * 100)} %`);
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
$('ocrPage').onclick = () => { if (etat.doc) { delete etat.mots[etat.page]; lancerOcrPage(etat.page); } };

function memeRect(z, r) {
  return Math.abs(z[0] - (r[0] - 0.5)) < 1 && Math.abs(z[1] - (r[1] - 0.5)) < 1
    && Math.abs(z[2] - (r[2] + 0.5)) < 1 && Math.abs(z[3] - (r[3] + 0.5)) < 1;
}
const zoneMot = (n, r) => (etat.zones[n] || []).find((z) => z.source === 'mot' && memeRect(z, r));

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
  const motsParPage = {};
  let nonLues = 0;
  if ($('memePartout').checked) {
    for (let n = 0; n < etat.nbPages; n++) {
      const mp = n === etat.page ? m : motsPage(n);
      if (mp) motsParPage[n] = mp.liste; else nonLues++;
    }
  } else motsParPage[etat.page] = [meilleur];
  const occ = O.occurrencesDuMot(motsParPage, meilleur.t);
  const dejaLa = !!zoneMot(etat.page, meilleur.r);
  const items = [];
  for (const o of occ) {
    const z = zoneMot(o.page, o.r);
    if (dejaLa && z) items.push({ page: o.page, zone: z });
    else if (!dejaLa && !z) {
      const r = o.r;
      items.push({ page: o.page, zone: creerZone([r[0] - 0.5, r[1] - 0.5, r[2] + 0.5, r[3] + 0.5], 'mot', o.t, O.normaliserMot(o.t)) });
    }
  }
  const pages = new Set(items.map((i) => i.page)).size;
  if (dejaLa) retirerZones(items); else ajouterZones(items);
  const note = nonLues ? ` ${nonLues} page(s) scannée(s) non lues (OCR) : non incluses.` : '';
  dire(`« ${meilleur.t} » : ${items.length} occurrence(s) ${dejaLa ? 'retirée(s)' : 'masquée(s)'} sur ${pages} page(s).${note}`);
}

// ---------------------------------------------------------------------------
// Enregistrement
// ---------------------------------------------------------------------------
function nomSortie(nom) { return nom.replace(/\.pdf$/i, '') + '_caviarde.pdf'; }

const libelleZone = (z) => z.libelle || '(zone sans texte : image ou scan)';
const bloc = (z) => `p.${z.page + 1} « ${libelleZone(z.zone || z)} »`;

/** Vérification détaillée : statut de chaque zone + contre-vérification des expressions et conditions. */
function verifierDetail(sortie, items) {
  const apresDoc = M.ouvrir(sortie);
  const avant = {}; const apres = {};
  const lire = (cache, doc, n) => (cache[n] ||= M.motsNatifs(doc.loadPage(n)));
  const lignes = items.map(({ page, zone }) => {
    const r = rognee(zone);
    const tAvant = M.texteDansZone(lire(avant, etat.doc, page), r);
    const tApres = M.texteDansZone(lire(apres, apresDoc, page), r);
    const statut = tApres.trim() ? 'residuel' : (tAvant.trim() ? 'ok' : 'image');
    return { page, zone, tAvant, tApres, statut };
  });
  const restes = [];
  const textes = [...new Set(items.filter((i) => i.zone.source === 'recherche' && !i.zone.cond && i.zone.expr).map((i) => i.zone.expr))];
  const regles = new Map();
  for (const i of items) if (i.zone.cond && !O.aNegation(i.zone.cond)) regles.set(i.zone.expr, i.zone.cond);
  for (let n = 0; n < apresDoc.countPages(); n++) {
    const page = apresDoc.loadPage(n);
    for (const e of textes) for (const r of M.rectsParRecherche(page, e)) restes.push({ page: n, expr: e, texte: e, r });
    if (regles.size) {
      const mots = lire(apres, apresDoc, n);
      for (const [desc, cond] of regles) {
        for (const el of O.elementsDePage(mots, cond.portee)) {
          if (O.correspond(el.t, cond)) restes.push({ page: n, expr: desc, texte: el.t, r: el.r });
        }
      }
    }
  }
  apresDoc.destroy?.();
  return { lignes, restes };
}

$('enregistrer').onclick = async () => {
  if (!etat.doc) return;
  try {
    dire('Caviardage en cours…');
    const items = toutesLesZones();
    const zones = {};
    for (const [k, l] of Object.entries(etat.zones)) if (l.length) zones[k] = l.map((z) => [z[0], z[1], z[2], z[3]]);
    const copie = M.ouvrir(etat.octets); // le document affiché reste intact
    const sortie = M.appliquer(copie, zones);
    copie.destroy?.();
    const v = verifierDetail(sortie, items);
    const nb = (st) => v.lignes.filter((l) => l.statut === st).length;
    const res = v.lignes.filter((l) => l.statut === 'residuel');
    const img = v.lignes.filter((l) => l.statut === 'image');
    const liste = (titre, rows, fmt) => {
      if (!rows.length) return '';
      const max = 40;
      return `\n${titre} (${rows.length}) :\n` + rows.slice(0, max).map((r) => '  ' + fmt(r)).join('\n')
        + (rows.length > max ? `\n  … ${rows.length - max} de plus` : '') + '\n';
    };
    let rapport = `Fichier : ${nomSortie(etat.nom)}\nZones appliquées : ${items.length} sur ${Object.keys(zones).length} page(s) : `
      + `${nb('ok')} vérifiée(s), ${res.length} avec texte restant, ${img.length} à regarder à l’œil.\n`;
    if (!res.length && !v.restes.length) rapport += '✔ Aucun texte restant dans les zones, aucune occurrence oubliée.\n';
    rapport += liste('⚠ Texte encore présent dans une zone', res, (l) => `p.${l.page + 1} « ${l.tAvant} » → reste « ${l.tApres} »`);
    rapport += liste('⚠ Occurrences non couvertes par une zone', v.restes, (r) => `p.${r.page + 1} « ${r.texte} » (cherché : ${r.expr})`);
    rapport += liste('Zones à vérifier à l’œil (scan ou image)', img, (l) => `p.${l.page + 1} (${l.zone.source})`);
    afficherRapport(rapport.trim());
    proposerSorties([{ nom: nomSortie(etat.nom), octets: sortie }]);
    const alerte = res.length || v.restes.length;
    dire(alerte ? 'Enregistrement prêt, mais vérifie les alertes ci-dessous.' : 'PDF caviardé prêt : utilise les boutons ci-dessous.', alerte ? 'alerte' : 'ok');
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

// ---------------------------------------------------------------------------
// Tableau à cocher (filtres pages / texte / origine, tout cocher, inverser)
// ---------------------------------------------------------------------------
function creerTableau(racine, { origines, onVoir, vide }) {
  const st = { lignes: [], coches: new Set(), pages: '', texte: '', origine: '' };
  racine.innerHTML = '';
  const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt) e.textContent = txt; return e; };
  const f1 = el('div', 'tab-filtres');
  const iPages = el('input'); iPages.type = 'search'; iPages.placeholder = 'Pages (1-3, 5)';
  const iTexte = el('input'); iTexte.type = 'search'; iTexte.placeholder = 'Texte';
  const sOrig = el('select');
  for (const [v, t] of [['', 'Toutes origines'], ...origines.map((o) => [o, o])]) { const o = el('option', '', t); o.value = v; sOrig.appendChild(o); }
  f1.append(iPages, iTexte, sOrig);
  const f2 = el('div', 'tab-filtres');
  const bCoche = el('button', 'petitbtn', 'Cocher les lignes affichées');
  const bDecoche = el('button', 'petitbtn', 'Décocher');
  const bInverse = el('button', 'petitbtn', 'Inverser');
  const cpt = el('span', 'discret');
  f2.append(bCoche, bDecoche, bInverse, cpt);
  const liste = el('div', 'tab-liste');
  racine.append(f1, f2, liste);

  const affichees = () => {
    const pages = O.parserPages(st.pages, etat.nbPages);
    const t = st.texte.trim().toLowerCase();
    return st.lignes.filter((l) => (!pages || pages.has(l.page)) && (!st.origine || l.origine === st.origine)
      && (!t || (l.libelle + ' ' + l.contexte).toLowerCase().includes(t)));
  };
  const rendre = () => {
    const aff = affichees();
    liste.innerHTML = '';
    if (!st.lignes.length) liste.appendChild(el('div', 'ligne discret', vide));
    else if (!aff.length) liste.appendChild(el('div', 'ligne discret', 'Aucune ligne ne correspond aux filtres.'));
    for (const l of aff.slice(0, 400)) {
      const row = el('div', 'ligne');
      const cb = el('input'); cb.type = 'checkbox'; cb.checked = st.coches.has(l.id);
      cb.onchange = () => { if (cb.checked) st.coches.add(l.id); else st.coches.delete(l.id); maj(); };
      const txt = el('div', 'txt', l.libelle || '(zone sans texte : image ou scan)');
      if (l.contexte && l.contexte !== l.libelle) txt.appendChild(el('span', 'ctx', l.contexte));
      const bp = el('button', 'pg', 'p.' + (l.page + 1)); bp.onclick = () => onVoir(l);
      row.append(cb, txt, el('span', 'orig', l.origine), bp);
      liste.appendChild(row);
    }
    if (aff.length > 400) liste.appendChild(el('div', 'ligne discret', `… ${aff.length - 400} lignes de plus : affine les filtres.`));
    maj(aff.length);
  };
  const maj = (nAff) => {
    cpt.textContent = `${st.coches.size} cochée(s) sur ${st.lignes.length}` + (nAff !== undefined && nAff !== st.lignes.length ? ` · ${nAff} affichée(s)` : '');
    if (racine.onchangeSelection) racine.onchangeSelection();
  };
  iPages.oninput = () => { st.pages = iPages.value; rendre(); };
  iTexte.oninput = () => { st.texte = iTexte.value; rendre(); };
  sOrig.onchange = () => { st.origine = sOrig.value; rendre(); };
  bCoche.onclick = () => { affichees().forEach((l) => st.coches.add(l.id)); rendre(); };
  bDecoche.onclick = () => { affichees().forEach((l) => st.coches.delete(l.id)); rendre(); };
  bInverse.onclick = () => { affichees().forEach((l) => (st.coches.has(l.id) ? st.coches.delete(l.id) : st.coches.add(l.id))); rendre(); };
  return {
    setLignes(lignes, toutCoche = false) {
      st.lignes = lignes;
      const ids = new Set(lignes.map((l) => l.id));
      if (toutCoche) st.coches = new Set(ids); else st.coches = new Set([...st.coches].filter((i) => ids.has(i)));
      rendre();
    },
    cochees: () => st.lignes.filter((l) => st.coches.has(l.id)),
  };
}

function voirPage(l) {
  if (l.page !== etat.page) { etat.page = l.page; afficherPage(); }
  $('zoneVue').scrollIntoView({ block: 'start', behavior: 'smooth' });
}

// --- Tableau des zones ------------------------------------------------------
const tabZones = creerTableau($('tabZones'), { origines: ['recherche', 'mot', 'rectangle'], onVoir: voirPage, vide: 'Aucune zone pour l’instant.' });
function majTableZones() {
  const l = toutesLesZones();
  tabZones.setLignes(l.map(({ page, zone }) => ({ id: zone.id, page, zone, libelle: zone.libelle, contexte: zone.contexte, origine: zone.source })));
  $('titreZones').textContent = `Zones à caviarder (${l.length})`;
}
$('zonesRetirer').onclick = () => {
  const sel = tabZones.cochees();
  if (!sel.length) { dire('Coche d’abord des zones dans le tableau.'); return; }
  retirerZones(sel.map((l) => ({ page: l.page, zone: l.zone })));
  dire(`${sel.length} zone(s) retirée(s).`);
};
$('zonesEffacer').onclick = () => {
  const tout = toutesLesZones();
  if (!tout.length) return;
  retirerZones(tout);
  dire('Toutes les zones ont été retirées (tu peux annuler).');
};

// --- Recherche : texte ou conditions ---------------------------------------
const tabRech = creerTableau($('tabRech'), { origines: [], onVoir: voirPage, vide: 'Lance une recherche pour voir les occurrences.' });
let modeRech = 'texte';
for (const [id, m] of [['rechTexte', 'texte'], ['rechCond', 'cond']]) {
  $(id).onclick = () => {
    modeRech = m;
    $('rechTexte').classList.toggle('actif', m === 'texte');
    $('rechCond').classList.toggle('actif', m === 'cond');
    $('blocTexte').classList.toggle('cache', m !== 'texte');
    $('blocCond').classList.toggle('cache', m !== 'cond');
  };
}
function ajouterLigneCondition(op = 'contient', val = '') {
  const d = document.createElement('div'); d.className = 'cond';
  const sel = document.createElement('select');
  for (const o of O.OPERATEURS) { const e = document.createElement('option'); e.textContent = o; sel.appendChild(e); }
  sel.value = op;
  const inp = document.createElement('input'); inp.type = 'text'; inp.placeholder = 'valeur'; inp.value = val;
  inp.setAttribute('autocapitalize', 'off'); inp.setAttribute('autocorrect', 'off');
  const x = document.createElement('button'); x.className = 'petitbtn'; x.textContent = '✕';
  x.onclick = () => { if ($('condListe').children.length > 1) d.remove(); };
  d.append(sel, inp, x);
  $('condListe').appendChild(d);
}
ajouterLigneCondition();
$('condPlus').onclick = () => ajouterLigneCondition();

function contexteMots(mots, r, nb = 4) {
  const h = r[3] - r[1];
  const cy = (r[1] + r[3]) / 2;
  const ligne = mots.filter((m) => Math.abs((m.r[1] + m.r[3]) / 2 - cy) < h).sort((a, b) => a.r[0] - b.r[0]);
  const idx = ligne.map((m, i) => (M.intersecte(m.r, r) ? i : -1)).filter((i) => i >= 0);
  if (!idx.length) return '';
  return ligne.slice(Math.max(0, idx[0] - nb), idx[idx.length - 1] + nb + 1).map((m) => m.t).join(' ');
}

let resultatsRech = [];
$('rechLancer').onclick = async () => {
  if (!etat.doc) { dire('Ouvre d’abord un PDF.', 'alerte'); return; }
  const textes = $('rechMots').value.split('\n').map((x) => x.trim()).filter(Boolean);
  let regles = null;
  if (modeRech === 'cond') {
    regles = {
      conditions: [...$('condListe').children].map((d) => [d.querySelector('select').value, d.querySelector('input').value]),
      combinaison: $('condComb').value, portee: $('condPortee').value, ignorerCasse: $('condCasse').checked,
    };
    if (!regles.conditions.some(([, v]) => v.trim())) { dire('Remplis au moins une condition.', 'alerte'); return; }
  } else if (!textes.length) { dire('Écris au moins un mot à chercher.', 'alerte'); return; }
  $('rechLancer').disabled = true;
  const res = [];
  const notes = [];
  try {
    const desc = regles ? O.decrireRegles(regles) : '';
    for (let n = 0; n < etat.nbPages; n++) {
      $('rechInfo').textContent = `Page ${n + 1} / ${etat.nbPages}…`;
      await new Promise((ok) => setTimeout(ok, 0));
      let mp = motsPage(n);
      if (!mp && $('rechOcr').checked) mp = await lancerOcrPage(n);
      if (!mp) { notes.push(n + 1); continue; }
      if (regles) {
        for (const e of O.elementsDePage(mp.liste, regles.portee)) {
          if (O.correspond(e.t, regles)) res.push({ page: n, r: e.r, libelle: e.t, expr: desc, cond: regles, contexte: regles.portee === 'Lignes' ? e.t : contexteMots(mp.liste, e.r) });
        }
      } else {
        for (const e of textes) {
          const rects = mp.source === 'ocr' ? M.rectsParMots(mp.liste, e) : M.rectsParRecherche(etat.doc.loadPage(n), e);
          for (const r of rects) res.push({ page: n, r, libelle: M.texteDansZone(mp.liste, rognee(r)) || e, expr: e, cond: null, contexte: contexteMots(mp.liste, r) });
        }
      }
    }
  } finally { $('rechLancer').disabled = false; }
  resultatsRech = res.map((x, i) => ({ ...x, id: i + 1, origine: 'recherche' }));
  tabRech.setLignes(resultatsRech, true);
  $('rechAjouter').classList.toggle('cache', !resultatsRech.length);
  const ign = notes.length ? ` · ${notes.length} page(s) scannée(s) non lues (coche l’OCR pour les inclure)` : '';
  $('rechInfo').textContent = `${resultatsRech.length} occurrence(s)${ign}`;
  dire(`${resultatsRech.length} occurrence(s) trouvée(s). Décoche ce que tu veux garder, puis ajoute aux zones.`);
};
$('rechAjouter').onclick = () => {
  const sel = tabRech.cochees();
  const items = [];
  const deja = (n, r) => (etat.zones[n] || []).some((z) => Math.abs(z[0] - r[0]) < 0.5 && Math.abs(z[1] - r[1]) < 0.5 && Math.abs(z[2] - r[2]) < 0.5 && Math.abs(z[3] - r[3]) < 0.5);
  for (const l of sel) if (!deja(l.page, l.r)) items.push({ page: l.page, zone: creerZone(l.r, 'recherche', l.libelle, l.expr, l.contexte, l.cond) });
  ajouterZones(items);
  dire(`${items.length} zone(s) ajoutée(s)` + (sel.length - items.length ? `, ${sel.length - items.length} déjà présente(s)` : '') + '.', 'ok');
};

// pour les tests automatisés
window.__caviardage = { etat, M };
