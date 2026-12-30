import type {StepCue} from './types';

export declare const BAND_DEFAULTS: {accent: string; from: string; to: string};
export declare const isHex: (v: string) => boolean;
export declare const readableText: (backgrounds: string[]) => string;
export declare function cueProblem(c: unknown, layout: string): string | null;
export declare function bandState(cues: StepCue[], t: number): {pill: string; head: string; sub: string; pillSince: number; textSince: number};
