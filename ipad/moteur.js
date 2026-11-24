// Moteur de caviardage : MuPDF (WebAssembly) + Tesseract.js, tout en local.
// Séparé de l'interface pour pouvoir être testé seul.

let mupdf = null;
let worker = null;
let ocrEtat = 'inconnu'; // 'inconnu' | 'pret' | 'indisponible'
export let derniereErreurOcr = '';

export async function chargerMupdf() {
  if (!mupdf) mupdf = await import('./vendor/mupdf/mupdf.js');
  return mupdf;
}

export function ouvrir(octets) {
  return mupdf.Document.openDocument(octets, 'application/pdf');
}

// ---------------------------------------------------------------------------
// Texte natif
// ---------------------------------------------------------------------------

function boite(quad) {
  const xs = [quad[0], quad[2], quad[4], quad[6]];
  const ys = [quad[1], quad[3], quad[5], quad[7]];
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

function union(a, b) {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];
}

export function intersecte(a, b) {
  return a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
}

/** Mots du texte sélectionnable d'une page : [{t, r:[x0,y0,x1,y1]}]. */
export function motsNatifs(page) {
  const st = page.toStructuredText('preserve-whitespace');
  const mots = [];
  let cur = null;
  st.walk({
    beginLine() { cur = null; },
    onChar(c, origine, police, taille, quad) {
      if (c === ' ' || c === '\t' || c === '\n' || c === ' ') { cur = null; return; }
      const b = boite(quad);
      if (!cur) { cur = { t: '', r: b }; mots.push(cur); } else { cur.r = union(cur.r, b); }
      cur.t += c;
    },
    endLine() { cur = null; },
  });
  st.destroy?.();
  return mots;
}

export function typePage(page, seuil = 10) {
  return motsNatifs(page).map((m) => m.t).join('').length >= seuil ? 'texte' : 'image';
}

/** Rectangles des occurrences d'une expression dans le texte natif. */
export function rectsParRecherche(page, expr) {
  const e = expr.trim();
  if (!e) return [];
  const res = [];
  for (const hit of page.search(e)) {
    for (const quad of hit) res.push(boite(quad));
  }
  return res;
}

// ---------------------------------------------------------------------------
// OCR (pages scannées)
// ---------------------------------------------------------------------------

export function ocrDisponible() { return ocrEtat !== 'indisponible'; }

async function chargerScript(url) {
  if (globalThis.Tesseract) return;
  await new Promise((ok, ko) => {
    const s = document.createElement('script');
    s.src = url; s.onload = ok; s.onerror = () => ko(new Error('Impossible de charger ' + url));
    document.head.appendChild(s);
  });
}

export async function preparerOcr(progression) {
  if (worker) return worker;
  if (ocrEtat === 'indisponible') throw new Error(derniereErreurOcr || 'OCR indisponible');
  try {
    const base = new URL('./vendor/tesseract/', import.meta.url);
    await chargerScript(new URL('tesseract.min.js', base).href);
    worker = await globalThis.Tesseract.createWorker('fra+eng', 1, {
      workerPath: new URL('worker.min.js', base).href,
      corePath: new URL('core/', base).href,
      langPath: new URL('lang/', base).href,
      workerBlobURL: false,
      logger: (m) => { if (progression && m.status) progression(m); },
    });
    ocrEtat = 'pret';
    return worker;
  } catch (e) {
    ocrEtat = 'indisponible';
    derniereErreurOcr = String(e && e.message || e);
    throw e;
  }
}

/** Mots reconnus par OCR : [{t, r}] en points PDF. */
export async function motsOcr(page, zoomOcr = 2, progression) {
  const w = await preparerOcr(progression);
  const b = page.getBounds();
  const pix = page.toPixmap(mupdf.Matrix.scale(zoomOcr, zoomOcr), mupdf.ColorSpace.DeviceRGB, false, true);
  const png = pix.asPNG();
  pix.destroy?.();
  const blob = new Blob([png], { type: 'image/png' });
  const { data } = await w.recognize(blob, {}, { blocks: true });
  const mots = [];
  const liste = data.words || (data.blocks || []).flatMap((bl) => (bl.paragraphs || []).flatMap((p) => (p.lines || []).flatMap((l) => l.words || [])));
  for (const m of liste) {
    const t = (m.text || '').trim();
    if (!t) continue;
    mots.push({
      t,
      r: [b[0] + m.bbox.x0 / zoomOcr, b[1] + m.bbox.y0 / zoomOcr, b[0] + m.bbox.x1 / zoomOcr, b[1] + m.bbox.y1 / zoomOcr],
    });
  }
  return mots;
}

function norm(s) {
  return s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, '');
}

/** Rectangles des occurrences d'une expression dans une liste de mots (OCR). */
export function rectsParMots(mots, expr) {
  const jetons = expr.trim().split(/\s+/).map(norm).filter(Boolean);
  if (!jetons.length) return [];
  const res = [];
  for (let i = 0; i + jetons.length <= mots.length; i++) {
    let ok = true;
    for (let j = 0; j < jetons.length; j++) {
      const m = norm(mots[i + j].t);
      if (jetons.length === 1 ? !m.includes(jetons[0]) : m !== jetons[j]) { ok = false; break; }
    }
    if (ok) {
      // une expression de plusieurs mots est masquée ligne par ligne
      let r = mots[i].r;
      for (let j = 1; j < jetons.length; j++) {
        const s = mots[i + j].r;
        if (Math.abs(s[1] - r[1]) < (r[3] - r[1]) * 0.8) r = union(r, s);
        else { res.push(r); r = s; }
      }
      res.push(r);
    }
  }
  return res;
}

// ---------------------------------------------------------------------------
// Caviardage réel et vérification
// ---------------------------------------------------------------------------

/** zones : { numPage: [[x0,y0,x1,y1], ...] } en points PDF. Renvoie le PDF (Uint8Array). */
export function appliquer(doc, zones) {
  for (const [num, liste] of Object.entries(zones)) {
    if (!liste.length) continue;
    const page = doc.loadPage(Number(num));
    for (const z of liste) {
      const a = page.createAnnotation('Redact');
      a.setRect(z);
    }
    // texte supprimé du flux, pixels des images noircis sous les rectangles
    page.applyRedactions(true, mupdf.PDFPage.REDACT_IMAGE_PIXELS);
  }
  return doc.saveToBuffer('garbage=4,compress').asUint8Array();
}

/** Texte natif présent dans une zone (avant caviardage), pour la vérification. */
export function texteDansZone(mots, zone) {
  return mots.filter((m) => intersecte(m.r, zone)).map((m) => m.t).join(' ');
}

/** Relit le PDF produit : renvoie les mots encore extractibles dans les zones caviardées. */
export function verifierSortie(octets, zones) {
  const doc = ouvrir(octets);
  const restants = [];
  for (const [num, liste] of Object.entries(zones)) {
    if (!liste.length) continue;
    const mots = motsNatifs(doc.loadPage(Number(num)));
    for (const z of liste) {
      for (const m of mots) {
        // un mot dont le centre est dans la zone devrait avoir disparu
        const cx = (m.r[0] + m.r[2]) / 2;
        const cy = (m.r[1] + m.r[3]) / 2;
        if (cx >= z[0] && cx <= z[2] && cy >= z[1] && cy <= z[3]) restants.push(`p.${Number(num) + 1} : ${m.t}`);
      }
    }
  }
  doc.destroy?.();
  return restants;
}

/** Mode lot sur un fichier. Renvoie {octets, occurrences, pages, restants, notes}. */
export async function caviarderParMots(octets, expressions, { ocr = false, progression } = {}) {
  const doc = ouvrir(octets);
  const n = doc.countPages();
  const zones = {};
  const notes = [];
  let occurrences = 0;
  const textesAvant = {};
  for (let i = 0; i < n; i++) {
    const page = doc.loadPage(i);
    const mots = motsNatifs(page);
    const natif = mots.map((m) => m.t).join('').length >= 10;
    let rects = [];
    if (natif) {
      for (const e of expressions) rects.push(...rectsParRecherche(page, e));
    } else if (ocr) {
      try {
        const mo = await motsOcr(page, 2);
        for (const e of expressions) rects.push(...rectsParMots(mo, e));
        notes.push(`p.${i + 1} : page scannée, OCR utilisé (à vérifier à l'œil)`);
      } catch (e) {
        notes.push(`p.${i + 1} : OCR impossible (${e.message || e})`);
      }
    } else {
      notes.push(`p.${i + 1} : page scannée ignorée (OCR désactivé)`);
    }
    if (rects.length) { zones[i] = rects; occurrences += rects.length; }
    if (natif) textesAvant[i] = mots;
    if (progression) progression(i + 1, n);
  }
  if (!occurrences) { doc.destroy?.(); return { octets: null, occurrences: 0, pages: 0, restants: [], notes }; }
  const sortie = appliquer(doc, zones);
  doc.destroy?.();
  const restants = verifierSortie(sortie, Object.fromEntries(Object.entries(zones).filter(([k]) => textesAvant[k])));
  return { octets: sortie, occurrences, pages: Object.keys(zones).length, restants, notes };
}

// pour les tests
export function _mupdf() { return mupdf; }
export function _matrice(z) { return mupdf.Matrix.scale(z, z); }
export function rendre(page, z) {
  const pix = page.toPixmap(mupdf.Matrix.scale(z, z), mupdf.ColorSpace.DeviceRGB, false, true);
  const png = pix.asPNG();
  const l = pix.getWidth();
  const h = pix.getHeight();
  pix.destroy?.();
  return { png, largeur: l, hauteur: h };
}
