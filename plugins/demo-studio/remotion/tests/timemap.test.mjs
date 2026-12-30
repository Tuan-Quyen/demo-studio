// Clip/scene/final time mapping shared by render.mjs and the composition. No Remotion, no node_modules.
// Run: node --test plugins/demo-studio/remotion/tests/*.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {buildProps} from '../render.mjs';

const RENDER = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'render.mjs');
const slug = fs.mkdtempSync(path.join(os.tmpdir(), 'timemap-test-'));
fs.writeFileSync(path.join(slug, 'c.webm'), '');
test.after(() => fs.rmSync(slug, {recursive: true, force: true}));

const clip = {file: 'c.webm', w: 1280, h: 720, fps: 25, offset_ms: 0};
const project = (scene, regions = [], clips = {s01: clip}) => ({
  events: {clips},
  timeline: {scenes: Array.isArray(scene) ? scene : [scene]},
  blur: {regions},
});
const seg = (a, b, start, end, speed) => ({in: a, out: b, start, end, speed});
const segmented = (segments, over = {}) => ({
  id: 's01', in: segments[0].in, out: segments.at(-1).out, start: segments[0].start,
  end: segments.at(-1).end, segments, ...over,
});
const THREE = [seg(0, 1000, 0, 1000, 1), seg(2000, 3000, 1000, 1500, 2), seg(3000, 3500, 1500, 2500, 0.5)];

test('blur times and margin stay in scene ms: speed 0.5 starts the blur when the data appears', async () => {
  const scene = {id: 's01', in: 0, out: 2000, start: 0, end: 4000, speed: 0.5};
  const region = {id: 'b1', scene: 's01', t_start: 1140, t_end: 2000, margin_ms: 150, bbox: [0, 0, 9, 9],
    keyframes: [{t: 1140, bbox: [0, 0, 9, 9]}]};
  const p = buildProps(project(scene, [region]), slug, {});
  const [b] = p.blur;
  assert.deepEqual([b.start, b.end, b.keyframes[0].t], [990, 2150, 1140]);
  // the data is on screen from scene t=1000 (final 2000): every such frame is blurred
  const {sceneTimes} = await import('../src/timemap.mjs');
  const bare = sceneTimes(p.scenes[0], p.fps).filter((t) => t >= 1000 && !(t >= b.start && t <= b.end));
  assert.deepEqual(bare, []);
});

test('segments: back to back, cuts skipped, never past a segment out', async () => {
  const {sceneTimes, sceneShots, shotAt} = await import('../src/timemap.mjs');
  const p = buildProps(project(segmented(THREE)), slug, {});
  const t = sceneTimes(p.scenes[0], p.fps);
  assert.equal(t.length, 63);
  assert.deepEqual(t.slice(24, 27), [960, 2000, 2080]);
  assert.deepEqual(t.slice(38, 40), [3000, 3020]);
  assert.ok(t.every((v) => v < 3500 && !(v >= 1000 && v < 2000)));
  const shots = sceneShots(p.scenes[0], p.fps);
  assert.deepEqual(shots.map((s) => [s.first, s.len]), [[0, 25], [25, 13], [38, 25]]);
  // held frames of a cross-fade: first / last selected frame
  assert.deepEqual([shotAt(shots, -5).j, shotAt(shots, 0).k], [0, 0]);
  assert.deepEqual([shotAt(shots, 99).k, shotAt(shots, 99).j], [2, 24]);
});

test('scenes sharing one clip file keep their own offset_ms', async () => {
  const {sceneTimes} = await import('../src/timemap.mjs');
  const clips = {s01: clip, s02: {...clip, offset_ms: 4000}};
  const p = buildProps(
    project([{id: 's01', in: 0, start: 0, end: 80}, {id: 's02', in: 4000, start: 80, end: 160}], [], clips), slug, {});
  assert.deepEqual(p.scenes.map((s) => s.src), ['c.webm', 'c.webm']);
  assert.deepEqual(sceneTimes(p.scenes[1], p.fps), [0, 40]);
});

test('bad segments: exit 2 naming #timeline and the scene', () => {
  const bad = [
    segmented(THREE, {start: 40}),
    segmented(THREE, {end: 2600}),
    segmented(THREE, {speed: 1}),
    segmented([seg(0, 1000, 0, 1000, 0)]),
    segmented([seg(0, 1000, 0, 1000, 2)]),
    segmented([seg(0, 1000, 0, 1000, 1), seg(960, 1960, 1000, 2000, 1)]),
    segmented([seg(0, 1000, 0, 1000, 1), seg(1000, 2000, 1040, 2040, 1)]),
    {id: 's01', in: 0, start: 0, end: 1000, segments: []},
    {id: 's01', in: 0, start: 0, end: 1000, segments: {}},
    {id: 's01', in: 0, start: 0, end: 1000, segments: 'fast'},
    segmented([seg(0, 10, 0, 10, 1)]),
  ];
  const file = path.join(slug, 'project.json');
  for (const scene of bad) {
    assert.throws(() => buildProps(project(scene), slug, {}), /#timeline scene s01/, JSON.stringify(scene));
    fs.writeFileSync(file, JSON.stringify(project(scene)));
    const r = spawnSync(process.execPath, [RENDER, '--project', file, '--props-only'], {encoding: 'utf8'});
    assert.equal(r.status, 2, r.stderr);
    assert.match(r.stderr, /#timeline scene s01/);
  }
});

test('F3: an unsegmented scene holds its last selected frame up to end', async () => {
  const {sceneTimes} = await import('../src/timemap.mjs');
  const p = buildProps(project({id: 's01', in: 0, out: 200, start: 0, end: 400}), slug, {});
  assert.deepEqual(sceneTimes(p.scenes[0], p.fps), [0, 40, 80, 120, 160, 160, 160, 160, 160, 160]);
});

// What the composition plays comes from layerFrame alone: every local frame of a layer, lead included.
test('F4: layerFrame plays the clip time that blur is evaluated at', async () => {
  const {layerFrame, sceneTimes, msToFrame} = await import('../src/timemap.mjs');
  const plain = {id: 's01', in: 1000, out: 2000, start: 500, end: 2500, speed: 1};
  const cut = segmented([seg(0, 1000, 580, 1580, 1), seg(2000, 3000, 1580, 2080, 2), seg(3000, 3500, 2080, 3080, 0.5)]);
  for (const scene of [plain, cut]) {
    const p = buildProps(project(scene), slug, {});
    const sc = p.scenes[0];
    const lead = 180;
    const fIn = sc.segments ? msToFrame(sc.start, p.fps) - msToFrame(sc.start - lead, p.fps) : msToFrame(lead, p.fps);
    const times = sceneTimes(sc, p.fps);
    for (let local = 0; local < fIn + times.length + 3; local++) {
      const f = layerFrame(sc, local, lead, p.fps);
      const played = ((f.trimBefore + (f.shown - f.from) * f.playbackRate) * 1000) / p.fps - sc.offsetMs;
      const want = times[Math.max(0, Math.min(times.length - 1, local - fIn))];
      assert.ok(Math.abs(played - want) < 1e-6 && Math.abs(f.tb - want) < 1e-6, `local ${local}: ${played} ${f.tb} ${want}`);
      assert.ok(f.shown >= f.from, `local ${local}`);
    }
  }
});

test('F5 and F10: duplicate scene ids and boolean numbers exit 2', () => {
  const one = {id: 's01', in: 0, start: 0, end: 80};
  assert.throws(() => buildProps(project([one, {...one, start: 80, end: 160}]), slug, {}), /duplicate scene id/);
  for (const bad of [{speed: true}, {out: true}, {in: false}]) {
    assert.throws(() => buildProps(project({...one, ...bad}), slug, {}), /#timeline scene s01/, JSON.stringify(bad));
  }
});
