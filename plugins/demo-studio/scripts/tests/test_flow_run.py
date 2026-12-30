"""Tests for scripts/flow_run.py with a fake driver, recorder, video and clock (no device, no ffmpeg).
Run: python -m unittest discover -s scripts/tests -v"""
import contextlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import flow_run as fr  # noqa: E402
import mobile_driver as md  # noqa: E402

W, H = 216, 480
TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "templates", "flow.json")
STRINGS = {"invoices": "Invoices", "newInvoice": "New invoice", "saveDraft": "Save draft",
           "sendInvoice": "Send invoice", "invoiceEmptyTitle": "No invoices yet",
           "count": "{n} invoices", "@count": {}, "xacNhan": "Xác nhận"}


def el(label="", rect=(10, 100, 100, 30), cls="Button", **kw):
    kw.setdefault("clickable", True)
    return md.El(id=kw.pop("id", ""), label=label, text=kw.pop("text", ""), cls=cls, rect=rect, **kw)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeDriver:
    """screens: name -> elements; moves: (screen, tapped label | key code) -> next screen."""
    device = None

    def __init__(self, clock, screens, moves=None, start="home"):
        self.clock, self.screens, self.moves, self.cur, self.start = clock, screens, moves or {}, start, start
        self.dumps, self.actions, self.windows = 0, [], ""

    def snapshot(self):
        self.dumps += 1
        self.clock.sleep(0.5)
        return list(self.screens[self.cur])

    def size(self):
        return W, H

    def _move(self, what):
        self.cur = self.moves.get((self.cur, what), self.cur)

    def tap(self, target):
        x, y = target.center if isinstance(target, md.El) else target
        self.clock.sleep(0.1)
        hit = next((e for e in reversed(self.screens[self.cur])
                    if e.rect[0] <= x < e.rect[0] + e.rect[2] and e.rect[1] <= y < e.rect[1] + e.rect[3]), None)
        name = hit.label if hit else ""
        self.actions.append(("tap", name))
        self._move(name)

    def type(self, text):
        self.clock.sleep(0.1)
        self.actions.append(("type", text))

    def key(self, name):
        self.clock.sleep(0.1)
        self.actions.append(("key", name))
        self._move(name)

    def swipe(self, *a):
        self.clock.sleep(0.5)
        self.actions.append(("swipe",) + a[:4])
        self._move("swipe")

    def launch(self, app, activity=None):
        self.cur = self.start

    def stop(self, app):
        pass

    def screenshot(self, path):
        with open(path, "wb") as fh:
            fh.write(b"png")

    def _shell(self, command, timeout=30):
        if command.startswith("pm list"):
            return "package:com.example.invoices\n"
        return self.windows

    def _adb(self, *args, timeout=30, binary=False):
        v = 20 + 30 * sorted(self.screens).index(self.cur)
        return struct.pack("<III", W, H, 1) + bytes([v, v, v, 255]) * (W * H)


class FakeRecorder:
    def __init__(self, clock):
        self.clock, self.began, self.durations = clock, None, {}

    def start(self):
        self.began = self.clock()

    def running(self):
        return True

    def stop(self, dest):
        with open(dest, "wb") as fh:
            fh.write(b"mp4")
        self.durations[os.path.basename(dest)] = int((self.clock() - self.began + 0.5) * 1000)


class FakeVideo:
    """gray: clip second at which the picture changes after each tap (None = never)."""
    ffmpeg = "ffmpeg"

    def __init__(self, rec, changes=()):
        self.rec, self.changes = rec, list(changes)

    def available(self):
        return True

    def cfr(self, src, dst, min_s=0):
        os.replace(src, dst)

    def probe(self, path):
        return {"w": W, "h": H, "fps": 30, "duration_ms": self.rec.durations[os.path.basename(path)]}

    def frames(self, path, start, dur, fps, width, height, pix):
        n = int(dur * fps)
        size = width * height * (3 if pix == "rgb24" else 1)
        for i in range(n):
            t = start + i / fps
            v = sum(1 for c in self.changes if c <= t) * 60 % 250
            yield bytes([v]) * size


def screens():
    title = el("Invoices", (10, 70, 100, 20), "View", clickable=False)
    return {
        "home": [title, el("New invoice", (10, 400, 100, 40))],
        "form": [el("Customer", (10, 70, 190, 30), "EditText"),
                 el("billing@example.com", (10, 120, 190, 20), "View", clickable=False),
                 el("Save draft", (10, 400, 100, 40))],
        "done": [el("Draft saved", (10, 70, 190, 30), "View", clickable=False)],
    }


MOVES = {("home", "New invoice"): "form", ("form", "Save draft"): "done"}


def flow(**kw):
    d = {"app": "com.example.invoices", "strings": ["app_en.arb"], "preflight": {"first": {"l10n": "invoices"}},
         "steps": [
             {"id": "open", "scene": "s01", "do": "tap", "target": {"l10n": "newInvoice"},
              "expect": {"l10n": "saveDraft"}},
             {"id": "name", "scene": "s01", "do": "tap", "target": {"cls": "EditText"}},
             {"id": "fill", "scene": "s02", "do": "type", "text": "Sup3rSecret"},
             {"id": "save", "scene": "s02", "do": "tap", "target": {"l10n": "saveDraft"},
              "expect": {"text": "Draft saved"}}]}
    d.update(kw)
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.clock = Clock()
        self.d = FakeDriver(self.clock, screens(), dict(MOVES))
        self.rec = FakeRecorder(self.clock)
        self.video = FakeVideo(self.rec)
        self.write("app_en.arb", STRINGS)

    def path(self, *p):
        return os.path.join(self.tmp, *p)

    def write(self, name, obj):
        with open(self.path(name), "w", encoding="utf-8") as fh:
            fh.write(obj if isinstance(obj, str) else json.dumps(obj))

    def read(self, *p):
        with open(self.path(*p), encoding="utf-8") as fh:
            return fh.read()

    def json(self, *p):
        return json.loads(self.read(*p))

    def go(self, f, *argv):
        self.write("flow.json", f)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fr.main([self.path("flow.json"), *argv], driver=self.d, recorder=self.rec,
                           video=self.video, clock=self.clock, sleep=self.clock.sleep)
        self.out, self.err = out.getvalue(), err.getvalue()
        return code

    def markers(self, type=None, scene=None):
        return [m for m in self.json("run", "events.json")["markers"]
                if (type is None or m["type"] == type) and (scene is None or m["scene"] == scene)]

    def all_output(self):
        text = self.out + self.err
        for name in os.listdir(self.path("run")):
            if not name.endswith(".png"):
                text += self.read("run", name)
        return text


class Check(Base):
    def bad(self, f, *needles):
        self.assertEqual(self.go(f, "check"), 2, self.out + self.err)
        for n in needles:
            self.assertIn(n, self.err)

    def one(self, **step):
        base = {"id": "a", "scene": "s01", "do": "tap", "target": {"text": "OK"}}
        base.update(step)
        return flow(steps=[base])

    def test_good_flow_and_template(self):
        self.assertEqual(self.go(flow(), "check"), 0, self.err)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(fr.main([TEMPLATE, "check"]), 0, out.getvalue())

    def test_no_copy_or_approval_in_flow(self):
        self.bad(self.one(caption="Hi"), "caption")
        self.bad(self.one(approved=True), "approved", "--approved")

    def test_scenes_required_contiguous_in_order(self):
        self.bad(self.one(scene=None), "scene")
        s = flow()["steps"]
        self.bad(flow(steps=[s[2], s[0]]), "order")
        self.bad(flow(steps=[s[0], s[2], dict(s[1])]), "order")

    def test_consequential_words_need_danger(self):
        for target in ({"l10n": "sendInvoice"}, {"text": "Pay now"}, {"id": "btn_delete"},
                       {"l10n": "xacNhan"}, {"text": "Thanh toán"}, {"id": "checkoutButton"}):
            self.bad(self.one(target=target), "danger")
        self.assertEqual(self.go(self.one(target={"text": "Postcard"}), "check"), 0, self.err)

    def test_consequential_start_step_is_covered(self):
        self.bad(flow(start=[{"id": "s0", "do": "tap", "target": {"l10n": "sendInvoice"}}]), "s0", "danger")

    def test_danger_values(self):
        self.bad(self.one(danger="none"), "why")
        self.bad(self.one(danger="maybe"), "danger")
        self.assertEqual(self.go(self.one(target={"text": "Pay"}, danger="none", why="opens a tab"), "check"), 0)

    def test_other_platforms_refused(self):
        self.write("demo.yaml", "version: 1\nplatform: ios\n")
        self.bad(flow(), "ios", "scenes.ios")

    def test_non_ascii_type_and_unknown_key(self):
        self.bad(flow(steps=[{"id": "a", "scene": "s01", "do": "type", "text": "Xin chào"}]), "ASCII")
        self.bad(flow(steps=[{"id": "a", "scene": "s01", "do": "key", "key": "rm"}]), "key")


class SubmitKeys(Base):
    """Enter and friends submit forms: gated like a consequential tap."""

    def key_flow(self, key, **kw):
        return flow(steps=[dict({"id": "go", "scene": "s01", "do": "key", "key": key}, **kw)])

    def test_submit_keys_need_danger(self):
        for key in ("enter", "KEYCODE_ENTER", "66", "KEYCODE_NUMPAD_ENTER", "160", "KEYCODE_DPAD_CENTER",
                    "KEYCODE_SEARCH", "KEYCODE_SPACE"):
            self.assertEqual(self.go(self.key_flow(key), "check"), 2, key)
            self.assertIn("danger", self.err)
        for key in ("back", "KEYCODE_DPAD_DOWN", "KEYCODE_MOVE_END", "tab"):
            self.assertEqual(self.go(self.key_flow(key), "check"), 0, key + self.err)

    def test_start_step_is_covered(self):
        f = flow(start=[{"id": "s0", "do": "key", "key": "enter"}])
        self.assertEqual(self.go(f, "check"), 2)
        self.assertIn("s0", self.err)

    def test_none_needs_why_and_others_need_approval(self):
        self.assertEqual(self.go(self.key_flow("enter", danger="none"), "check"), 2)
        self.assertEqual(self.go(self.key_flow("enter", danger="none", why="search box"), "run", "--fast"), 0, self.err)
        self.d.actions = []
        self.assertEqual(self.go(self.key_flow("enter", danger="send"), "run", "--fast"), 0, self.err)
        self.assertEqual(self.d.actions, [])
        self.assertEqual(self.go(self.key_flow("enter", danger="send"), "run", "--record", "--fast"), 2)
        self.assertEqual(self.d.actions, [])
        self.assertEqual(self.go(self.key_flow("enter", danger="send"), "run", "--record", "--fast",
                                 "--approved", "go"), 0, self.err)
        self.assertEqual(self.d.actions, [("key", "enter")])

    def test_typed_newline_refused(self):
        f = flow(steps=[{"id": "a", "scene": "s01", "do": "type", "text": "Sup3rSecret\n"}])
        self.assertEqual(self.go(f, "check"), 2)
        self.assertIn("newline", self.err)
        self.assertNotIn("Sup3rSecret", self.out + self.err)


class Danger(Base):
    def send_flow(self):
        self.d.screens["form"].append(el("Send invoice", (10, 340, 100, 40)))
        s = flow()["steps"]
        return flow(steps=[s[0], {"id": "send", "scene": "s01", "do": "tap",
                                  "target": {"l10n": "sendInvoice"}, "danger": "send"}])

    def test_unapproved_refused_before_any_action(self):
        self.assertEqual(self.go(self.send_flow(), "run", "--record", "--fast"), 2)
        self.assertIn("send", self.err)
        self.assertEqual(self.d.actions, [])

    def test_approved_runs(self):
        self.assertEqual(self.go(self.send_flow(), "run", "--fast", "--rehearse-danger", "send"), 0, self.err)
        self.assertIn(("tap", "Send invoice"), self.d.actions)

    def test_resolved_element_is_checked_before_the_tap(self):
        self.d.screens["home"][1] = el("Pay now", (10, 400, 100, 40))
        f = flow(steps=[{"id": "a", "scene": "s01", "do": "tap", "target": {"xy": [50, 420]}}])
        self.assertEqual(self.go(f, "run", "--fast"), 10)
        self.assertIn("danger", self.err)
        self.assertEqual(self.d.actions, [])


class Rehearsal(Base):
    """A consequential step never happens twice just because we rehearse."""

    def send_flow(self, start=False):
        self.d.screens["form"].append(el("Send invoice", (10, 340, 100, 40)))
        s = flow()["steps"]
        send = {"id": "send", "do": "tap", "target": {"l10n": "sendInvoice"}, "danger": "send"}
        if start:
            return flow(start=[send], steps=s)
        return flow(steps=[s[0], s[1], dict(send, scene="s02"), dict(s[2], scene="s02")])

    def sends(self):
        return self.d.actions.count(("tap", "Send invoice"))

    def test_stops_before_the_danger_step(self):
        self.assertEqual(self.go(self.send_flow(), "run", "--fast"), 0, self.err)
        self.assertIn("REHEARSED up to name; not rehearsed: send, fill", self.out)
        self.assertEqual(self.json("run", "summary.json")["not_rehearsed"], ["send", "fill"])
        self.assertEqual((self.sends(), [a[0] for a in self.d.actions]), (0, ["tap", "tap"]))
        self.assertFalse(os.path.exists(self.path("run", "performed.json")))

    def test_start_step_is_covered(self):
        self.assertEqual(self.go(self.send_flow(start=True), "run", "--fast"), 0, self.err)
        self.assertIn("REHEARSED up to (start); not rehearsed: send, open", self.out)
        self.assertEqual(self.d.actions, [])

    def test_approved_without_record_is_usage(self):
        self.assertEqual(self.go(self.send_flow(), "run", "--fast", "--approved", "send"), 2)
        self.assertIn("--rehearse-danger", self.err)
        self.assertEqual(self.d.actions, [])

    def test_performed_is_persisted_and_needs_repeat(self):
        f = self.send_flow()
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--approved", "send"), 0, self.err)
        done = self.json("run", "performed.json")["performed"]
        self.assertEqual([(x["id"], x["danger"], sorted(x)) for x in done],
                         [("send", "send", ["at", "danger", "id"])])
        for argv in (("--record", "--approved", "send"), ("--record", "--approved", "send", "--from", "send"),
                     ("--rehearse-danger", "send")):
            self.d.actions = []
            self.assertEqual(self.go(f, "run", "--fast", *argv), 2, argv)
            self.assertIn("--repeat", self.err)
            self.assertEqual(json.loads(self.err.strip().splitlines()[-1])["performed"], ["send"])
            self.assertEqual(self.d.actions, [])
        self.assertEqual(self.go(f, "run", "--fast"), 0, self.err)  # a plain rehearsal stays fine
        self.d.actions = []
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--approved", "send", "--repeat", "send"), 0, self.err)
        self.assertEqual(self.sends(), 1)
        self.assertEqual(len(self.json("run", "performed.json")["performed"]), 2)

    def test_range_before_the_danger_step_needs_no_repeat(self):
        f = self.send_flow()
        self.go(f, "run", "--record", "--fast", "--approved", "send")
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--to", "name"), 0, self.err)

    def test_failure_after_a_danger_step_reports_it(self):
        f = self.send_flow()
        f["steps"][3]["expect"] = {"text": "Never"}
        f["steps"][3]["timeout_ms"] = 500
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--approved", "send"), 10)
        self.assertEqual(json.loads(self.err.strip().splitlines()[-1])["performed"], ["send"])
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--approved", "send", "--from", "fill"), 2)
        self.assertEqual(self.sends(), 1)


class Record(Base):
    def test_events_shape(self):
        self.assertEqual(self.go(flow(), "run", "--record"), 0, self.err)
        ev = self.json("run", "events.json")
        self.assertEqual((ev["schema"], ev["platform"], ev["retries"]), (1, "android", {}))
        self.assertEqual(ev["bbox_space"], {"unit": "px", "frame": [W, H], "scale": 1.0, "origin": [0, 0]})
        self.assertEqual(sorted(ev["clips"]), ["s01", "s02"])
        a, b = ev["clips"]["s01"], ev["clips"]["s02"]
        self.assertEqual(a["file"], "media/take-1.raw.mp4")
        self.assertEqual(a["file"], b["file"])
        self.assertLess(a["offset_ms"], b["offset_ms"])
        self.assertEqual(set(a), {"file", "w", "h", "fps", "scale", "offset_ms", "duration_ms"})
        ends = self.markers("scene_end", "s01")[0]["t"]
        self.assertAlmostEqual(a["offset_ms"] + ends, b["offset_ms"], delta=2)
        self.assertEqual([m["t"] for m in self.markers("scene_start")], [0, 0])
        self.assertEqual(len(self.markers("tap")), 3)
        self.assertEqual(self.markers("key")[0]["label"], "typed 11 chars")

    def test_measure_marker(self):
        f = flow()
        f["steps"][0]["measure"] = {"save": {"l10n": "saveDraft"}, "top": [0, 0, W, 50]}
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        got = {m["label"]: m["bbox"] for m in self.markers("measure", "s01")}
        self.assertEqual(got, {"save": [10, 400, 100, 40], "top": [0, 0, W, 50]})

    def test_offset_estimated_from_taps(self):
        f = flow()  # a tap counts only with a moment of still screen before it
        f["steps"].insert(0, {"id": "lead", "scene": "s01", "do": "wait", "no_touch_ms": 500})
        self.go(f, "run", "--record")
        takes = [json.loads(x) for x in self.read("run", "steps.jsonl").splitlines()]
        taps = [x["nominal"] for x in takes if x.get("event") == "action" and x["kind"] == "tap"]
        base = self.json("run", "events.json")["clips"]["s01"]["offset_ms"]
        shutil.rmtree(self.path("run"))
        shutil.rmtree(self.path("media"))
        self.setUp_again([t + 0.4 for t in taps])
        self.go(f, "run", "--record")
        meta = [json.loads(x) for x in self.read("run", "steps.jsonl").splitlines()]
        take = [x for x in meta if x.get("event") == "take"][0]
        self.assertAlmostEqual(take["shift_s"], 0.4, delta=0.1)
        self.assertEqual(take["confidence"], "high")
        self.assertAlmostEqual(self.json("run", "events.json")["clips"]["s01"]["offset_ms"],
                               base - 500 + 400, delta=120)

    def test_no_change_seen_reports_confidence_none(self):
        self.go(flow(), "run", "--record")
        meta = [json.loads(x) for x in self.read("run", "steps.jsonl").splitlines()]
        take = [x for x in meta if x.get("event") == "take"][0]
        self.assertEqual((take["confidence"], take["shift_s"]), ("none", 0.5))

    def test_transition_sheets_listed(self):
        self.go(flow(), "run", "--record")
        summary = self.json("run", "summary.json")
        self.assertTrue(summary["transitions"])
        for p in summary["transitions"]:
            self.assertIn(p, self.out)
            with open(self.path(p), "rb") as fh:
                head = fh.read(24)
            self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
            w, h = struct.unpack(">II", head[16:24])
            self.assertLessEqual(max(w, h), 2000)

    def test_sheets_cover_until_the_next_action(self):
        """A name that shows after the screen already looked still (loading, then a flash)."""
        f = flow()
        f["steps"] = f["steps"][:2]
        f["steps"][0]["hold_ms"] = 4000
        self.go(flow(steps=f["steps"]), "run", "--record")
        tap = [json.loads(x) for x in self.read("run", "steps.jsonl").splitlines()
               if '"action"' in x][0]["nominal"]
        for d in ("run", "media"):
            shutil.rmtree(self.path(d))
        self.setUp_again([tap + 0.5 + 2.95])  # 0.5 = assumed shift: 3 s after the tap, long after stillness
        labels, real = [], fr.write_sheet
        self.addCleanup(setattr, fr, "write_sheet", real)
        fr.write_sheet = lambda path, cells, *a: (labels.extend(c[0] for c in cells), real(path, cells, *a))
        self.assertEqual(self.go(flow(steps=f["steps"]), "run", "--record"), 0, self.err)
        self.assertIn("open +3.0s", labels)
        self.assertIn("s01 start", [x[:9] for x in labels])

    def setUp_again(self, changes):
        self.clock = Clock()
        self.d = FakeDriver(self.clock, screens(), dict(MOVES))
        self.rec = FakeRecorder(self.clock)
        self.video = FakeVideo(self.rec, changes)

    def test_new_take_only_at_scene_boundary(self):
        self.assertEqual(self.go(flow(take_max_s=1), "run", "--record"), 0, self.err)
        clips = self.json("run", "events.json")["clips"]
        self.assertEqual([clips[s]["file"] for s in ("s01", "s02")],
                         ["media/take-1.raw.mp4", "media/take-2.raw.mp4"])

    def test_scene_over_the_recorder_limit_fails(self):
        f = flow()
        f["steps"][0]["hold_ms"] = 200000
        self.assertEqual(self.go(f, "run", "--record"), 10)
        self.assertIn("split the scene", self.err)


class Resume(Base):
    """Defect 1."""

    def broken(self):
        f = flow()
        f["steps"][3]["expect"] = {"text": "Never"}
        f["steps"][3]["timeout_ms"] = 1000
        return f

    def test_failure_line_and_only_complete_scenes(self):
        self.assertEqual(self.go(self.broken(), "run", "--record"), 10)
        line = json.loads(self.err.strip().splitlines()[-1])
        self.assertEqual((line["error_class"], line["scene"], line["step"], line["screenshot"]),
                         ("step", "s02", "save", "run/fail.png"))
        self.assertEqual(sorted(self.json("run", "events.json")["clips"]), ["s01"])
        self.assertEqual({m["scene"] for m in self.markers()}, {"s01"})

    def test_resume_keeps_takes_and_restarts_the_scene(self):
        self.go(self.broken(), "run", "--record")
        first = self.json("run", "events.json")["clips"]["s01"]
        self.d.cur = "form"
        n = len(self.d.actions)
        self.assertEqual(self.go(flow(), "run", "--record", "--from", "save"), 0, self.err)
        self.assertIn("start of scene s02", self.out)
        self.assertEqual(self.d.actions[n][0], "type")
        clips = self.json("run", "events.json")["clips"]
        self.assertEqual(clips["s01"], first)
        self.assertEqual(clips["s02"]["file"], "media/take-2.raw.mp4")
        self.assertTrue(os.path.exists(self.path("media", "take-1.raw.mp4")))
        self.assertFalse(os.path.exists(self.path("run", "fail.txt")))
        self.assertFalse(os.path.exists(self.path("run", "fail.png")))
        done = [json.loads(x) for x in self.read("run", "steps.jsonl").splitlines()]
        self.assertEqual([x["step"] for x in done if "do" in x], ["open", "name", "fill", "save"])

    def test_to_with_record_finishes_the_scene(self):
        self.assertEqual(self.go(flow(), "run", "--record", "--to", "open"), 0, self.err)
        self.assertIn("end of scene s01", self.out)
        self.assertEqual(sorted(self.json("run", "events.json")["clips"]), ["s01"])
        self.assertEqual(len(self.markers("tap")), 2)

    def test_unknown_step_is_usage(self):
        self.assertEqual(self.go(flow(), "run", "--from", "nope"), 2)


class RecordExtras(Base):
    def test_scrolled_away_item_covers_the_path(self):
        self.d.screens["end"] = [el("Totals", (10, 70, 100, 20), "View", clickable=False)]
        self.d.moves[("form", "swipe")] = "end"
        f = flow()
        f["steps"] = f["steps"][:1] + [{"id": "down", "scene": "s01", "do": "scroll"}]
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        boxes = [m["bbox"] for m in self.markers("sensitive", "s01")]
        self.assertEqual(boxes, [[10, 120, 190, 20], [10, 120, 190, 20], [10, 0, 190, H], [10, 0, 190, H], None])

    def test_preflight_failure_is_environment(self):
        self.assertEqual(self.go(flow(app="com.other.app"), "run"), 20)
        line = json.loads(self.err.strip().splitlines()[-1])
        self.assertEqual((line["error_class"], line["step"]), ("environment", "preflight"))


class Sensitive(Base):
    def test_attributed_to_the_screen_where_seen(self):  # defect 2
        self.assertEqual(self.go(flow(), "run", "--fast"), 0, self.err)
        found = self.json("run", "sensitive.json")
        self.assertEqual([(x["step"], x["kind"]) for x in found], [("open", "email")])
        self.assertNotIn("billing@example.com", self.all_output())

    def test_marker_times(self):
        self.go(flow(), "run", "--record")
        tap = self.markers("tap", "s01")[0]["t"]
        first, = self.markers("sensitive", "s01")
        self.assertLessEqual(first["t"], tap)
        self.assertGreater(first["t"], tap - 200)
        self.assertEqual(first["bbox"], [10, 120, 190, 20])
        again, gone = self.markers("sensitive", "s02")
        self.assertEqual((again["t"], again["label"]), (0, first["label"]))
        self.assertIsNone(gone["bbox"])
        self.assertGreater(gone["t"], self.markers("tap", "s02")[0]["t"])

    def test_expected_items_and_not_seen(self):
        f = flow()
        f["steps"][0]["sensitive"] = [{"label": "customer", "target": {"cls": "EditText"}},
                                      {"label": "tax id", "target": {"text": "TX-1"}},
                                      {"label": "logo", "target": [0, 200, 50, 50]}]
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        labels = {m["label"] for m in self.markers("sensitive", "s01")}
        self.assertTrue({"customer", "logo"} <= labels)
        self.assertEqual(self.json("run", "summary.json")["not_seen"], ["tax id"])
        self.assertIn("not_seen", self.out)
        self.assertIsNone(self.markers("sensitive", "s02")[-1]["bbox"])

    def test_content_arriving_after_stillness_is_marked(self):
        self.d.screens["late"] = [el("late@example.com", (10, 200, 190, 20), "View", clickable=False)]
        real = self.clock.sleep

        def sleep(s):  # the screen changes during the hold, without any action
            if s >= 4:
                self.d.cur = "late"
            real(s)
        self.clock.sleep = sleep
        f = flow(steps=[{"id": "a", "scene": "s01", "do": "hold", "hold_ms": 4000}])
        self.assertEqual(self.go(f, "run", "--record"), 0, self.err)
        self.assertEqual([m["bbox"] for m in self.markers("sensitive")], [[10, 200, 190, 20]])

    def test_typed_value_never_logged(self):
        self.d.screens["form"][0] = el("", (10, 70, 190, 30), "EditText", password=True, text="Sup3rSecret")
        f = flow()
        f["steps"][3]["expect"] = {"text": "Never"}
        f["steps"][3]["target"] = {"l10n": "saveDraft"}
        f["steps"][3]["timeout_ms"] = 500
        self.d.moves.pop(("form", "Save draft"))
        self.assertEqual(self.go(f, "run", "--record"), 10)
        self.assertNotIn("Sup3rSecret", self.all_output())


class EmptyScreens(Base):
    """Defect 3."""

    def one(self, **kw):
        self.d.screens["home"].append(el("No invoices yet", (10, 200, 190, 30), "View", clickable=False))
        return flow(steps=[dict({"id": "a", "scene": "s01", "do": "hold"}, **kw)])

    def test_empty_selector_fails(self):
        self.assertEqual(self.go(self.one(empty={"l10n": "invoiceEmptyTitle"}), "run", "--fast"), 10)
        self.assertIn("empty", self.err)

    def test_warns_on_empty_state_strings(self):
        self.assertEqual(self.go(self.one(), "run", "--fast"), 0, self.err)
        self.assertIn("invoiceEmptyTitle", self.out)
        self.assertEqual(self.json("run", "summary.json")["warnings"][0]["step"], "a")

    def test_empty_ok_silences(self):
        self.assertEqual(self.go(self.one(empty_ok=True), "run", "--fast"), 0)
        self.assertEqual(self.json("run", "summary.json")["warnings"], [])


class KeysAndSpeed(Base):
    def test_key_times(self):  # defect 4
        f = flow(steps=[{"id": "a", "scene": "s01", "do": "key", "key": "KEYCODE_DPAD_DOWN", "times": 3}])
        self.assertEqual(self.go(f, "run", "--fast"), 0, self.err)
        self.assertEqual(self.d.actions, [("key", "KEYCODE_DPAD_DOWN")] * 3)

    def test_unchanged_picture_reuses_the_dump(self):  # defect 5
        f = flow(steps=[{"id": "a", "scene": "s01", "do": "hold", "hold_ms": 100},
                        {"id": "b", "scene": "s01", "do": "scroll_to", "target": {"l10n": "newInvoice"},
                         "expect": {"l10n": "invoices"}, "hold_ms": 100}], preflight={})
        self.assertEqual(self.go(f, "run"), 0, self.err)
        self.assertEqual(self.d.dumps, 1)
        self.assertEqual(set(self.json("run", "summary.json")["time_s"]), {"dump", "settle", "hold", "other"})

    def test_stillness_threshold(self):
        a = fr.sample(struct.pack("<III", W, H, 1) + bytes(4) * (W * H), 0)
        raw = bytearray(struct.pack("<III", W, H, 1) + bytes(4) * (W * H))
        self.assertEqual(fr.moved(a, fr.sample(bytes(raw), 0)), 0)
        raw[12:12 + 40 * W * 4] = b"\xff" * (40 * W * 4)  # status bar strip only
        self.assertEqual(fr.moved(fr.sample(struct.pack("<III", W, H, 1) + bytes(4) * (W * H), 60),
                                  fr.sample(bytes(raw), 60)), 0)
        raw[-W * 100 * 4:] = b"\xff" * (W * 100 * 4)
        self.assertGreater(fr.moved(fr.sample(struct.pack("<III", W, H, 1) + bytes(4) * (W * H), 60),
                                    fr.sample(bytes(raw), 60)), 0.2)


class SceneScriptGuard(unittest.TestCase):
    """The reference Ctx of platform-automation (copied to demo_ctx.py) applies the same danger rule."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        skill = os.path.join(os.path.dirname(os.path.dirname(HERE)), "skills", "platform-automation", "SKILL.md")
        with open(skill, encoding="utf-8") as fh:
            code = fh.read().split("```python\n", 1)[1].split("```", 1)[0]
        self.ns = {"__file__": os.path.join(self.tmp, "demo_ctx.py")}
        exec(code, self.ns)

    def ctx(self, **kw):
        return self.ns["Ctx"]("s01", None, **kw)

    def performed(self):
        path = os.path.join(self.tmp, "run", "performed.json")
        if not os.path.exists(path):
            return []
        with open(path) as fh:
            return [x["id"] for x in json.load(fh)["performed"]]

    def test_dry_run_stops_before_the_action(self):
        with self.assertRaises(self.ns["Rehearsed"]):
            self.ctx(dry=True).danger("send-invoice", "send")
        self.ctx(dry=True).danger("open-sheet", "none")
        self.assertEqual(self.performed(), [])

    def test_live_needs_approval_and_repeat(self):
        with self.assertRaises(self.ns["NotApproved"]):
            self.ctx().danger("send-invoice", "send")
        self.ctx(approved=["send-invoice"]).danger("send-invoice", "send")
        self.assertEqual(self.performed(), ["send-invoice"])
        for kw in ({"approved": ["send-invoice"]}, {"dry": True, "rehearse": ["send-invoice"]}):
            with self.assertRaises(self.ns["NotApproved"]):
                self.ctx(**kw).danger("send-invoice", "send")
        self.ctx(approved=["send-invoice"], repeat=["send-invoice"]).danger("send-invoice", "send")
        self.assertEqual(self.performed(), ["send-invoice"] * 2)

    def test_broken_performed_json_is_refused(self):
        os.makedirs(os.path.join(self.tmp, "run"))
        for bad in ('{"performed": {}}', '{"performed": ["x"]}', "{"):
            with open(os.path.join(self.tmp, "run", "performed.json"), "w") as fh:
                fh.write(bad)
            with self.assertRaises(self.ns["NotApproved"], msg=bad):
                self.ctx(approved=["send-invoice"]).danger("send-invoice", "send")


def view(label, y, **kw):
    return el(label, (10, y, 190, 20), "View", clickable=False, **kw)


class Review(Base):
    """One test per finding of the independent review."""

    def step(self, **kw):
        return flow(steps=[dict({"id": "a", "scene": "s01", "do": "tap"}, **kw)])

    def boxes(self, prefix, scene=None):
        return [m["bbox"] for m in self.markers("sensitive", scene) if m["label"].startswith(prefix)]

    def labels(self, prefix):
        return {m["label"] for m in self.markers("sensitive") if m["label"].startswith(prefix)}

    def on_long_sleep(self, screen, at_least):
        """The screen changes during a long wait, without any action."""
        real = self.clock.sleep

        def sleep(s):
            if s >= at_least:
                self.d.cur = screen
            real(s)
        self.clock.sleep = sleep

    def test_f1_resume_keeps_earlier_declarations(self):
        self.d.screens["form"].append(view("Nguyen An", 200))
        self.d.screens["done"].append(view("Nguyen An", 200))
        f = flow()
        f["steps"][0]["sensitive"] = [{"label": "customer", "target": {"text": "Nguyen An"}}]
        self.d.cur = "form"
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--from", "fill"), 0, self.err)
        self.assertEqual(self.boxes("customer", "s02")[0], [10, 200, 190, 20])

    def test_f2_every_node_containing_the_text(self):
        self.d.screens["form"] += [view("Nguyễn An", 200), view("Invoice for NGUYEN AN", 250),
                                   view("nguyen\u00a0an, 2 invoices", 280)]
        f = flow()
        f["steps"] = f["steps"][:1]
        f["steps"][0]["sensitive"] = [{"label": "name", "target": {"text": "Nguyen An"}}]
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        self.assertEqual(sorted(b[1] for b in self.boxes("name")), [200, 250, 280])

    def test_f3_same_label_two_targets(self):
        self.d.screens["form"].append(view("Nguyen An", 200))
        self.d.screens["done"].append(view("Binh Le", 300))
        f = flow()
        f["steps"][0]["sensitive"] = [{"label": "name", "target": {"text": "Nguyen An"}},
                                      {"label": "name", "target": [0, 0, 20, 20]}]
        f["steps"][3]["sensitive"] = [{"label": "name", "target": {"text": "Binh Le"}}]
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        self.assertEqual(self.labels("name"), {"name", "name#2", "name#3"})
        self.assertIn([10, 300, 190, 20], self.boxes("name"))

    def test_f4_incoming_item_is_covered_from_the_edge(self):
        box, path = [10, 100, 190, 20], [10, 0, 190, H]
        for way in ("down", "up"):
            self.setUp()
            self.d.screens["form"] = [el("Customer", (10, 70, 190, 30), "EditText")]
            self.d.screens["end"] = [view("new@example.com", 100)]
            self.d.moves[("form", "swipe")] = "end"
            f = flow()
            f["steps"] = f["steps"][:1] + [{"id": "down", "scene": "s01", "do": "scroll", "way": way}]
            f["steps"][0].pop("expect")
            self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
            self.assertEqual(self.boxes("email"), [path, path, box], way)

    def test_f5_every_node_under_the_tap(self):
        cases = [
            ([el("", (10, 300, 190, 40), id="x:id/action_row"),
              el("", (100, 310, 60, 20), "TextView", clickable=False, text="Send")], {"id": "action_row"}),
            ([el("Send", (10, 300, 190, 60)), el("", (20, 310, 20, 20), "ImageView", id="x:id/icon")],
             {"xy": [30, 320]}),
            ([el("Invoice 12", (10, 300, 190, 40), "View"), el("Delete", (90, 300, 40, 40))], {"text": "Invoice 12"}),
            ([view("Row", 300), el("Delete", (170, 300, 20, 20))], {"text": "Row"}),  # a descendant
        ]
        for els, target in cases:
            self.setUp()
            self.d.screens["home"] = [view("Invoices", 70)] + els
            self.assertEqual(self.go(self.step(target=target), "run", "--fast"), 10, target)
            self.assertIn("danger", self.err, target)
            self.assertEqual([x for x in self.d.actions if x[0] == "tap"], [], target)
        self.setUp()  # a near full-screen container says nothing about the button
        self.d.screens["home"] = [el("Delete draft?", (0, 0, W, H), "View"), view("Invoices", 70),
                                  el("Keep it", (10, 300, 100, 40))]
        self.assertEqual(self.go(self.step(target={"text": "Keep it"}), "run", "--fast"), 0, self.err)

    def test_f6_one_approval_one_input(self):
        for step in ({"do": "key", "key": "enter"}, {"do": "scroll", "way": "left"}):
            bad = dict({"id": "go", "scene": "s01", "times": 3, "danger": "send"}, **step)
            self.assertEqual(self.go(flow(steps=[bad]), "check"), 2)
            self.assertIn("times", self.err)

    def test_f7_record_to_keeps_the_other_scenes(self):
        self.go(flow(), "run", "--record", "--fast")
        second = self.json("run", "events.json")["clips"]["s02"]
        self.d.cur = "home"
        self.assertEqual(self.go(flow(), "run", "--record", "--fast", "--to", "open"), 0, self.err)
        clips = self.json("run", "events.json")["clips"]
        self.assertEqual(sorted(clips), ["s01", "s02"])
        self.assertEqual(clips["s02"], second)

    def test_f8_an_animated_screen_gives_no_confidence(self):
        self.video = FakeVideo(self.rec, [i / 10 for i in range(600)])
        self.go(flow(), "run", "--record")
        offset, = self.json("run", "summary.json")["offset"]
        self.assertEqual((offset["shift_s"], offset["confidence"]), (0.5, "none"))

    def test_f9_words(self):
        for text in ("btn_xoa", "btnSend", "Thanh\u00a0toán", "Thanh toan", "Chuyển tiền", "Chuyển khoản",
                     "Mua ngay", "Nạp", "Rút tiền", "Hủy", "XAC NHAN"):
            self.assertEqual(self.go(self.step(target={"text": text}), "check"), 2, text)
        for text in ("Đang tải", "Mùa hè", "Postcard", "Đà Nẵng"):
            self.assertEqual(self.go(self.step(target={"text": text}), "check"), 0, text + self.err)

    def test_accented_names_are_not_danger_words(self):
        for text in ("Đạt Trần", "Huy Đỗ", "Trần Dat", "Mùa thu"):
            self.assertEqual(self.go(self.step(target={"text": text}), "check"), 0, text + self.err)
        for text in ("Dat hang", "Đặt hàng", "Huy don", "Đà Nẵng - đặt xe"):
            self.assertEqual(self.go(self.step(target={"text": text}), "check"), 2, text)
        self.assertEqual(self.go(self.step(target={"id": "btn_thanh_toan"}), "check"), 2)

    def test_f9_unreadable_target_must_be_declared(self):
        self.d.screens["home"] = [view("Invoices", 70), el("", (10, 300, 40, 40), "ImageButton")]
        self.assertEqual(self.go(self.step(target={"cls": "ImageButton"}), "run", "--fast"), 10)
        self.assertIn("danger", self.err)
        self.assertEqual(self.d.actions, [])
        f = self.step(target={"cls": "ImageButton"}, danger="none", why="opens the menu")
        self.assertEqual(self.go(f, "run", "--fast"), 0, self.err)

    def test_f9_row_swipe_must_be_declared(self):
        bad = {"id": "sw", "scene": "s01", "do": "scroll", "way": "left", "in": {"text": "New invoice"}}
        self.assertEqual(self.go(flow(steps=[bad]), "check"), 2)
        self.assertIn("danger", self.err)
        self.assertEqual(self.go(flow(steps=[dict(bad, danger="none", why="carousel")]), "check"), 0)

    def test_f9_danger_none_words_are_shown(self):
        self.d.screens["home"][1] = el("Pay", (10, 400, 100, 40))
        f = self.step(target={"text": "Pay"}, danger="none", why="only opens a tab")
        self.assertEqual(self.go(f, "check"), 0)
        self.assertRegex(self.out, r"danger none: a .*'Pay'")
        self.assertEqual(self.go(f, "run", "--fast"), 0, self.err)
        self.assertRegex(self.out, r"danger none: a .*'Pay'")
        self.assertEqual(self.json("run", "summary.json")["danger_none"],
                         [{"step": "a", "word": "Pay", "why": "only opens a tab"}])

    def test_f10_integer_key_rejected(self):
        bad = {"id": "a", "scene": "s01", "do": "key", "key": 66, "danger": "send"}
        self.assertEqual(self.go(flow(steps=[bad]), "check"), 2)
        self.assertIn("key", self.err)

    def test_f11_broken_dump_is_environment(self):
        def broken():
            return md.parse_uiautomator("<hierarchy><node text='\x01'/></hierarchy>")
        self.d.snapshot = broken
        self.assertEqual(self.go(flow(), "run"), 20)

    def test_f12_no_screen_text_in_reports(self):
        self.d.screens["form"].append(view("Nguyen An", 200))
        f = flow()
        f["steps"][1]["expect"] = {"text": "jo@example.com"}
        f["steps"][1]["timeout_ms"] = 500
        self.assertEqual(self.go(f, "run", "--fast"), 10)
        report = self.read("run", "fail.txt") + self.err
        for secret in ("Nguyen An", "billing@example.com", "jo@example.com"):
            self.assertNotIn(secret, report)
        self.assertIn("l10n=saveDraft", report)  # app strings are named, so the step can be repaired
        self.setUp()
        self.d.screens["home"] = [view("Nguyen An", 200)]
        self.assertEqual(self.go(flow(), "run"), 20)
        self.assertNotIn("Nguyen", self.out + self.err)

    def test_f13_interrupt_keeps_the_take(self):
        def stop(text):
            raise KeyboardInterrupt
        self.d.type = stop
        with self.assertRaises(KeyboardInterrupt):
            self.go(flow(), "run", "--record", "--fast")
        self.assertTrue(os.path.exists(self.path("run", "aborted-1.mp4")))
        self.assertFalse(os.path.exists(self.path("run", "tmp")))

    def test_f14_stale_recorder_and_files_are_removed(self):
        calls = []
        real = self.d._shell
        self.d._shell = lambda command, timeout=30: calls.append(command) or ""
        fr.AdbRecorder(self.d, self.clock.sleep).cleanup()
        self.assertTrue(any(c.startswith("pkill") and "demo_studio_take" in c for c in calls))
        removed = [c for c in calls if c.startswith("rm ")]
        self.assertTrue(removed)
        for path in removed[0].split()[2:]:
            self.assertTrue(path.startswith("/sdcard/demo_studio_"), path)
        self.d._shell = real
        cleaned = []
        self.rec.cleanup = lambda keep_in=None: cleaned.append(len(self.d.actions))
        self.assertEqual(self.go(flow(), "run", "--record", "--fast"), 0, self.err)
        self.assertEqual(cleaned[0], 0)

    def test_f15_performed_json_is_checked(self):
        os.makedirs(self.path("run"))
        for bad in ({"performed": {}}, {"performed": ["send"]}, {"performed": [{"id": 1}]}, [], "{"):
            self.write("run/performed.json", bad)
            self.assertEqual(self.go(flow(), "run", "--fast"), 2, bad)
            self.assertIn("performed.json", self.err)

    def test_f18_offscreen_box_is_reported(self):
        f = flow()
        f["steps"][0]["sensitive"] = [{"label": "avatar", "target": [900, 900, 50, 50]}]
        self.assertEqual(self.go(f, "run", "--fast"), 0, self.err)
        summary = self.json("run", "summary.json")
        self.assertEqual(summary["not_seen"], ["avatar"])
        self.assertIn("avatar", json.dumps(summary["warnings"]))
        self.assertIn("WARN", self.out)

    # F19: behaviour no test pinned down
    def test_performed_is_written_before_the_input(self):
        def lost(target):
            raise md.EnvError("device offline")
        self.d.tap = lost
        f = self.step(target={"l10n": "newInvoice"}, danger="send")
        self.assertEqual(self.go(f, "run", "--record", "--approved", "a"), 20)
        self.assertEqual([x["id"] for x in self.json("run", "performed.json")["performed"]], ["a"])

    def test_failure_line_separates_this_run_from_history(self):
        f = flow()
        f["steps"][0].update(danger="send", expect={"text": "never"}, timeout_ms=300)
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--approved", "open"), 10)
        self.assertEqual(json.loads(self.err.strip().splitlines()[-1])["performed_now"], ["open"])
        self.d.cur = "form"
        f["steps"][2]["expect"] = {"text": "never"}
        f["steps"][2]["timeout_ms"] = 300
        self.assertEqual(self.go(f, "run", "--fast", "--from", "fill"), 10)
        line = json.loads(self.err.strip().splitlines()[-1])
        self.assertEqual(line["performed"], ["open"])
        self.assertNotIn("performed_now", line)

    def test_wait_with_danger_is_recorded(self):
        f = flow(steps=[{"id": "w", "scene": "s01", "do": "hold", "danger": "post"}])
        self.assertEqual(self.go(f, "run", "--record", "--fast", "--approved", "w"), 0, self.err)
        self.assertEqual([x["id"] for x in self.json("run", "performed.json")["performed"]], ["w"])

    def test_item_on_screen_when_the_scene_starts(self):
        self.d.screens["home"].append(view("kim@example.com", 200))
        self.d.screens["later"] = [view("Invoices", 70)]
        self.on_long_sleep("later", 4)
        f = flow(steps=[{"id": "w", "scene": "s01", "do": "wait", "no_touch_ms": 5000}])
        f["preflight"] = {}  # no first-screen poll: only the scene start can have seen it
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        self.assertEqual(self.markers("sensitive")[0]["t"], 0)

    def test_fixed_box_ends_with_its_step(self):
        f = flow()
        f["steps"][0]["sensitive"] = [{"label": "logo", "target": [0, 200, 50, 50]}]
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        self.assertEqual(self.boxes("logo"), [[0, 200, 50, 50], None])


class Moving(Base):
    """Content that moves must stay covered all the way, not only where it is read."""

    def row(self, name, y, x=10, width=190):
        return el(name, (x, y, width, 30), "View", clickable=False, id="x:id/customer_name")

    def run_scroll(self, before, after, **step):
        self.d.screens = {"home": [view("Customers", 70)] + before, "end": [view("Customers", 70)] + after}
        self.d.moves = {("home", "swipe"): "end"}
        step = dict({"id": "d", "scene": "s01", "do": "scroll",
                     "sensitive": [{"label": "name", "target": {"id": "customer_name"}}]}, **step)
        self.assertEqual(self.go(flow(preflight={}, steps=[step]), "run", "--record", "--fast"), 0, self.err)
        return self.markers("sensitive")

    def covered(self, markers, label):
        return [m["bbox"] for m in markers if m["label"] == label and m["bbox"]]

    def test_equal_rows_scrolled_by_one_row(self):
        got = self.run_scroll([self.row("An", 100), self.row("Binh", 300)],
                              [self.row("Binh", 100), self.row("Chi", 300)])
        for label in ("name", "name 2"):
            self.assertIn([10, 0, 190, H], self.covered(got, label))
        self.assertEqual(self.covered(got, "name")[-1], [10, 100, 190, 30])

    def test_uneven_rows(self):
        got = self.run_scroll([self.row("An", 100), self.row("Binh", 300)],
                              [self.row("Binh", 120), self.row("Chi", 330)])
        self.assertIn([10, 0, 190, H], self.covered(got, "name 2"))

    def test_item_leaving_and_entering(self):
        got = self.run_scroll([self.row("An", 100)], [view("An", 70), self.row("Binh", 300)])
        self.assertIn([10, 0, 190, H], self.covered(got, "name"))
        got = self.run_scroll_again([self.row("An", 100), view("x", 200)], [self.row("Chi", 120), self.row("Dung", 300)])
        self.assertIn([10, 0, 190, H], self.covered(got, "name 2"))

    def run_scroll_again(self, before, after):
        self.setUp()
        return self.run_scroll(before, after)

    def test_horizontal_carousel(self):
        got = self.run_scroll([self.row("An", 200, 10, 80), self.row("Binh", 200, 110, 80)],
                              [self.row("Binh", 200, 10, 80), self.row("Chi", 200, 110, 80)], way="left")
        for label in ("name", "name 2"):
            self.assertIn([0, 200, W, 30], self.covered(got, label))

    def test_multi_swipe_auto_scroll(self):
        pages = [[self.row("An", 100), self.row("Binh", 300)], [self.row("Binh", 100), self.row("Chi", 300)],
                 [self.row("Chi", 100), self.row("Dung", 300), el("Open", (10, 400, 100, 40))]]
        self.d.screens = {"p%d" % i: [view("Customers", 70)] + p for i, p in enumerate(pages)}
        self.d.start = self.d.cur = "p0"
        self.d.moves = {("p0", "swipe"): "p1", ("p1", "swipe"): "p2"}
        f = flow(preflight={}, steps=[{"id": "o", "scene": "s01", "do": "scroll_to", "target": {"text": "Open"},
                                       "sensitive": [{"label": "name", "target": {"id": "customer_name"}}]}])
        f["steps"][0]["target"] = {"id": "open_button"}
        self.d.screens["p2"][-1] = el("Open", (10, 400, 100, 40), id="x:id/open_button")
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        full = [m for m in self.markers("sensitive") if m["label"] == "name 2" and m["bbox"] == [10, 0, 190, H]]
        self.assertGreaterEqual(len({m["t"] for m in full}), 4)  # both swipes, start and end

    def test_fling_after_the_finger_lifts(self):
        real = self.d.snapshot

        def snapshot():
            els = real()
            if self.d.cur == "mid":
                self.d.cur = "end"  # still moving: the next read differs
            return els
        self.d.snapshot = snapshot
        self.d.screens = {"home": [view("Customers", 70), self.row("An", 300)],
                          "mid": [view("Customers", 70), self.row("An", 200)],
                          "end": [view("Customers", 70), self.row("An", 100), self.row("Binh", 400)]}
        self.d.moves = {("home", "swipe"): "mid"}
        f = flow(preflight={}, steps=[{"id": "d", "scene": "s01", "do": "scroll",
                                       "sensitive": [{"label": "name", "target": {"id": "customer_name"}}]}])
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        self.assertIn([10, 0, 190, H], self.covered(self.markers("sensitive"), "name 2"))

    def moved_without_swipe(self, before, after):
        self.d.screens = {"home": [view("Customers", 70)] + before, "later": [view("Customers", 70)] + after}
        real = self.clock.sleep

        def sleep(seconds):
            if seconds >= 4:
                self.d.cur = "later"
            real(seconds)
        self.clock.sleep = sleep
        f = flow(preflight={}, steps=[{"id": "w", "scene": "s01", "do": "wait", "no_touch_ms": 5000,
                                       "sensitive": [{"label": "name", "target": {"id": "customer_name"}}]}])
        self.assertEqual(self.go(f, "run", "--record", "--fast"), 0, self.err)
        return self.markers("sensitive")

    def test_reorder_without_swipe(self):
        got = self.moved_without_swipe([self.row("An", 100), self.row("Binh", 300)],
                                       [self.row("Binh", 100), self.row("An", 300)])
        for label in ("name", "name 2"):
            self.assertIn([10, 100, 190, 230], self.covered(got, label))

    def test_rows_inserted_while_loading(self):
        got = self.moved_without_swipe([self.row("An", 100), self.row("Binh", 200)],
                                       [self.row("Moi", 100), self.row("An", 200), self.row("Binh", 300)])
        for label in ("name", "name 2", "name 3"):
            self.assertIn([10, 100, 190, 230], self.covered(got, label))


class Leftover(Base):
    """A take still on the device is pulled before anything is removed."""

    def device(self, pull_fails):
        self.files, self.cmds = {"/sdcard/demo_studio_take.mp4"}, []
        real = self.d._adb

        def shell(command, timeout=30):
            self.cmds.append(command)
            if command.startswith("ls "):
                return "".join(f + "\n" for f in sorted(self.files))
            if command.startswith("rm "):
                self.files -= set(command.split()[2:])
            return ""

        def adb(*args, **kw):
            if args[0] != "pull":
                return real(*args, **kw)
            if pull_fails:
                raise md.EnvError("adb pull failed")
            with open(args[2], "wb") as fh:
                fh.write(b"old take")
        self.d._shell, self.d._adb = shell, adb
        os.makedirs(self.path("run"), exist_ok=True)
        rec = fr.AdbRecorder(self.d, self.clock.sleep)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rec.cleanup(self.path("run"))
        return rec, err.getvalue()

    def test_pulled_then_removed(self):
        rec, said = self.device(False)
        self.assertEqual(self.read("run", "aborted-device-1.mp4"), "old take")
        self.assertEqual(self.files, set())
        self.assertIn("run/aborted-device-1.mp4", said)

    def test_failed_pull_keeps_it_and_uses_another_name(self):
        rec, said = self.device(True)
        self.assertEqual(self.files, {"/sdcard/demo_studio_take.mp4"})
        self.assertNotEqual(rec.remote, "/sdcard/demo_studio_take.mp4")
        self.assertIn("demo_studio", rec.remote)
        self.assertIn("still on the device", said)

    def test_failed_listing_removes_nothing(self):
        cmds = []

        def shell(command, timeout=30):
            cmds.append(command)
            if command.startswith("ls "):
                raise md.EnvError("adb: device offline")
            return ""
        self.d._shell = shell
        with self.assertRaises(md.EnvError):
            fr.AdbRecorder(self.d, self.clock.sleep).cleanup(self.path("run"))
        self.assertEqual([c for c in cmds if c.startswith("rm ")], [])

    def test_waits_for_a_stopped_recorder_before_the_pull(self):
        t = self.clock()
        self.device(False)
        self.assertGreater(self.clock() - t, 0.79)

    def test_pull_failure_at_stop_keeps_the_take(self):
        self.device(True)
        rec = fr.AdbRecorder(self.d, self.clock.sleep)
        rec.proc = type("P", (), {"wait": lambda s, t=None: 0, "poll": lambda s: 0, "kill": lambda s: None})()
        self.cmds.clear()
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(md.EnvError):
            rec.stop(self.path("run", "take.mp4"))
        self.assertIn("still on the device", err.getvalue())
        self.assertEqual([c for c in self.cmds if c.startswith("rm ")], [])


class Ffmpeg(unittest.TestCase):
    def test_every_call_has_nostdin_and_y(self):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            import subprocess
            return subprocess.CompletedProcess(cmd, 0, "", "Duration: 00:00:02.50, start: 0\n"
                                               " Stream #0:0: Video: h264, yuv420p, 1080x2400, 30 fps")
        v = fr.Video(ffmpeg="ffmpeg", ffprobe=None, runner=run)
        v.cfr("a.mp4", "b.mp4")
        self.assertEqual(v.probe("b.mp4"), {"w": 1080, "h": 2400, "fps": 30, "duration_ms": 2500})
        self.assertTrue(calls)
        for c in calls:
            self.assertIn("-nostdin", c)
            self.assertIn("-y", c)

    def test_png_writer(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        p = os.path.join(d, "a.png")
        fr.write_png(p, 2, 1, bytes([255, 0, 0, 0, 255, 0]))
        with open(p, "rb") as fh:
            data = fh.read()
        i = data.index(b"IDAT")
        n = struct.unpack(">I", data[i - 4:i])[0]
        self.assertEqual(zlib.decompress(data[i + 4:i + 4 + n]), bytes([0, 255, 0, 0, 0, 255, 0]))


if __name__ == "__main__":
    unittest.main()
