import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from inputdeck import core
from inputdeck.core import Step


def ev(t, name, v):
    return (t, name, v)


class MacroTests(unittest.TestCase):
    def test_tap_and_wait(self):
        steps = core.events_to_steps([ev(0.0, "KEY_A", 1), ev(0.05, "KEY_A", 0),
                                      ev(0.65, "KEY_B", 1), ev(0.70, "KEY_B", 0)])
        self.assertEqual(core.steps_to_text(steps), "key(KEY_A).wait(600).key(KEY_B)")

    def test_chord_uses_down_up(self):
        steps = core.events_to_steps([
            ev(0.0, "KEY_LEFTCTRL", 1), ev(0.1, "KEY_C", 1), ev(0.15, "KEY_C", 0),
            ev(0.3, "KEY_LEFTCTRL", 0)])
        self.assertEqual(core.steps_to_text(steps),
                         "key_down(KEY_LEFTCTRL).wait(100).key(KEY_C).wait(150).key_up(KEY_LEFTCTRL)")

    def test_long_press_is_not_a_tap(self):
        steps = core.events_to_steps([ev(0, "BTN_LEFT", 1), ev(0.5, "BTN_LEFT", 0)])
        self.assertEqual(core.steps_to_text(steps), "key_down(BTN_LEFT).wait(500).key_up(BTN_LEFT)")

    def test_orphan_release_dropped_and_stuck_key_released(self):
        steps = core.events_to_steps([ev(0, "BTN_LEFT", 0), ev(1, "KEY_A", 1)])
        self.assertEqual(core.steps_to_text(steps), "key(KEY_A)")

    def test_fixed_delay(self):
        steps = core.events_to_steps([ev(0, "KEY_A", 1), ev(0.01, "KEY_A", 0),
                                      ev(3, "KEY_B", 1), ev(3.01, "KEY_B", 0)], fixed_delay_ms=50)
        self.assertEqual(core.steps_to_text(steps), "key(KEY_A).wait(50).key(KEY_B)")

    def test_parse_roundtrip(self):
        text = "key_down(KEY_LEFTCTRL).wait(100).key(KEY_C).key_up(KEY_LEFTCTRL)"
        steps = core.parse_macro(text)
        self.assertEqual(core.steps_to_text(steps), text)
        self.assertEqual(steps[1], Step("wait", 100))

    def test_parse_rejects_unknown_functions(self):
        self.assertIsNone(core.parse_macro("repeat(3, key(a))"))
        self.assertIsNone(core.parse_macro("hold_keys(a, b)"))
        self.assertEqual(core.parse_macro(""), [])

    def test_loop_wrap_unwrap(self):
        self.assertEqual(core.wrap_loop("key(BTN_LEFT)", "hold", 50), "hold(key(BTN_LEFT).wait(50))")
        self.assertEqual(core.wrap_loop("key(a)", "toggle"), "toggle(key(a))")
        self.assertEqual(core.wrap_loop("key(a)", ""), "key(a)")
        self.assertEqual(core.unwrap_loop("hold(key(BTN_LEFT).wait(50))"), ("hold", "key(BTN_LEFT)", 50))
        self.assertEqual(core.unwrap_loop("toggle(key(a))"), ("toggle", "key(a)", 0))
        self.assertEqual(core.unwrap_loop("key(a).key(b)"), ("", "key(a).key(b)", 0))

    def test_loop_around_a_plain_key_or_hotkey(self):
        self.assertEqual(core.wrap_loop("KEY_C", "toggle", 3500), "toggle(key(KEY_C).wait(3500))")
        self.assertEqual(core.wrap_loop("KEY_C", "hold"), "hold(key(KEY_C))")
        ctrl_c = "key_down(KEY_LEFTCTRL).key(KEY_C).key_up(KEY_LEFTCTRL)"
        self.assertEqual(core.wrap_loop("hold_keys(KEY_LEFTCTRL, KEY_C)", "hold", 50), f"hold({ctrl_c}.wait(50))")
        self.assertEqual(core.wrap_loop("KEY_LEFTCTRL + KEY_C", "toggle"), f"toggle({ctrl_c})")
        self.assertEqual(core.wrap_loop("KEY_C", ""), "KEY_C")
        self.assertEqual(core.wrap_loop("disable", "hold", 50), "disable")
        mode, inner, delay = core.unwrap_loop("toggle(KEY_C.wait(3500))")
        self.assertEqual(core.wrap_loop(inner, mode, delay), "toggle(key(KEY_C).wait(3500))")

    def test_keys_to_output(self):
        self.assertEqual(core.keys_to_output(["KEY_A"]), "KEY_A")
        self.assertEqual(core.keys_to_output(["KEY_LEFTCTRL", "KEY_C"]), "hold_keys(KEY_LEFTCTRL, KEY_C)")

    def test_guess_target(self):
        self.assertEqual(core.guess_target("KEY_A"), "keyboard")
        self.assertEqual(core.guess_target("Control_L + a"), "keyboard")
        self.assertEqual(core.guess_target("BTN_LEFT"), "mouse")
        self.assertEqual(core.guess_target("key(BTN_LEFT).wait(50)"), "mouse")
        self.assertEqual(core.guess_target("key(KEY_A).key(BTN_RIGHT)"), "keyboard + mouse")
        self.assertEqual(core.guess_target("hold_keys(KEY_A, BTN_SIDE)"), "keyboard + mouse")
        self.assertEqual(core.guess_target("wheel(up, 10)"), "mouse")

    def test_left_click_guard(self):
        swallow = core.make_mapping([(1, 272, None)], "KEY_A", "keyboard")
        autofire = core.make_mapping([(1, 272, None)], "hold(key(BTN_LEFT).wait(50))", "mouse")
        chord = core.make_mapping([(1, 29, None), (1, 272, None)], "KEY_A", "keyboard")
        self.assertTrue(core.blocks_left_click([swallow]))
        self.assertFalse(core.blocks_left_click([autofire]))
        self.assertFalse(core.blocks_left_click([chord]))

    def test_syntax_check(self):
        self.assertIsNone(core.check_macro_syntax("key(a).wait(1)"))
        self.assertIsNotNone(core.check_macro_syntax("key(a"))
        self.assertIsNotNone(core.check_macro_syntax("key(a))"))


class MappingTests(unittest.TestCase):
    def test_make_mapping_keeps_unknown_fields(self):
        base = {"macro_key_sleep_ms": 100, "release_timeout": 0.2, "output_type": 2}
        m = core.make_mapping([(1, 30, "abc")], "KEY_B", "keyboard", base)
        self.assertEqual(m["macro_key_sleep_ms"], 100)
        self.assertEqual(m["release_timeout"], 0.2)
        self.assertNotIn("output_type", m)
        self.assertEqual(m["input_combination"], [{"type": 1, "code": 30, "origin_hash": "abc"}])
        self.assertEqual(core.describe_input(m), "KEY_A")


class PresetStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.paths = core.Paths(self.tmp / "ir", self.tmp / "cfg", self.tmp / "data")
        self.store = core.PresetStore(self.paths)

    def test_create_save_load_backup_delete(self):
        self.assertEqual(self.store.devices(), [])
        self.store.create("Mouse X", "Default")
        self.assertEqual(self.store.presets("Mouse X"), ["Default"])
        m = [core.make_mapping([(1, 275, None)], "KEY_F", "keyboard")]
        self.store.save("Mouse X", "Default", m)
        self.assertEqual(self.store.load("Mouse X", "Default"), m)
        self.store.save("Mouse X", "Default", [])
        self.assertTrue(list((self.paths.backups_dir / "Mouse X").glob("Default.json.*")))
        self.store.create("Mouse X", "Game", base="Default")
        self.store.delete("Mouse X", "Game")
        self.assertEqual(self.store.presets("Mouse X"), ["Default"])
        self.assertTrue(list((self.paths.trash_dir / "Mouse X").glob("Game.json.*")))

    def damage(self, content: bytes) -> Path:
        path = self.store.file("Mouse X", "Default")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_every_kind_of_damaged_preset_is_a_preset_error(self):
        for content in (b'[{"input_combination": [{"ty', b'[{"name": "\xff"}]', b'{"a": 1}', b"[1, 2]",
                        b'[{"input_combination": 5}]', b'[{"input_combination": [30]}]'):
            with self.subTest(content=content):
                self.damage(content)
                with self.assertRaises(core.PresetError):
                    self.store.load("Mouse X", "Default")
        self.damage(b"")
        self.assertEqual(self.store.load("Mouse X", "Default"), [])
        with self.assertRaisesRegex(core.PresetError, "no such preset"):
            self.store.load("Mouse X", "Nope")

    def test_unreadable_preset_is_a_preset_error(self):
        self.store.file("Mouse X", "Default").mkdir(parents=True)
        with self.assertRaisesRegex(core.PresetError, "can't be read"):
            self.store.load("Mouse X", "Default")

    def test_newest_backup_skips_damaged_and_empty_ones(self):
        self.assertIsNone(self.store.newest_backup("Mouse X", "Default"))
        folder = self.paths.backups_dir / "Mouse X"
        folder.mkdir(parents=True)
        m = [core.make_mapping([(1, 275, None)], "KEY_F", "keyboard")]
        for name, content in (("Default.json.20260101-000000", "[]"),
                              ("Default.json.20260102-000000", json.dumps(m)),
                              ("Default.json.20260103-000000", "[{"),
                              ("Default.json.20260104-000000", ""),
                              ("Default2.json.20260105-000000", json.dumps(m + m))):
            (folder / name).write_text(content)
        path, mappings = self.store.newest_backup("Mouse X", "Default")
        self.assertEqual((path.name, mappings), ("Default.json.20260102-000000", m))

    def test_backups_made_in_the_same_second_are_all_kept(self):
        for output in ("KEY_A", "KEY_B", "KEY_C"):
            self.store.save("Mouse X", "Default", [core.make_mapping([(1, 275, None)], output, "keyboard")])
        backups = sorted((self.paths.backups_dir / "Mouse X").iterdir())
        self.assertEqual([json.loads(p.read_text())[0]["output_symbol"] for p in backups], ["KEY_A", "KEY_B"])

    def test_duplicate_and_bad_files(self):
        self.store.create("K", "A")
        with self.assertRaises(core.PresetError):
            self.store.create("K", "A")
        self.store.file("K", "A").write_text("{not json")
        with self.assertRaises(core.PresetError):
            self.store.load("K", "A")
        self.store.file("K", "A").write_text('{"a": 1}')
        with self.assertRaises(core.PresetError):
            self.store.load("K", "A")
        self.store.file("K", "A").write_text("")
        self.assertEqual(self.store.load("K", "A"), [])

    def test_loads_documented_example(self):
        example = [{"input_combination": [{"type": 1, "code": 307}], "target_uinput": "keyboard",
                    "output_symbol": "key(2).key(3)", "macro_key_sleep_ms": 100},
                   {"input_combination": [{"type": 3, "code": 1}], "target_uinput": "mouse",
                    "output_type": 2, "output_code": 1, "gain": 0.5}]
        self.store.file("gamepad", "a").parent.mkdir(parents=True)
        self.store.file("gamepad", "a").write_text(json.dumps(example))
        loaded = self.store.load("gamepad", "a")
        self.assertEqual(core.describe_output(loaded[1]), "analog 2:1")
        self.store.save("gamepad", "a", loaded)
        self.assertEqual(self.store.load("gamepad", "a"), example)


class HashRepairTests(unittest.TestCase):
    def test_repair_unique_and_ambiguous(self):
        nodes = [{"hash": "n1", "codes": {(1, 30), (1, 31)}},
                 {"hash": "n2", "codes": {(1, 272), (1, 273)}},
                 {"hash": "n3", "codes": {(1, 272), (1, 274)}}]
        mappings = [core.make_mapping([(1, 30, "stale")], "KEY_B", "keyboard"),
                    core.make_mapping([(1, 272, "stale2")], "KEY_C", "keyboard"),
                    core.make_mapping([(1, 273, "n2")], "KEY_D", "keyboard"),
                    core.make_mapping([(1, 999, "stale3")], "KEY_E", "keyboard")]
        out, changes, unresolved = core.repair_origin_hashes(mappings, nodes)
        self.assertEqual(out[0]["input_combination"][0]["origin_hash"], "n1")
        self.assertEqual(out[1]["input_combination"][0]["origin_hash"], "n2")
        self.assertEqual(len(changes), 2)
        self.assertEqual(len(unresolved), 1)

    def test_origin_hash_recipe(self):
        h = core.origin_hash({1: [30]}, "Kbd")
        self.assertEqual(len(h), 32)
        self.assertEqual(h, core.origin_hash({1: [30]}, "Kbd"))
        self.assertNotEqual(h, core.origin_hash({1: [31]}, "Kbd"))


class RuleTests(unittest.TestCase):
    TEXT = """# comment
Palworld-Win64-Shipping.exe|Razer Tartarus|Palworld
tModLoader | Razer Tartarus | Terraria   # trailing
DEFAULT|Razer Tartarus|Default
steam|Mouse|Browsing
bad line
"""

    def test_parse_dump_roundtrip(self):
        rules = core.parse_rules(self.TEXT)
        self.assertEqual(len(rules), 4)
        self.assertEqual(core.parse_rules(core.dump_rules(rules)), rules)

    def test_decide_first_match_per_device_and_default(self):
        rules = core.parse_rules(self.TEXT)
        self.assertEqual(core.decide(rules, ["/usr/bin/bash"]), {"Razer Tartarus": "Default"})
        got = core.decide(rules, ["/x/Palworld-Win64-Shipping.exe -foo", "tmodloader"])
        self.assertEqual(got, {"Razer Tartarus": "Palworld"})
        got = core.decide(rules, ["/home/u/.steam/steam"])
        self.assertEqual(got, {"Razer Tartarus": "Default", "Mouse": "Browsing"})

    def test_scan_processes(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "123").mkdir()
        (tmp / "123" / "cmdline").write_bytes(b"/usr/bin/game\0--fullscreen\0")
        (tmp / "124").mkdir()
        (tmp / "124" / "cmdline").write_bytes(b"")
        (tmp / "self").mkdir()
        self.assertEqual(core.scan_processes(tmp), ["/usr/bin/game --fullscreen"])

    def test_save_rules_makes_backup(self):
        tmp = Path(tempfile.mkdtemp()) / "rules.txt"
        core.save_rules(tmp, core.parse_rules(self.TEXT))
        core.save_rules(tmp, [])
        self.assertTrue(tmp.with_name("rules.txt.bak").is_file())
        self.assertEqual(core.load_rules(tmp), [])


class LogFileTests(unittest.TestCase):
    def test_append_tail_rotate(self):
        p = Path(tempfile.mkdtemp()) / "sub" / "x.log"
        self.assertEqual(core.read_tail(p), "(nothing logged yet)")
        for i in range(50):
            core.append_log(p, f"line {i}")
        self.assertEqual(core.read_tail(p, 3), "line 47\nline 48\nline 49")
        core.rotate_log(p, max_bytes=10_000)
        self.assertEqual(len(p.read_text().splitlines()), 50)
        core.rotate_log(p, max_bytes=100, keep_lines=5)
        self.assertEqual(p.read_text().splitlines(), [f"line {i}" for i in range(45, 50)])
        core.rotate_log(p.with_name("missing.log"))


class SwitcherWarningTests(unittest.TestCase):
    def test_skipped_mappings_show_up_in_the_switch_log(self):
        tmp = Path(tempfile.mkdtemp())
        paths = core.Paths(tmp / "ir", tmp / "cfg", tmp / "data")
        store = core.PresetStore(paths)
        store.create("Pad", "Game")

        class Ctl:
            last_warnings = ["KEY_8: expected ')' — skipped", "KEY_3: “p” was read as KEY_P"]

            def start(self, d, p):
                return 0, ""

        logs = []
        sw = core.Switcher(Ctl(), store, lambda: [core.Rule("x", "Pad", "Game")], lambda: ["x"], logs.append)
        sw.tick()
        self.assertEqual(len(logs), 1)
        self.assertIn("1 mapping(s) skipped", logs[0])


class SwitcherWaitingTests(unittest.TestCase):
    def test_log_says_when_a_switch_is_still_waiting(self):
        class Control:
            waiting, running = {"Mouse"}, {}

            def start(self, device, preset):
                return 0, ""

        class Store:
            def exists(self, device, preset):
                return True

        logs: list = []
        core.Switcher(Control(), Store(), lambda: [core.Rule("DEFAULT", "Mouse", "Game")],
                      scan=lambda: [], log=logs.append).tick()
        self.assertIn("once all keys", logs[0])


class KeyCapTests(unittest.TestCase):
    def test_labels(self):
        for name, label in (("KEY_LEFTCTRL", "Left Ctrl"), ("BTN_SIDE", "Side button"), ("KEY_F5", "F5"),
                            ("KEY_A", "A"), ("KEY_ENTER", "Enter"), ("KEY_VOLUMEUP", "Volumeup")):
            self.assertEqual(core.key_label(name), label)

    def test_only_plain_keys_become_caps(self):
        self.assertEqual(core.cap_names("KEY_A"), ["KEY_A"])
        self.assertEqual(core.cap_names("KEY_LEFTCTRL + BTN_MIDDLE"), ["KEY_LEFTCTRL", "BTN_MIDDLE"])
        self.assertEqual(core.cap_names("hold_keys(KEY_LEFTCTRL, KEY_C)"), ["KEY_LEFTCTRL", "KEY_C"])
        for other in ("key(KEY_A)", "toggle(key(BTN_LEFT).wait(50))", "disable", "a", "(none)", "(empty)",
                      "axis 2:8", "analog 2:0", ""):
            self.assertIsNone(core.cap_names(other), other)


class HasMappingsTests(unittest.TestCase):
    def test_empty_presets_do_not_count_but_damaged_ones_do(self):
        tmp = Path(tempfile.mkdtemp())
        store = core.PresetStore(core.Paths(tmp / "ir", tmp / "cfg", tmp / "data"))
        self.assertFalse(store.has_mappings("Mouse"))
        store.create("Mouse", "Default")
        self.assertFalse(store.has_mappings("Mouse"))
        store.save("Mouse", "Game", [core.make_mapping([(1, 275, None)], "KEY_F", "keyboard")])
        self.assertTrue(store.has_mappings("Mouse"))
        store.file("Mouse", "Game").write_text("[{")
        self.assertTrue(store.has_mappings("Mouse"))


class SettingsFileTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.paths = core.Paths(tmp / "ir", tmp / "cfg", tmp / "data")
        self.paths.config_dir.mkdir(parents=True)

    def kept(self):
        return [p.read_bytes() for p in self.paths.config_dir.glob("settings.json.damaged-*")]

    def test_damaged_file_is_copied_before_it_is_written(self):
        for content in (b'{"lights": {"a', b"[1]", b'{"interval": "fast"}', b"\xff"):
            with self.subTest(content=content):
                for old in self.paths.config_dir.iterdir():
                    old.unlink()
                self.paths.settings_file.write_bytes(content)
                settings = core.load_settings(self.paths)
                self.assertEqual(settings["interval"], 3.0)
                self.assertTrue(core.settings_problem(self.paths))
                core.save_settings(self.paths, settings)
                self.assertEqual(self.kept(), [content])
                self.assertEqual(core.settings_problem(self.paths), "")

    def test_good_values_survive_next_to_a_bad_one(self):
        self.paths.settings_file.write_text('{"interval": 0, "notify": "yes", "lights": {"a": 1}, "new": 5}')
        settings = core.load_settings(self.paths)
        self.assertEqual((settings["interval"], settings["notify"], settings["lights"], settings["new"]),
                         (1.0, False, {"a": 1}, 5))

    def test_missing_and_healthy_files_are_not_problems(self):
        self.assertEqual(core.settings_problem(self.paths), "")
        core.save_settings(self.paths, dict(core.DEFAULT_SETTINGS))
        core.save_settings(self.paths, dict(core.DEFAULT_SETTINGS))
        self.assertEqual(self.kept(), [])


class RulesFileTests(unittest.TestCase):
    def test_missing_is_empty_but_unreadable_is_an_error(self):
        path = Path(tempfile.mkdtemp()) / "rules.txt"
        self.assertEqual(core.load_rules(path), [])
        path.write_bytes("game|Mäuse|Default\n".encode("latin-1"))
        with self.assertRaisesRegex(core.RulesError, "UTF-8"):
            core.load_rules(path)
        path.unlink()
        path.mkdir()
        with self.assertRaisesRegex(core.RulesError, "can't be read"):
            core.load_rules(path)

    def test_daemon_keeps_its_rules_when_the_file_gets_damaged(self):
        import contextlib
        import io
        import os
        import unittest.mock as m
        from inputdeck import __main__ as cli
        tmp = Path(tempfile.mkdtemp())
        paths = core.Paths(tmp / "ir", tmp / "cfg", tmp / "data")
        path = tmp / "rules.txt"
        path.write_text("game|Mouse X|Game\n")
        seen = []

        class FakeSwitcher:
            def __init__(self, control, store, get_rules, **_kw):
                self.get_rules = get_rules

            def start(self):
                seen.append(self.get_rules())
                path.write_bytes(b"game|\xff|Game\n")
                os.utime(path, (1, 1))
                seen.extend([self.get_rules(), self.get_rules()])

            def stop(self):
                pass

        out = io.StringIO()
        with m.patch.object(cli.core, "Switcher", FakeSwitcher), m.patch.object(cli.signal, "signal"), \
                m.patch.object(cli.threading, "Event"), contextlib.redirect_stdout(out):
            self.assertEqual(cli.run_daemon(paths, path), 0)
        self.assertEqual([[r.preset for r in rules] for rules in seen], [["Game"]] * 3)
        self.assertEqual(out.getvalue().count("[error]"), 1)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.lib = core.MacroLibrary(core.Paths(tmp / "ir", tmp / "cfg", tmp / "data"))

    def test_save_get_rename_delete(self):
        self.assertEqual(self.lib.all(), [])
        self.lib.save(" Autoclick ", "hold(key(BTN_LEFT).wait(50))")
        self.assertEqual(self.lib.get("autoclick"), "hold(key(BTN_LEFT).wait(50))")
        with self.assertRaises(core.LibraryError):
            self.lib.save("AUTOCLICK", "key(a)")
        self.lib.save("AUTOCLICK", "key(a)", overwrite=True)
        self.assertEqual(self.lib.names(), ["Autoclick"])
        self.lib.save("Other", "key(b)")
        with self.assertRaises(core.LibraryError):
            self.lib.rename("Other", "autoclick")
        self.lib.rename("Other", "Second")
        self.lib.delete("Autoclick")
        self.assertEqual(self.lib.names(), ["Second"])
        with self.assertRaises(core.LibraryError):
            self.lib.save("", "key(a)")

    def test_a_damaged_library_is_never_written_over(self):
        self.lib.path.parent.mkdir(parents=True, exist_ok=True)
        good = {"name": "a", "output": "key(a)"}
        for content in (b"not json", b"[]", b'{"macros": 5}', b'{"macros": [{"name": "\xff"}]}',
                        json.dumps({"macros": [good, {"name": "no output"}]}).encode()):
            with self.subTest(content=content):
                self.lib.path.write_bytes(content)
                self.assertEqual(self.lib.all(), [good] if b"no output" in content else [])
                self.assertIn(str(self.lib.path), self.lib.problem())
                for change in (lambda: self.lib.save("x", "key(a)"),
                               lambda: self.lib.save("x", "key(a)", overwrite=True),
                               lambda: self.lib.rename("a", "b"), lambda: self.lib.delete("a")):
                    with self.assertRaises(core.LibraryError) as caught:
                        change()
                    self.assertNotIsInstance(caught.exception, core.MacroExists)
                self.assertEqual(self.lib.path.read_bytes(), content)

    def test_missing_library_is_simply_empty(self):
        self.assertEqual(self.lib.problem(), "")
        self.lib.save("x", "key(a)")
        self.assertEqual(self.lib.names(), ["x"])


class PathsTests(unittest.TestCase):
    def test_standalone_uses_own_folder_and_prefers_input_remappers_when_present(self):
        import os
        import unittest.mock as m
        tmp = Path(tempfile.mkdtemp())
        env = {"XDG_CONFIG_HOME": str(tmp / "cfg"), "XDG_DATA_HOME": str(tmp / "data")}
        with m.patch.dict(os.environ, env), m.patch.object(core.shutil, "which", lambda e: None):
            os.environ.pop("INPUT_REMAPPER_CONFIG_DIR", None)
            p = core.Paths.default()
            self.assertEqual(p.presets_dir, tmp / "cfg" / "inputdeck" / "presets")
            (tmp / "cfg" / "input-remapper-2").mkdir(parents=True)
            self.assertEqual(core.Paths.default().remapper_dir, tmp / "cfg" / "input-remapper-2")
        with m.patch.dict(os.environ, env), m.patch.object(core.shutil, "which", lambda e: "/bin/x"):
            os.environ.pop("INPUT_REMAPPER_CONFIG_DIR", None)
            (tmp / "cfg" / "input-remapper-2").rmdir()
            self.assertEqual(core.Paths.default().remapper_dir, tmp / "cfg" / "input-remapper-2")


class SetupTests(unittest.TestCase):
    def test_hints_follow_package_manager(self):
        import unittest.mock as m
        for exe, family, expect in (("pacman", "pacman", "sudo pacman -S --needed python-pyqt6 python-evdev"),
                                    ("apt-get", "apt", "sudo apt install python3-pyqt6 python3-evdev"),
                                    ("dnf", "dnf", "sudo dnf install python3-qt6 python3-evdev")):
            with m.patch.object(core.shutil, "which", lambda e, exe=exe: "/bin/x" if e == exe else None):
                self.assertEqual(core.package_manager(), family)
                self.assertEqual(core.python_deps_hint(), expect)
        with m.patch.object(core.shutil, "which", lambda e: None):
            self.assertEqual(core.package_manager(), "")
            self.assertIn("venv", core.python_deps_hint())

    def test_report_flags_old_1x_folder(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "input-remapper").mkdir()
        paths = core.Paths(tmp / "input-remapper", tmp / "c", tmp / "d")
        ctl = core.RemapperControl(runner=lambda c: (1, ""), binary="/nonexistent")
        report = {w: ok for ok, w, _h in core.setup_report(ctl, paths)}
        self.assertFalse(report["input-remapper 2.x preset folder (not the 1.x layout)"])
        paths2 = core.Paths(tmp / "input-remapper-2", tmp / "c", tmp / "d")
        report2 = {w: ok for ok, w, _h in core.setup_report(ctl, paths2)}
        self.assertTrue(report2["input-remapper 2.x preset folder (not the 1.x layout)"])


class FakeControl:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def start(self, device, preset):
        self.calls.append((device, preset))
        return (1, "boom") if self.fail else (0, "")


class SwitcherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.paths = core.Paths(self.tmp / "ir", self.tmp / "cfg", self.tmp / "data")
        self.store = core.PresetStore(self.paths)
        for p in ("Default", "Game"):
            self.store.create("Pad", p)
        self.procs = ["bash"]
        self.logs = []

    def make(self, control):
        rules = core.parse_rules("mygame|Pad|Game\nDEFAULT|Pad|Default\nother|Pad|Missing")
        return core.Switcher(control, self.store, lambda: rules, lambda: list(self.procs),
                             self.logs.append)

    def test_switches_only_on_change(self):
        c = FakeControl()
        s = self.make(c)
        s.tick(); s.tick()
        self.assertEqual(c.calls, [("Pad", "Default")])
        self.procs.append("/opt/mygame")
        s.tick(); s.tick()
        self.assertEqual(c.calls, [("Pad", "Default"), ("Pad", "Game")])
        self.procs.remove("/opt/mygame")
        s.tick()
        self.assertEqual(c.calls[-1], ("Pad", "Default"))

    def test_missing_preset_is_skipped_and_failures_back_off(self):
        c = FakeControl()
        s = self.make(c)
        self.procs.append("other")
        s.tick()
        self.assertEqual(c.calls, [])
        self.assertTrue(any("does not exist" in l for l in self.logs))
        self.procs.remove("other")
        c2 = FakeControl(fail=True)
        s2 = self.make(c2)
        s2.tick(); s2.tick()
        self.assertEqual(len(c2.calls), 1)

    def test_pause_resume_reapplies(self):
        c = FakeControl()
        s = self.make(c)
        s.tick()
        s.pause(); s.tick()
        self.assertEqual(len(c.calls), 1)
        s.resume(); s.tick()
        self.assertEqual(len(c.calls), 2)
        s.pause(); s.resume(keep=["Pad"]); s.tick()
        self.assertEqual(len(c.calls), 2)
        self.procs.append("mygame"); s.tick()
        self.assertEqual(c.calls[-1], ("Pad", "Game"))


class ControlTests(unittest.TestCase):
    def test_commands(self):
        seen = []
        ctl = core.RemapperControl(runner=lambda cmd: (seen.append(cmd), (0, "Daemon answered with \"hello\""))[1],
                                   binary="irc")
        self.assertTrue(ctl.hello())
        ctl.start("Dev", "P")
        ctl.stop("Dev")
        ctl.stop_all()
        self.assertEqual(seen[1], ["irc", "--command", "start", "--device", "Dev", "--preset", "P"])
        self.assertEqual(seen[2], ["irc", "--command", "stop", "--device", "Dev"])
        self.assertEqual(seen[3], ["irc", "--command", "stop-all"])
        self.assertEqual(ctl.running, {})

    def test_tracks_running_presets(self):
        ctl = core.RemapperControl(runner=lambda cmd: (0, ""), binary="irc")
        ctl.start("A", "P1"); ctl.start("B", "P2"); ctl.stop("A")
        self.assertEqual(ctl.running, {"B": "P2"})
        ctl.stop_all()
        self.assertEqual(ctl.running, {})
        failing = core.RemapperControl(runner=lambda cmd: (1, "x"), binary="irc")
        failing.start("A", "P")
        self.assertEqual(failing.running, {})
        self.assertEqual(ctl.autoload()[0], 0)


if __name__ == "__main__":
    unittest.main()
