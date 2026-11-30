// Fonctions pures (sans MuPDF ni DOM) : conditions de recherche, lignes, mêmes mots, filtres de pages.
// Reprend la logique de redaction_core.py (version PC) pour avoir les mêmes résultats sur l'iPad.

export const OPERATEURS = ['contient', 'ne contient pas', 'commence par', 'ne commence pas par',
  'se termine par', 'ne se termine pas par', 'est exactement'];

const PONCTUATION = /^[.,;:!?()[\]{}«»"'’\s ]+|[.,;:!?()[\]{}«»"'’\s ]+$/g;

/** Forme comparable d'un mot : minuscules, sans ponctuation autour (« Dupont, » = « dupont »). */
export function normaliserMot(t) {
  return String(t).toLowerCase().replace(PONCTUATION, '');
}

/** Regroupe des mots [{t, r}] en lignes [{t, r}] (texte de la ligne et rectangle englobant). */
export function regrouperEnLignes(mots) {
  const tries = [...mots].sort((a, b) => ((a.r[1] + a.r[3]) / 2 - (b.r[1] + b.r[3]) / 2) || (a.r[0] - b.r[0]));
  const lignes = [];
  for (const m of tries) {
    const cy = (m.r[1] + m.r[3]) / 2;
    const h = Math.max(m.r[3] - m.r[1], 1);
    const lig = lignes.find((l) => Math.abs(l.cy - cy) < 0.6 * Math.max(h, l.h));
    if (lig) lig.mots.push(m); else lignes.push({ cy, h, mots: [m] });
  }
  return lignes.map((l) => {
    const ms = l.mots.sort((a, b) => a.r[0] - b.r[0]);
    return {
      t: ms.map((m) => m.t).join(' '),
      r: [Math.min(...ms.map((m) => m.r[0])), Math.min(...ms.map((m) => m.r[1])),
        Math.max(...ms.map((m) => m.r[2])), Math.max(...ms.map((m) => m.r[3]))],
    };
  });
}

/** Éléments testables d'une page : mots ou lignes. */
export function elementsDePage(mots, portee) {
  return portee === 'Lignes' ? regrouperEnLignes(mots) : mots;
}

function preparer(texte, portee, ignorerCasse) {
  const t = portee === 'Mots' ? texte.replace(PONCTUATION, '') : texte.split(/\s+/).filter(Boolean).join(' ');
  return ignorerCasse ? t.toLowerCase() : t;
}

export function testerCondition(texte, operateur, valeur, portee = 'Lignes', ignorerCasse = true) {
  const t = preparer(texte, portee, ignorerCasse);
  const v = ignorerCasse ? valeur.trim().toLowerCase() : valeur.trim();
  switch (operateur) {
    case 'contient': return t.includes(v);
    case 'ne contient pas': return !t.includes(v);
    case 'commence par': return t.startsWith(v);
    case 'ne commence pas par': return !t.startsWith(v);
    case 'se termine par': return t.endsWith(v);
    case 'ne se termine pas par': return !t.endsWith(v);
    case 'est exactement': return t === v;
    default: throw new Error('Opérateur inconnu : ' + operateur);
  }
}

/** regles = {conditions: [[operateur, valeur], ...], combinaison: 'ET'|'OU', portee: 'Mots'|'Lignes', ignorerCasse} */
export function correspond(texte, regles) {
  const conds = regles.conditions.filter(([, v]) => v.trim());
  if (!conds.length) return false;
  const res = conds.map(([o, v]) => testerCondition(texte, o, v, regles.portee, regles.ignorerCasse));
  return regles.combinaison === 'ET' ? res.every(Boolean) : res.some(Boolean);
}

export function decrireRegles(regles) {
  return regles.conditions.filter(([, v]) => v.trim()).map(([o, v]) => `${o} « ${v.trim()} »`)
    .join(` ${regles.combinaison} `);
}

/** Les règles contiennent-elles une négation ? (la contre-vérification n'a alors pas de sens) */
export function aNegation(regles) {
  return regles.conditions.some(([o, v]) => v.trim() && o.startsWith('ne '));
}

/** Toutes les occurrences d'un mot (mot entier, casse et ponctuation ignorées).
 *  motsParPage : {numPage: [{t, r}]}. Renvoie [{page, r, t}]. */
export function occurrencesDuMot(motsParPage, mot) {
  const cible = normaliserMot(mot);
  if (!cible) return [];
  const res = [];
  for (const [n, mots] of Object.entries(motsParPage)) {
    for (const w of mots) if (normaliserMot(w.t) === cible) res.push({ page: Number(n), r: w.r, t: w.t });
  }
  return res;
}

/** « 1-3, 5 » → Set de numéros de page (base 0). Renvoie null si le champ est vide. */
export function parserPages(texte, nbPages) {
  const s = String(texte || '').trim();
  if (!s) return null;
  const pages = new Set();
  for (const bloc of s.split(/[,;\s]+/).filter(Boolean)) {
    const m = bloc.match(/^(\d+)(?:-(\d+))?$/);
    if (!m) continue;
    const a = Number(m[1]); const b = m[2] ? Number(m[2]) : a;
    for (let p = Math.min(a, b); p <= Math.max(a, b) && p <= nbPages; p++) if (p >= 1) pages.add(p - 1);
  }
  return pages;
}
