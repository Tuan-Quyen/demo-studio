// Clip <-> final-timeline mapping (media-specs "Spaces and time"). Plain JS: render.mjs, the
// composition and the node tests all use it, and scripts/project.py mirrors it (check-blur), so
// change both together: tests/test_project.py RendererParityTests compares them frame by frame.

export const msToFrame = (ms, fps) => Math.round((ms * fps) / 1000);

const FIELDS = ['in', 'out', 'start', 'end', 'speed'];

// Problems of one #timeline scene's numbers and segments; [] = fine.
export function segmentProblems(scene, fps) {
  const nan = FIELDS.filter((k) => scene[k] !== undefined && scene[k] !== null && !Number.isFinite(scene[k]));
  if (nan.length) return [`${nan.join(', ')} must be a number`];
  const segs = scene.segments;
  if (segs === undefined || segs === null) return [];
  if (!Array.isArray(segs) || !segs.length) return ['segments must be a non-empty list'];
  const bad = segs.findIndex((s) => !s || !FIELDS.every((k) => Number.isFinite(s[k])));
  if (bad >= 0) return [`segment ${bad + 1} needs numbers ${FIELDS.join(', ')}`];
  const out = [];
  segs.forEach((s, i) => {
    const n = `segment ${i + 1}`;
    if (!(s.speed > 0)) out.push(`${n}: speed must be > 0`);
    else if (!(s.in >= 0 && s.out > s.in && s.end > s.start)) out.push(`${n}: needs 0 <= in < out and start < end`);
    else if (Math.abs(s.end - s.start - (s.out - s.in) / s.speed) > 1000 / fps + 1e-6) {
      out.push(`${n}: end - start differs from (out - in) / speed by more than one frame`);
    }
    if (i && s.start !== segs[i - 1].end) out.push(`${n}: start must equal the previous end`);
    if (i && s.in < segs[i - 1].out) out.push(`${n}: in is before the previous out`);
  });
  if (segs.every((s) => msToFrame(s.end, fps) <= msToFrame(s.start, fps))) out.push('segments show no output frame');
  const first = segs[0];
  const last = segs[segs.length - 1];
  if (first.start !== scene.start) out.push('first segment start must equal the scene start');
  if (last.end !== scene.end) out.push('last segment end must equal the scene end');
  if (scene.in !== first.in) out.push('scene in must equal the first segment in');
  if (scene.out !== last.out) out.push('scene out must equal the last segment out');
  if (scene.speed !== undefined && scene.speed !== null) out.push('scene speed must be omitted with segments');
  return out;
}

// Last of `len` local frames whose clip time is before outMs; later frames hold it.
const inside = (outMs, inMs, speed, len, fps) => {
  const k = Math.ceil((outMs - (msToFrame(inMs, fps) * 1000) / fps) / ((1000 / fps) * speed) - 1e-6) - 1;
  return Math.max(0, Math.min(len - 1, k));
};

// A normalized scene ({inMs, outMs, speed, start, end, segments}) as runs of output frames; `first`
// counts from the scene's first frame. Without segments: one run over start..end from `in` that holds
// its last frame from `out` on (no `out`: it plays on).
export function sceneShots(sc, fps) {
  if (!sc.segments) {
    const len = Math.max(1, msToFrame(sc.end - sc.start, fps));
    const last = Number.isFinite(sc.outMs) ? inside(sc.outMs, sc.inMs, sc.speed, len, fps) : len - 1;
    return [{first: 0, len, last, inMs: sc.inMs, speed: sc.speed}];
  }
  const f0 = msToFrame(sc.start, fps);
  return sc.segments
    .map((s) => {
      const len = msToFrame(s.end, fps) - msToFrame(s.start, fps);
      return {first: msToFrame(s.start, fps) - f0, len, last: inside(s.outMs, s.inMs, s.speed, len, fps), inMs: s.inMs, speed: s.speed};
    })
    .filter((s) => s.len > 0);
}

// Run k and its local frame j for scene frame i; frames before / after the scene hold the first / last one.
export function shotAt(shots, i) {
  let k = 0;
  while (k < shots.length - 1 && i >= shots[k + 1].first) k++;
  return {k, j: Math.max(0, Math.min(i - shots[k].first, shots[k].last))};
}

// Scene-ms time (as in #events and #blur) of the clip frame shown by local frame j of a run.
export const sceneTimeAt = (sc, shot, j, fps) =>
  (msToFrame(shot.inMs, fps) * 1000) / fps + ((j * 1000) / fps) * shot.speed - sc.offsetMs;

// Everything the composition needs for frame `local` of a scene's layer, which starts `lead` ms before
// the scene (cross-fade): the video to play (run k, its Sequence `from`, the frame to show, trim and
// rate) and `tb`, the scene time of that picture, at which blur is evaluated.
export function layerFrame(sc, local, lead, fps) {
  const fIn = sc.segments ? msToFrame(sc.start, fps) - msToFrame(sc.start - lead, fps) : msToFrame(lead, fps);
  const shots = sceneShots(sc, fps);
  const {k, j} = shotAt(shots, local - fIn);
  const shot = shots[k];
  const from = fIn + shot.first;
  return {k, from, shown: from + j, trimBefore: msToFrame(shot.inMs, fps), playbackRate: shot.speed,
    tb: sceneTimeAt(sc, shot, j, fps)};
}

export function sceneTimes(sc, fps) {
  const shots = sceneShots(sc, fps);
  const tail = shots[shots.length - 1];
  return Array.from({length: tail.first + tail.len}, (_, i) => layerFrame(sc, i, 0, fps).tb);
}
