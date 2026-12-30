// Normalized render props. Built by render.mjs from project.json + demo.yaml values;
// every time is ms on the FINAL timeline unless said otherwise (#blur stays in scene ms), every
// coordinate is source-frame px of the scene's clip (media-specs "Spaces and time"). The composition
// never reads project.json.

export type Box = [number, number, number, number]; // x, y, w, h
export type Point = [number, number];

export type Scene = {
  id: string;
  src: string; // path relative to the public dir (the .demo/<slug>/ folder)
  w: number;
  h: number;
  inMs: number; // clip time where the scene starts
  outMs: number | null; // from here the last frame is held; null = plays on
  speed: number;
  start: number; // final timeline
  end: number;
  offsetMs: number; // clip time of scene_start: scene ms = clip ms - offsetMs
  segments: Segment[] | null; // several speeds / cuts; null = start..end from inMs at speed
};

export type Segment = {inMs: number; outMs: number; start: number; end: number; speed: number};

export type BlurRegion = {
  id: string;
  scene: string;
  start: number; // scene ms, already widened by margin_ms
  end: number;
  bbox: Box;
  pad: number;
  mode: 'boxblur' | 'pixelate';
  strength: number;
  keyframes: {t: number; bbox: Box}[] | null; // t in scene ms
};

export type Effect = {
  scene: string | null;
  type: string;
  t_start: number;
  t_end: number;
  params: Record<string, any>;
};

export type LineCue = {start: number; end: number; pos: 'bottom' | 'top'; lines: string[]}; // overlay, band
export type StepCue = {start: number; end: number; pill: string; head: string; sub: string}; // step_band
export type Cue = LineCue | StepCue;

export type DemoProps = {
  width: number;
  height: number;
  fps: number;
  durationMs: number;
  ratio: '16x9' | '9x16' | '1x1';
  level: 'none' | 'basic' | 'cinematic';
  layout: 'overlay' | 'band' | 'step_band';
  band: {accent: string; from: string; to: string}; // step_band colours; accent also outlines a spotlight
  bg: string;
  audio: string | null;
  scenes: Scene[];
  blur: BlurRegion[];
  effects: Effect[];
  cues: Cue[]; // empty unless captions are burned in
};

// Props of the `art` composition (render.mjs --art): layers drawn bottom to top over one canvas.
// src relative to the public dir (.demo/<slug>/); place = a PNG drawn in that rect (px), else full canvas.
export type ArtLayer = {src: string; kind: 'svg' | 'png'; place?: {x: number; y: number; w: number; h: number}};

export type ArtProps = {
  width: number;
  height: number;
  bg: string; // #RRGGBB or 'transparent'
  layers: ArtLayer[];
};
