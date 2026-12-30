// step_band captions and spotlight: what render.mjs accepts and the band's text state. No node_modules.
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
const slug = fs.mkdtempSync(path.join(os.tmpdir(), 'band-test-'));
fs.writeFileSync(path.join(slug, 'c.webm'), '');
test.after(() => fs.rmSync(slug, {recursive: true, force: true}));

const step = (i, a, b, pill, head, sub) => ({i, scene: 's01', t_start: a, t_end: b, pill, head, ...(sub ? {sub} : {})});
const project = (cues, effects = []) => ({
  events: {clips: {s01: {file: 'c.webm', w: 1280, h: 720, fps: 30}}},
  timeline: {scenes: [{id: 's01', in: 0, start: 0, end: 9000}]},
  captions: {cues},
  motion: {level: 'basic', effects},
});
const STEPS = [step(1, 0, 3000, 'Step 1', 'Open the form', 'Click New'), step(2, 3000, 6000, 'Step 1', 'Fill it in')];
const opts = {layout: 'step_band', burnIn: true};

test('step_band props: cue fields, default and given colours', () => {
  const p = buildProps(project(STEPS), slug, opts);
  assert.equal(p.layout, 'step_band');
  assert.deepEqual(p.band, {accent: '#FFC83D', from: '#0B1020', to: '#1B2540'});
  assert.deepEqual(p.cues[1], {start: 3000, end: 6000, pill: 'Step 1', head: 'Fill it in', sub: ''});
  const q = buildProps(project(STEPS), slug, {...opts, bandAccent: '#112233', bandFrom: '#FFFFFF', bandTo: '#eeeeee'});
  assert.deepEqual(q.band, {accent: '#112233', from: '#FFFFFF', to: '#eeeeee'});
});

test('wrong cue shape, colour or flags exit 2', () => {
  const file = path.join(slug, 'project.json');
  const lines = [{i: 1, scene: 's01', t_start: 0, t_end: 3000, lines: ['hi']}];
  const run = (cues, ...args) => {
    fs.writeFileSync(file, JSON.stringify(project(cues)));
    return spawnSync(process.execPath, [RENDER, '--project', file, '--props-only', ...args], {encoding: 'utf8'});
  };
  const band = ['--layout', 'step_band', '--burn-in'];
  for (const [cues, args, why] of [
    [lines, band, /#captions cue 1/],
    [[step(1, 0, 3000, '', 'x')], band, /#captions cue 1/],
    [[step(1, 3000, 3000, 'a', 'x')], band, /#captions cue 1/],
    [STEPS, ['--burn-in'], /#captions cue 1/],
    [STEPS, ['--layout', 'band', '--burn-in'], /#captions cue 1/],
    [STEPS, ['--layout', 'step_band'], /--burn-in/],
    [STEPS, [...band, '--band-from', 'red'], /--band-from/],
    [STEPS, [...band, '--band-accent', '#FFF'], /--band-accent/],
  ]) {
    const r = run(cues, ...args);
    assert.equal(r.status, 2, `${args} ${r.stderr}`);
    assert.match(r.stderr, why);
  }
  assert.equal(run(lines, '--burn-in').status, 0);
  assert.equal(run(STEPS, ...band).status, 0);
});

test('band text: pill animates only on a new pill text, head/sub on new text or after a gap', async () => {
  const {bandState} = await import('../src/band.mjs');
  const cues = buildProps(project([...STEPS, step(3, 7000, 9000, 'Step 1', 'Fill it in')]), slug, opts).cues;
  assert.deepEqual(bandState(cues, 3100), {pill: 'Step 1', head: 'Fill it in', sub: '', pillSince: 0, textSince: 3000});
  assert.deepEqual(bandState(cues, 6500), {pill: 'Step 1', head: '', sub: '', pillSince: 0, textSince: 0});
  assert.deepEqual(bandState(cues, 7100), {pill: 'Step 1', head: 'Fill it in', sub: '', pillSince: 0, textSince: 7000});
  assert.equal(bandState([], 100).pill, '');
});

test('text colour is the readable one for the pill and the band', async () => {
  const {readableText} = await import('../src/band.mjs');
  assert.equal(readableText(['#FFC83D']), '#0B1020');
  assert.equal(readableText(['#0B1020', '#1B2540']), '#FFFFFF');
  assert.equal(readableText(['#FFFFFF', '#F2F2F2']), '#0B1020');
});

test('spotlight: kept at basic, dropped at none, bad bbox exit 2', () => {
  const e = {scene: 's01', type: 'spotlight', t_start: 0, t_end: 2000, params: {bbox: [1, 2, 3, 4]}};
  assert.equal(buildProps(project([], [e]), slug, {}).effects.length, 1);
  assert.equal(buildProps(project([], [e]), slug, {level: 'none'}).effects.length, 0);
  for (const params of [{}, {bbox: [1, 2, 0, 4]}, {bbox: [1, 2, 3, true]}]) {
    assert.throws(() => buildProps(project([], [{...e, params}]), slug, {}), /#motion spotlight/, JSON.stringify(params));
  }
});
