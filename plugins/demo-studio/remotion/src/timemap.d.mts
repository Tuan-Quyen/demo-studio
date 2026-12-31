import type {Scene} from './types';

export type Shot = {first: number; len: number; last: number; inMs: number; speed: number};
export declare const msToFrame: (ms: number, fps: number) => number;
export declare function segmentProblems(scene: unknown, fps: number): string[];
export declare function sceneShots(sc: Scene, fps: number): Shot[];
export declare function shotAt(shots: Shot[], i: number): {k: number; j: number};
export declare const sceneTimeAt: (sc: Scene, shot: Shot, j: number, fps: number) => number;
export type LayerFrame = {k: number; from: number; shown: number; trimBefore: number; playbackRate: number; tb: number};
export declare function layerFrame(sc: Scene, local: number, lead: number, fps: number): LayerFrame;
export declare function sceneTimes(sc: Scene, fps: number): number[];
