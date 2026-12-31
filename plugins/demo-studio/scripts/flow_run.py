#!/usr/bin/env python3
"""Run a declarative flow.json on Android: no model in the loop (stdlib only, Python 3.9+).

    flow_run.py FLOW check                       static check, no device
    flow_run.py FLOW preflight                   device, app, files, first screen
    flow_run.py FLOW run [--fast] [--from STEP] [--to STEP] [--rehearse-danger id,id] [--device ID]
    flow_run.py FLOW run --record [--approved id,id] [--repeat id,id] [...]

A run without --record is a rehearsal: it stops before the first consequential step (danger not
none). Performed consequential ids are kept in run/performed.json; doing one again needs --repeat.
A failed or interrupted run keeps the last complete result (events.json, sensitive.json, transition
sheets); what a failed record did finish waits in run/partial.json for --from.

FLOW is .demo/<slug>/flow.json. Outputs: <slug>/run/ (steps.jsonl, NN-<id>.png, sheet.png,
sensitive.json, summary.json, performed.json, events.json, partial.json, transitions-NN.png, fail.txt + fail.png) and, with
--record, <slug>/media/take-N.raw.mp4. Field table: platform-automation/references/flow.md.
Exit codes: 0 ok, 2 bad flow / usage, 10 step failure, 20 environment / preflight. On 10/20 one JSON
line goes to stderr: {"error_class","scene","step","detail","screenshot"}.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import statistics
import struct
import subprocess
import sys
import time
import unicodedata
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mobile_driver as md  # noqa: E402

ACTIONS = ("tap", "type", "key", "scroll_to", "scroll", "wait", "hold")
DANGERS = ("send", "pay", "delete", "post", "none")
TOP_KEYS = {"app", "activity", "strings", "preflight", "start", "steps", "take_max_s", "public", "scan"}
STEP_KEYS = {"id", "scene", "do", "target", "scroll", "in", "text", "chunk", "key", "times", "way",
             "part", "expect", "gone", "window", "window_gone", "measure", "sensitive", "empty",
             "empty_ok", "hold_ms", "no_touch_ms", "timeout_ms", "danger", "why", "public"}
SEL_KEYS = {"l10n", "args", "text", "id", "cls", "xy", "index", "match"}
MATCHES = ("auto", "exact", "line", "prefix", "contains")
# whole words. A safety net, not proof: the author and the user's review of the step list are the control.
DANGER_WORDS = ("send", "pay", "buy", "order", "checkout", "delete", "remove", "post", "publish",
                "submit", "confirm", "purchase", "subscribe", "unsubscribe", "transfer", "erase",
                "withdraw", "donate", "refund", "gửi", "thanh toán", "đặt", "xóa", "xoá", "đăng",
                "xác nhận", "chuyển tiền", "chuyển khoản", "mua", "nạp", "rút", "hủy", "huỷ")
# keys that submit a form or activate the focused button (names and numeric key codes)
SUBMIT_KEYS = {"KEYCODE_ENTER", "KEYCODE_NUMPAD_ENTER", "KEYCODE_DPAD_CENTER", "KEYCODE_SEARCH",
               "KEYCODE_SPACE"}
SUBMIT_CODES = {66, 160, 23, 84, 62}
# the second part is case sensitive: chatNoConversations, noBookings, tour_no_reviews (not commonNo, NotFound)
EMPTY_KEY = re.compile(r"(?i:empty|no_?result|no_?data)|(?:^no|[a-z0-9]No)(?=[A-Z])|(?:^|_)no_")
SENSITIVE_RE = (
    ("email", r"[\w.+-]+@[\w-]+\.[\w.]*\w"),
    ("amount", r"\d{1,3}(?:[.,]\d{3})+\s?(?:đ|₫|VND)|(?:₫|\$|€|£)\s?\d[\d.,]*"),
    ("phone", r"(?<![\w.,])(?:\+\d{1,3}[ .-]?|0)\d(?:[ .-]?\d){7,11}(?![\w])"),
    ("code", r"\b[A-Z]{2,4}-?\d{4,}\b"),
)
HOLD_MS = 600          # still moment the editor can stretch; never a voice-over pause
TAKE_MAX_S = 120       # start a new take at the next scene boundary after this
TAKE_LIMIT_S = 175     # screenrecord stops by itself at 180 s
FULL_SCREEN = 0.6      # a node this large is a container, not the thing being tapped
CFR_FPS = 30
DEFAULT_SHIFT = 0.5    # clip time - (time since recorder start() returned), when unmeasured
WINDOW_S = 30          # longest stretch after one action that goes into the transition sheets
CACHE_S = 5.0          # re-dump an unchanged picture after this long
WATCH_S = 1.5          # read the list this often while a step's screen keeps moving
MOVED_PX = 12          # channel difference that counts as a changed pixel
STILL_FRACTION = 0.0015
# "is it still in the picture": tiles of an item's box, compared with the picture where it was last listed
TILE_TEXTURE = 6.0     # grey levels (rms, edges removed): a tile with something to recognise
TILE_BLANK = 1.0       # below this a tile shows nothing now
SAME_CORR = 0.9        # |correlation|: the same content, also dimmed or inverted (measured: 0.99+, others < 0.55)
SCREEN_KEPT = 0.3      # share of the screen's tiles that still match while it is the same screen
# a focused share sheet or app chooser: any tap in it can post or send
CHOOSER = re.compile(r"mCurrentFocus=.*(?:Chooser|Resolver)")


class Usage(Exception):
    pass


# ---------------------------------------------------------------------------
# selectors and static check
# ---------------------------------------------------------------------------
def to_regex(value, args):
    """ARB value -> regex. {name} takes args[name], anything else in braces is a wildcard."""
    out, i = "", 0
    while i < len(value):
        if value[i] == "{":
            depth, j = 1, i + 1
            while j < len(value) and depth:
                depth += {"{": 1, "}": -1}.get(value[j], 0)
                j += 1
            name = value[i + 1:j - 1].split(",")[0].strip()
            out += re.escape(str(args[name])) if name in args else ".+?"
            i = j
        else:
            out += re.escape(value[i])
            i += 1
    return out


def fold(value):
    """Case, diacritics and compatibility forms (NBSP) removed."""
    s = unicodedata.normalize("NFKD", str(value)).casefold().replace("đ", "d")
    return "".join(c for c in s if not unicodedata.combining(c))


class Sel:
    def __init__(self, raw, strings):
        raw = {"text": raw} if isinstance(raw, str) else raw
        if not isinstance(raw, dict):
            raise ValueError("a selector is an object or a text")
        unknown = set(raw) - SEL_KEYS
        if unknown:
            raise ValueError("unknown selector key %s" % ", ".join(sorted(unknown)))
        self.raw, self.xy, self.id = raw, raw.get("xy"), raw.get("id")
        self.index, self.cls, self.match = raw.get("index", 0), raw.get("cls"), raw.get("match", "auto")
        if self.match not in MATCHES:
            raise ValueError("match must be one of %s" % ", ".join(MATCHES))
        if not isinstance(self.index, int) or self.index < 0:
            raise ValueError("index must be a number >= 0")
        if self.xy is not None and not _numbers(self.xy, 2):
            raise ValueError("xy must be [x, y]")
        self.rx = self.value = self.loose = None
        if "l10n" in raw:
            if raw["l10n"] not in strings:
                raise ValueError("string key not found: %s" % raw["l10n"])
            self.value = strings[raw["l10n"]]
            self.rx = to_regex(self.value, raw.get("args", {}))
            self.loose = to_regex(fold(self.value), {fold(k): fold(v) for k, v in raw.get("args", {}).items()})
        elif "text" in raw:
            self.value = str(raw["text"])
            self.rx = re.escape(self.value)
            self.loose = re.escape(fold(self.value))
        if not (self.xy or self.id or self.rx or self.cls):
            raise ValueError("empty selector")

    def __str__(self):
        return json.dumps(self.raw, ensure_ascii=False)

    def every(self, els):
        """For private items: every node containing the text, whatever case or diacritics."""
        els = [e for e in els if (not self.id or self.id in (e.short_id, e.id))
               and (not self.cls or e.cls == self.cls)]
        if not self.rx:
            return els
        rx = re.compile(self.loose, re.S)
        return [e for e in els if rx.search(fold(e.label)) or rx.search(fold(e.text))]

    def hits(self, els):
        """(matching elements, tier that matched or None)."""
        els = [e for e in els if (not self.id or self.id in (e.short_id, e.id))
               and (not self.cls or e.cls == self.cls)]
        if not self.rx:
            return els, "id" if els else None
        tiers = {"exact": r"^(?:%s)$", "line": r"(?m)^(?:%s)$", "prefix": r"^(?:%s)(?!\w)", "contains": "%s"}
        for tier in (["exact", "line", "prefix"] if self.match == "auto" else [self.match]):
            rx = re.compile(tiers[tier] % self.rx, re.S if tier == "contains" else 0)
            found = [e for e in els if rx.search(e.label) or rx.search(e.text)]
            if found:
                return found, tier
        return [], None

    def at(self, els):
        """The match `index` picks, or None."""
        found = self.hits(els)[0]
        return found[self.index] if len(found) > self.index else None


def _numbers(v, n):
    return isinstance(v, list) and len(v) == n and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)


def _many(step, key):
    v = step.get(key)
    return [] if v is None else v if isinstance(v, list) else [v]


def _words(s):
    """'checkoutButton' / 'btn_delete' -> words separated by spaces."""
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", unicodedata.normalize("NFKC", str(s)))
    return re.sub(r"[_\-./:]+", " ", s)


_PHRASES = [tuple(unicodedata.normalize("NFKC", w).casefold().split()) for w in DANGER_WORDS]


def danger_word(*values):
    """The first danger word in any value. A value with no Vietnamese diacritics at all also matches the
    plain form of a word ("Dat hang"); accented text matches accented words only ("Đạt" is not "đặt")."""
    for v in values:
        if not v:
            continue
        found = re.findall(r"\w+", _words(v))
        plain = fold(v) == unicodedata.normalize("NFKC", str(v)).casefold()
        low = [t.casefold() for t in found]
        for phrase in _PHRASES:
            for i in range(len(low) - len(phrase) + 1):
                if all(h == w or plain and h == fold(w) for h, w in zip(low[i:], phrase)):
                    return " ".join(found[i:i + len(phrase)])
    return None


def consequential(step):
    return step.get("danger") not in (None, "none")


def row_swipe(step):
    """True when the step swipes sideways inside a row (`in`): itself or to find its target."""
    do, target = step.get("do"), step.get("target")
    if "in" not in step or do not in ("scroll", "tap", "scroll_to"):
        return False
    if do != "scroll" and isinstance(target, dict) and "xy" in target:
        return False  # a fixed point is not looked up
    return step.get("way" if do == "scroll" else "scroll") in ("left", "right")


def _ids(value):
    return {x.strip() for x in (value or "").split(",") if x.strip()}


def submits(name):
    """True for a `key` value that can submit a form."""
    code = md._ANDROID_KEYS.get(str(name).lower(), str(name))
    return code in SUBMIT_KEYS or (code.isdigit() and int(code) in SUBMIT_CODES)


def load_strings(base, paths):
    strings, bad = {}, []
    for p in paths:
        try:
            with open(os.path.join(base, p), encoding="utf-8-sig") as fh:
                data = json.load(fh)
            strings.update({k: v for k, v in data.items() if isinstance(v, str) and not k.startswith("@")})
        except (OSError, ValueError, AttributeError, TypeError) as e:
            bad.append("strings %s: cannot read (%s)" % (p, type(e).__name__))
    return strings, bad


def check_flow(flow, base):
    """(problems, strings). Never quotes a typed value."""
    if not isinstance(flow, dict):
        return ["the flow must be a JSON object"], {}
    bad = []
    for k in sorted(set(flow) - TOP_KEYS):
        bad.append("unknown key %r (copy, captions and styling belong to storyboard/narration/#motion)" % k)
    if not re.fullmatch(r"[A-Za-z0-9_.]+", str(flow.get("app", ""))):
        bad.append("app: package id missing or invalid")
    paths, pre = flow.get("strings") or [], flow.get("preflight") or {}
    if not isinstance(paths, list) or not isinstance(pre, dict):
        return bad + ["strings must be a list of paths and preflight an object"], {}
    strings, errs = load_strings(base, paths)
    bad += errs
    limit = flow.get("take_max_s", TAKE_MAX_S)
    if not isinstance(limit, (int, float)) or not 0 < limit <= 170:
        bad.append("take_max_s must be between 0 and 170")
    if not isinstance(flow.get("scan", False), bool):
        bad.append("scan must be true or false")

    def sel(where, raw):
        try:
            return Sel(raw, strings)
        except (ValueError, TypeError) as e:
            bad.append("%s: %s" % (where, e))
            return None

    def located(where, raw, index=True):
        """A selector looked up on screen, where a point means nothing. index=False: every match counts."""
        found = sel(where, raw)
        if found and found.xy is not None:
            bad.append("%s: xy is only a tap target" % where)
        if found and found.index and not index:
            bad.append("%s: index would be ignored here, every match counts" % where)
        return found

    def public(where, holder):
        items = _many(holder, "public")
        for item in items:
            if not isinstance(item, dict) or set(item) != {"target", "why"} or not str(item.get("why", "")).strip():
                bad.append("%s: public is a list of {target, why}" % where)
                continue
            found = (None if isinstance(item["target"], list)
                     else located("%s.public" % where, item["target"], False))
            if isinstance(item["target"], list) or found and not (found.rx or found.id or found.cls):
                bad.append("%s.public: the target is a selector with text, l10n, id or cls" % where)
            elif found and found.value and any(
                    re.search(rx, found.value) for kind, rx in SENSITIVE_RE if kind in ("email", "phone")):
                bad.append("%s.public: an email or a phone number is never public" % where)

    public("flow", flow)
    for k in sorted(set(pre) - {"first", "files", "gallery_images"}):
        bad.append("preflight: unknown key %r" % k)
    if "first" in pre:
        located("preflight.first", pre["first"])
    steps, start = flow.get("steps"), flow.get("start") or []
    if not isinstance(steps, list) or not steps or not isinstance(start, list):
        return bad + ["steps must be a non-empty list (start: a list)"], strings
    ids, scenes = set(), []
    for on_camera, s in [(False, s) for s in start] + [(True, s) for s in steps]:
        if not isinstance(s, dict):
            bad.append("every step must be an object")
            continue
        sid = s.get("id")
        if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", sid) or sid in ids:
            bad.append("%s: id missing, repeated, or not letters/digits/-/_" % sid)
        ids.add(str(sid))
        for k in sorted(set(s) - STEP_KEYS):
            if k == "approved":
                bad.append("%s: approved is not a flow field; approval comes from the user via --approved" % sid)
            else:
                bad.append("%s: unknown key %r (copy, captions and styling belong to "
                           "storyboard/narration/#motion)" % (sid, k))
        do = s.get("do")
        if do not in ACTIONS:
            bad.append("%s: do must be one of %s" % (sid, ", ".join(ACTIONS)))
        scene = s.get("scene")
        if not on_camera:
            if scene is not None:
                bad.append("%s: start steps are off camera and take no scene" % sid)
        elif not isinstance(scene, str) or not re.fullmatch(r"s\d\d", scene):
            bad.append("%s: scene (sNN) is required" % sid)
        elif not scenes or scene != scenes[-1]:
            if scenes and scene < scenes[-1]:
                bad.append("%s: scenes must be contiguous and in order (%s after %s)" % (sid, scene, scenes[-1]))
            scenes.append(scene)
        if do in ("tap", "scroll_to") and "target" not in s:
            bad.append("%s: target missing" % sid)
        if do == "type":
            text = s.get("text")
            try:
                if not isinstance(text, str) or not text:
                    raise md.StepError("text missing")
                if "\n" in text or "\r" in text:
                    raise md.StepError("text has a newline, which submits the field: use a key step "
                                       "with its danger declared")
                md.escape_input_text(text)
            except md.StepError as e:
                bad.append("%s: %s" % (sid, e))
        if do == "key":
            name = str(s.get("key", ""))
            if not isinstance(s.get("key"), str) or not re.fullmatch(r"KEYCODE_[A-Z0-9_]+|\d+", md._ANDROID_KEYS.get(name.lower(), name)):
                bad.append("%s: key must be %s or KEYCODE_*" % (sid, ", ".join(md._ANDROID_KEYS)))
        for k, low in (("times", 1), ("chunk", 1)):
            if k in s and (not isinstance(s[k], int) or s[k] < low):
                bad.append("%s: %s must be a whole number >= %d" % (sid, k, low))
        for k in ("hold_ms", "no_touch_ms", "timeout_ms"):
            if k in s and (not isinstance(s[k], (int, float)) or s[k] < 0):
                bad.append("%s: %s must be a number >= 0" % (sid, k))
        if consequential(s) and isinstance(s.get("times"), int) and s["times"] > 1:
            bad.append("%s: times > 1 with danger repeats it on one approval: one step per input" % sid)
        if "part" in s and not (isinstance(s["part"], (int, float)) and 0 < s["part"] <= 0.6):
            bad.append("%s: part must be in 0..0.6" % sid)
        if s.get("way", "down") not in ("down", "up", "left", "right"):
            bad.append("%s: way must be down, up, left or right" % sid)
        if s.get("scroll", "down") not in ("down", "up", "left", "right", "none"):
            bad.append("%s: scroll must be down, up, left, right or none" % sid)
        target = sel("%s.target" % sid, s["target"]) if "target" in s else None
        if target and target.xy is not None and target.index:
            bad.append("%s.target: index would be ignored with xy" % sid)
        if "in" in s:
            row = sel("%s.in" % sid, s["in"])
            if row and (row.xy or not (row.rx or row.id or row.cls)):
                bad.append("%s.in: a row selector needs text, l10n, id or cls, not xy" % sid)
        for k in ("expect", "gone", "empty"):
            for raw in _many(s, k):
                located("%s.%s" % (sid, k), raw, k == "expect")
        measure = s.get("measure") or {}
        if not isinstance(measure, dict):
            bad.append("%s: measure is {name: selector or [x,y,w,h]}" % sid)
            measure = {}
        for name, raw in measure.items():
            if isinstance(raw, list):
                if not _numbers(raw, 4):
                    bad.append("%s.measure.%s: a box is [x,y,w,h]" % (sid, name))
            else:
                located("%s.measure.%s" % (sid, name), raw)
        public(sid, s)
        for item in _many(s, "sensitive"):
            if not isinstance(item, dict) or set(item) - {"part"} != {"label", "target"} or not item.get("label"):
                bad.append("%s: sensitive is a list of {label, target, part?}" % sid)
                continue
            part = item.get("part")
            if part is not None and (isinstance(item["target"], list) or not _numbers(part, 4) or not (
                    part[0] >= 0 and part[1] >= 0 and part[2] > 0 and part[3] > 0
                    and part[0] + part[2] <= 1 and part[1] + part[3] <= 1)):
                bad.append("%s.sensitive: part is [x,y,w,h] as fractions (0..1) of a selector's element" % sid)
            if isinstance(item["target"], list):
                if not _numbers(item["target"], 4):
                    bad.append("%s.sensitive: a box is [x,y,w,h]" % sid)
            else:
                found = located("%s.sensitive" % sid, item["target"], False)
                if found and not (found.rx or found.id or found.cls):
                    bad.append("%s.sensitive: a selector needs text, l10n, id or cls (or give a box)" % sid)
        danger = s.get("danger")
        if danger is not None and danger not in DANGERS:
            bad.append("%s: danger must be one of %s" % (sid, ", ".join(DANGERS)))
        if danger == "none" and not str(s.get("why", "")).strip():
            bad.append("%s: danger none needs a why" % sid)
        if danger is None:
            word = None
            if do == "tap" and target:
                raw = s["target"]
                word = danger_word(target.value, raw.get("l10n") if isinstance(raw, dict) else None, target.id)
                word = word and "target says %r" % word
            elif do == "key" and submits(s.get("key", "")):
                word = "key %s can submit a form" % s["key"]
            if not word and row_swipe(s):
                word = "a horizontal swipe on a list row can delete or archive it"
            if word:
                bad.append("%s: %s: declare danger (%s; none needs a why)" % (sid, word, "|".join(DANGERS)))
    return bad, strings


# ---------------------------------------------------------------------------
# picture: stillness, PNG, labels
# ---------------------------------------------------------------------------
def sample(raw, top):
    """Every 6th pixel of every 6th row below the `top` strip of a raw `screencap`, as (R, G, B) bytes."""
    w, h = struct.unpack_from("<II", raw)
    data = memoryview(raw)[len(raw) - w * h * 4:]  # header is 12 or 16 bytes
    rows = [bytes(data[y * w * 4:(y + 1) * w * 4]) for y in range(top, h, 6)]
    return tuple(b"".join(r[c::24] for r in rows) for c in range(3))


def moved(a, b):
    """Fraction of sampled pixels where any channel differs by more than MOVED_PX."""
    if a == b:
        return 0.0
    if len(a[0]) != len(b[0]):
        return 1.0
    n = sum(1 for r, s, g, h, x, y in zip(a[0], b[0], a[1], b[1], a[2], b[2])
            if abs(r - s) > MOVED_PX or abs(g - h) > MOVED_PX or abs(x - y) > MOVED_PX)
    return n / max(1, len(a[0]))


def _residual(rows):
    """(values, rms) of a tile of grey rows minus its row and column means: a card edge or a divider
    (purely horizontal or vertical) vanishes, glyphs and pictures stay."""
    n = len(rows[0])
    rm = [sum(r) / n for r in rows]
    cm = [sum(c) / len(rows) for c in zip(*rows)]
    mean = sum(rm) / len(rm)
    values = [v - a - b + mean for r, a in zip(rows, rm) for v, b in zip(r, cm)]
    return values, (sum(v * v for v in values) / len(values)) ** 0.5


def _tiles(ref, cur, box):
    """(correlation or None if the tile is blank now) for every textured tile of `ref` inside `box`.
    Green channel of two raw `screencap`s of one size."""
    w = struct.unpack_from("<I", ref)[0]
    size = max(16, w // 15)
    step = max(1, size // 24)
    x, y, bw, bh = box
    offs = [len(raw) - w * struct.unpack_from("<I", raw, 4)[0] * 4 for raw in (ref, cur)]
    nx, ny = max(1, round(bw / size)), max(1, round(bh / size))
    for j in range(ny):
        for i in range(nx):
            x0, x1 = x + bw * i // nx, x + bw * (i + 1) // nx
            y0, y1 = y + bh * j // ny, y + bh * (j + 1) // ny
            a, b = ([bytes(raw[off + (r * w + x0) * 4 + 1:off + (r * w + x1) * 4:4 * step])
                     for r in range(y0, y1, step)] for raw, off in zip((ref, cur), offs))
            va, sa = _residual(a)
            if sa < TILE_TEXTURE:
                continue
            vb, sb = _residual(b)
            yield None if sb < TILE_BLANK else abs(sum(p * q for p, q in zip(va, vb))) / (sa * sb * len(va))


SEEN, KEPT, GONE = 2, 1, 0


SEEN, KEPT, GONE = 2, 1, 0


def recognised(ref, cur, box):
    """Is some textured tile of `box` in `ref` still to be seen in `cur`?"""
    return ref[:8] == cur[:8] and any(r is not None and r >= SAME_CORR for r in _tiles(ref, cur, box))


def still_there(ref, cur, box):
    """Is what `box` showed in `ref` still in `cur`? SEEN (a tile still matches, also under a scrim or
    with inverted colours), KEPT (nothing to decide by, and it is still the same screen), GONE."""
    if ref == cur:
        return SEEN
    if ref[:8] != cur[:8]:
        return GONE
    textured = changed = 0
    for r in _tiles(ref, cur, box):
        if r is not None and r >= SAME_CORR:
            return SEEN
        textured += 1
        changed += r is not None
    if textured and changed * 2 >= textured:
        return GONE
    w, h = struct.unpack_from("<II", ref)
    screen = list(_tiles(ref, cur, [0, h // 40, w, h - h // 40]))
    if screen:
        same = sum(1 for r in screen if r is not None and r >= SAME_CORR)
        return KEPT if same >= SCREEN_KEPT * len(screen) else GONE
    return KEPT if moved(sample(ref, h // 40), sample(cur, h // 40)) <= 0.6 else GONE


def new_picture(a, b, cw, ch):
    """Do two rgb24 cells of cw x ch differ by more than a blinking cursor? A change inside one
    caret-sized box is not a new picture; a line of text is wider."""
    if a == b:
        return False
    max_w, max_h = max(3, cw // 60), ch // 16
    x0, y0, x1, y1, row = cw, ch, -1, -1, cw * 3
    for y in range(ch):
        ra, rb = a[y * row:(y + 1) * row], b[y * row:(y + 1) * row]
        if ra == rb:
            continue
        xs = [i // 3 for i, (p, q) in enumerate(zip(ra, rb)) if abs(p - q) > 24]
        if not xs:
            continue
        x0, x1, y0, y1 = min(x0, xs[0]), max(x1, xs[-1]), min(y0, y), y
        if x1 - x0 >= max_w or y1 - y0 >= max_h:
            return True
    return False


def cell_label(name, at, cw):
    """"<step> +1.2s" that fits a sheet cell: the step id is cut, never the time."""
    time_ = " %+.1fs" % at
    return name[:max(0, cw // 12 - len(time_))] + time_


def _holds(a, b):
    """Is box `b` wholly inside box `a`?"""
    return a[0] <= b[0] and a[1] <= b[1] and b[0] + b[2] <= a[0] + a[2] and b[1] + b[3] <= a[1] + a[3]


def check_markers(markers):
    """Every marker lies inside its scene and each track goes forward in time, else EnvError."""
    end = {m["scene"]: m["t"] for m in markers if m["type"] == "scene_end"}
    last = {}
    for m in markers:
        key = (m["scene"], m["type"], m["label"])
        if not (0 <= m["t"] <= end.get(m["scene"], -1) and m["t"] >= last.get(key, 0)):
            raise md.EnvError("a %s marker of scene %s has a wrong time (%d ms, scene ends at %s): a runner "
                              "bug; this run's events are not written"
                              % (m["type"], m["scene"], m["t"], end.get(m["scene"])))
        last[key] = m["t"]


def write_png(path, w, h, rgb):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    rows = b"".join(b"\x00" + bytes(rgb[y * w * 3:(y + 1) * w * 3]) for y in range(h))
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


# 3x5 glyphs, one octal digit per row
_FONT = dict(zip("abcdefghijklmnopqrstuvwxyz0123456789-_.:+ ", (
    "25755 65656 34443 65556 74647 74644 34553 55755 72227 11152 55655 44447 57755 "
    "65555 25552 65644 25563 65655 34216 72222 55557 55552 55775 55255 55222 71247 "
    "75557 26227 61247 61216 55711 74616 34657 71222 25252 75716 00700 00007 00002 02020 02720 00000").split()))
BAR = 21


def draw_text(img, width, right, x, y, text, scale=3):
    """Draw `text` at (x, y) into an RGB buffer `width` wide, cut at column `right`."""
    for ch in text.lower():
        rows = _FONT.get(ch, _FONT["-"])
        if x + 3 * scale > right:
            return
        for row, bits in enumerate(rows):
            for col in range(3):
                if int(bits, 8) & (4 >> col):
                    for dy in range(scale):
                        at = ((y + row * scale + dy) * width + x + col * scale) * 3
                        img[at:at + scale * 3] = b"\xff" * (scale * 3)
        x += 4 * scale


def sheet_layout(frame_w, frame_h):
    cw = 270
    ch = max(2, int(round(cw * frame_h / frame_w / 2)) * 2)
    if ch > 900:
        ch = 900
        cw = max(2, int(round(ch * frame_w / frame_h / 2)) * 2)
    cols, rows = max(1, 1800 // (cw + 6)), max(1, 1900 // (ch + BAR + 6))
    return cw, ch, cols, rows


def write_sheet(path, cells, cw, ch, cols):
    """cells: [(label, rgb bytes of cw x ch)]."""
    rows = -(-len(cells) // cols)
    cols = min(cols, len(cells))
    w, h = cols * (cw + 6), rows * (ch + BAR + 6)
    img = bytearray(b"\x40" * (w * h * 3))
    for i, (label, rgb) in enumerate(cells):
        x, y = (i % cols) * (cw + 6), (i // cols) * (ch + BAR + 6)
        draw_text(img, w, x + cw, x + 3, y + 3, label)
        for row in range(ch):
            at = ((y + BAR + row) * w + x) * 3
            img[at:at + cw * 3] = rgb[row * cw * 3:(row + 1) * cw * 3]
    write_png(path, w, h, img)


# ---------------------------------------------------------------------------
# ffmpeg and recorder
# ---------------------------------------------------------------------------
def _run(cmd, **kw):
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=900, **kw)


def find_ffmpeg(flow_dir):
    """ffmpeg on PATH, else imageio-ffmpeg of this or the toolkit interpreter (.demo/.venv)."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    venv = os.path.join(os.path.dirname(flow_dir), ".venv")
    for py in (sys.executable, os.path.join(venv, "bin", "python"), os.path.join(venv, "Scripts", "python.exe")):
        if not os.path.exists(py):
            continue
        try:
            res = _run([py, "-I", "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"], text=True)
        except (OSError, subprocess.TimeoutExpired):
            continue
        lines = res.stdout.strip().splitlines()
        if res.returncode == 0 and lines and os.path.exists(lines[-1]):
            return lines[-1]
    return None


class Video:
    def __init__(self, ffmpeg=None, ffprobe=None, runner=_run):
        self.ffmpeg, self.ffprobe, self.runner = ffmpeg, ffprobe, runner

    def available(self):
        return bool(self.ffmpeg)

    def _call(self, cmd, **kw):
        try:
            res = self.runner(cmd, **kw)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise md.EnvError("%s: %s" % (os.path.basename(cmd[0]), type(e).__name__))
        if res.returncode != 0:
            err = res.stderr if isinstance(res.stderr, str) else (res.stderr or b"").decode("utf-8", "replace")
            raise md.EnvError("%s exited %d: %s" % (os.path.basename(cmd[0]), res.returncode, err.strip()[-300:]))
        return res

    def cfr(self, src, dst, min_s=0):
        """screenrecord writes a frame only when the screen changes (variable rate) and nothing for a
        still tail: resample to CFR_FPS and hold the last frame up to min_s."""
        vf = "fps=%d" % CFR_FPS
        if min_s:
            vf += ",tpad=stop_mode=clone:stop_duration=%.2f" % min_s
        cmd = [self.ffmpeg, "-nostdin", "-y", "-v", "error", "-i", src, "-vf", vf]
        if min_s:  # never longer than the longer of the source and min_s
            cmd += ["-t", "%.2f" % max(min_s, self.probe(src)["duration_ms"] / 1000)]
        self._call(cmd + ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                          "-movflags", "+faststart", dst], text=True)

    def probe(self, path):
        if self.ffprobe:
            out = self._call([self.ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height,r_frame_rate:format=duration", "-of", "json", path],
                             text=True).stdout
            data = json.loads(out)
            st = data["streams"][0]
            num, den = st["r_frame_rate"].split("/")
            fps = float(num) / float(den or 1)
            w, h, dur = st["width"], st["height"], float(data["format"]["duration"])
        else:
            err = self._call([self.ffmpeg, "-nostdin", "-y", "-hide_banner", "-i", path, "-map", "0:v:0",
                              "-c", "copy", "-f", "null", "-"], text=True).stderr
            d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
            s = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})", err)
            r = re.search(r"Video:.*?([\d.]+) (?:fps|tbr)", err)
            if not (d and s and r):
                raise md.EnvError("cannot read the video properties of %s" % os.path.basename(path))
            dur = int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3])
            w, h, fps = int(s[1]), int(s[2]), float(r[1])
        fps = round(fps) if abs(fps - round(fps)) < 0.01 else round(fps, 3)
        return {"w": w, "h": h, "fps": fps, "duration_ms": int(round(dur * 1000))}

    def frames(self, path, start, dur, fps, width, height, pix):
        raw = self._call([self.ffmpeg, "-nostdin", "-y", "-v", "error", "-ss", "%.3f" % start, "-i", path,
                          "-t", "%.3f" % dur, "-vf", "fps=%s,scale=%d:%d" % (fps, width, height),
                          "-pix_fmt", pix, "-f", "rawvideo", "-"]).stdout
        size = width * height * (3 if pix == "rgb24" else 1)
        for i in range(0, len(raw) - size + 1, size):
            yield raw[i:i + size]


class AdbRecorder:
    REMOTE = "/sdcard/demo_studio_take.mp4"
    STOP = "pkill -INT -f '[s]creenrecord.*demo_studio_take'"  # [s]: not the shell running pkill

    def __init__(self, driver, sleep):
        self.d, self.sleep, self.proc = driver, sleep, None
        self.remote = self.REMOTE

    def start(self):
        self.d._shell("rm -f %s" % self.remote)
        cmd = ["adb"] + (["-s", self.d.device] if self.d.device else []) + [
            "shell", "screenrecord --bit-rate 16000000 --time-limit 180 %s" % self.remote]
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
        except OSError:
            raise md.EnvError("cannot start adb screenrecord")
        try:
            self.sleep(1)
        except BaseException:  # interrupted before the run knows about this take
            self.cleanup()
            raise
        if self.proc.poll() is not None:
            raise md.EnvError("screenrecord exited at start")

    def cleanup(self, keep_in=None):
        """Stop a recorder of ours left running; with `keep_in`, pull the takes it left on the device
        there first. Then remove our files; a take that could not be pulled stays."""
        if self.proc:
            self.proc.kill()
            self.proc = None
        try:
            self.d._shell(self.STOP)
        except md.EnvError:
            pass  # nothing to stop
        kept = self.rescue(keep_in) if keep_in else []
        base, n = self.REMOTE[:-len(".mp4")], 1
        while self.remote in kept:
            n += 1
            self.remote = "%s-%d.mp4" % (base, n)
        drop = [md.DUMP_PATH] if kept else [self.remote, md.DUMP_PATH]
        try:
            self.d._shell("rm -f %s" % " ".join(drop))
        except md.EnvError:
            pass

    def rescue(self, folder):
        """Returns the device takes that could not be pulled. A failed listing raises: without it
        nothing may be removed."""
        base = self.REMOTE[:-len(".mp4")]
        listed = self.d._shell("ls %s*.mp4 2>/dev/null; true" % base).split()
        if listed:
            self.sleep(0.8)  # a recorder just stopped may still be writing its file
        kept, n = [], 0
        for remote in (x for x in listed if x.startswith(base)):
            n += 1
            while os.path.exists(os.path.join(folder, "aborted-device-%d.mp4" % n)):
                n += 1
            name = "aborted-device-%d.mp4" % n
            path = os.path.join(folder, name)
            try:
                self.d._adb("pull", remote, path, timeout=120)
                if not os.path.getsize(path):
                    raise OSError("empty")
                self.d._shell("rm -f %s" % remote)
                print("an earlier take was still on the device: saved as run/%s" % name, file=sys.stderr)
            except (md.EnvError, OSError):
                kept.append(remote)
                print("WARN: an earlier take could not be pulled; it is still on the device: %s" % remote,
                      file=sys.stderr)
        return kept

    def running(self):
        return bool(self.proc) and self.proc.poll() is None

    def stop(self, dest):
        self.sleep(0.6)
        try:
            self.d._shell(self.STOP)
        except md.EnvError:
            pass  # already stopped by its time limit
        try:
            self.proc.wait(15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.proc = None
        self.sleep(0.8)  # the device finishes writing the file
        try:
            self.d._adb("pull", self.remote, dest, timeout=120)
            if not os.path.exists(dest) or not os.path.getsize(dest):
                raise md.EnvError("empty recording")
        except md.EnvError:
            print("WARN: the take is still on the device: %s (the next run pulls it)" % self.remote,
                  file=sys.stderr)
            raise
        self.d._shell("rm -f %s" % self.remote)


# ---------------------------------------------------------------------------
# sensitive items -> markers
# ---------------------------------------------------------------------------
class Sensitive:
    """Follows items over element dumps. A marker starts at the action that led to the screen and ends
    only when the item is neither listed nor in the picture any more (a sheet or a dialog takes the
    page out of the list while it stays readable); `emit(t_ms, label, bbox)` is called while a scene
    records."""

    def __init__(self, frame, clock, scan=False):
        self.frame, self.clock, self.scan = frame, clock, scan
        self.items, self.found, self.expected, self.rects, self.seen = {}, [], [], {}, set()
        self.names, self.carried, self.offscreen = {}, set(), {}
        self.emit, self.t0, self.acted, self.way, self.kinds = None, 0, 0, None, {}
        self.read = 0  # clock of the last element list
        self.public = []  # (where, why, Sel): amounts and codes on these elements are not marked

    def clamp(self, box):
        w, h = self.frame
        x1, y1 = max(0, int(box[0])), max(0, int(box[1]))
        x2, y2 = min(w, int(box[0] + box[2])), min(h, int(box[1] + box[3]))
        return [x1, y1, x2 - x1, y2 - y1] if x2 > x1 and y2 > y1 else None

    def name(self, item):
        """Marker label: the same label on another target is another track (name, name#2)."""
        key = (item["label"], json.dumps([item["target"], item.get("part")], sort_keys=True))
        if key not in self.names:
            n = sum(1 for label, _ in self.names if label == item["label"])
            self.names[key] = item["label"] + ("#%d" % (n + 1) if n else "")
        return self.names[key]

    def declare(self, step, boxes=True):
        """`boxes=False`: a step this run skips; its selectors still apply, its fixed boxes do not."""
        for item in _many(step, "sensitive"):
            if not isinstance(item["target"], list):
                name = self.name(item)
                if not any(n == name for _, _, n in self.expected):
                    self.expected.append((item, step["id"], name))
                    if not boxes:
                        self.carried.add(name)
            elif boxes:
                name = self.name(item)
                if self.clamp(item["target"]):
                    self.rects[name] = item["target"]
                    self.seen.add(name)
                else:
                    self.offscreen.setdefault(name, step["id"])

    def action(self, step, way=None):
        """A fixed box belongs to the steps that declare it: the next action of another step ends it."""
        self.acted, self.way = self.clock(), way
        mine = {self.name(i) for i in _many(step, "sensitive")}
        self.rects = {k: v for k, v in self.rects.items() if k in mine}

    def scene(self, emit, t0):
        self.emit, self.t0, self.acted, self.way, self.read = emit, t0, t0, None, t0
        for it in self.items.values():
            it["t"] = 0  # times are per scene, also for an item that is away right now
            if it["box"] and emit:
                emit(0, it["label"], it["box"])

    def _ms(self, t):
        return max(0, int(round((t - self.t0) * 1000)))

    def _visible(self, els, sels):
        """key -> (kind, label, box, value, group, text). A group is what one declared selector matches."""
        now, count = {}, {}
        for label, box in self.rects.items():
            key = ("rect", label)
            now[key] = ("expected", label, self.clamp(box), None, key, None)
        narrow = {}  # id(element) -> the declared part of it, for the automatic hits too
        for (item, _, name), sel in zip(self.expected, sels):
            for i, e in enumerate(sel.every(els)):
                label = name + (" %d" % (i + 1) if i else "")
                box = list(e.rect)
                if item.get("part"):
                    x, y, w, h = e.rect
                    px, py, pw, ph = item["part"]
                    box = [x + round(px * w), y + round(py * h), round(pw * w), round(ph * h)]
                    old = narrow.get(id(e), box)  # several parts of one element: their hull
                    x, y = min(old[0], box[0]), min(old[1], box[1])
                    narrow[id(e)] = [x, y, max(old[0] + old[2], box[0] + box[2]) - x,
                                     max(old[1] + old[3], box[1] + box[3]) - y]
                now[("sel", label)] = ("expected", label, self.clamp(box), None, ("sel", name),
                                       (e.label, e.text))
                self.seen.add(name)
        public = {id(e) for _, _, sel in self.public for e in sel.every(els)}
        for e in els if self.scan else ():
            blob = e.label if e.label == e.text else e.label + "\n" + e.text
            for kind, rx in SENSITIVE_RE:
                for m in re.finditer(rx, blob):
                    n = count[m.group(0)] = count.get(m.group(0), 0) + 1
                    key = (kind, m.group(0), n)
                    if not (kind in ("amount", "code") and id(e) in public):  # never an email or a phone
                        # a declared part never narrows an email or a phone: the whole element
                        box = narrow.get(id(e), e.rect) if kind in ("amount", "code") else e.rect
                        now[key] = (kind, None, self.clamp(box), m.group(0), key, None)
                blob = re.sub(rx, " ", blob)
        return now

    def swept(self, boxes, way):
        """The whole screen along the scroll axis, at the cross-axis range of `boxes`."""
        fw, fh = self.frame
        axis = 0 if way in ("up", "down") else 1
        a = min(b[axis] for b in boxes)
        b = max(b[axis] + b[axis + 2] for b in boxes)
        return [a, 0, b - a, fh] if axis == 0 else [0, a, fw, b - a]

    def _in_picture(self, now, shot):
        """Add to `now` the items the list lost but the picture still shows."""
        checked = {}

        def there(it):
            key = (id(it["ref"]), tuple(it["box"]), it["fixed"])
            if key not in checked:
                # a fixed box belongs to its steps: it outlives them only on something recognised
                checked[key] = (SEEN if recognised(it["ref"], shot, it["box"]) else GONE) if it["fixed"] \
                    else still_there(it["ref"], shot, it["box"])
            return checked[key]

        for key, it in list(self.items.items()):
            box = it["box"]
            if not box or it["ref"] is None:
                continue
            if key not in now:
                behind = key[0] == "behind" and any(v[2] == box for v in now.values())
                if not behind and there(it):
                    now[key] = (it["kind"], it["label"], box, None, it["group"], it["text"])
            elif now[key][2] and not _holds(now[key][2], box) and there(it) == SEEN:
                # listed somewhere else (the sheet shows it too, however it was opened) while the old
                # place still shows it
                new = ("behind", key, tuple(box))
                if new not in self.items:
                    n = sum(1 for k in self.items if k[0] == "behind" and k[1] == key)
                    self.items[new] = dict(it, label=it["label"] + " behind" + (" %d" % (n + 1) if n else ""),
                                           box=None, group=new, text=None)
                self.items[new]["ref"] = it["ref"]  # every time: an ended entry has none
                now[new] = (it["kind"], self.items[new]["label"], box, None, new, None)

    def observe(self, els, sels, step_id, shot=None):
        now = self._visible(els, sels)
        listed = set(now)
        if shot is not None:
            self._in_picture(now, shot)
        ta, t = self._ms(self.acted), self._ms(self.clock())
        prev, self.read = self._ms(self.read), self.clock()
        for key, (kind, label, box, value, group, text) in now.items():
            if not box or key in self.items:
                continue
            if label is None:
                self.kinds[kind] = self.kinds.get(kind, 0) + 1
                label = "%s %d" % (kind, self.kinds[kind])
            self.items[key] = {"label": label, "box": None, "t": 0, "group": group, "text": None,
                               "kind": kind, "ref": None, "fixed": key[0] == "rect"}
            entry = {"step": step_id, "kind": kind, "label": label, "bbox": box}
            if value:
                entry["value"] = value[:2] + "***" + value[-2:]
            self.found.append(entry)
        old, new, changed = {}, {}, set()  # per group: boxes before, boxes now, content differs
        for key, it in self.items.items():
            box, text = (now[key][2], now[key][5]) if key in now else (None, None)
            if it["box"]:
                old.setdefault(it["group"], []).append(it["box"])
            if box:
                new.setdefault(it["group"], []).append(box)
            if (it["box"], it["text"]) != (box, text if box else None):
                changed.add(it["group"])
        # after a swipe: the first list, and any later one still differing (a fling), sweeps everything
        swiping = bool(self.way) and (prev <= ta or bool(changed))
        for key, it in self.items.items():
            box, text = (now[key][2], now[key][5]) if key in now else (None, None)
            if not (it["box"] or box):
                continue
            span, start = None, 0
            if swiping:
                span = self.swept([b for b in (it["box"], box) if b], self.way)
                start = max(ta if prev <= ta else prev, it["t"])
            elif it["group"] in changed and it["group"] in old and it["group"] in new:
                # moved by itself (reordered, rows inserted while loading): cover the hull
                boxes = old[it["group"]] + new[it["group"]]
                x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
                span = [x, y, max(b[0] + b[2] for b in boxes) - x, max(b[1] + b[3] for b in boxes) - y]
                start = max(prev, it["t"])
            if self.emit:
                if span:
                    if it["box"] and start > it["t"]:
                        self.emit(start, it["label"], it["box"])
                    self.emit(start, it["label"], span)
                    end = max(t, start)
                    self.emit(end, it["label"], span)
                    it["t"] = end + 1 if box else end
                    self.emit(it["t"], it["label"], box)
                elif box != it["box"]:
                    it["t"] = max(ta if box else t, it["t"])
                    self.emit(it["t"], it["label"], box)
            it["box"], it["text"] = box, text if box else None
            if not box:
                it["ref"] = None
            elif key in listed:  # a kept item keeps the picture it was last listed in
                it["ref"] = shot

    def not_seen(self):
        return ([(name, sid) for _, sid, name in self.expected
                 if name not in self.seen and name not in self.carried] + list(self.offscreen.items()))


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------
class Run:
    def __init__(self, path, flow, strings, args, driver, recorder, video, clock, sleep):
        self.f, self.strings, self.a = flow, strings, args
        self.dir = os.path.dirname(os.path.abspath(path))
        self.out, self.media = os.path.join(self.dir, "run"), os.path.join(self.dir, "media")
        self.tmp = os.path.join(self.out, "tmp")
        self.d, self.rec, self.video = driver, recorder, video
        self.clock, self.sleep = clock, sleep
        self.steps = [(s, False) for s in flow.get("start") or []] + [(s, True) for s in flow["steps"]]
        self.ids = [s["id"] for s, _ in self.steps]
        self.typed = [s["text"] for s, _ in self.steps if s.get("do") == "type"]
        self.empty_keys = [(k, Sel({"l10n": k}, strings)) for k, v in strings.items()
                           if EMPTY_KEY.search(k) and re.search(r"\w", re.sub(r"\{.*\}", "", v))]
        # hiding is opt-in: with nothing declared and no `scan` there is nothing to search for
        self.scan = flow.get("scan") is True
        self.hiding = self.scan or any(_many(s, "sensitive") for s, _ in self.steps)
        self.time = {"dump": 0.0, "settle": 0.0, "hold": 0.0}
        self.cache = None  # (elements, picture sample, clock) since the last action
        self.raw = None    # the last screencap
        self.complete = False  # the result on disk is a complete one: a failure must not touch it
        self.stale = []        # scenes of the earlier result whose markers are wrong
        self.last = []
        self.frame_w = self.frame_h = 0
        self.step, self.step_id, self.screen_step = None, "preflight", "preflight"
        self.scene = None  # {"id", "t0", "markers", "take"} while recording
        self.done = []     # recorded scenes (+ "t1")
        self.take = None   # {"n", "zero", "path", "actions"}
        self.takes = []
        self.warnings, self.log, self.sens = [], None, None
        self.performed, self.performed_now = [], set()  # consequential steps already done (ids, time)
        self.not_rehearsed, self.unsampled, self.danger_none = [], [], []
        # app copy (from the string files) may be named in fail.txt; other screen text never is
        self.app_strings = [(k, re.compile(r"^(?:%s)$" % to_regex(v, {}))) for k, v in strings.items()
                            if len(re.findall(r"\w", re.sub(r"\{.*\}", "", v))) >= 2]

    # -- output ------------------------------------------------------------
    def mask(self, text):
        for value in self.typed:
            for v in {value, value.strip()}:
                if v:
                    text = text.replace(v, "<%d chars>" % len(value))
        for _, rx in SENSITIVE_RE:
            text = re.sub(rx, lambda m: m.group(0)[:2] + "***" + m.group(0)[-2:], text)
        return text

    def put(self, obj):
        self.log.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.log.flush()

    def dump_json(self, name, obj):
        path = os.path.join(self.out, name)
        with open(path + ".part", "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
        os.replace(path + ".part", path)

    def load_json(self, name, default):
        try:
            with open(os.path.join(self.out, name), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return default

    # -- screen --------------------------------------------------------------
    def sel(self, raw):
        return Sel(raw, self.strings)

    def picture(self):
        raw = self.raw = self.d._adb("exec-out", "screencap", binary=True)
        return sample(raw, self.frame_h // 40)  # status bar strip: clock and icons

    def els(self):
        """Element list; the last dump is reused while nothing was done and the picture is the same."""
        shot = self.picture()
        raw = self.raw
        c = self.cache
        if c and c[1] == shot and self.clock() - c[2] < CACHE_S:
            els = c[0]
        else:
            start = self.clock()
            for attempt in range(3):
                try:
                    els = self.d.snapshot()
                    break
                except md.EnvError:
                    if attempt == 2:
                        raise
                    self.sleep(0.5)
            self.time["dump"] += self.clock() - start
            self.cache = (els, shot, self.clock())
        self.last = els
        if self.sens:
            self.sens.observe(els, [self.sel(i["target"]) for i, _, _ in self.sens.expected], self.screen_step,
                              raw)
        return els

    def load_performed(self):
        path = os.path.join(self.out, "performed.json")
        if not os.path.exists(path):
            return []
        try:
            with open(path, encoding="utf-8") as fh:
                items = json.load(fh)["performed"]
            if not isinstance(items, list) or not all(
                    isinstance(x, dict) and all(isinstance(x.get(k), str) for k in ("id", "danger", "at"))
                    for x in items):
                raise ValueError("shape")
            return items
        except (OSError, ValueError, KeyError, TypeError):
            raise Usage("run/performed.json is unreadable: it records what already happened for real; "
                        "ask the user before removing it")

    def note_performed(self):
        """Persist before the input: an input that fails may still have reached the app."""
        s = self.step
        if s["id"] in self.performed_now:
            return
        self.performed_now.add(s["id"])
        self.performed.append({"id": s["id"], "danger": s["danger"],
                               "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        self.dump_json("performed.json", {"performed": self.performed})

    def performed_ids(self):
        return sorted({x["id"] for x in self.performed})

    def act(self, kind, call, way=None):
        """Every input goes through here. Returns the clock just before and just after it."""
        self.cache = None
        self.screen_step = self.step_id
        self.sens.action(self.step or {}, way)
        s = self.step or {}
        lookup = kind == "swipe" and (s.get("do") == "scroll" or row_swipe(s))  # may already act on a row
        if consequential(s) and (kind == s["do"] or lookup):
            self.note_performed()
        before = self.clock()
        call()
        after = self.clock()
        if self.take:
            # a swipe and typing move the screen while they run: their pictures start with them
            at = before if kind in ("swipe", "type") else after
            self.take["actions"].append({"step": self.step_id, "kind": kind, "t": at,
                                         "scene": self.scene["id"] if self.scene else None})
            self.put({"event": "action", "step": self.step_id, "kind": kind,
                      "nominal": round(at - self.take["zero"], 3)})
        return before, after

    def settle(self, timeout=8.0, watch=False):
        """Still = two frames in a row where under 0.15% changed (a blinking cursor passes). With
        `watch` the list is also read as soon as the picture moves and every WATCH_S while it does, so
        an item shown on a long loading screen is marked. Reads do not count against `timeout`."""
        start, read, due = self.clock(), 0.0, self.clock()
        prev, calm, result = self.picture(), 0, None
        while self.clock() - start - read < timeout:
            self.sleep(0.1)
            cur = self.picture()
            calm = calm + 1 if moved(prev, cur) < STILL_FRACTION else 0
            prev = cur
            if calm >= 2:
                result = round(self.clock() - start - read, 2)
                break
            if watch and not calm and self.clock() >= due:
                before = self.clock()
                try:
                    self.els()
                except md.EnvError:
                    pass  # no list while it animates; the read after it must work
                due = self.clock() + WATCH_S
                read += self.clock() - before
        self.time["settle"] += self.clock() - start - read
        return result

    def covered(self, el, els):
        cx, cy = el.center
        x, y, w, h = el.rect
        seen = False
        for e in els:
            if e is el:
                seen = True
            elif seen and e.clickable:
                a, b, c, d = e.rect
                if a <= cx < a + c and b <= cy < b + d and not (a >= x and b >= y and a + c <= x + w and b + d <= y + h):
                    return True
        return False

    def seek(self, s, timeout):
        """(element or (x, y), match tier, scrolls): visible and not covered, else scroll to it."""
        sel = self.sel(s["target"])
        if sel.xy:
            self.els()
            return tuple(sel.xy), "xy", 0
        way, n, start, same = s.get("scroll", "down"), 0, self.clock(), None
        width = self.frame_w
        once = consequential(s) and row_swipe(s)  # one approval: one swipe on the row
        while True:
            els = self.els()
            found, tier = sel.hits(els)
            if len(found) > sel.index:
                el = found[sel.index]
                x, _, w, _ = el.rect
                # only the side the content comes in from can be clipped usefully
                edge = (way == "left" and x + w >= width - 60 and w < width * .6) or (way == "right" and x <= 8)
                stuck = same == [(e.label, e.text, e.rect) for e in els]  # the last swipe moved nothing
                if not self.covered(el, els) and (stuck or not (edge and n < 6) or once and n):
                    return el, tier, n
            elif self.clock() - start < min(2.5, timeout) and n == 0:
                self.sleep(0.2)
                continue
            if once and n:
                raise md.StepError("not found, or covered, after one row swipe %s: %s; a second swipe needs "
                                   "its own approved step" % (way, sel))
            if way == "none":
                if self.clock() - start > timeout:
                    raise md.StepError("not on screen: %s" % sel)
                self.sleep(0.3)
                continue
            sig = [(e.label, e.text, e.rect) for e in els]
            if sig == same or n >= 14:
                raise md.StepError("not found after %d scrolls %s: %s" % (n, way, sel))
            same, n = sig, n + 1
            self.swipe(way, s, els, 0.3)

    def swipe(self, way, s, els, part):
        w, h = self.frame_w, self.frame_h
        if way in ("left", "right"):
            row = h // 2
            if "in" in s:
                sel = self.sel(s["in"])
                found = sel.at(els)
                if found is None:
                    raise md.StepError("row not on screen: %s" % sel)
                row = found.center[1]
            a, b = int(w * .8), int(w * .8 - w * part * 1.6)
            a, b = (a, b) if way == "left" else (b, a)
            self.act("swipe", lambda: self.d.swipe(a, row, b, row, 500), way)
        else:
            a, b = int(h * .72), int(h * (.72 - part))
            a, b = (a, b) if way == "down" else (b, a)
            self.act("swipe", lambda: self.d.swipe(int(w * .96), a, int(w * .96), b, 700), way)
        self.settle(3)

    # -- recording -------------------------------------------------------------
    def marker(self, t, type_, bbox, label):
        self.scene["markers"].append({"t": t, "scene": self.scene["id"], "type": type_, "bbox": bbox,
                                      "label": label})

    def mark(self, type_, at, bbox, label):
        if self.scene:
            self.marker(max(0, int(round((at - self.scene["t0"]) * 1000))), type_,
                        self.sens.clamp(bbox) if bbox else None, label)

    def next_take(self):
        used = [int(m.group(1)) for m in (re.fullmatch(r"take-(\d+)\.raw\.mp4", x)
                for x in os.listdir(self.media)) if m]
        return max(used + [t["n"] for t in self.takes], default=0) + 1

    def take_start(self):
        n = self.next_take()
        self.rec.start()
        self.take = {"n": n, "zero": self.clock(), "actions": [],
                     "path": os.path.join(self.tmp, "take-%d.raw.mp4" % n)}
        self.takes.append(self.take)

    def remove(self, name):
        try:
            os.remove(os.path.join(self.out, name))
        except FileNotFoundError:
            pass

    def keep_aborted(self, put=shutil.move, takes=None, why="interrupted: the partial recording is kept"):
        """Keep what was pulled from the device and did not reach media/, never over an earlier one."""
        for take in self.takes if takes is None else takes:
            if "kept" not in take and os.path.exists(take["path"]):
                n = take["n"]
                while os.path.exists(os.path.join(self.out, "aborted-%d.mp4" % n)):
                    n += 1
                put(take["path"], os.path.join(self.out, "aborted-%d.mp4" % n))
                take["kept"] = "run/aborted-%d.mp4" % n
                print("%s at %s (not in events.json)" % (why, take["kept"]), file=sys.stderr)

    def take_stop(self):
        take, self.take = self.take, None
        if take:
            self.rec.stop(take["path"])
            take["pulled"] = True

    def scene_start(self, sid):
        if not self.take or self.clock() - self.take["zero"] > self.f.get("take_max_s", TAKE_MAX_S):
            self.take_stop()
            self.take_start()
        self.scene = {"id": sid, "t0": self.clock(), "markers": [], "take": self.take}
        self.marker(0, "scene_start", None, "")
        self.sens.scene(lambda t, label, box: self.marker(t, "sensitive", box, label), self.scene["t0"])

    def scene_end(self):
        if not self.scene:
            return
        self.within_limit()
        self.scene["t1"] = self.clock()
        last = max((m["t"] for m in self.scene["markers"]), default=0)
        if last == int(round((self.scene["t1"] - self.scene["t0"]) * 1000)) + 1:
            self.scene["t1"] = self.scene["t0"] + last / 1000  # "gone" is stamped 1 ms after a sweep
        self.mark("scene_end", self.scene["t1"], None, "")
        self.done.append(self.scene)
        self.scene = None
        self.sens.scene(None, self.clock())

    def within_limit(self):
        if not self.take or not self.scene:
            return
        age = self.clock() - self.take["zero"]
        if age > TAKE_LIMIT_S:
            raise md.StepError("scene %s outgrew the recorder's 180 s limit (take at %.0f s, scene %.0f s): "
                               "split the scene (or lower take_max_s)"
                               % (self.scene["id"], age, self.clock() - self.scene["t0"]))
        if not self.rec.running():
            raise md.EnvError("the recorder stopped by itself")

    # -- one step ----------------------------------------------------------------
    def poll(self, ok, started, limit, what, pause=0.2):
        while not ok():
            if self.clock() - started > limit:
                raise md.StepError("%s after %.0fs" % (what, limit))
            self.sleep(pause)

    def under_tap(self, target, els):
        """(nodes the tap may reach, nodes that describe the target): every node containing the tap
        point except near full-screen containers, plus what lies inside the target."""
        area = lambda e: e.rect[2] * e.rect[3]
        full = FULL_SCREEN * self.frame_w * self.frame_h
        el = target if isinstance(target, md.El) else None
        x, y = el.center if el else target
        near = [e for e in els if area(e) < full and e.rect[0] <= x < e.rect[0] + e.rect[2]
                and e.rect[1] <= y < e.rect[1] + e.rect[3]]
        hit = el or min(near, key=area, default=None)
        own = [hit] if hit else []
        if hit and area(hit) < full:
            a, b, c, d = hit.rect
            own += [e for e in els if e is not hit and e.rect[0] >= a and e.rect[1] >= b
                    and e.rect[0] + e.rect[2] <= a + c and e.rect[1] + e.rect[3] <= b + d]
        return own + [e for e in near if e not in own], own

    def guard(self, s, target, els):
        """The screen may say more than the selector did. Returns the danger word found on it."""
        declared = s.get("danger")
        if declared not in (None, "none"):
            return None
        chooser = CHOOSER.search(self.d._shell("dumpsys window | grep mCurrentFocus; true"))
        choices = "(%s; none needs a why)" % "|".join(DANGERS)
        if chooser and declared is None:
            raise md.StepError("danger: a share sheet is open, where any tap can post or send: declare "
                               "danger %s" % choices)
        reach, own = self.under_tap(target, els)
        word = danger_word(*(v for e in reach
                             for v in (e.label, "" if e.cls == "EditText" else e.text, e.short_id)))
        if declared == "none":
            return word or ("share sheet" if chooser else None)
        if word:
            raise md.StepError("danger: the element to tap says %r and the step declares no danger %s"
                               % (word, choices))
        if not any(e.label or e.text or e.short_id or e.cls == "EditText" for e in own):
            raise md.StepError("danger: the element to tap has no readable text, description or id: "
                               "declare what it does %s" % choices)
        return None

    def do(self, s, n, on_camera):
        self.step, self.step_id = s, s["id"]
        limit = s.get("timeout_ms", 10000) / 1000
        row = {"step": s["id"], "scene": s.get("scene"), "do": s["do"]}
        self.declare_public(s["id"], s)
        self.sens.declare(s)
        for name, sid in self.sens.offscreen.items():
            if sid == s["id"] and not any(w["step"] == sid and name in w["key"] for w in self.warnings):
                self.warnings.append({"step": sid, "key": "sensitive box off screen: " + name})
                print("WARN %s: sensitive box of %r is off the screen" % (sid, name))
        target, word = None, None
        if consequential(s) and s["do"] in ("wait", "hold"):
            self.note_performed()
        if s["do"] in ("tap", "scroll_to"):
            target, row["match"], row["scrolls"] = self.seek(s, limit)
        started = self.clock()
        if s["do"] == "tap":
            word = self.guard(s, target, self.last)
            box = target.bbox if isinstance(target, md.El) else [target[0] - 30, target[1] - 30, 60, 60]
            row["target"] = box
            _, after = self.act("tap", lambda: self.d.tap(target))
            self.mark("tap", after, box, s["id"])
        elif s["do"] == "type":
            field = next((e for e in self.els() if e.focused and e.cls == "EditText"), None)
            text, size = s["text"], s.get("chunk", 4)

            def typing():
                for i in range(0, len(text), size):
                    self.d.type(text[i:i + size])
                    self.sleep(0.15)
            before, _ = self.act("type", typing)
            self.mark("key", before, field.bbox if field else None, "typed %d chars" % len(text))
        elif s["do"] == "key":
            if self.hiding:
                self.els()
            for _ in range(s.get("times", 1)):
                _, after = self.act("key", lambda: self.d.key(s["key"]))
                self.mark("key", after, None, s["key"])
        elif s["do"] == "scroll":
            for _ in range(s.get("times", 1)):
                self.swipe(s.get("way", "down"), s, self.els(), s.get("part", 0.4))
        if s.get("danger") == "none":
            self.danger_none.append({"step": s["id"], "word": word, "why": s["why"]})
            print("danger none: %s (%s)%s" % (s["id"], s["why"], " says %r" % word if word else ""))
        if s.get("no_touch_ms"):
            self.sleep(s["no_touch_ms"] / 1000)
        for key, want in (("expect", True), ("gone", False)):
            for raw in _many(s, key):
                sel = self.sel(raw)
                self.poll(lambda: (sel.at(self.els()) is not None) == want, started, limit,
                          "%s failed: %s" % (key, sel))
        if s.get("window"):
            cmd = "dumpsys window windows | grep -E 'Window #|mCurrentFocus'"
            self.poll(lambda: s["window"] in self.d._shell(cmd), started, limit,
                      "window %s did not appear" % s["window"])
        if s.get("window_gone"):
            cmd = "dumpsys window windows | grep -E 'Window #'"
            self.poll(lambda: s["window_gone"] not in self.d._shell(cmd), started, limit,
                      "window %s still there" % s["window_gone"], 0.3)
        row["settle_s"] = self.settle(watch=self.hiding)
        checks = s.get("empty") or s.get("measure") or (self.empty_keys and not s.get("empty_ok"))
        els = self.els() if checks or self.hiding else []
        for raw in _many(s, "empty"):
            sel = self.sel(raw)
            if sel.hits(els)[0]:
                raise md.StepError("empty screen: %s is on screen" % sel)
        if not s.get("empty_ok"):
            for key, sel in self.empty_keys:
                if sel.hits(els)[0]:
                    self.warnings.append({"step": s["id"], "key": key})
                    print("WARN %s: looks like an empty state (%s); check the data or set empty_ok" % (s["id"], key))
        for name, raw in (s.get("measure") or {}).items():
            if isinstance(raw, list):
                box = raw
            else:
                found = self.sel(raw).at(els)
                if found is None:
                    raise md.StepError("measure %s: not on screen: %s" % (name, self.sel(raw)))
                box = found.bbox
            if not self.sens.clamp(box):
                raise md.StepError("measure %s: outside the screen: %s" % (name, box))
            row.setdefault("boxes", {})[name] = box
            self.mark("measure", self.clock(), box, name)
        self.d.screenshot(os.path.join(self.out, "%02d-%s.png" % (n, s["id"])))
        if on_camera and not self.a.fast:
            start = self.clock()
            self.sleep(s.get("hold_ms", HOLD_MS) / 1000)
            self.time["hold"] += self.clock() - start
        if self.hiding:
            self.els()  # content that arrived after the screen first looked still
        self.within_limit()
        self.put(row)
        notes = " [%s]" % row["match"] if row.get("match") not in (None, "exact") else ""
        notes += " scrolls=%d" % row["scrolls"] if row.get("scrolls") else ""
        notes += " NEVER_STILL" if row["settle_s"] is None else ""
        print("ok %02d %s%s" % (n, s["id"], notes))

    def declare_public(self, where, holder):
        """Public data is followed from the step that declares it, like a sensitive selector."""
        for item in _many(holder, "public"):
            if not any(w == where and y == item["why"] for w, y, _ in self.sens.public):
                self.sens.public.append((where, item["why"], self.sel(item["target"])))

    # -- preflight -----------------------------------------------------------------
    def connect(self):
        if self.d is None:
            self.d = md.connect("android", self.a.device)
        self.frame_w, self.frame_h = self.d.size()

    def preflight(self):
        p = self.f.get("preflight") or {}
        self.connect()
        if "package:%s" % self.f["app"] not in self.d._shell("pm list packages").split():
            return "app not installed: %s" % self.f["app"]
        bad = ["file missing: %s" % x for x in p.get("files", [])
               if not os.path.exists(os.path.join(self.dir, x))]
        if p.get("gallery_images") is not None:
            n = self.d._shell("content query --uri content://media/external/images/media "
                              "--projection _id").count("Row:")
            if n != p["gallery_images"]:
                bad.append("gallery has %d images, wanted %d" % (n, p["gallery_images"]))
        if bad:
            return "; ".join(bad)
        self.d.stop(self.f["app"])
        self.d.launch(self.f["app"], self.f.get("activity"))
        if "first" in p:
            sel, start = self.sel(p["first"]), self.clock()
            while sel.at(self.els()) is None:
                if self.clock() - start > 30:
                    return "first screen not seen in 30 s: %s" % sel
                self.sleep(0.5)
            self.settle()
        return None

    # -- the run ---------------------------------------------------------------------
    def select(self):
        """(first index, last index) of the steps to run; --record widens to whole scenes."""
        for name in (self.a.frm, self.a.to):
            if name is not None and name not in self.ids:
                raise Usage("unknown step id: %s" % name)
        i = self.ids.index(self.a.frm) if self.a.frm else 0
        j = self.ids.index(self.a.to) if self.a.to else len(self.ids) - 1
        if j < i:
            raise Usage("--to comes before --from")
        if self.a.record:
            scene = [s.get("scene") for s, _ in self.steps]
            if self.a.frm and scene[i]:
                i = scene.index(scene[i])
                if self.ids[i] != self.a.frm:
                    print("--record starts at the start of scene %s (step %s); put the app on that screen"
                          % (scene[i], self.ids[i]))
            if self.a.to and scene[j]:
                j = len(scene) - 1 - scene[::-1].index(scene[j])
                if self.ids[j] != self.a.to:
                    print("--record runs to the end of scene %s (step %s)" % (scene[j], self.ids[j]))
        return i, j

    def prepare_output(self, chosen):
        """Drop only this run's scratch files; the earlier result stays until finish() replaces it."""
        os.makedirs(self.out, exist_ok=True)
        if self.a.record:
            os.makedirs(self.media, exist_ok=True)
        shutil.rmtree(self.tmp, ignore_errors=True)
        os.makedirs(self.tmp)
        self.rerun_ids = {s["id"] for s, _ in chosen}
        self.rerun_scenes = {s["scene"] for s, on in chosen if on}
        self.fresh = not (self.a.frm or self.a.to)  # a partial run keeps the rest of an earlier one
        keep_ids = set() if self.fresh else set(self.ids) - self.rerun_ids
        for name in os.listdir(self.out):
            step_png = re.fullmatch(r"\d+-(.+)\.png", name)
            if name in ("fail.txt", "fail.png") or step_png and step_png.group(1) not in keep_ids:
                os.remove(os.path.join(self.out, name))
        log = os.path.join(self.out, "steps.jsonl")
        kept = []
        if os.path.exists(log):
            with open(log, encoding="utf-8") as fh:
                for line in fh:
                    row = json.loads(line)
                    if row.get("step") in keep_ids or (not self.fresh and row.get("event") == "take"):
                        kept.append(line)
        with open(log, "w", encoding="utf-8") as fh:
            fh.writelines(kept)
        old = self.load_json("summary.json", {})
        self.committed = {
            "events": self.load_json("events.json", {}), "sheets": self.on_disk(old.get("sheets", [])),
            "found": self.load_json("sensitive.json", []), "warnings": old.get("warnings", []),
            "not_seen_at": old.get("not_seen_at", []), "danger_none": old.get("danger_none", [])}
        self.complete = bool(self.committed["events"].get("clips")) and old.get(
            "complete", bool(old.get("ok")) and not old.get("missing_scenes"))
        # until finish() says otherwise this run is not ok, whatever stops it (kill -9 too)
        self.dump_json("summary.json", dict(old, ok=False, running=True, sheet=None,
                                            complete=bool(self.complete)))
        # --from / --to after a failed record build on what that run did finish
        partial = self.load_json("partial.json", None) if self.a.record and not self.fresh else None
        self.base = dict(partial, sheets=self.on_disk(partial["sheets"])) if partial else self.committed

    def on_disk(self, sheets):
        return [x for x in sheets if os.path.exists(os.path.join(self.dir, x["file"]))]

    def run(self):
        first, last = self.select()
        chosen = self.steps[first:last + 1]
        if self.a.record:
            approved = _ids(self.a.approved)
            blocked = ["%s (%s)" % (s["id"], s["danger"]) for s, _ in chosen
                       if consequential(s) and s["id"] not in approved]
            if blocked:
                raise Usage("not approved: %s. These act for real: pass --approved <ids> only when the user "
                            "approved them" % ", ".join(blocked))
        else:  # rehearsal: stop before the first consequential step not explicitly allowed
            allowed = _ids(self.a.rehearse_danger)
            cut = next((i for i, (s, _) in enumerate(chosen)
                        if consequential(s) and s["id"] not in allowed), len(chosen))
            self.not_rehearsed = [s["id"] for s, _ in chosen[cut:]]
            chosen = chosen[:cut]
        self.performed = self.load_performed()
        done, repeat = set(self.performed_ids()), _ids(self.a.repeat)
        again = [s for s, _ in chosen if consequential(s) and s["id"] in done and s["id"] not in repeat]
        if again:
            detail = ("already performed: %s. Doing it again needs a new approval from the user: --repeat <ids>"
                      % ", ".join(s["id"] for s in again))
            print(detail, file=sys.stderr)
            self.fail_line("approval", again[0]["id"], again[0].get("scene"), detail, None)
            return 2
        if self.a.record and not self.video.available() and not getattr(self.video, "ffprobe", None):
            self.fail_line("environment", "preflight", None, "neither ffmpeg nor ffprobe found", None)
            return 20
        self.prepare_output(chosen)
        for where, item in [("flow", x) for x in _many(self.f, "public")] + [
                (s["id"], x) for s, _ in chosen for x in _many(s, "public")]:
            print(public_line(where, item))
        self.log = open(os.path.join(self.out, "steps.jsonl"), "a", encoding="utf-8")
        start, code, finished, interrupted = self.clock(), 0, False, False
        try:
            try:
                self.connect()
                self.sens = Sensitive((self.frame_w, self.frame_h), self.clock, self.scan)
                self.declare_public("flow", self.f)
                if self.rec is None:
                    self.rec = AdbRecorder(self.d, self.sleep)
                if hasattr(self.rec, "cleanup"):
                    self.rec.cleanup(self.out)  # left over from a run that was killed
                if self.a.frm:
                    for s, _ in self.steps[:first]:
                        self.declare_public(s["id"], s)
                        self.sens.declare(s, boxes=False)
                    self.screen_step = chosen[0][0]["id"] if chosen else "preflight"
                else:
                    problem = self.preflight()
                    if problem:
                        raise md.EnvError("preflight: " + problem)
                for n, (s, on_camera) in enumerate(chosen, first + 1):
                    self.step, self.step_id = s, s["id"]
                    if self.a.record and on_camera and (not self.scene or self.scene["id"] != s["scene"]):
                        self.scene_end()
                        self.scene_start(s["scene"])
                        self.declare_public(s["id"], s)
                        self.sens.declare(s)
                        if self.hiding:
                            self.els()  # what is already visible starts at t=0
                    self.do(s, n, on_camera)
                self.scene_end()
            except md.DriverError as e:
                code = self.failed(e)
            except KeyboardInterrupt:
                code, interrupted = 130, True
            finally:
                self.scene = None
                try:
                    self.take_stop()
                except md.DriverError as e:
                    code = code or self.failed(e)
            if interrupted:
                self.keep_aborted(shutil.copy)  # the unfinished scene; finished ones are kept like a failure's
            code = self.finish(code, chosen, self.clock() - start)
            finished = True
        finally:
            if not finished:
                self.keep_aborted()
            if self.d:
                try:
                    self.d._shell("rm -f %s" % md.DUMP_PATH)  # holds the last screen's text
                except md.DriverError:
                    pass
            self.log.close()
            shutil.rmtree(self.tmp, ignore_errors=True)
        if interrupted:
            raise KeyboardInterrupt
        return code

    def fail_line(self, error_class, step, scene, detail, screenshot):
        line = {"error_class": error_class, "scene": scene, "step": step, "detail": detail,
                "screenshot": screenshot}
        if self.performed:
            line["performed"] = self.performed_ids()
        if self.performed_now:
            line["performed_now"] = sorted(self.performed_now)
        print(json.dumps(line, ensure_ascii=False), file=sys.stderr)

    def failed(self, error):
        scene = (self.step or {}).get("scene")
        detail = self.mask(str(error))
        shot, els = None, self.last
        if self.d:
            try:
                self.d.screenshot(os.path.join(self.out, "fail.png"))
                shot = "run/fail.png"
                els = self.d.snapshot()
            except md.DriverError:
                pass
        asked = []
        for k in ("target", "expect", "gone", "in", "empty"):
            for raw in _many(self.step or {}, k):
                asked += [(k, self.sel(raw))]
        lines = []
        for e in els:
            if not (e.label or e.text or e.short_id or e.cls == "EditText"):
                continue
            note = ["id=" + e.short_id] if e.short_id else []
            if not (e.password or e.cls == "EditText"):
                note += ["l10n=" + k for k, rx in self.app_strings if rx.search(e.label) or rx.search(e.text)][:3]
            note += ["matches-%s" % k for k, sel in asked if sel.hits([e])[0]]
            size = len(e.label or e.text)
            lines.append("%s %s%s %s%s" % (list(e.rect), e.cls, " tap" if e.clickable else "",
                                           " ".join(note), " <%d chars>" % size if size else ""))
        with open(os.path.join(self.out, "fail.txt"), "w", encoding="utf-8") as fh:
            fh.write("step %s (scene %s): %s\nON SCREEN\n%s\n" % (self.step_id, scene, detail, "\n".join(lines)))
        print("FAIL %s: %s\nsee run/fail.txt%s" % (self.step_id, detail, ", run/fail.png" if shot else ""))
        self.fail_line(error.error_class, self.step_id, scene, detail, shot)
        return 10 if error.error_class == "step" else 20

    # -- after the run -----------------------------------------------------------------
    def offset(self, take, path):
        """Median of (first changed frame - tap time): how far clip time runs from our clock. It includes
        the device's input-to-frame latency."""
        if not self.video.available():
            return DEFAULT_SHIFT, "none"
        w, h = 108, max(2, int(round(108 * self.frame_h / self.frame_w / 2)) * 2)
        found = []
        for a in take["actions"]:
            if a["kind"] != "tap":
                continue
            nominal = a["t"] - take["zero"]
            if nominal < 0.2:
                continue  # too early to know the screen was still before the tap
            begin = max(0.0, nominal - 0.5)
            ref = None
            for i, frame in enumerate(self.video.frames(path, begin, 2.0, CFR_FPS, w, h, "gray")):
                if ref is None:
                    ref = frame
                elif frame != ref and sum(1 for x, y in zip(frame, ref) if abs(x - y) > MOVED_PX) > len(ref) / 200:
                    delay = begin + i / CFR_FPS - nominal
                    if delay >= 0:  # changing before the tap = an animation: says nothing about the clock
                        found.append(delay)
                    break
        if not found:
            return DEFAULT_SHIFT, "none"
        mid = statistics.median(found)
        spread = statistics.median(abs(x - mid) for x in found)
        agreeing = sum(1 for x in found if abs(x - mid) <= 0.1)
        return round(mid, 3), "high" if agreeing >= 3 and spread <= 0.1 else "low"

    def finish_take(self, take):
        """Move the take to media/ as constant frame rate; probe it; estimate its offset."""
        rel = "media/take-%d.raw.mp4" % take["n"]
        path = os.path.join(self.dir, rel)
        try:
            if self.video.available():
                ends = [s["t1"] - take["zero"] for s in self.done if s["take"] is take]
                self.video.cfr(take["path"], path, min_s=max(ends) + DEFAULT_SHIFT if ends else 0)
            else:
                shutil.move(take["path"], path)
                print("no ffmpeg: %s keeps its variable frame rate" % rel)
            info = self.video.probe(path)
            shift, confidence = self.offset(take, path)
        except BaseException:
            # the pulled take is still there: what was converted from it may be half written
            if os.path.exists(take["path"]) and os.path.exists(path):
                os.remove(path)
            raise
        take.update(rel=rel, file=path, info=info, shift=shift, confidence=confidence)
        self.put({"event": "take", "n": take["n"], "file": rel, "shift_s": shift, "confidence": confidence})

    def events(self, old, replaced):
        """This run's scenes over `old`, whose `replaced` scenes are dropped."""
        keep = {s["scene"] for s in self.f["steps"]} - replaced
        clips = {k: v for k, v in (old.get("clips") or {}).items()
                 if k in keep and os.path.exists(os.path.join(self.dir, v["file"]))}
        markers = []
        for scene in list(clips):
            kept = [m for m in old.get("markers") or [] if m["scene"] == scene]
            try:
                check_markers(kept)
                markers += kept
            except md.EnvError:
                self.stale.append(scene)
                del clips[scene]
        space = old.get("bbox_space")
        for scene in self.done:
            take = scene["take"]
            info = take.get("info")
            if not info:
                continue
            scale = info["w"] / self.frame_w
            if abs(info["h"] - self.frame_h * scale) > 0.01 * info["h"]:
                raise md.EnvError("the recording is %dx%d but the screen is %dx%d (rotated or letterboxed)"
                                  % (info["w"], info["h"], self.frame_w, self.frame_h))
            scale = 1.0 if info["w"] == self.frame_w else scale
            space = {"unit": "px", "frame": [info["w"], info["h"]], "scale": scale, "origin": [0, 0]}
            clips[scene["id"]] = {
                "file": take["rel"], "w": info["w"], "h": info["h"], "fps": info["fps"], "scale": scale,
                "offset_ms": max(0, int(round((scene["t0"] - take["zero"] + take["shift"]) * 1000))),
                "duration_ms": info["duration_ms"]}
            for m in scene["markers"]:
                if m["bbox"] and scale != 1.0:
                    m = dict(m, bbox=[round(v * scale) for v in m["bbox"]])
                markers.append(m)
        check_markers(markers)
        markers.sort(key=lambda m: (m["scene"], m["t"]))  # stable: same-time markers keep their order
        return {"schema": 1, "platform": "android",
                "bbox_space": space or {"unit": "px", "frame": [self.frame_w, self.frame_h], "scale": 1.0,
                                        "origin": [0, 0]},
                "clips": dict(sorted(clips.items())), "markers": markers, "retries": {}}

    def transitions(self):
        """Frames every 0.2 s over each whole scene: from its start and from each action up to the next
        one (a loading screen can look still and flash content later). Repeated frames are dropped."""
        cw, ch, cols, rows = sheet_layout(self.frame_w, self.frame_h)
        used = [int(m.group(1)) for m in (re.fullmatch(r"transitions-(\d+)\.png", x)
                for x in os.listdir(self.out)) if m]
        n, sheets = max(used, default=0), []
        for scene in self.done:
            take, cells = scene["take"], []
            if not take.get("info"):
                continue
            marks = [(scene["id"] + " start", scene["t0"])] + [
                (a["step"], a["t"]) for a in take["actions"] if a["scene"] == scene["id"]]
            ends = [t for _, t in marks[1:]] + [scene["t1"]]
            for (name, t), until in zip(marks, ends):
                at = t - take["zero"] + take["shift"]
                begin = max(0.0, at - 0.2)
                length = until - take["zero"] + take["shift"] - begin
                if length > WINDOW_S:
                    self.unsampled.append("%s (%.0f s after %d s)" % (name, length - WINDOW_S, WINDOW_S))
                prev = None
                frames = self.video.frames(take["file"], begin, max(0.6, min(WINDOW_S, length)), 5, cw, ch, "rgb24")
                for i, frame in enumerate(frames):
                    if prev is None or new_picture(prev, frame, cw, ch):
                        cells.append((cell_label(name, round(begin + i / 5 - at, 1) + 0.0, cw), frame))
                        prev = frame
            for i in range(0, len(cells), cols * rows):
                n += 1
                name = "transitions-%02d.png" % n
                write_sheet(os.path.join(self.out, name), cells[i:i + cols * rows], cw, ch, cols)
                sheets.append({"file": "run/" + name, "scene": scene["id"]})
        return sheets

    def step_sheet(self):
        shots = sorted((int(m.group(1)), m.group(2), x) for x, m in
                       ((x, re.fullmatch(r"(\d+)-(.+)\.png", x)) for x in os.listdir(self.out)) if m)
        if not shots:
            return None
        cw, ch, cols, rows = sheet_layout(self.frame_w, self.frame_h)
        step = max(1, -(-len(shots) // (cols * rows)))
        cells = []
        for n, sid, name in shots[::step]:
            # a single picture yields no frame below 25 fps in ffmpeg
            for frame in self.video.frames(os.path.join(self.out, name), 0, 1, 25, cw, ch, "rgb24"):
                cells.append(("%02d %s" % (n, sid), frame))
                break
        if not cells:
            return None
        write_sheet(os.path.join(self.out, "sheet.png"), cells, cw, ch, cols)
        return "run/sheet.png"

    def state(self, events, sheets, guarded):
        """The result on disk once this run is added: what it re-ran replaces the old entries. With
        `guarded` (a failure over a complete result) only its finished scenes replace anything."""
        if guarded:
            scenes = {s["id"] for s in self.done}
            ids = {s["id"] for s, on in self.steps if on and s["scene"] in scenes}
            base = self.base
        else:
            scenes, ids = self.rerun_scenes, self.rerun_ids
            base = {} if self.fresh else self.base
        keep = set(self.ids) - ids
        found = [x for x in base.get("found", []) if x["step"] in keep]
        seen = self.sens.seen if self.sens else set()
        not_seen = [x for x in base.get("not_seen_at", []) if x[1] in keep and x[0] not in seen]
        old_sheets = self.base.get("sheets", [])
        if self.a.record:
            old_sheets = [x for x in base.get("sheets", []) if x["scene"] not in scenes]
        return {
            "events": events, "sheets": old_sheets + sheets,
            "found": found + (self.sens.found if self.sens else []),
            "warnings": [x for x in base.get("warnings", []) if x["step"] in keep] + self.warnings,
            "not_seen_at": not_seen + [list(x) for x in (self.sens.not_seen() if self.sens else [])],
            "danger_none": [x for x in base.get("danger_none", []) if x["step"] in keep] + self.danger_none}

    def finish(self, code, chosen, seconds):
        sheets, events, sheet = [], None, None
        try:
            if self.a.record and self.frame_w:
                used = [s["take"] for s in self.done]
                left = [t for t in self.takes if t.get("pulled")]
                try:
                    while left:
                        take = left[0]
                        if take in used:
                            self.finish_take(take)
                        else:  # no complete scene in it: keep the recording, unused
                            shutil.move(take["path"], os.path.join(self.media, "take-%d.raw.mp4" % take["n"]))
                        left.pop(0)
                finally:  # empty unless a take failed: it and the later ones must outlive run/tmp
                    self.keep_aborted(takes=left, why="not saved to media/: the recording is kept")
                if code and self.complete:  # (a stale scene found below is dropped by events())
                    events = self.events(self.base.get("events", {}), {s["id"] for s in self.done})
                else:
                    events = self.events({} if self.fresh else self.base.get("events", {}), self.rerun_scenes)
                if self.video.available():
                    sheets = self.transitions()
                else:
                    print("no ffmpeg: transition sheets skipped%s" %
                          ("; do not pass the recording without them" if self.hiding else ""))
            if self.frame_w:
                if self.video.available():
                    sheet = self.step_sheet()
                else:
                    print("no ffmpeg: step sheet skipped")
        except (md.DriverError, OSError, ValueError) as e:
            detail = self.mask(str(e))
            kept = [t["kept"] for t in self.takes if "kept" in t]
            if kept:
                detail += "; recording kept at %s" % ", ".join(kept)
            print("FAIL after the run: %s" % detail)
            self.fail_line("environment", "post", None, detail, None)
            code = code or 20
        if self.stale:
            first = next(s["id"] for s, on in self.steps if on and s["scene"] == self.stale[0])
            detail = ("wrong marker times in scene %s of the earlier result: record this scene again "
                      "(--record --from %s); this run's scenes are kept in run/partial.json"
                      % (", ".join(self.stale), first))
            print("FAIL after the run: %s" % detail)
            self.fail_line("environment", first, self.stale[0], detail, None)
            code = code or 20
        # a failure never replaces a complete result, nor one whose kept scene has to be redone
        guarded = bool(code) and (self.complete or bool(self.stale) or code == 130 and not self.done)
        state = self.state(events, sheets, guarded)
        found, not_seen_at = state["found"], state["not_seen_at"]
        missing = sorted({s["scene"] for s in self.f["steps"]} - set(events["clips"])) if events else []
        partial, listed = None, state["sheets"]
        if guarded:
            listed = self.committed["sheets"]
            if events and self.done:
                self.dump_json("partial.json", state)
                partial = "run/partial.json"
        else:
            if events:
                self.dump_json("events.json", events)
            # a rehearsal leaves the list that belongs to a recording alone
            keep = not self.a.record and bool(self.committed["events"].get("clips"))
            self.dump_json("sensitive.rehearsal.json" if keep else "sensitive.json", found)
            if events:
                self.remove("partial.json")
                self.complete = not code and not missing
        took = {k: round(v, 1) for k, v in self.time.items()}
        took["other"] = round(max(0.0, seconds - sum(self.time.values())), 1)
        offsets = [{"take": t["n"], "shift_s": t["shift"], "confidence": t["confidence"]}
                   for t in self.takes if "shift" in t]
        public = [{"at": where, "why": why, "target": sel.raw} for where, why, sel in
                  (self.sens.public if self.sens else [])]
        new_sheets = [x["file"] for x in sheets]
        self.dump_json("summary.json", {
            "ok": not code, "steps": len(chosen), "seconds": round(seconds, 1), "time_s": took,
            "sensitive": len(found), "not_seen": [x[0] for x in not_seen_at], "not_seen_at": not_seen_at,
            "warnings": state["warnings"], "sheet": sheet,
            "transitions": new_sheets if guarded else [x["file"] for x in listed] if self.a.record else [],
            "sheets": listed, "offset": offsets, "complete": bool(self.complete), "partial": partial,
            "missing_scenes": missing, "not_rehearsed": self.not_rehearsed, "performed": self.performed_ids(),
            "unsampled": self.unsampled, "danger_none": state["danger_none"], "public": public})
        # only now that nothing lists them: replaced sheets and the step sheet of an earlier run
        if not sheet:
            self.remove("sheet.png")
        if events and not guarded:
            names = {os.path.basename(x["file"]) for x in listed}
            for name in os.listdir(self.out):
                if re.fullmatch(r"transitions-\d+\.png", name) and name not in names:
                    self.remove(name)
        if guarded and self.a.record:
            print("kept the last complete result (run/events.json); %s"
                  % ("this run's finished scenes are in run/partial.json for --from" if partial
                     else "this run finished no scene"))
        kinds = {}
        for x in found:
            kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
        print("%s steps=%d s=%.0f takes=%d sensitive=%s%s" % (
            "STOPPED" if code else "PASS", len(chosen), seconds, len(self.takes),
            kinds or 0, " sheet=run/sheet.png" if sheet else ""))
        print("time " + " ".join("%s=%.1fs" % (k, took[k]) for k in ("dump", "settle", "hold", "other")))
        for o in offsets:
            print("offset take-%(take)d: %(shift_s)+.2fs confidence=%(confidence)s" % o)
        if not_seen_at:
            print("not_seen (expected sensitive items never found): %s" % ", ".join(x[0] for x in not_seen_at))
        if self.not_rehearsed and not code:
            print("REHEARSED up to %s; not rehearsed: %s"
                  % (chosen[-1][0]["id"] if chosen else "(start)", ", ".join(self.not_rehearsed)))
        if self.unsampled:
            print("NOT in the sheets (watch the clip): %s" % "; ".join(self.unsampled))
        if missing:
            print("scenes without a clip: %s" % ", ".join(missing))
        if new_sheets and self.hiding:
            print("LOOK at every transition sheet (names and pictures are invisible to the scan):")
            for x in new_sheets:
                print("  " + x)
        return code


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def public_line(where, item):
    return "public (not blurred): %s %s (%s)" % (where, json.dumps(item["target"], ensure_ascii=False), item["why"])


def demo_platform(flow_dir):
    try:
        with open(os.path.join(flow_dir, "demo.yaml"), encoding="utf-8-sig") as fh:
            m = re.search(r"(?m)^platform:\s*[\"']?(\w+)", fh.read())
    except OSError:
        return None
    return m.group(1) if m else None


def main(argv=None, driver=None, recorder=None, video=None, clock=time.monotonic, sleep=time.sleep):
    ap = argparse.ArgumentParser(description="Run a flow.json on Android (check needs no device).")
    ap.add_argument("flow")
    ap.add_argument("cmd", choices=["check", "preflight", "run"])
    ap.add_argument("--device", help="adb serial (default: the only one)")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--fast", action="store_true", help="skip the holds")
    ap.add_argument("--from", dest="frm")
    ap.add_argument("--to")
    ap.add_argument("--approved", help="with --record: ids of danger steps the user approved, comma separated")
    ap.add_argument("--rehearse-danger", help="rehearsal only: perform these danger steps (the user agreed "
                                              "to a repeat, e.g. sandbox data)")
    ap.add_argument("--repeat", help="ids already performed that the user approved to perform again")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0)
    if args.approved and not args.record:
        print("--approved is for --record. A run without --record is a rehearsal that stops before danger "
              "steps; only if the user agreed to perform one twice (e.g. sandbox data): --rehearse-danger <ids>",
              file=sys.stderr)
        return 2
    if args.rehearse_danger and args.record:
        print("--rehearse-danger is for runs without --record; with --record use --approved", file=sys.stderr)
        return 2
    base = os.path.dirname(os.path.abspath(args.flow))
    platform = demo_platform(base)
    if platform not in (None, "android", "null"):
        print("flow.json runs on Android only; platform is %s: write scenes.%s.* instead" % (platform, platform),
              file=sys.stderr)
        return 2
    try:
        with open(args.flow, encoding="utf-8-sig") as fh:
            flow = json.load(fh)
    except (OSError, ValueError) as e:
        print("BAD FLOW\ncannot read %s: %s" % (args.flow, e), file=sys.stderr)
        return 2
    bad, strings = check_flow(flow, base)
    if bad:
        print("BAD FLOW\n" + "\n".join(bad), file=sys.stderr)
        return 2
    if args.cmd == "check":
        every = (flow.get("start") or []) + flow["steps"]
        print("flow ok: %d steps in %d scenes, %d start steps"
              % (len(flow["steps"]), len({s["scene"] for s in flow["steps"]}), len(flow.get("start") or [])))
        for s in every:
            if s.get("danger") == "none":
                raw = s.get("target")
                target = Sel(raw, strings) if raw is not None else None
                word = target and danger_word(
                    target.value, raw.get("l10n") if isinstance(raw, dict) else None, target.id)
                print("danger none: %s (%s)%s" % (s["id"], s["why"], " says %r" % word if word else ""))
            elif s.get("danger"):
                print("needs --approved: %s (%s)" % (s["id"], s["danger"]))
        for where, holder in [("flow", flow)] + [(s["id"], s) for s in every]:
            for item in _many(holder, "public"):
                print(public_line(where, item))
        return 0
    if video is None:
        video = Video(find_ffmpeg(base), shutil.which("ffprobe"))
    run = Run(args.flow, flow, strings, args, driver, recorder, video, clock, sleep)
    try:
        if args.cmd == "preflight":
            try:
                problem = run.preflight()
            except md.DriverError as e:
                problem = str(e)
            if problem:
                print(problem)
                run.fail_line("environment", "preflight", None, run.mask(problem), None)
                return 20
            print("preflight ok")
            return 0
        return run.run()
    except Usage as e:
        print(str(e), file=sys.stderr)
        return 2


SIGNALS = [getattr(signal, n) for n in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, n)]


def _interrupt(signum, frame):
    for n in SIGNALS:  # one interrupt: let the cleanup finish
        signal.signal(n, signal.SIG_IGN)
    raise KeyboardInterrupt


if __name__ == "__main__":
    for n in SIGNALS:
        signal.signal(n, _interrupt)
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
