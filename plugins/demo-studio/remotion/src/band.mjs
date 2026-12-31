// step_band captions (layout `step_band`): cue shapes, colours and what the band shows at a time.
// Plain JS: render.mjs, the composition and the node tests use it.
export const BAND_DEFAULTS = {accent: '#FFC83D', from: '#0B1020', to: '#1B2540'};
const DARK = '#0B1020';
const LIGHT = '#FFFFFF';

export const isHex = (v) => /^#[0-9a-fA-F]{6}$/.test(v);

const luminance = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

// Dark or white, whichever reads better on the worst of the background colours.
export const readableText = (backgrounds) => {
  const worst = (fg) => Math.min(...backgrounds.map((bg) => contrast(fg, bg)));
  return worst(DARK) >= worst(LIGHT) ? DARK : LIGHT;
};

// Why a #captions cue does not fit the layout; null = it does.
export function cueProblem(c, layout) {
  const text = (v) => typeof v === 'string' && v.trim() !== '';
  if (!c || !Number.isFinite(c.t_start) || !Number.isFinite(c.t_end) || !(c.t_end > c.t_start)) {
    return 'needs numbers t_start < t_end';
  }
  if (layout === 'step_band') {
    if (!text(c.pill) || !text(c.head) || c.lines !== undefined) return 'step_band needs pill and head (sub optional), no lines';
    return c.sub === undefined || c.sub === null || typeof c.sub === 'string' ? null : 'sub must be text';
  }
  return Array.isArray(c.lines) && c.lines.length ? null : `layout ${layout} needs lines`;
}

// Band content at time t; cues are normalized ({start, end, pill, head, sub}) and in time order.
// `pillSince` / `textSince` = when that text last changed (the entry animation runs from there). The
// pill stays through a gap when the next cue keeps it; head and sub leave with their cue.
export function bandState(cues, t) {
  const empty = {pill: '', head: '', sub: '', pillSince: 0, textSince: 0};
  let i = -1;
  while (i + 1 < cues.length && cues[i + 1].start <= t) i++;
  if (i < 0) return empty;
  const cur = cues[i];
  const live = t < cur.end;
  if (!live && cues[i + 1]?.pill !== cur.pill) return empty;
  let p = i;
  while (p > 0 && cues[p - 1].pill === cur.pill) p--;
  let k = i;
  while (k > 0 && cues[k - 1].head === cur.head && cues[k - 1].sub === cur.sub && cues[k - 1].end >= cues[k].start) k--;
  return live
    ? {pill: cur.pill, head: cur.head, sub: cur.sub, pillSince: cues[p].start, textSince: cues[k].start}
    : {...empty, pill: cur.pill, pillSince: cues[p].start};
}
