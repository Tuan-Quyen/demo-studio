"""Tests for scripts/config.py. Run: python -m unittest discover -s scripts/tests -v"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import config  # noqa: E402
import project  # noqa: E402

def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = config.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class ParserSubset(unittest.TestCase):
    def test_maps_lists_scalars(self):
        text = (
            "# top comment\n"
            "a: 1\n"
            "b: -2.5   # trailing\n"
            "c: true\n"
            "d: null\n"
            "e: ~\n"
            "f: hello world\n"
            "g: \"quoted # not comment: x\"\n"
            "h: 'it''s'\n"
            "flow: [\"16:9\", 'x', 3, true, null]\n"
            "empty: []\n"
            "block:\n"
            "  - one\n"
            "  - two # c\n"
            "same:\n"
            "- p\n"
            "- q\n"
            "nested:\n"
            "  inner:\n"
            "    deep: 7\n"
            "  after: x\n"
            "nothing:\n"
        )
        got = config.parse_builtin(text)
        self.assertEqual(got["a"], 1)
        self.assertEqual(got["b"], -2.5)
        self.assertIs(got["c"], True)
        self.assertIsNone(got["d"])
        self.assertIsNone(got["e"])
        self.assertEqual(got["f"], "hello world")
        self.assertEqual(got["g"], "quoted # not comment: x")
        self.assertEqual(got["h"], "it's")
        self.assertEqual(got["flow"], ["16:9", "x", 3, True, None])
        self.assertEqual(got["empty"], [])
        self.assertEqual(got["block"], ["one", "two"])
        self.assertEqual(got["same"], ["p", "q"])
        self.assertEqual(got["nested"], {"inner": {"deep": 7}, "after": "x"})
        self.assertIsNone(got["nothing"])

    def test_empty_file(self):
        self.assertEqual(config.parse_builtin("# only a comment\n\n"), {})

    def test_errors_have_line_numbers(self):
        cases = {
            "a: 1\n\tb: 2\n": (2, "tabs"),
            "a: 1\nb: {x: 1}\n": (2, "flow maps"),
            "a: &x 1\n": (1, "unsupported"),
            "a: |\n  text\n": (1, "unsupported"),
            "a: [1, 2\n": (1, "one line"),
            "a: [[1], 2]\n": (1, "nested"),
            "a: 1\na: 2\n": (2, "duplicate"),
            "a: 1\n  b: 2\n": (2, "indentation"),
            "a: 1\nb: \"open\n": (2, "unterminated"),
            "list:\n  - k: v\n": (2, "':'"),
            "---\na: 1\n": (1, "document"),
            "- x\n": (1, "key"),
            "a: [1,,2]\n": (1, "empty item"),
            "  a: 1\n": (1, "column 0"),
            "just text\n": (1, "key: value"),
        }
        for text, (line, frag) in cases.items():
            with self.assertRaises(config.ParseError, msg=text) as cm:
                config.parse_builtin(text)
            self.assertEqual(cm.exception.line, line, text)
            self.assertIn(frag, str(cm.exception), text)

    def test_yes_no_stay_strings(self):
        got = config.parse_builtin("a: no\nb: yes\nc: on\nd: off\ne: 16:9\n")
        self.assertEqual(got, {"a": "no", "b": "yes", "c": "on", "d": "off", "e": "16:9"})

    def test_duplicate_key_is_error(self):
        with self.assertRaises(config.ParseError) as cm:
            config.parse_builtin("voice:\n  engine: edge\n  engine: kokoro\n")
        self.assertEqual(cm.exception.line, 3)

    def test_template_parses_to_defaults(self):
        with open(config.TEMPLATE, encoding="utf-8") as f:
            self.assertEqual(config.merge(config.defaults(), config.parse_builtin(f.read())),
                             config.defaults())


class Workspace(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name
        self.path = os.path.join(self.dir, "demo.yaml")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def cli(self, *argv):
        return run("--project", self.path, *argv)


class Validation(Workspace):
    def test_template_valid_all_defaults(self):
        code, out, err = self.cli("init")
        self.assertEqual(code, 0, err)
        code, out, err = self.cli("validate")
        self.assertEqual(code, 0, err)
        self.assertIn("not set yet", out)
        self.assertEqual(config.load_config(self.path), config.defaults())

    def test_init_keeps_existing(self):
        self.write("length_s: 60\n")
        code, out, _ = self.cli("init")
        self.assertEqual((code, out.split(":")[0]), (0, "exists"))
        self.assertEqual(config.load_config(self.path)["length_s"], 60)

    def test_defaults_match_specs(self):
        d = config.defaults()
        self.assertEqual(d["targets"], {"lufs": -14, "true_peak": -1, "max_drift_ms": 80,
                                        "caption_offset_ms": 200})
        self.assertEqual(d["captions"], {"enabled": None, "burn_in": False, "layout": "overlay",
                                         "max_chars": 42, "band": {"accent": "#FFC83D",
                                                                   "from": "#0B1020", "to": "#1B2540"}})
        for path in config.DECISIONS:
            self.assertIsNone(config.flatten(d)[path], path)

    def test_partial_file_gets_defaults(self):
        self.write("voice:\n  engine: kokoro\nlength_s: 90\n")
        cfg = config.load_config(self.path)
        self.assertEqual(cfg["voice"], {"engine": "kokoro", "name": None, "rate": "+0%", "pitch": "+0Hz", "language": "en",
                                      "lexicon": {}})
        self.assertEqual(cfg["length_s"], 90)
        self.assertEqual(cfg["targets"]["lufs"], -14)

    def bad(self, text, *fragments):
        self.write(text)
        code, _, err = self.cli("validate")
        self.assertEqual(code, 2, err)
        for f in fragments:
            self.assertIn(f, err)

    def test_unknown_keys(self):
        self.bad("voice:\n  speed: 2\nbogus: 1\n", "voice.speed: unknown key", "bogus: unknown key")

    def test_enum_errors(self):
        self.bad("platform: windows\nvoice:\n  engine: azure\nmotion:\n  level: wild\n",
                 "platform: must be one of", "voice.engine", "motion.level")

    def test_formats_errors(self):
        self.bad('formats: ["4:3"]\n', "formats[0]: must be one of")
        self.bad('formats: []\n', "at least 1")
        self.bad('formats: ["16:9", "16:9"]\n', "duplicate")

    def test_type_errors(self):
        self.bad('length_s: "ninety"\n', "length_s: must be a whole number")
        self.bad("length_s: 60.5\n", "whole number")
        self.bad("captions:\n  burn_in: 1\n", "true or false")
        self.bad("captions:\n  layout: top\n", "captions.layout")
        self.write("captions:\n  layout: band\n")
        self.assertEqual(config.load_config(self.path)["captions"]["layout"], "band")
        self.bad("targets:\n  lufs: loud\n", "must be a number")
        self.bad("targets:\n  lufs: true\n", "must be a number")

    def test_range_errors(self):
        self.bad("length_s: 4\n", "between 5 and 600")
        self.bad("length_s: 601\n", "between 5 and 600")
        self.write("length_s: 600\n")
        self.assertEqual(config.load_config(self.path)["length_s"], 600)
        self.bad("targets:\n  true_peak: 3\n", "targets.true_peak")
        self.bad("captions:\n  max_chars: 5\n", "captions.max_chars")
        self.bad("targets:\n  max_drift_ms: -1\n", "targets.max_drift_ms")
        self.bad("music:\n  duck_db: 6\n", "music.duck_db")

    def test_install_lists(self):
        self.bad("install:\n  approved: [a]\n  declined: [a]\n", "both approved and declined")
        self.bad("install:\n  approved: [Bad Name]\n", "not a valid feature")

    def test_language(self):
        self.bad("voice:\n  language: english language\n", "voice.language")
        self.write("voice:\n  language: pt-BR\n")
        self.assertEqual(config.load_config(self.path)["voice"]["language"], "pt-BR")
        self.write('voice:\n  language: "no"\n')
        self.assertEqual(config.load_config(self.path)["voice"]["language"], "no")

    def test_syntax_error_reports_line(self):
        self.write("length_s: 60\nvoice: {engine: edge}\n")
        code, _, err = self.cli("validate")
        self.assertEqual(code, 2)
        self.assertIn("line 2", err)

    def test_missing_file(self):
        code, _, err = self.cli("validate")
        self.assertEqual(code, 2)
        self.assertIn("run init", err)

    def test_no_target(self):
        code, _, err = run("validate")
        self.assertEqual(code, 2)
        self.assertIn("--project or --slug", err)


class Lexicon(Workspace):
    def test_block_form_quoted_keys(self):
        self.write('voice:\n  lexicon:\n    "AI": ây ai\n    "AI Video Trends: 2026": "ây ai # vi-đi-ô"\n'
                   "    'It''s': it is\n    plain: x\n")
        lex = config.load_config(self.path)["voice"]["lexicon"]
        self.assertEqual(lex, {"AI": "ây ai", "AI Video Trends: 2026": "ây ai # vi-đi-ô",
                               "It's": "it is", "plain": "x"})

    def test_flow_form(self):
        self.write('voice:\n  lexicon: {"AI": "ây ai", "You, Tube": "diu-tíu", "a: b": "c"}\n')
        self.assertEqual(config.load_config(self.path)["voice"]["lexicon"],
                         {"AI": "ây ai", "You, Tube": "diu-tíu", "a: b": "c"})
        self.write("voice:\n  lexicon: {}\n")
        self.assertEqual(config.load_config(self.path)["voice"]["lexicon"], {})

    def test_flow_map_errors(self):
        for text in ('a: {x: 1}\n', 'a: {"x": 1, "x": 2}\n', 'a: {"x": [1]}\n', 'a: {"x": 1\n',
                     'a: {"x"}\n'):
            with self.assertRaises(config.ParseError, msg=text):
                config.parse_builtin(text)

    def test_duplicate_term_is_error(self):
        with self.assertRaises(config.ParseError):
            config.parse_builtin('l:\n  "AI": a\n  "AI": b\n')

    def test_get(self):
        self.write('voice:\n  lexicon:\n    "AI": ây ai\n')
        self.assertEqual(json.loads(self.cli("get", "voice.lexicon")[1]), {"AI": "ây ai"})
        self.write("")
        self.assertEqual(json.loads(self.cli("get", "voice.lexicon")[1]), {})

    def bad(self, text, *fragments):
        self.write(text)
        code, _, err = self.cli("validate")
        self.assertEqual(code, 2, err)
        for f in fragments:
            self.assertIn(f, err)

    def test_invalid_values(self):
        self.bad('voice:\n  lexicon:\n    "AI": ""\n', "must not be empty")
        self.bad('voice:\n  lexicon:\n    "AI":\n', "voice.lexicon['AI']")
        self.bad('voice:\n  lexicon:\n    "AI": 5\n', "must be text")
        self.bad('voice:\n  lexicon:\n    "%s": x\n' % ("a" * 61), "term is longer than 60")
        self.bad('voice:\n  lexicon:\n    "AI": "%s"\n' % ("a" * 61), "spoken spelling is longer")
        self.bad("voice:\n  lexicon: [a]\n", "must be a map")
        self.bad("voice:\n  lexicon: x\n", "must be a map")
        self.write('voice:\n  lexicon:\n    "%s": "%s"\n' % ("a" * 60, "b" * 60))
        self.assertEqual(self.cli("validate")[0], 0)

    def test_free_form_keys_do_not_trip_unknown_key(self):
        self.write('voice:\n  lexicon: {"engine": "x", "bogus": "y"}\n')
        self.assertEqual(self.cli("validate")[0], 0)
        self.bad("voice:\n  speed: 2\n", "voice.speed: unknown key")


class ApplyLexicon(Workspace):
    LEX = ('voice:\n  lexicon:\n    "AI": ây ai\n    "AI Video Trends": ây ai vi-đi-ô tren\n'
           '    "YouTube": diu-tíu\n    "C++": xi cộng cộng\n')

    def conv(self, text, lex=None):
        self.write(self.LEX if lex is None else lex)
        code, out, err = self.cli("apply-lexicon", "--text", text)
        self.assertEqual(code, 0, err)
        return out

    def test_longest_first(self):
        self.assertEqual(self.conv("AI Video Trends and AI"), "ây ai vi-đi-ô tren and ây ai")

    def test_whole_word_only(self):
        self.assertEqual(self.conv("AIM and trAIn, NAI AIs"), "AIM and trAIn, NAI AIs")

    def test_case_sensitive(self):
        self.assertEqual(self.conv("ai Ai youtube"), "ai Ai youtube")

    def test_adjacent_punctuation(self):
        self.assertEqual(self.conv('"AI," (YouTube). AI?'), '"ây ai," (diu-tíu). ây ai?')
        self.assertEqual(self.conv("in C++, yes"), "in xi cộng cộng, yes")

    def test_vietnamese_neighbours(self):
        self.assertEqual(self.conv("của AI và"), "của ây ai và")
        self.assertEqual(self.conv("AIđ đAI"), "AIđ đAI")  # diacritic letters are word chars
        self.assertEqual(self.conv("AIế"), "AIế")
        self.assertEqual(self.conv("AI" + "é"), "AI" + "é")  # decomposed accent

    def test_no_resubstitution(self):
        lex = 'voice:\n  lexicon:\n    "A": B\n    "B": C\n'
        self.assertEqual(self.conv("A B", lex), "B C")
        self.assertEqual(self.conv("AI", 'voice:\n  lexicon: {"AI": "AI AI"}\n'), "AI AI")

    def test_empty_lexicon_is_identity(self):
        text = "AI  YouTube\n\ttext é\n"
        self.assertEqual(self.conv(text, ""), text)

    def test_json_counts(self):
        self.write(self.LEX)
        code, out, _ = self.cli("apply-lexicon", "--json", "--text", "AI, AI and YouTube AI Video Trends")
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual(res["text"], "ây ai, ây ai and diu-tíu ây ai vi-đi-ô tren")
        self.assertEqual(res["applied"], [
            {"term": "AI Video Trends", "spoken": "ây ai vi-đi-ô tren", "count": 1},
            {"term": "YouTube", "spoken": "diu-tíu", "count": 1},
            {"term": "AI", "spoken": "ây ai", "count": 2}])

    def test_file_and_stdin(self):
        self.write(self.LEX)
        src = os.path.join(self.dir, "narr.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write("Xin chào AI\n")
        self.assertEqual(self.cli("apply-lexicon", "--file", src)[1], "Xin chào ây ai\n")
        old = sys.stdin
        sys.stdin = io.StringIO("YouTube\n")
        try:
            self.assertEqual(self.cli("apply-lexicon")[1], "diu-tíu\n")
        finally:
            sys.stdin = old

    def test_errors(self):
        self.write(self.LEX)
        self.assertEqual(self.cli("apply-lexicon", "--file", os.path.join(self.dir, "none.txt"))[0], 2)
        self.assertEqual(self.cli("apply-lexicon", "--text", "a", "--file", "b")[0], 2)
        self.write("voice:\n  lexicon:\n    AI: ''\n")
        self.assertEqual(self.cli("apply-lexicon", "--text", "AI")[0], 2)


class VoiceProps(Workspace):
    def bad(self, text, *fragments):
        self.write(text)
        code, _, err = self.cli("validate")
        self.assertEqual(code, 2, err)
        for f in fragments:
            self.assertIn(f, err)

    def test_defaults_and_valid(self):
        self.write("")
        v = config.load_config(self.path)["voice"]
        self.assertEqual((v["rate"], v["pitch"]), ("+0%", "+0Hz"))
        self.write('voice:\n  engine: recorded\n  rate: "-30%"\n  pitch: "+50Hz"\n')
        v = config.load_config(self.path)["voice"]
        self.assertEqual((v["engine"], v["rate"], v["pitch"]), ("recorded", "-30%", "+50Hz"))
        self.write('voice:\n  rate: "+30%"\n  pitch: "-50Hz"\n')
        self.assertEqual(self.cli("validate")[0], 0)
        for e in ("edge", "kokoro", "elevenlabs", "recorded"):
            self.write("voice:\n  engine: %s\n" % e)
            self.assertEqual(self.cli("validate")[0], 0, e)

    def test_bad_patterns(self):
        for text in ('rate: "10%"', 'rate: "+10"', 'rate: "+100%"', 'rate: fast', 'rate: "+5 %"',
                     'rate: 10'):
            self.bad("voice:\n  %s\n" % text, "voice.rate")
        for text in ('pitch: "5Hz"', 'pitch: "+5"', 'pitch: "+1000Hz"', 'pitch: high',
                     'pitch: "+5hz"'):
            self.bad("voice:\n  %s\n" % text, "voice.pitch")
        self.bad("voice:\n  rate: null\n", "must not be null")

    def test_out_of_range(self):
        self.bad('voice:\n  rate: "+31%"\n', "voice.rate: must be between -30 and +30")
        self.bad('voice:\n  rate: "-31%"\n', "voice.rate")
        self.bad('voice:\n  pitch: "+51Hz"\n', "voice.pitch: must be between -50 and +50")
        self.bad('voice:\n  pitch: "-51Hz"\n', "voice.pitch")


class SourceLanguage(Workspace):
    def test_default_null_and_valid(self):
        self.write("")
        self.assertIsNone(config.load_config(self.path)["language"])
        self.assertIsNone(json.loads(self.cli("get", "language")[1]))
        self.write("language: pt-BR\n")
        self.assertEqual(config.load_config(self.path)["language"], "pt-BR")
        self.write('language: "no"\n')
        self.assertEqual(config.load_config(self.path)["language"], "no")

    def test_invalid(self):
        for text in ("language: english language\n", "language: e\n", "language: 5\n", 'language: ""\n'):
            self.write(text)
            code, _, err = self.cli("validate")
            self.assertEqual(code, 2, text)
            self.assertIn("language", err)

    def test_template_has_language_and_recommended_voice(self):
        with open(config.TEMPLATE, encoding="utf-8") as f:
            text = f.read()
        self.assertIsNone(config.parse_builtin(text)["language"])
        self.assertLess(text.index("vi-VN-NamMinhNeural"), text.index("vi-VN-HoaiMyNeural"))
        self.assertIsNone(config.defaults()["voice"]["name"])


class Get(Workspace):
    def test_get_paths(self):
        self.write("voice:\n  engine: elevenlabs\n")
        self.assertEqual(json.loads(self.cli("get", "voice.engine")[1]), "elevenlabs")
        self.assertEqual(json.loads(self.cli("get", "targets.lufs")[1]), -14)
        self.assertEqual(json.loads(self.cli("get", "captions")[1]),
                         config.defaults()["captions"])
        self.assertIsNone(json.loads(self.cli("get", "formats")[1]))
        self.assertIsNone(json.loads(self.cli("get", "platform")[1]))
        self.assertEqual(json.loads(self.cli("get")[1])["voice"]["engine"], "elevenlabs")

    def test_get_unknown(self):
        self.write("")
        code, _, err = self.cli("get", "voice.nope")
        self.assertEqual(code, 2)
        self.assertIn("unknown path", err)


class DiffMapping(Workspace):
    def diff(self, before, after):
        self.write(before)
        self.assertEqual(self.cli("apply")[0], 0)
        self.write(after)
        code, out, err = self.cli("diff", "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def keys(self, res):
        return [r["key"] for r in res["rerun"]]

    def test_no_snapshot(self):
        self.write("")
        res = json.loads(self.cli("diff", "--json")[1])
        self.assertFalse(res["baseline"])
        self.assertEqual(res["rerun"], [])
        self.assertIn("first run", self.cli("diff")[1])

    def test_no_change(self):
        res = self.diff("length_s: 60\n", "length_s: 60  # same\n")
        self.assertEqual(res["changed"], [])
        self.assertIn("no changes", self.cli("diff")[1])

    def test_defaults_equal_explicit(self):
        res = self.diff("", "captions:\n  layout: overlay\ntargets:\n  lufs: -14\n")
        self.assertEqual(res["changed"], [])

    def test_voice_engine(self):
        res = self.diff("voice:\n  engine: edge\n", "voice:\n  engine: kokoro\n")
        self.assertEqual(res["changed"][0]["path"], "voice.engine")
        self.assertEqual(self.keys(res), ["voice", "timeline", "motion", "captions", "mix",
                                          "checks", "delivery"])
        self.assertEqual(res["pre"], ["scriptwriter"])  # no narration.md next to demo.yaml

    def test_voice_language_reopens_narration(self):
        res = self.diff("", "voice:\n  language: vi\n")
        self.assertEqual(res["pre"], ["scriptwriter"])
        self.assertEqual(res["gates"], ["text"])
        self.assertEqual(self.keys(res)[:3], ["art", "privacy", "voice"])

    def test_motion(self):
        res = self.diff("motion:\n  level: basic\n", "motion:\n  level: cinematic\n")
        self.assertEqual(self.keys(res), ["motion", "checks", "delivery"])

    def test_formats(self):
        res = self.diff('formats: ["16:9"]\n', 'formats: ["16:9", "9:16"]\n')
        self.assertEqual(self.keys(res), ["art", "privacy", "motion", "captions", "checks", "delivery"])
        self.assertEqual(res["art_formats"], {"added": ["9:16"], "removed": []})
        self.assertIn("art ratios: +9:16 -none", self.cli("diff")[1])

    def test_formats_remove_ratio(self):
        res = self.diff('formats: ["16:9", "9:16"]\n', 'formats: ["16:9"]\n')
        self.assertEqual(res["art_formats"], {"added": [], "removed": ["9:16"]})
        self.assertIn("art", self.keys(res))

    def test_art_rules(self):
        # AC12: these never re-run art (nor privacy, its audit)
        for text in ("length_s: 40\n", "voice:\n  engine: kokoro\n", "voice:\n  name: Aria\n",
                     'voice:\n  lexicon: {"API": "A P I"}\n', "captions:\n  max_chars: 30\n",
                     "captions:\n  burn_in: true\n", "music:\n  style: calm\n", "motion:\n  level: basic\n",
                     "targets:\n  lufs: -16\n", "targets:\n  max_drift_ms: 40\n",
                     "privacy:\n  real_data: true\n"):
            res = self.diff("", text)
            self.assertNotIn("art", self.keys(res), text)
            self.assertNotIn("art_formats", res, text)
        # E9/E11: formats and the localization rule re-run art; platform re-runs everything
        for before, after in (('formats: ["16:9"]\n', 'formats: ["16:9", "1:1"]\n'), ("", "language: vi\n"),
                              ("", "voice:\n  language: vi\n"),
                              ("language: en\n", "language: en\nvoice:\n  language: vi\n"),
                              ("platform: web\n", "platform: ios\n")):
            self.assertEqual(self.keys(self.diff(before, after))[0], "art", after)

    def test_captions(self):
        res = self.diff("", "captions:\n  max_chars: 36\n")
        self.assertEqual(self.keys(res), ["captions", "checks", "delivery"])
        res = self.diff("", "captions:\n  layout: band\n")
        self.assertEqual(self.keys(res), ["captions", "checks", "delivery"])

    def test_mix_fields(self):
        for text in ("music:\n  style: calm\n", "music:\n  duck_db: -24\n",
                     "targets:\n  lufs: -16\n", "targets:\n  true_peak: -2\n"):
            res = self.diff("", text)
            self.assertEqual(self.keys(res), ["mix", "checks", "delivery"], text)

    def test_privacy(self):
        res = self.diff("", 'privacy:\n  blur: ["email"]\n  real_data: true\n')
        self.assertEqual(self.keys(res), ["blur", "checks", "delivery"])
        self.assertEqual(len(res["changed"]), 2)

    def test_drift(self):
        res = self.diff("", "targets:\n  max_drift_ms: 40\n")
        self.assertEqual(self.keys(res), ["timeline", "motion", "captions", "mix", "checks", "delivery"])

    def test_caption_offset(self):
        res = self.diff("", "targets:\n  caption_offset_ms: 100\n")
        self.assertEqual(self.keys(res), ["captions", "checks", "delivery"])

    def test_platform_is_whole_rerecord(self):
        res = self.diff("platform: web\n", "platform: android\n")
        self.assertEqual(self.keys(res), project.RUN_ORDER)
        self.assertEqual(res["pre"], ["app-scout", "storyboarder", "scriptwriter"])
        self.assertEqual(res["gates"], ["G2"])

    def test_length_asks_user(self):
        res = self.diff("length_s: 60\n", "length_s: 90\n")
        self.assertTrue(res["needs_user"])
        self.assertEqual(res["pre"], ["storyboarder"])
        self.assertEqual(res["gates"], [])
        self.assertEqual(self.keys(res), ["timeline", "motion", "captions", "mix", "checks", "delivery"])
        self.assertNotIn("voice", self.keys(res))
        self.assertNotIn("events", self.keys(res))
        self.assertTrue(any("word budget" in n and "narration changes" in n for n in res["notes"]))

    def test_voice_and_events_only_from_expected_fields(self):
        cases = {
            "platform: android\n": (True, True),
            "voice:\n  engine: kokoro\n": (True, False),
            "voice:\n  name: Aria\n": (True, False),
            "voice:\n  language: vi\n": (True, False),
            "length_s: 40\n": (False, False),
            "formats: [\"9:16\"]\n": (False, False),
            "motion:\n  level: basic\n": (False, False),
            "music:\n  style: calm\n": (False, False),
            "captions:\n  burn_in: true\n": (False, False),
            "targets:\n  lufs: -16\n": (False, False),
            "targets:\n  max_drift_ms: 40\n": (False, False),
            "targets:\n  caption_offset_ms: 100\n": (False, False),
            "privacy:\n  real_data: true\n": (False, False),
            "install:\n  approved: [mix]\n": (False, False),
        }
        for text, (voice, events) in cases.items():
            res = self.diff("voice:\n  engine: edge\n" if "engine" in text else "", text)
            keys = self.keys(res)
            self.assertEqual("voice" in keys, voice, text)
            self.assertEqual("events" in keys, events, text)

    def test_lexicon_add_change_remove(self):
        base = 'voice:\n  lexicon: {"AI": "ây ai", "Old": "o"}\n'
        res = self.diff("", base)
        self.assertEqual(res["lexicon"]["added"], {"AI": "ây ai", "Old": "o"})
        self.assertEqual(self.keys(res), ["voice", "timeline", "motion", "captions", "mix",
                                          "checks", "delivery"])
        self.assertEqual((res["pre"], res["gates"], res["needs_user"]), ([], [], False))
        self.assertNotIn("events", self.keys(res))
        res = self.diff(base, 'voice:\n  lexicon: {"AI": "ay eye", "New": "n"}\n')
        lex = res["lexicon"]
        self.assertEqual(lex["added"], {"New": "n"})
        self.assertEqual(lex["changed"], {"AI": {"old": "ây ai", "new": "ay eye"}})
        self.assertEqual(lex["removed"], {"Old": "o"})
        self.assertEqual(self.keys(res)[0], "voice")
        self.assertEqual(res["pre"], [])
        text = self.cli("diff")[1]
        self.assertIn('lexicon + "New" -> "n"', text)
        self.assertIn('lexicon ~ "AI": "ây ai" -> "ay eye"', text)
        self.assertIn('lexicon - "Old" (was "o")', text)
        res = self.diff(base, "")
        self.assertEqual(res["lexicon"]["removed"], {"AI": "ây ai", "Old": "o"})
        self.assertEqual(self.keys(res)[0], "voice")

    def test_lexicon_unchanged_no_rerun(self):
        res = self.diff('voice:\n  lexicon: {"AI": "x"}\n', 'voice:\n  lexicon:\n    "AI": x\n')
        self.assertEqual(res["changed"], [])
        self.assertNotIn("lexicon", res)

    def test_diff_reruns_voice(self):
        for text in ('voice:\n  rate: "-10%"\n', 'voice:\n  pitch: "+5Hz"\n',
                     ):
            res = self.diff("", text)
            self.assertEqual(self.keys(res), ["voice", "timeline", "motion", "captions", "mix",
                                           "checks", "delivery"], text)
            self.assertEqual((res["pre"], res["gates"]), ([], []), text)
        for a, b in (("recorded", "edge"), ("edge", "recorded")):
            res = self.diff("voice:\n  engine: %s\n" % a, "voice:\n  engine: %s\n" % b)
            self.assertEqual(self.keys(res)[0], "voice")

    def test_language_reopens_script_and_localization(self):
        res = self.diff("", "language: vi\n")
        self.assertEqual(res["pre"], ["scriptwriter", "localizer"])
        self.assertEqual(res["gates"], ["text"])
        self.assertTrue(res["needs_user"])
        self.assertEqual(self.keys(res), ["art", "privacy", "voice", "timeline", "motion", "captions",
                                          "mix", "checks", "delivery"])
        self.assertEqual(res["localization"], {"source": "vi", "target": "en", "needed": True})
        self.assertTrue(any(n.startswith("localization:") and "localizer translates" in n
                            for n in res["notes"]))
        self.assertIn("re-run first: scriptwriter, localizer (confirm the new text)", self.cli("diff")[1])

    def test_language_change_between_values(self):
        res = self.diff("language: en\nvoice:\n  language: vi\n", "language: de\nvoice:\n  language: vi\n")
        self.assertEqual(res["pre"], ["scriptwriter", "localizer"])
        self.assertTrue(res["needs_user"])

    def test_language_set_to_effective_value_is_noop(self):
        res = self.diff("voice:\n  language: vi\n", "language: vi\nvoice:\n  language: vi\n")
        self.assertEqual(len(res["changed"]), 1)
        self.assertEqual((res["pre"], res["rerun"], res["needs_user"]), ([], [], False))
        res = self.diff("language: vi\nvoice:\n  language: vi\n", "voice:\n  language: vi\n")
        self.assertEqual((res["pre"], res["rerun"]), ([], []))

    def test_voice_language_with_source_language_uses_localizer(self):
        res = self.diff("language: en\n", "language: en\nvoice:\n  language: vi\n")
        self.assertEqual(res["pre"], ["localizer"])
        self.assertEqual(res["gates"], ["text"])
        self.assertTrue(res["needs_user"])
        self.assertEqual(self.keys(res)[:3], ["art", "privacy", "voice"])
        self.assertEqual(res["localization"], {"source": "en", "target": "vi", "needed": True})

    def test_voice_language_without_source_language_uses_scriptwriter(self):
        res = self.diff("", "voice:\n  language: vi\n")
        self.assertEqual(res["pre"], ["scriptwriter"])
        self.assertEqual(res["gates"], ["text"])
        self.assertTrue(res["needs_user"])
        self.assertEqual(res["localization"]["needed"], False)
        self.assertTrue(any("none needed" in n for n in res["notes"]))

    def test_voice_language_back_to_source_uses_scriptwriter(self):
        res = self.diff("language: en\nvoice:\n  language: vi\n", "language: en\nvoice:\n  language: en\n")
        self.assertEqual(res["pre"], ["scriptwriter"])

    def test_burn_in_only_reruns_render(self):
        res = self.diff("", "captions:\n  burn_in: true\n")
        self.assertEqual(self.keys(res), ["checks", "delivery"])
        self.assertEqual(res["pre"], [])
        self.assertFalse(res["needs_user"])
        self.assertEqual(self.keys(self.diff("", "captions:\n  max_chars: 30\n")),
                         ["captions", "checks", "delivery"])

    def test_install_only(self):
        res = self.diff("", "install:\n  approved: [mix]\n")
        self.assertEqual(res["rerun"], [])
        self.assertEqual(len(res["changed"]), 1)

    def test_declining_remotion_switches_engine(self):
        res = self.diff("install:\n  approved: [remotion]\n", "install:\n  declined: [remotion]\n")
        self.assertEqual(self.keys(res), ["motion", "checks", "delivery"])
        self.assertTrue(any("render engine changed (remotion -> ffmpeg)" in n for n in res["notes"]))

    def test_approving_remotion_keeps_engine(self):
        res = self.diff("", "install:\n  approved: [remotion]\n")
        self.assertEqual(res["rerun"], [])

    def test_multiple_changes_run_order_and_owners(self):
        res = self.diff("", "music:\n  style: calm\nprivacy:\n  real_data: true\n")
        self.assertEqual(self.keys(res), ["blur", "mix", "checks", "delivery"])
        self.assertEqual(res["rerun"][0]["owner"], project.OWNERS["blur"])

    def test_every_schema_field_has_a_rule(self):
        for path in config.flatten(config.defaults()):
            config.lookup_rule(path)

    def test_diff_text_output(self):
        self.write("")
        self.cli("apply")
        self.write("motion:\n  level: basic\n")
        self.cli("apply")
        self.write("motion:\n  level: cinematic\n")
        code, out, _ = self.cli("diff")
        self.assertEqual(code, 0)
        self.assertIn('motion.level: "basic" -> "cinematic"', out)
        self.assertIn("motion (motion-designer)", out)

    def test_invalid_file_blocks_diff_and_apply(self):
        self.write("motion:\n  level: wild\n")
        self.assertEqual(self.cli("diff")[0], 2)
        self.assertEqual(self.cli("apply")[0], 2)
        self.assertFalse(os.path.exists(config.snapshot_path(self.path)))

    def test_apply_snapshot_then_clean_diff(self):
        self.write("length_s: 60\n")
        code, _, _ = self.cli("apply")
        self.assertEqual(code, 0)
        with open(config.snapshot_path(self.path), encoding="utf-8") as f:
            snap = json.load(f)
        self.assertEqual(snap["config"]["length_s"], 60)
        self.assertIn("no changes", self.cli("diff")[1])

    def test_corrupt_snapshot(self):
        self.write("")
        with open(config.snapshot_path(self.path), "w", encoding="utf-8") as f:
            f.write("{nope")
        code, _, err = self.cli("diff")
        self.assertEqual(code, 2)
        self.assertIn("unreadable", err)


class Decisions(Workspace):
    """Choices made stage by stage: null = undecided, never assumed."""

    def bad(self, text, *fragments):
        self.write(text)
        code, _, err = self.cli("validate")
        self.assertEqual(code, 2, err)
        for f in fragments:
            self.assertIn(f, err)

    def test_new_values_valid(self):
        self.write('voice:\n  engine: none\nformats: null\ncaptions:\n  enabled: true\n  burn_in: true\n'
                   '  layout: step_band\n  band:\n    accent: "#00ff00"\nmusic:\n  enabled: true\n'
                   '  file: assets/bed.mp3\n')
        cfg = config.load_config(self.path)
        self.assertEqual(cfg["voice"]["engine"], "none")
        self.assertEqual(cfg["captions"]["band"], {"accent": "#00ff00", "from": "#0B1020", "to": "#1B2540"})
        self.assertIsNone(cfg["formats"])

    def test_cross_checks(self):
        self.bad("captions:\n  layout: step_band\n", "set captions.burn_in: true")
        self.bad('captions:\n  band:\n    accent: "#12"\n', "captions.band.accent")
        self.bad("captions:\n  band:\n    top: red\n", "captions.band.top: unknown key")
        for f in ("/tmp/a.mp3", "../a.mp3", "a/../../b.mp3", "https://x.test/a.mp3", '"~/a.mp3"', '"C:/a.mp3"'):
            self.bad("music:\n  file: %s\n" % f, "music.file")

    def test_older_files_count_as_decided(self):
        self.write("captions:\n  burn_in: true\nmusic:\n  style: calm\n")
        cfg = config.load_config(self.path)
        self.assertTrue(cfg["captions"]["enabled"])
        self.assertTrue(cfg["music"]["enabled"])
        self.write("captions:\n  burn_in: false\n")
        cfg = config.load_config(self.path)
        self.assertIsNone(cfg["captions"]["enabled"])
        self.assertIsNone(cfg["music"]["enabled"])
        self.write("captions:\n  enabled: false\n  burn_in: true\n")
        self.assertFalse(config.load_config(self.path)["captions"]["enabled"])

    def test_old_project_with_explicit_engine_keeps_working(self):
        self.write("voice:\n  engine: edge\nmotion:\n  level: basic\nformats: [\"16:9\"]\n")
        cfg = config.load_config(self.path)
        self.assertEqual((cfg["voice"]["engine"], cfg["motion"]["level"], cfg["formats"]),
                         ("edge", "basic", ["16:9"]))

    def test_example_project_validates(self):
        path = os.path.join(config.PLUGIN_ROOT, "..", "..", "example", ".demo", "ai-video-trends-v2", "demo.yaml")
        code, _, err = run("--project", path, "validate")
        self.assertEqual(code, 0, err)

    def test_validate_lists_undecided(self):
        self.write("")
        out = self.cli("validate")[1]
        for path in config.DECISIONS:
            self.assertIn(path, out)


class Pending(Workspace):
    def pending(self, text, stage=None):
        self.write(text)
        argv = ["pending", "--json"] + (["--stage", stage] if stage else [])
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, err)
        return {r["stage"]: [a["field"] for a in r["ask"]] for r in json.loads(out)["stages"]}

    def template(self):
        with open(config.TEMPLATE, encoding="utf-8") as f:
            return f.read()

    def test_fresh_project_by_stage(self):
        self.assertEqual(self.pending(self.template()), {
            "content": ["platform", "length_s"], "record": [],
            "captions": ["captions.enabled", "captions.band", "voice.language"],
            "voice": ["voice.engine", "voice.name", "voice.language"],
            "effects": ["motion.level", "install", "formats"],
            "music": ["music.enabled", "music.file"], "output": []})

    def test_one_stage_only(self):
        self.assertEqual(list(self.pending("", "music")), ["music"])

    def test_decided_is_not_asked(self):
        got = self.pending("platform: web\nlength_s: 60\nformats: [\"9:16\"]\nvoice:\n  engine: none\n  language: en\n"
                           "motion:\n  level: none\ncaptions:\n  enabled: false\nmusic:\n  enabled: false\n"
                           "install:\n  declined: [remotion]\n")
        self.assertEqual(sum(got.values(), []), [])

    def test_voice_follow_ups(self):
        self.assertEqual(self.pending("voice:\n  engine: edge\n  language: vi\n", "voice"),
                         {"voice": ["voice.name"]})
        self.assertEqual(self.pending("voice:\n  engine: recorded\n  language: vi\n", "voice"), {"voice": []})

    def test_options_set_valid_config(self):
        self.write("platform: android\n")
        res = json.loads(self.cli("pending", "--json")[1])["stages"]
        for r in res:
            for a in r["ask"]:
                for o in a["options"]:
                    cfg = {}
                    for path, value in o["set"].items():
                        if path.startswith("install."):
                            value = [value[1:]]
                        node = cfg
                        parts = path.split(".")
                        for part in parts[:-1]:
                            node = node.setdefault(part, {})
                        node[parts[-1]] = value
                    self.assertEqual(config.validate_tree(cfg), [], o)
                    self.assertEqual(config.cross_check(config.merge(config.defaults(), cfg)), [], o)
        formats = [a for r in res for a in r["ask"] if a["field"] == "formats"][0]
        self.assertEqual(formats["recommended"], ["9:16"])

    def test_text_output_and_read_only(self):
        self.write("voice:\n  engine: edge\n")
        before = sorted(os.listdir(self.dir))
        code, out, _ = self.cli("pending", "--stage", "record")
        self.assertEqual(code, 0)
        self.assertIn("RECORD confirmation", out)
        code, out, _ = self.cli("pending", "--stage", "effects")
        self.assertIn('recommended: "basic"', out)
        self.assertEqual(sorted(os.listdir(self.dir)), before)

    def test_step_band_on_portrait_is_a_warning(self):
        band = "captions:\n  enabled: true\n  burn_in: true\n  layout: step_band\n"
        self.write(band)
        res = json.loads(self.cli("pending", "--json", "--stage", "effects")[1])["stages"][0]["ask"]
        self.assertIn("TikTok", [a for a in res if a["field"] == "formats"][0]["hint"])
        self.assertNotIn("warning", self.cli("validate")[1])
        self.write(band + 'formats: ["9:16"]\n')
        code, out, _ = self.cli("validate")
        self.assertEqual(code, 0)
        self.assertIn("warning: 9:16 with step_band", out)

    def test_bad_stage(self):
        self.write("")
        self.assertEqual(self.cli("pending", "--stage", "render")[0], 2)


class DiffStages(Workspace):
    """Switching voice, captions and music on or off."""
    diff, keys = DiffMapping.diff, DiffMapping.keys
    VOICED = "voice:\n  engine: edge\n"
    SILENT = "voice:\n  engine: none\n"

    def narration(self, body="## s01\ntext\n", name="narration.md"):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            f.write(body)

    def test_first_decision_invalidates_nothing(self):
        res = self.diff("", 'voice:\n  engine: edge\nmotion:\n  level: basic\nformats: ["9:16"]\n'
                            "captions:\n  enabled: true\nmusic:\n  enabled: true\n")
        self.assertEqual((res["rerun"], res["pre"], res["gates"]), ([], [], []))

    def test_undecided_again_invalidates_nothing(self):
        res = self.diff(self.VOICED, "")
        self.assertEqual((res["rerun"], res["pre"]), ([], []))

    def test_add_voice_to_a_silent_video(self):
        res = self.diff(self.SILENT, self.VOICED)
        self.assertEqual((res["pre"], res["gates"]), (["scriptwriter"], ["text"]))
        self.assertEqual(self.keys(res)[0], "voice")
        self.assertNotIn("events", self.keys(res))
        self.narration()
        res = self.diff(self.SILENT, self.VOICED)
        self.assertEqual((res["pre"], res["gates"]), ([], []))

    def test_add_voice_in_another_language(self):
        base = "language: en\n"
        res = self.diff(base + "voice:\n  engine: none\n  language: vi\n",
                        base + "voice:\n  engine: edge\n  language: vi\n")
        self.assertEqual(res["pre"], ["scriptwriter", "localizer"])

    def test_voice_off(self):
        res = self.diff(self.VOICED, self.SILENT)
        self.assertEqual(self.keys(res), ["timeline", "motion", "captions", "mix", "checks", "delivery"])
        self.assertEqual(res["pre"], [])

    def test_voice_settings_without_voice(self):
        res = self.diff(self.SILENT, self.SILENT + '  rate: "-10%"\n')
        self.assertEqual(res["rerun"], [])

    def test_captions_on_off(self):
        on, off = "captions:\n  enabled: true\n", "captions:\n  enabled: false\n"
        self.narration()
        res = self.diff(self.VOICED + off, self.VOICED + on)
        self.assertEqual((self.keys(res), res["pre"]), (["captions", "checks", "delivery"], []))
        res = self.diff(self.VOICED + on, self.VOICED + off)
        self.assertEqual(self.keys(res), ["checks", "delivery"])
        res = self.diff(self.SILENT + off, self.SILENT + on)
        self.assertIn("timeline", self.keys(res))
        self.assertNotIn("voice", self.keys(res))

    def test_step_band_needs_band_copy(self):
        base = self.SILENT + "captions:\n  enabled: true\n  burn_in: true\n"
        self.narration()
        res = self.diff(base, base + "  layout: step_band\n")
        self.assertEqual((res["pre"], res["gates"]), (["scriptwriter"], ["text"]))
        self.assertIn("timeline", self.keys(res))
        self.narration("## s01\ntext\n\n## Band copy\n| step | pill | head | sub |\n")
        res = self.diff(base, base + "  layout: step_band\n")
        self.assertEqual(res["pre"], [])
        res = self.diff(base, base + '  band:\n    accent: "#FFFFFF"\n')
        self.assertEqual(self.keys(res), ["checks", "delivery"])

    def test_silent_language_change_retimes(self):
        cap = "captions:\n  enabled: %s\n"
        base = "language: en\n" + self.SILENT
        for enabled in ("true", "false"):
            res = self.diff(base + "  language: vi\n" + cap % enabled, base + "  language: de\n" + cap % enabled)
            self.assertEqual("timeline" in self.keys(res), enabled == "true", self.keys(res))
            self.assertEqual("captions" in self.keys(res), enabled == "true", self.keys(res))
            self.assertIn("art", self.keys(res))

    def test_new_source_text_outdates_the_translation(self):
        base = "language: en\n" + self.SILENT + "  language: vi\ncaptions:\n  enabled: true\n  burn_in: true\n"
        band = "## s01\ntext\n\n## Band copy\n| step | pill | head | sub |\n"
        after = base + "  layout: step_band\n"
        for source, translation, pre in (
                ("## s01\ntext\n", "## s01\nchu\n", ["scriptwriter", "localizer"]),
                (None, "## s01\nchu\n", ["scriptwriter", "localizer"]),
                (band, "## s01\nchu\n", ["localizer"]),
                (band, None, ["localizer"]),
                (band, band, [])):
            for name, body in (("narration.md", source), ("narration.vi.md", translation)):
                if body is not None:
                    self.narration(body, name)
                elif os.path.exists(os.path.join(self.dir, name)):
                    os.remove(os.path.join(self.dir, name))
            self.assertEqual(self.diff(base, after)["pre"], pre, (source, translation))

    def test_music_on_off(self):
        on, off = "music:\n  enabled: true\n", "music:\n  enabled: false\n"
        for before, after in ((off, on), (on, off)):
            res = self.diff(self.VOICED + before, self.VOICED + after)
            self.assertEqual(self.keys(res), ["mix", "checks", "delivery"], after)
        res = self.diff(self.SILENT + on, self.SILENT + off)
        self.assertEqual(self.keys(res), ["checks", "delivery"])
        res = self.diff(on, on + "  file: a.mp3\n")
        self.assertEqual(self.keys(res), ["mix", "checks", "delivery"])


class ReviewFixes(Workspace):
    """Old snapshots, field-wise apply, and half-answered choices."""
    DONE = ("platform: web\nlength_s: 60\nvoice:\n  engine: edge\n  name: en-US-AndrewNeural\n"
            "captions:\n  enabled: true\n  burn_in: true\n")

    def snapshot(self):
        with open(config.snapshot_path(self.path), encoding="utf-8") as f:
            return json.load(f)

    def diff_paths(self):
        return [c["path"] for c in json.loads(self.cli("diff", "--json")[1])["changed"]]

    def produced(self, key, owner):
        ppath = os.path.join(self.dir, "project.json")
        data = os.path.join(self.dir, "key.json")
        with open(data, "w", encoding="utf-8") as f:
            f.write("{}")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            project.main(["--project", ppath, "init"])
            self.assertEqual(project.main(["--project", ppath, "set", key, "--as", owner, "--file", data]), 0)

    def fields(self, stage):
        res = json.loads(self.cli("pending", "--json", "--stage", stage)[1])
        return [a["field"] for a in res["stages"][0]["ask"]]

    def test_old_snapshot_without_the_new_fields_is_unchanged(self):
        self.write(self.DONE)
        self.cli("apply")
        data = self.snapshot()
        cap = data["config"]["captions"]
        del cap["enabled"], cap["layout"], cap["band"], data["config"]["music"]["file"]
        del data["config"]["music"]["enabled"]
        with open(config.snapshot_path(self.path), "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(self.diff_paths(), [])

    def test_example_project_shows_no_change(self):
        path = os.path.join(HERE, "..", "..", "..", "..", "example", ".demo",
                            "ai-video-trends-v2", "demo.yaml")
        code, out, err = run("--project", path, "diff", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["changed"], [])

    def test_apply_field_keeps_other_edits_visible(self):
        self.write(self.DONE)
        self.cli("apply")
        self.write(self.DONE.replace("Andrew", "Ava") + "motion:\n  level: basic\n")
        self.produced("voice", "voice-producer")
        self.assertEqual(self.cli("apply", "--field", "motion.level")[0], 0)
        self.assertEqual(self.diff_paths(), ["voice.name"])

    def test_apply_field_keeps_a_change_to_something_already_made(self):
        self.write(self.DONE)
        self.cli("apply")
        self.produced("voice", "voice-producer")
        self.write(self.DONE.replace("Andrew", "Ava"))
        code, out, _ = self.cli("apply", "--field", "voice.name")
        self.assertEqual(code, 0)
        self.assertIn("kept for diff: voice.name", out)
        self.assertEqual(self.diff_paths(), ["voice.name"])

    def test_apply_field_takes_a_first_decision(self):
        self.write("platform: web\n")
        self.cli("apply")
        self.write("platform: web\nvoice:\n  language: vi\ncaptions:\n  enabled: true\n  burn_in: true\n")
        self.assertEqual(self.cli("apply", "--field", "voice.language", "captions")[0], 0)
        self.assertEqual(self.diff_paths(), [])

    def test_apply_unknown_field(self):
        self.write("")
        self.cli("apply")
        self.assertEqual(self.cli("apply", "--field", "voice.nmae")[0], 2)

    def test_voice_of_another_engine_is_asked_again(self):
        self.write(self.DONE.replace("engine: edge", "engine: elevenlabs"))
        self.assertIn("voice.name", self.fields("voice"))
        self.assertIn("warning: voice.name", self.cli("validate")[1])
        self.write(self.DONE)
        self.assertNotIn("voice.name", self.fields("voice"))
        self.assertNotIn("warning", self.cli("validate")[1])

    def test_captions_wanted_without_a_form(self):
        self.write("captions:\n  enabled: true\n")
        self.assertIn("captions.layout", self.fields("captions"))
        self.write("captions:\n  enabled: true\n  burn_in: false\n")
        self.assertNotIn("captions.layout", self.fields("captions"))
        self.write("captions:\n  enabled: true\n  burn_in: true\n  layout: step_band\n")
        self.assertIn("captions.band", self.fields("captions"))

    def test_template_leaves_the_form_open(self):
        with open(config.TEMPLATE, encoding="utf-8") as f:
            text = f.read()
        self.write(text.replace("  enabled: null      # true | false (text", "  enabled: true      # true | false (text"))
        self.assertIn("captions.layout", self.fields("captions"))

    def test_on_screen_language_without_voice_or_captions(self):
        silent = "voice:\n  engine: none\ncaptions:\n  enabled: false\n"
        self.write(silent)
        self.assertIn("voice.language", self.fields("effects"))
        self.write(silent.replace("none\n", "none\n  language: vi\n"))
        self.assertNotIn("voice.language", self.fields("effects"))

    def test_step_band_without_remotion(self):
        band = "captions:\n  enabled: true\n  burn_in: true\n  layout: step_band\n"
        self.write(band + "install:\n  declined: [remotion]\n")
        self.assertIn("warning: step_band needs Remotion", self.cli("validate")[1])
        self.write("install:\n  declined: [remotion]\n")
        ask = json.loads(self.cli("pending", "--json", "--stage", "captions")[1])["stages"][0]["ask"]
        self.assertNotIn("step_band", [o["value"] for o in ask[0]["options"]])


if __name__ == "__main__":
    unittest.main()
