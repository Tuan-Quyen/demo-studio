import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import project  # noqa: E402


def run(argv, cwd):
    old = os.getcwd()
    out, err = io.StringIO(), io.StringIO()
    os.chdir(cwd)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = project.main(argv)
    finally:
        os.chdir(old)
    return code, out.getvalue(), err.getvalue()


class ProjectPathTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.slug_dir = os.path.join(self.root, ".demo", "vid")
        os.makedirs(self.slug_dir)
        self.pj = os.path.join(self.slug_dir, "project.json")

    def test_set_from_root_prints_version_and_path(self):
        code, out, _ = run(["--slug", "vid", "init"], self.root)
        self.assertEqual(code, 0)
        code, out, _ = run(["--slug", "vid", "set", "blur", "--as", "privacy",
                            "--json", '{"regions": []}'], self.root)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("blur version 1 ("), out)
        self.assertIn(self.pj, out)

    def test_run_from_inside_demo_dir_uses_same_file(self):
        run(["--slug", "vid", "init"], self.root)
        code, out, _ = run(["--slug", "vid", "set", "blur", "--as", "privacy",
                            "--json", "{}"], os.path.join(self.root, ".demo"))
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".demo", ".demo")))
        code, out, _ = run(["--slug", "vid", "get", "blur", "--version"], self.slug_dir)
        self.assertEqual(out.strip(), "1")

    def test_inside_demo_without_project_refuses(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        d = os.path.join(other.name, ".demo")
        os.makedirs(d)
        code, _, err = run(["--slug", "vid", "init"], d)
        self.assertEqual(code, 2)
        self.assertIn("inside .demo", err)
        self.assertFalse(os.path.exists(os.path.join(d, ".demo")))

    def test_explicit_nested_project_refused(self):
        bad = os.path.join(self.root, ".demo", ".demo", "vid", "project.json")
        code, _, err = run(["--project", bad, "init"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("nested", err)

    def test_art_privacy_keys(self):
        run(["--slug", "vid", "init"], self.root)
        code, out, _ = run(["deps", "art"], self.root)
        self.assertEqual((code, out.split()), (0, ["privacy", "motion", "checks", "delivery"]))
        code, out, _ = run(["deps", "privacy"], self.root)
        self.assertEqual((code, out.split()), (0, []))
        code, out, _ = run(["deps", "art", "--json"], self.root)
        self.assertEqual([r["owner"] for r in json.loads(out)["rerun"]],
                         ["privacy", "motion-designer", "render-engineer", "packager"])
        for key, owner in (("art", "art-designer"), ("privacy", "privacy")):
            code, out, _ = run(["owner", key], self.root)
            self.assertEqual(out.strip(), owner)
            code, _, _ = run(["--slug", "vid", "set", key, "--as", "packager", "--json", "{}"], self.root)
            self.assertEqual(code, 4)
            code, out, _ = run(["--slug", "vid", "set", key, "--as", owner, "--json", "{}"], self.root)
            self.assertEqual(code, 0)
            self.assertTrue(out.startswith("%s version 1 (" % key), out)
        self.assertEqual(project.RUN_ORDER[:2], ["art", "privacy"])
        self.assertEqual(sorted(project.RUN_ORDER), sorted(project.OWNERS))
        pos = {k: i for i, k in enumerate(project.RUN_ORDER)}
        for k, deps in project.DOWNSTREAM.items():
            for d in deps:
                self.assertLess(pos[k], pos[d])

    def test_owner_mismatch_and_get_version_unset(self):
        run(["--slug", "vid", "init"], self.root)
        code, _, _ = run(["--slug", "vid", "set", "timeline", "--as", "x", "--json", "{}"], self.root)
        self.assertEqual(code, 4)
        code, out, _ = run(["--slug", "vid", "get", "timeline", "--version"], self.root)
        self.assertEqual(out.strip(), "0")
        run(["--slug", "vid", "set", "timeline", "--as", "sync-editor", "--json", '{"total_s": 1}'], self.root)
        code, out, _ = run(["--slug", "vid", "get", "timeline"], self.root)
        self.assertNotIn("version", json.loads(out))  # version lives in _meta: use --version / keys


def _proj(markers, regions, timeline=None, w=1280, h=720):
    data = {"events": {"clips": {"s01": {"w": w, "h": h, "fps": 25, "offset_ms": 0, "duration_ms": 5000}},
                       "markers": [{"t": 0, "scene": "s01", "type": "scene_start", "bbox": None}]
                       + markers + [{"t": 4000, "scene": "s01", "type": "scene_end", "bbox": None}]},
            "blur": {"schema": 1, "space": "source", "time": "scene", "regions": regions}}
    if timeline is not None:
        data["timeline"] = {"scenes": timeline}
    return data


def _sens(t, bbox, label="email"):
    return {"t": t, "scene": "s01", "type": "sensitive", "bbox": bbox, "label": label}


def _reg(t0, t1, bbox, rid="b1", pad=0, margin=0, strength=25, mode="boxblur"):
    return {"id": rid, "scene": "s01", "t_start": t0, "t_end": t1, "bbox": bbox, "pad": pad,
            "margin_ms": margin, "mode": mode, "strength": strength, "keyframes": None}


class CheckBlurTests(unittest.TestCase):
    def test_static_marker_covered_passes(self):
        r = project.check_blur(_proj([_sens(100, [100, 100, 200, 40])],
                                     [_reg(100, 4000, [100, 100, 200, 40], pad=4)]))
        self.assertTrue(r["pass"], r)
        self.assertGreater(r["frames_checked"], 0)

    def test_region_ending_early_is_a_gap_with_its_span(self):
        r = project.check_blur(_proj([_sens(100, [100, 100, 200, 40])],
                                     [_reg(100, 2000, [100, 100, 200, 40])]))
        self.assertFalse(r["pass"])
        [g] = r["gaps"]
        self.assertEqual((g["t_from"], g["t_to"], g["owner"]), (2040, 4000, "privacy"))
        self.assertEqual(g["frames"], 50)  # 25 fps clip: 2040, 2080, ... 4000

    def test_transit_needs_the_hull_not_only_the_endpoints(self):
        marks = [_sens(1000, [80, 600, 170, 40]), _sens(1300, [80, 100, 170, 40])]
        ends = [_reg(1000, 1150, [80, 600, 170, 40], "a"), _reg(1150, 4000, [80, 100, 170, 40], "b")]
        self.assertFalse(project.check_blur(_proj(marks, ends))["pass"])
        hull = [_reg(1000, 1300, [80, 100, 170, 540], "a"), _reg(1300, 4000, [80, 100, 170, 40], "b")]
        self.assertTrue(project.check_blur(_proj(marks, hull))["pass"])

    def test_no_blur_key_passes_only_with_nothing_to_hide(self):
        data = _proj([], [])
        del data["blur"]
        self.assertTrue(project.check_blur(data)["pass"])
        data = _proj([_sens(100, [10, 10, 50, 20])], [])
        del data["blur"]
        with self.assertRaises(project.CliError):
            project.check_blur(data)

    def test_sensitive_end_stops_the_requirement(self):
        marks = [_sens(100, [10, 10, 50, 20]), _sens(900, None)]
        self.assertTrue(project.check_blur(_proj(marks, [_reg(100, 900, [10, 10, 50, 20])]))["pass"])

    def test_bbox_outside_frame_is_invalid_for_capture_operator(self):
        r = project.check_blur(_proj([_sens(0, [1250, 10, 100, 20])], []))
        self.assertFalse(r["pass"])
        self.assertEqual(r["invalid"][0]["owner"], "capture-operator")
        self.assertEqual(r["gaps"], [])

    def test_weak_strength_for_tall_text(self):
        r = project.check_blur(_proj([_sens(0, [0, 0, 400, 120])],
                                     [_reg(0, 4000, [0, 0, 400, 120], strength=20)]))
        self.assertEqual([w["region"] for w in r["weak"]], ["b1"])
        self.assertEqual(r["weak"][0]["needed"], 36.0)
        ok = project.check_blur(_proj([_sens(0, [0, 0, 400, 120])],
                                      [_reg(0, 4000, [0, 0, 400, 120], strength=25, mode="pixelate")]))
        self.assertTrue(ok["pass"], ok)  # pixelate radius = 25 * 1.6 = 40

    def test_only_the_rendered_window_counts(self):
        marks = [_sens(0, [10, 10, 50, 20])]
        regs = [_reg(0, 2000, [10, 10, 50, 20])]
        self.assertFalse(project.check_blur(_proj(marks, regs))["pass"])
        cut = [{"id": "s01", "in": 0, "out": 1900, "start": 0, "end": 1900, "speed": 1}]
        self.assertTrue(project.check_blur(_proj(marks, regs, timeline=cut))["pass"])

    def test_every_rendered_frame_is_checked(self):
        # gap 31..49 ms holds the 40 ms frame of a 25 fps render; 20 ms steps from 15 (15/35/55) missed it
        marks = [_sens(15, [10, 10, 50, 20])]
        regs = [_reg(0, 30, [10, 10, 50, 20], "a"), _reg(50, 4000, [10, 10, 50, 20], "b")]
        r = project.check_blur(_proj(marks, regs))
        self.assertFalse(r["pass"])
        self.assertEqual([(g["t_from"], g["t_to"], g["frames"]) for g in r["gaps"]], [(40, 40, 1)])

    def test_frames_follow_the_timeline_mapping(self):
        # offset 100, in 300 (clip ms), speed 2 at 25 fps: scene ms 200, 280, 360, ...
        data = _proj([_sens(0, [10, 10, 50, 20])], [_reg(0, 4000, [10, 10, 50, 20])],
                     timeline=[{"id": "s01", "in": 300, "out": 1300, "start": 1000, "end": 1500, "speed": 2}])
        data["events"]["clips"]["s01"]["offset_ms"] = 100
        clip = data["events"]["clips"]["s01"]
        self.assertEqual(project._frame_times(clip, data["timeline"]["scenes"][0], 3900, 25)[:3],
                         [220.0, 300.0, 380.0])  # round(300 ms at 25 fps) = frame 8 = 320 ms clip
        r = project.check_blur(data)
        self.assertTrue(r["pass"], r)
        self.assertEqual(r["frames_checked"], 13)  # round(500 ms * 25 fps / 1000) = 12.5 -> 13

    def test_cli_exit_codes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pj = os.path.join(tmp.name, "project.json")
        data = _proj([_sens(0, [10, 10, 50, 20])], [_reg(0, 1000, [10, 10, 50, 20])])
        with open(pj, "w", encoding="utf-8") as f:
            json.dump(data, f)
        code, out, _ = run(["--project", pj, "check-blur"], tmp.name)
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["pass"])
        del data["blur"]
        with open(pj, "w", encoding="utf-8") as f:
            json.dump(data, f)
        code, _, err = run(["--project", pj, "check-blur"], tmp.name)
        self.assertEqual(code, 2)
        self.assertIn("privacy", err)


def _seg(a, b, start, end, speed):
    return {"in": a, "out": b, "start": start, "end": end, "speed": speed}


def _scene(segments, **over):
    sc = {"id": "s01", "in": segments[0]["in"], "out": segments[-1]["out"],
          "start": segments[0]["start"], "end": segments[-1]["end"], "segments": segments}
    sc.update(over)
    return sc


# clip 0..1000 at 1x, 1000..2000 cut, 2000..3000 at 2x, 3000..3500 at 0.5x
THREE = [_seg(0, 1000, 0, 1000, 1), _seg(2000, 3000, 1000, 1500, 2), _seg(3000, 3500, 1500, 2500, 0.5)]

BAD_SEGMENTS = {
    "empty": {"id": "s01", "in": 0, "out": 1, "start": 0, "end": 1, "segments": []},
    "first start": _scene(THREE, start=40),
    "last end": _scene(THREE, end=2600),
    "gap on final": _scene([_seg(0, 1000, 0, 1000, 1), _seg(1000, 2000, 1040, 2040, 1)]),
    "overlap on clip": _scene([_seg(0, 1000, 0, 1000, 1), _seg(960, 1960, 1000, 2000, 1)]),
    "speed 0": _scene([_seg(0, 1000, 0, 1000, 0)]),
    "duration": _scene([_seg(0, 1000, 0, 1000, 2)]),
    "scene in": _scene(THREE, **{"in": 40}),
    "scene out": _scene(THREE, out=3400),
    "scene speed": _scene(THREE, speed=1),
    "not a number": _scene([dict(_seg(0, 1000, 0, 1000, 1), speed="2")], **{"in": 0}),
}


class SegmentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = self._tmp.name

    def write(self, data, name="project.json"):
        pj = os.path.join(self.root, name)
        with open(pj, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return pj

    def test_frames_play_the_segments_back_to_back(self):
        clip = {"fps": 25, "offset_ms": 100}
        t = project._frame_times(clip, _scene(THREE), 9999, 25)
        self.assertEqual(len(t), 63)  # round(2500 ms * 25 fps) = 62.5 -> 63
        self.assertEqual(t[0:2], [-100.0, -60.0])
        self.assertEqual(t[24:27], [860.0, 1900.0, 1980.0])  # cut: 960 ms clip -> 2000 ms clip
        self.assertEqual(t[38:40], [2900.0, 2920.0])  # 0.5x from 3000 ms clip
        self.assertTrue(all(x + 100 < 3500 and not 1000 <= x + 100 < 2000 for x in t))

    def test_data_only_in_cut_footage_needs_no_region(self):
        marks = [_sens(1100, [10, 10, 50, 20]), _sens(1900, None)]
        self.assertTrue(project.check_blur(_proj(marks, [], timeline=[_scene(THREE)]))["pass"])

    def test_data_persisting_over_a_cut_is_needed_on_kept_frames(self):
        marks = [_sens(960, [10, 10, 50, 20])]
        r = project.check_blur(_proj(marks, [_reg(960, 1500, [10, 10, 50, 20])], timeline=[_scene(THREE)]))
        self.assertFalse(r["pass"])
        self.assertEqual(r["gaps"][0]["t_from"], 2000)
        ok = project.check_blur(_proj(marks, [_reg(960, 4000, [10, 10, 50, 20])], timeline=[_scene(THREE)]))
        self.assertTrue(ok["pass"], ok)

    def test_bad_segments_exit_2_in_check_blur_and_1_in_check_timeline(self):
        for name, sc in BAD_SEGMENTS.items():
            with self.subTest(name):
                pj = self.write(_proj([], [], timeline=[sc]))
                code, _, err = run(["--project", pj, "check-blur"], self.root)
                self.assertEqual(code, 2, name)
                self.assertIn("#timeline scene s01", err)
                code, out, _ = run(["--project", pj, "check-timeline"], self.root)
                self.assertEqual(code, 1, name)
                res = json.loads(out)
                self.assertFalse(res["pass"])
                self.assertEqual(res["problems"][0]["scene"], "s01")

    def test_check_timeline_passes_segments_and_plain_scenes(self):
        for tl in ([_scene(THREE)], [{"id": "s01", "in": 0, "out": 900, "start": 0, "end": 1200, "speed": 1}]):
            code, out, _ = run(["--project", self.write(_proj([], [], timeline=tl)), "check-timeline"], self.root)
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads(out)["problems"], [])

    def test_duration_tolerance_is_one_output_frame(self):
        ok = _scene([_seg(0, 1040, 0, 1000, 1)])
        code, out, _ = run(["--project", self.write(_proj([], [], timeline=[ok])), "check-timeline"], self.root)
        self.assertEqual(code, 0, out)

    def map_time(self, data, *times, scene="s01"):
        argv = ["--project", self.write(data), "map-time", "--scene", scene]
        for t in times:
            argv += ["--t", str(t)]
        code, out, err = run(argv, self.root)
        self.assertEqual(code, 0, err)
        return [(x["t"], x["final"], x["cut"]) for x in json.loads(out)["times"]]

    def test_map_time_through_offset_and_segments(self):
        data = _proj([], [], timeline=[_scene(THREE)])
        data["events"]["clips"]["s01"]["offset_ms"] = 100
        # scene t + 100 = clip ms
        self.assertEqual(self.map_time(data, 400, 1400, 2300, 3100, -100, 5000),
                         [(400, 500, False), (1400, 1000, True), (2300, 1200, False),
                          (3100, 1900, False), (-100, 0, False), (5000, 2500, True)])

    def test_map_time_without_segments_uses_the_played_range(self):
        data = _proj([], [], timeline=[{"id": "s01", "in": 1000, "out": 2000, "start": 500, "end": 2500,
                                        "speed": 1}])
        # footage stops at `out` (final 1500); the last frame is held up to `end`
        self.assertEqual(self.map_time(data, 500, 1500, 2500),
                         [(500, 500, True), (1500, 1000, False), (2500, 1500, True)])
        del data["timeline"]["scenes"][0]["out"]  # no out: start..end plays 2000 ms from `in`
        self.assertEqual(self.map_time(data, 2500, 3500), [(2500, 2000, False), (3500, 2500, True)])

    def test_map_time_at_the_start_of_a_cut_is_cut(self):
        # clip 1000 is where the cut begins (next segment starts at 2000): not in the video
        data = _proj([], [], timeline=[_scene(THREE)])
        self.assertEqual(self.map_time(data, 999, 1000, 3000, 3500),
                         [(999, 999, False), (1000, 1000, True), (3000, 1500, False), (3500, 2500, False)])

    def test_scene_shorter_than_one_frame_is_refused(self):
        sc = _scene([_seg(0, 10, 0, 10, 1)])
        code, out, _ = run(["--project", self.write(_proj([], [], timeline=[sc])), "check-timeline"], self.root)
        self.assertEqual(code, 1, out)
        self.assertIn("output frame", out)

    def test_map_time_usage_errors(self):
        pj = self.write(_proj([], [], timeline=[_scene(THREE)]))
        self.assertEqual(run(["--project", pj, "map-time", "--scene", "s09", "--t", "0"], self.root)[0], 2)
        pj = self.write(_proj([], [], timeline=[BAD_SEGMENTS["speed 0"]]))
        self.assertEqual(run(["--project", pj, "map-time", "--scene", "s01", "--t", "0"], self.root)[0], 2)

    def test_scenes_sharing_one_clip_file_and_measure_markers(self):
        clip = {"file": "media/all.webm", "w": 1280, "h": 720, "fps": 25, "duration_ms": 9000}
        data = {"events": {"clips": {"s01": dict(clip, offset_ms=0), "s02": dict(clip, offset_ms=4000)},
                           "markers": [
                               {"t": 0, "scene": "s02", "type": "sensitive", "bbox": [10, 10, 50, 20], "label": "a"},
                               {"t": 500, "scene": "s02", "type": "measure", "bbox": [0, 0, 900, 600], "label": "a"},
                               {"t": 1000, "scene": "s02", "type": "scene_end", "bbox": None}]},
                "blur": {"regions": [dict(_reg(0, 1000, [10, 10, 50, 20]), scene="s02")]},
                "timeline": {"scenes": [{"id": "s01", "in": 0, "out": 4000, "start": 0, "end": 4000},
                                        {"id": "s02", "in": 4000, "out": 5000, "start": 4000, "end": 5000}]}}
        r = project.check_blur(data)
        self.assertTrue(r["pass"], r)
        self.assertEqual((r["tracks"], r["frames_checked"]), (1, 25))

    def test_shared_clip_scene_must_not_run_into_another_scenes_footage(self):
        clip = {"file": "media/all.webm", "w": 1280, "h": 720, "fps": 25, "duration_ms": 9000}
        clips = {"s01": dict(clip, offset_ms=0), "s02": dict(clip, offset_ms=2000)}
        markers = [_sens(0, [10, 10, 50, 20])]
        markers[0]["scene"] = "s02"
        for end_marker in ([{"t": 2000, "scene": "s01", "type": "scene_end", "bbox": None}], []):
            data = {"events": {"clips": clips, "markers": markers + end_marker},
                    "blur": {"regions": [dict(_reg(0, 9000, [10, 10, 50, 20]), scene="s02")]},
                    # s01 takes 3 s of the file: its last second is s02's footage, unblurred
                    "timeline": {"scenes": [{"id": "s01", "in": 0, "out": 3000, "start": 0, "end": 3000}]}}
            pj = self.write(data)
            for cmd in ("check-blur", "check-timeline"):
                with self.subTest(cmd=cmd, scene_end=bool(end_marker)):
                    code, out, err = run(["--project", pj, cmd], self.root)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn("another scene", out)

    def test_shared_clip_pre_roll_and_tail_of_the_file_are_the_scenes_own(self):
        clip = {"file": "media/all.webm", "w": 1280, "h": 720, "fps": 25, "duration_ms": 9000}
        data = {"events": {"clips": {"s01": dict(clip, offset_ms=200), "s02": dict(clip, offset_ms=4000)},
                           "markers": [{"t": 1000, "scene": s, "type": "scene_end", "bbox": None}
                                       for s in ("s01", "s02")]},
                "timeline": {"scenes": [{"id": "s01", "in": 0, "out": 1200, "start": 0, "end": 1200},
                                        {"id": "s02", "in": 4000, "out": 8000, "start": 1200, "end": 5200}]}}
        self.assertEqual(project.timeline_problems(data), [])

    def test_fps_comes_from_the_timeline_clips_like_the_renderer(self):
        data = _proj([_sens(0, [10, 10, 50, 20])], [_reg(0, 4000, [10, 10, 50, 20])],
                     timeline=[{"id": "s01", "in": 0, "out": 1000, "start": 0, "end": 1000}])
        data["events"]["clips"]["unused"] = {"w": 1, "h": 1, "fps": 10}
        self.assertEqual(project.check_blur(data)["fps"], 25)


def _clip(off=0, file="c.webm"):
    return {"file": file, "w": 1280, "h": 720, "fps": 25, "offset_ms": off, "duration_ms": 9000}


def _end(t, scene="s01"):
    return {"t": t, "scene": scene, "type": "scene_end", "bbox": None}


def _on(scene, mark):
    return dict(mark, scene=scene)


BOX = [10, 10, 50, 20]


class ReviewTests(unittest.TestCase):
    setUp = SegmentTests.setUp
    write = SegmentTests.write

    def cli(self, data, cmd):
        return run(["--project", self.write(data), cmd], self.root)

    def data(self, scenes, marks, regions, clips=None):
        return {"events": {"clips": clips or {"s01": _clip()}, "markers": marks},
                "blur": {"regions": regions}, "timeline": {"scenes": scenes}}

    def shared(self, scenes, marks, regions, off2=2000, file2="c.webm"):
        return self.data(scenes, marks, regions, {"s01": _clip(), "s02": _clip(off2, file2)})

    def test_f1_no_slack_against_the_next_scenes_footage(self):
        scenes = [{"id": "s01", "in": 0, "out": 2040, "start": 0, "end": 2040},
                  {"id": "s02", "in": 2040, "out": 3000, "start": 2040, "end": 3000}]
        d = self.shared(scenes, [_on("s02", _sens(0, BOX)), _end(2000), _end(1000, "s02")],
                        [dict(_reg(0, 1000, BOX), scene="s02")])
        r = project.check_blur(d)  # frame at clip 2000 is already s02's
        self.assertFalse(r["pass"], r)
        self.assertEqual(r["invalid"][0]["scene"], "s01")

    def test_f1_no_slack_against_the_previous_scenes_end(self):
        scenes = [{"id": "s01", "in": 0, "out": 2000, "start": 0, "end": 2000},
                  {"id": "s02", "in": 1960, "out": 3000, "start": 2000, "end": 3040}]
        d = self.shared(scenes, [_on("s02", _sens(0, BOX)), _end(2000), _end(1000, "s02")],
                        [dict(_reg(-100, 1100, BOX), scene="s02")])
        self.assertEqual([x["scene"] for x in project.shared_clip_overruns(d)], ["s02"])

    def test_f3_unsegmented_scene_holds_at_out(self):
        sc = {"id": "s01", "in": 0, "out": 1000, "start": 0, "end": 2000, "speed": 1}
        t = project._frame_times(_clip(), sc, 0, 25)
        self.assertEqual((len(t), max(t), t[-1]), (50, 960.0, 960.0))
        self.assertTrue(project.check_blur(self.data([sc], [_sens(500, BOX), _end(1000)],
                                                     [_reg(500, 1000, BOX)]))["pass"])

    def test_f3_frames_past_scene_end_still_need_cover(self):
        marks = [_sens(500, BOX), _end(1000)]
        plain = {"id": "s01", "in": 0, "start": 0, "end": 2000}  # no out: plays on past scene_end
        segs = _scene([_seg(0, 2000, 0, 2000, 1)])
        for name, sc in (("no out", plain), ("segment past scene_end", segs)):
            with self.subTest(name):
                r = project.check_blur(self.data([sc], marks, [_reg(500, 1000, BOX)]))
                self.assertFalse(r["pass"], r)
                self.assertEqual(r["gaps"][0]["t_from"], 1040)
                ok = project.check_blur(self.data([sc], marks, [_reg(500, 2000, BOX)]))
                self.assertTrue(ok["pass"], ok)

    def test_f5_duplicate_scene_ids_are_refused(self):
        scenes = [{"id": "s01", "in": 0, "out": 1000, "start": 0, "end": 1000},
                  {"id": "s01", "in": 1000, "out": 2000, "start": 1000, "end": 2000}]
        code, _, err = self.cli(self.data(scenes, [_sens(0, BOX), _end(2000)], []), "check-blur")
        self.assertEqual(code, 2)
        self.assertIn("duplicate scene id", err)

    def test_f6_no_sensitive_markers_passes_check_blur(self):
        d = self.shared([{"id": "s01", "in": 0, "out": 3000, "start": 0, "end": 3000}], [_end(2000)], [])  # overrun
        self.assertEqual(self.cli(d, "check-blur")[0], 0)
        self.assertEqual(self.cli(d, "check-timeline")[0], 1)

    def test_f7_the_same_clip_spelled_differently_is_shared(self):
        for file2 in ("./c.webm", "x/../c.webm", ".\\c.webm"):
            d = self.shared([{"id": "s01", "in": 0, "out": 3000, "start": 0, "end": 3000}],
                            [_end(2000)], [], file2=file2)
            with self.subTest(file2):
                self.assertEqual(len(project.shared_clip_overruns(d)), 1)

    def test_f10_booleans_are_not_numbers(self):
        cases = [_scene([_seg(0, 1000, 0, 1000, 1)], **{"in": False}),
                 _scene([_seg(0, 1000, 0, 1000, 1)], start=False),
                 {"id": "s01", "in": 0, "out": 1000, "start": 0, "end": 1000, "speed": True},
                 {"id": "s01", "in": 0, "out": True, "start": 0, "end": 1000}]
        for sc in cases:
            with self.subTest(sc=sc):
                self.assertTrue(project.segment_problems(sc, 25))


# Scene times of every output frame as render.mjs + src/timemap.mjs produce them.
JS_FRAMES = """
const fs = await import('node:fs');
const {buildProps} = await import(process.argv[1] + '/render.mjs');
const {sceneTimes} = await import(process.argv[1] + '/src/timemap.mjs');
const out = JSON.parse(fs.readFileSync(0, 'utf8')).map(({project, dir}) => {
  const p = buildProps(project, dir, {});
  return p.scenes.map((s) => sceneTimes(s, p.fps));
});
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class RendererParityTests(unittest.TestCase):
    def test_renderer_and_check_blur_see_the_same_frames(self):
        timelines = {
            "plain": [{"id": "s01", "in": 0, "out": 2000, "start": 0, "end": 2000, "speed": 1}],
            "half": [{"id": "s01", "in": 300, "out": 1300, "start": 1000, "end": 3000, "speed": 0.5}],
            "double": [{"id": "s01", "in": 580, "out": 2580, "start": 580, "end": 1580, "speed": 2}],
            "cuts": [_scene(THREE)],
            "odd": [_scene([_seg(17, 1234, 333, 1550, 1), _seg(1801, 4444, 1550, 2211, 4),
                            _seg(4444, 4999, 2211, 3321, 0.5), _seg(5100, 5700, 3321, 3843, 1.15)])],
            "fractional ms": [_scene([_seg(0.5, 1001.5, 100.25, 1101.25, 1), _seg(1500.75, 2500.75, 1101.25, 1768, 1.5)])],
            "held at out": [{"id": "s01", "in": 17, "out": 1234, "start": 0, "end": 2500, "speed": 1.15}],
            "no out": [{"id": "s01", "in": 300, "start": 0, "end": 1000}],
            "ties": [_scene([_seg(580, 1140, 0, 560, 1), _seg(2260, 2300, 560, 580, 2),
                             _seg(4020, 4100, 580, 660, 1)])],
        }
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for fps in (24, 25, 30, 60):
            with tempfile.TemporaryDirectory() as d:
                open(os.path.join(d, "c.webm"), "w").close()
                clip = {"file": "c.webm", "w": 1280, "h": 720, "fps": fps, "offset_ms": 137}
                cases = [{"dir": d, "project": {"events": {"clips": {"s01": clip}},
                                                "timeline": {"scenes": tl}}} for tl in timelines.values()]
                r = subprocess.run(["node", "--input-type=module", "-e", JS_FRAMES,
                                    os.path.join(root, "remotion")],
                                   input=json.dumps(cases), capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                for (name, tl), got in zip(timelines.items(), json.loads(r.stdout)):
                    with self.subTest(name=name, fps=fps):
                        self.assertEqual(got[0], project._frame_times(clip, tl[0], 9999, fps))


if __name__ == "__main__":
    unittest.main()
