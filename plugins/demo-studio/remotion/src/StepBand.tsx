import React from 'react';
import {bandState, readableText} from './band.mjs';
import {bandHeight, safe, unit} from './layout';
import type {DemoProps, StepCue} from './types';

const FONT = "'Inter', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif";

const enter = (t: number, since: number, u: number): React.CSSProperties => {
  const k = Math.min(1, Math.max(0, (t - since) / 300));
  return {opacity: k, transform: `translateY(${(1 - k) * 14 * u}px)`};
};

// The step band under the picture: progress bar for the whole video, pill, head and sub.
// 16:9: pill left of one-line head and sub. 9:16 / 1:1: stacked, text may wrap; the 1:1 band is
// shallow, so its type is smaller to hold two-line head and sub.
export const StepBand: React.FC<{t: number; p: DemoProps}> = ({t, p}) => {
  const u = unit(p);
  const h = bandHeight(p);
  const row = p.ratio === '16x9';
  const z = p.ratio === '1x1'
    ? {pill: 24, pad: 5, head: 36, sub: 25, gap: 8}
    : {pill: 28, pad: 10, head: 46, sub: 31, gap: row ? 36 : 20};
  const s = bandState(p.cues as StepCue[], t);
  const color = readableText([p.band.from, p.band.to]);
  const line: React.CSSProperties = row ? {whiteSpace: 'nowrap'} : {overflowWrap: 'anywhere'};
  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        top: p.height - h,
        width: p.width,
        height: h,
        overflow: 'hidden',
        background: `linear-gradient(90deg, ${p.band.from}, ${p.band.to})`,
        display: 'flex',
        flexDirection: row ? 'row' : 'column',
        alignItems: row ? 'center' : 'flex-start',
        justifyContent: row ? 'flex-start' : 'center',
        gap: z.gap * u,
        padding: `${6 * u}px ${row ? 48 * u : safe(p).side * p.width}px 0`,
        boxSizing: 'border-box',
        fontFamily: FONT,
        color,
      }}
    >
      <div
        style={{
          position: 'absolute',
          left: 0,
          top: 0,
          height: 6 * u,
          width: p.width * Math.min(1, t / Math.max(1, p.durationMs - 1000 / p.fps)),
          background: p.band.accent,
        }}
      />
      {s.pill ? (
        <div
          style={{
            ...enter(t, s.pillSince, u),
            flexShrink: 0,
            background: p.band.accent,
            color: readableText([p.band.accent]),
            borderRadius: 999,
            padding: `${z.pad * u}px ${24 * u}px`,
            fontSize: z.pill * u,
            fontWeight: 700,
            whiteSpace: 'nowrap',
          }}
        >
          {s.pill}
        </div>
      ) : null}
      <div style={{...enter(t, s.textSince, u), minWidth: 0}}>
        <div style={{...line, fontSize: z.head * u, fontWeight: 700, lineHeight: 1.2}}>{s.head}</div>
        {s.sub ? <div style={{...line, fontSize: z.sub * u, lineHeight: 1.35, opacity: 0.85}}>{s.sub}</div> : null}
      </div>
    </div>
  );
};
