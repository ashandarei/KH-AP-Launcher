import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import kh_launcher as kh


def zip_data(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return stream.getvalue()


def player(core=False, player="Alice"):
    files = {n: "{}" for n in (kh.CORE_FILES if core else kh.SEED_FILES)}
    settings = {"seed": "01234"}
    if not core:
        files.update({"mod.yml": "unused", "scripts/evil.lua": "never installed"})
        settings.update(world_version=[1, 4, 3], slot_name=player)
    files["settings.json"] = json.dumps(settings)
    files["archipelago.json"] = json.dumps({"game": "Kingdom Hearts", "player_name": player})
    return files


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(kh, "HOME", self.base / "profile"))
        self.path = self.base / "seed.zip"
        self.game = self.base / "game"
        self.game.mkdir()
        (self.game / kh.GAME).touch()

    def test_identify_player_not_filename(self):
        self.path.write_bytes(zip_data({"P1_0.6.8.zip": zip_data(player()),
                                        "P2.zip": zip_data(player(True, "Bob"))}))
        info, contents = kh.read_seed(self.path, "Alice")
        self.assertEqual(info["world"], kh.VERSION)
        self.assertEqual(set(contents), set(kh.SEED_FILES.values()))
        self.assertEqual(kh.read_seed(self.path, "Bob")[0]["world"], "0.6.8")
        with self.assertRaisesRegex(ValueError, "Multiple"):
            kh.read_seed(self.path)
        with self.assertRaises(ValueError):
            kh.read_seed(self.path, "Carol")

    def test_bad_pin_and_mismatched_player(self):
        for core in (True, False):
            files = player(core)
            self.path.write_bytes(zip_data(files))
            with self.assertRaises(ValueError):
                kh.read_seed(self.path, "Bob")
            info = json.loads(files["archipelago.json"])
            info["world_release"] = {"game": "Kingdom Hearts", "release": "0.6.8", "sha256": "a" * 64}
            files["archipelago.json"] = json.dumps(info)
            self.path.write_bytes(zip_data(files))
            with self.assertRaises(ValueError):
                kh.read_seed(self.path)

    def test_preserve_shared_paths(self):
        config = ('[kh1]\nscripts = [{path="scripts/kh1/",relative=true}]\ngame_docs = "old"\n'
                  '[kh2]\nscripts = [{path="D:/Other/scripts",relative=false}]\n')
        updated = kh.lua_settings(config, self.base, "Steam")
        self.assertIn(config[config.index("[kh2]"):].encode(), updated)
        self.assertEqual(kh.lua_settings(updated.decode(), self.base, "Steam"), updated)
        with self.assertRaises(ValueError):
            kh.lua_settings(updated.decode(), self.game, "Steam")

    def test_bbs_seed_uses_fixed_target_and_matches_slot(self):
        self.path.write_bytes(zip_data({
            "archipelago.json": json.dumps({"game": "Kingdom Hearts Birth by Sleep", "player_name": "Alice"}),
            "mod.yml": "ignored", "seed.lua": 'LUAGUI_NAME = "bbsAPSeed"',
        }))
        _, data = kh.read_seed(self.path, "Alice", "bbs")
        self.assertEqual(set(data), {"scripts/seed.lua"})
        with self.assertRaises(ValueError):
            kh.read_seed(self.path, "Bob", "bbs")
        with self.assertRaises(ValueError):
            kh.read_seed(self.path, "Alice", "kh1")

    def test_titles_keep_separate_mod_roots(self):
        self.enterContext(patch.object(kh, "loaders", return_value={}))
        self.enterContext(patch.object(kh, "closed"))
        mod = zip_data({"mod/mod.yml": "assets: [{name: scripts/test.lua, method: copy, source: [{name: A.lua}]}]",
                        "mod/a.lua": b"test"})
        self.enterContext(patch.object(kh, "package", side_effect=lambda *_: zipfile.ZipFile(io.BytesIO(mod))))
        with patch.object(kh.os, "startfile", create=True) as launch:
            for key in ("bbs", "kh3d", "recom"):
                (self.game / kh.PROGRAMS[key]).touch()
                info = {"world": key, "player": "Alice", "seed": "123"}
                kh.switch(self.game, "Steam", (info, {}), lambda _: None, key)
                kh.play(self.game, "Steam", info, key)
                launch.assert_called_with("steam://rungameid/" + ("2552440" if key == "kh3d" else "2552430"))
        kh.switch(self.game, "Steam", key="bbs")
        root = kh.mod_root(self.game)
        self.assertFalse((root / "bbs").exists())
        for key in ("kh3d", "recom"):
            self.assertEqual((root / key / "scripts/test.lua").read_bytes(), b"test")

    def test_emulator_routes(self):
        hawk = self.base / "EmuHawk.exe"
        hawk.touch()
        with (patch.object(kh.subprocess, "Popen") as spawn, patch.object(kh, "download", return_value=hawk),
              patch.object(kh, "package", return_value=zipfile.ZipFile(io.BytesIO(zip_data({"MelonMix.exe": b"ok"}))))):
            rom = self.base / "my game.gba"
            rom.touch()
            kh.emulator("com", rom, hawk, print)
            command = spawn.call_args.args[0]
            self.assertEqual(command[0], str(hawk))
            self.assertTrue(command[1].startswith("--lua="))
            with self.assertRaises(ValueError):
                kh.emulator("days", rom, hawk, print)
            nds = self.base / "days.nds"
            nds.touch()
            kh.emulator("days", nds, hawk, print)
            self.assertEqual(spawn.call_args.args[0], [str(kh.HOME / "days/MelonMix.exe"), str(nds)])

    def test_mod_swap_and_restore(self):
        root = self.base / "openkh/mod"
        live = root / "kh1"
        live.mkdir(parents=True)
        (live / "previous").touch()
        (self.game / "panacea_settings.txt").write_text(f"mod_path={root}\nenable_cache=true\n")
        self.path.write_bytes(zip_data(player(True)))
        seed = kh.read_seed(self.path)
        self.enterContext(patch.object(kh, "loaders", return_value={}))
        self.enterContext(patch.object(kh, "closed"))
        generate = self.enterContext(patch.object(kh, "core_mod", side_effect=ValueError("failed")))
        with self.assertRaisesRegex(ValueError, "failed"):
            kh.switch(self.game, "Steam", seed, lambda _: None)
        self.assertTrue((live / "previous").exists())
        generate.side_effect = lambda game, info, data, put, log: put("scripts/generated.lua", b"ok")
        for _ in range(2):
            kh.switch(self.game, "Steam", seed, lambda _: None)
            self.assertTrue((live / "scripts/generated.lua").is_file())
            self.assertFalse((live / "previous").exists())
        with patch.object(kh.os, "startfile", create=True) as launch:
            with self.assertRaises(ValueError):
                kh.play(self.game, "Steam", {"player": "Bob"})
            kh.play(self.game, "Steam", seed[0])
            launch.assert_called_once_with(kh.LAUNCH["Steam"])
        kh.switch(self.game, "Steam")
        self.assertTrue((live / "previous").is_file())
        self.assertFalse((live / kh.MARKER).exists())


if __name__ == "__main__":
    unittest.main()
