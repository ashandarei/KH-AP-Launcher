"""Windows launcher for Kingdom Hearts Archipelago."""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

import psutil
import yaml

TITLE = "KH AP Launcher"
GAME = "KINGDOM HEARTS FINAL MIX.exe"
COLLECTION = "KINGDOM HEARTS -HD 1.5+2.5 ReMIX-"
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / TITLE
VERSION = "1.4.3"
WORLD = "88e2879ab235c7cd0a5869c011110ea07df893542858c43175fa68327504759d"
LAUNCH = {
    "Steam": "steam://rungameid/2552430",
    "Epic": "com.epicgames.launcher://apps/4158b699dd70447a981fee752d970a3e%3A5aac304f0e8948268ddfd404334dbdc7"
            "%3A68c214c58f694ae88c2dab6f209b43e4?action=launch&silent=true",
}
GAMES = {"kh1": "Kingdom Hearts Final Mix", "bbs": "Birth by Sleep Final Mix",
         "recom": "Re:Chain of Memories", "kh3d": "Dream Drop Distance",
         "com": "Chain of Memories (GBA)", "days": "358/2 Days (DS)"}
PROGRAMS = {"kh1": GAME, "bbs": "KINGDOM HEARTS Birth by Sleep FINAL MIX.exe",
            "recom": "KINGDOM HEARTS Re_Chain of Memories.exe",
            "kh3d": "KINGDOM HEARTS Dream Drop Distance.exe"}
CLIENTS = {"bbs": "KHBBS Client", "recom": "KHRECOM Client", "kh3d": "KHDDD Client",
           "com": "KHCOM Client", "days": "KH Days Client"}
DDD_COLLECTION = "KINGDOM HEARTS HD 2.8 Final Chapter Prologue"
DDD_LAUNCH = {
    "Steam": "steam://rungameid/2552440",
    "Epic": "com.epicgames.launcher://apps/c8ff067c1c984cd7ab1998e8a9afc8b6%3Aaa743b9f52e84930b0ba1b701951e927"
            "%3Ad1a8f7c478d4439b8c60a5808715dc05?action=launch&silent=true",
}
PACKAGES = {
    "bbs": ("https://codeload.github.com/gaithern/KH-BBS-AP-LUA/zip/0eb576f9ccb3c071f79d426e31f5467d9e5e6acb",
            "3060f81281eb69bfa4a8deddf491bb9f6df39491ae5bcf7d50cb153970b82e77"),
    "recom": ("https://codeload.github.com/gaithern/KH-RECOM-AP-LUA/zip/d5e5c06bb8dd803ee153d2ba47a862fc773c9901",
              "cc75d246ef3660fbc716ae36ca6b2f08b7820888480fe5ddd86a5a32eb50dac4"),
    "kh3d": ("https://codeload.github.com/LuxMake/KHDDD-AP/zip/a549d143c843c05609df048e96aa48fb878d34c5",
             "7665d49156b2c9ea257dbb3e344b76d47e41e94e7433b1007372c49e6cb0e7f5"),
    "days": ("https://github.com/LanaHIki/KHMelonMixAP/releases/download/0.4/MelonMixAp.v0.4.zip",
             "59030de5d316436b856f9b76c359fdc400a89f76739c35de0996302ebf7d99a0"),
    "com": ("https://github.com/gaithernOrg/ArchipelagoKHCOM/releases/download/1.0.1/connector_khcom.lua",
            "1d78195bff9fe88e5419dfd7ad35e7e01ef0c823797624282cd1714daf843ff6"),
    "generator": ("https://github.com/gaithern/KH1FM-RANDOMIZER/releases/download/0.8.7/kh1rando_v0.8.7.zip",
                  "9a1cd031c24101ddb7c21487be274375ac2c82aa340ed8f8ec2dc6a52d8366e4"),
    "openkh": ("https://github.com/OpenKH/OpenKh/releases/download/release2-1816/openkh.zip",
               "51196349e6dce8ae211f0d42a868360f7d70954b8a0c6f1b820265b23c345b16"),
    "lua": ("https://github.com/Sirius902/LuaBackend/releases/download/v1.9.1-hook/DBGHELP.zip",
            "61889ff6f7af080d9f65db8c5ded8e3521311999aaa23e2b62d9cf172d818fd0"),
    "lib": ("https://codeload.github.com/gaithern/KH1-LUA-LIBRARY/zip/cfa86f6061461262ec805f97eedeb4bd4958a399",
            "fbacec9c7b320e1b7231e432bbac59c24eb20505b5147e2874e18c9bb6e3abc8"),
    "core": ("https://codeload.github.com/gaithern/KH1-RANDOMIZER/zip/4496996e781db14adc925bb3a8eeec00d9170d64",
             "892058a53efdebfce386e3ae47ae7171698d4e0f526363ef6e084abc7c666f85"),
}
DEPENDENCIES = ("avcodec-vgmstream-59 avformat-vgmstream-59 avutil-vgmstream-57 bass bass_vgmstream "
                "libatrac9 libcelt-0061 libcelt-0110 libg719_decode libmpg123-0 libspeex-1 libvorbis "
                "swresample-vgmstream-4").split()
# Never accept file destinations, scripts or libraries from a room archive.
SEED_FILES = {name + ".json": "scripts/io_packages/json/" + name + ".json" for name in (
    "item_location_map location_spheres progression_locations weapon_stats settings ap_costs mp_costs "
    "spell_effectiveness sora_level_ups party_level_ups items locations").split()}
SEED_FILES.update({"UK_Word.bin": "remastered/btltbl.bin/UK_Word.bin",
                   "UK_ItemHelp.bin": "remastered/btltbl.bin/UK_ItemHelp.bin",
                   "UK_sysmsg.binl": "remastered/menu/uk/sysmsg.bin/UK_sysmsg.binl"})
LIMIT = 32 << 20
MARKER = ".kh-ap-launcher.json"


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
        except Exception:
            f.close()
            temp.unlink()
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def download(key, log):
    url, expected = PACKAGES[key]
    path = HOME / "downloads" / (expected + ".zip")
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        log("Downloading " + key + "…")
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read(100 << 20)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Download checksum mismatch for " + key)
        atomic(path, data)
    return path


def package(key, log):
    return zipfile.ZipFile(download(key, log))


def bbs_seed(z, player):
    if sorted(z.namelist()) != ["archipelago.json", "mod.yml", "seed.lua"] or sum(
            i.file_size for i in z.infolist()) > 4 << 20:
        raise ValueError("Expected a BBS seed ZIP.")
    info = json.loads(z.read("archipelago.json"))
    if not isinstance(info, dict) or info.get("game") != "Kingdom Hearts Birth by Sleep":
        raise ValueError("Not a BBS player.")
    slot = info.get("player_name")
    if not isinstance(slot, str) or not slot or (player and player != slot):
        raise ValueError("The BBS seed does not match the player.")
    script = z.read("seed.lua")
    if not script.startswith(b'LUAGUI_NAME = "bbsAPSeed"'):
        raise ValueError("Unrecognized BBS seed script.")
    info = {"player": slot, "seed": hashlib.sha256(script).hexdigest()[:16], "world": "bbs"}
    return info, {"scripts/seed.lua": script}


def read_seed(path, player="", key="kh1"):
    reader = bbs_seed if key == "bbs" else player_seed
    if path.stat().st_size > 512 << 20:
        raise ValueError("Choose the individual KH1 player ZIP.")
    with zipfile.ZipFile(path) as z:
        if "archipelago.json" in z.namelist():
            return reader(z, player)
        entries = [i for i in z.infolist() if i.filename.lower().endswith(".zip")]
        if len(entries) > 512 or sum(i.file_size for i in entries) > 256 << 20:
            raise ValueError("Choose the individual KH1 player ZIP.")
        matches = []
        for entry in entries:
            if entry.file_size > LIMIT:
                continue
            try:
                with zipfile.ZipFile(io.BytesIO(z.read(entry))) as inner:
                    result = reader(inner, player)
            except (KeyError, ValueError, zipfile.BadZipFile):
                continue
            if matches:
                raise ValueError("Multiple seeds match. Choose a player ZIP.")
            matches.append(result)
        if not matches:
            raise ValueError("No matching player ZIP in this generation.")
        return matches[0]


CORE = "5eb77c9aa9672abd12ec8214b3b4168996d9d992b36afe9387d0280a4ecaf0aa"
CORE_FILES = {"item_location_map.json", "settings.json", "keyblade_stats.json", "ap_costs.json"}


def player_seed(z, player):
    names = z.namelist()
    if set(names) == CORE_FILES | {"archipelago.json"} and len(names) == 5:
        if sum(i.file_size for i in z.infolist()) > LIMIT:
            raise ValueError("Oversized KH1 patch.")
        info = json.loads(z.read("archipelago.json"))
        settings = json.loads(z.read("settings.json"))
        if not isinstance(info, dict) or not isinstance(settings, dict):
            raise ValueError("Invalid KH1 player metadata.")
        pin = info.get("world_release")
        slot = info.get("player_name")
        if (info.get("game") != "Kingdom Hearts" or not isinstance(slot, str) or not slot
                or (player and player != slot) or "world_version" in settings
                or not re.fullmatch(r"[0-9]{1,20}", str(settings.get("seed")))
                or (pin is not None and (not isinstance(pin, dict) or pin.get("release") != "0.6.8"
                                         or pin.get("sha256") != CORE or pin.get("game") != "Kingdom Hearts"))):
            raise ValueError("Expected the matching AP 0.6.8 player ZIP.")
        data = {name: z.read(name) for name in CORE_FILES}
        for raw in data.values():
            json.loads(raw)
        return {"player": slot, "seed": str(settings["seed"]), "world": "0.6.8"}, data
    if (len(names) > 64 or len(set(names)) != len(names) or sum(i.file_size for i in z.infolist()) > LIMIT
            or not set(SEED_FILES).union({"archipelago.json", "mod.yml"}) <= set(names)):
        raise ValueError("Expected a KH1 beta 1.4.3 player ZIP.")
    info = json.loads(z.read("archipelago.json"))
    settings = json.loads(z.read("settings.json"))
    if not isinstance(info, dict) or not isinstance(settings, dict):
        raise ValueError("Invalid player metadata.")
    slot = info.get("player_name")
    pin = info.get("world_release")
    if (info.get("game") != "Kingdom Hearts" or settings.get("world_version") != [1, 4, 3]
            or (pin is not None and (not isinstance(pin, dict) or pin.get("release") != VERSION
                                     or pin.get("sha256") != WORLD or pin.get("game") != "Kingdom Hearts"))):
        raise ValueError("Only the KH1 1.4.3 beta is supported.")
    if not isinstance(slot, str) or not slot or slot != settings.get("slot_name") or (player and player != slot):
        raise ValueError("The selected player and seed do not match.")
    contents = {dest: z.read(name) for name, dest in SEED_FILES.items()}
    for name, data in contents.items():
        if name.endswith(".json"):
            json.loads(data)
    return {"player": slot, "seed": str(settings["seed"]), "world": VERSION}, contents


def run_tool(command, cwd):
    # Each generator invocation gets its own clean working directory.
    if getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    result = subprocess.run(command, cwd=cwd, creationflags=subprocess.CREATE_NO_WINDOW,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=300,
                            env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    if result.returncode:
        raise ValueError("KH1 tool failed. " + (result.stderr or result.stdout).decode(errors="replace")[-600:])


def core_mod(game, info, contents, put, log):
    dotnet = Path(os.environ["ProgramFiles"]) / "dotnet/dotnet.exe"
    if not dotnet.is_file():
        raise ValueError("Install the x64 .NET 8 runtime for the AP 0.6.8 data extractor.")
    image = game / "Image/dt"
    if not (image / "kh1_first.hed").is_file():
        raise ValueError("Missing KH1 game data under Image/dt.")
    with tempfile.TemporaryDirectory(prefix="kh1-build-") as tmp:
        work = Path(tmp)
        with package("generator", log) as archive:
            archive.extractall(work)
        with package("openkh", log) as archive:
            for name in archive.namelist():
                if name.startswith("openkh/Apps/") and (name.endswith(".dll") or "/resources/" in name):
                    archive.extract(name, work)
        apps = work / "openkh/Apps"
        helper = Path(__file__).resolve().parent / "extractor"
        if not getattr(sys, "frozen", False):
            helper = helper / "bin/Release/net8.0"
        for name in ("Extract.dll", "Extract.runtimeconfig.json", "Extract.deps.json"):
            shutil.copyfile(helper / name, apps / name)
        files = set()
        for table in (work / "Documentation").glob("KH1FM Documentation*.csv"):
            with table.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
                for row in csv.DictReader(stream):
                    if row.get("File"):
                        files.add(row["File"].lstrip("/").removeprefix("remastered/").split("/")[0])
        names = work / "required.txt"
        names.write_text("\n".join(sorted(files)), encoding="utf-8")
        log("Reading the KH1 files needed for this seed…")
        run_tool([dotnet, apps / "Extract.dll", image, work / "data", names], apps)
        patch = work / "player.zip"
        with zipfile.ZipFile(patch, "w") as rebuilt:
            for name, data in contents.items():
                rebuilt.writestr(name, data)
        log("Generating the AP 0.6.8 mod…")
        run_tool([work / "mod_generator.exe", "--ignore-gooey", patch, work / "data"], work)
        outputs = list((work / "Output").glob("mod_*.zip"))
        if len(outputs) != 1:
            raise ValueError("The KH1 generator did not produce a single mod.")
        with zipfile.ZipFile(outputs[0]) as mod:
            title = yaml.safe_load(mod.read("mod.yml"))["title"]
            if title != f"KH1 Randomizer Seed {int(info['seed']):X}":
                raise ValueError("Unexpected generated seed.")
            for member in mod.infolist():
                if not member.is_dir() and member.filename != "mod.yml":
                    put(member.filename, mod.read(member))


def build(folder, seed, log, game, key="kh1"):
    info, contents = seed
    paths = set()

    def put(name, data):
        target = folder / name
        if not target.resolve().is_relative_to(folder) or "\\" in name or ":" in name:
            raise ValueError("Invalid mod path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        paths.add(name)

    legacy = info["world"] == "0.6.8"
    if legacy:
        core_mod(game, info, contents, put, log)
    mods = ("lib", "core") if key == "kh1" else (key,)
    for mod in (() if legacy else mods):
        with package(mod, log) as z:
            prefix = z.namelist()[0].partition("/")[0] + "/"
            assets = yaml.safe_load(z.read(prefix + "mod.yml"))["assets"]
            # OpenKH resolves manifest sources on Windows, including DDD's Lboard_Finder.lua.
            members = {n.casefold(): n for n in z.namelist()}
            for asset in assets:
                if asset["method"] != "copy" or len(asset["source"]) != 1:
                    raise ValueError("Unsupported mod operation.")
                put(asset["name"], z.read(members[(prefix + asset["source"][0]["name"]).casefold()]))
    if not legacy:
        for name, data in contents.items():
            put(name, data)

    def destination(name):
        if name.startswith(("scripts/", "dlls/")):
            return "special/" + name
        prefix = "Recom/" if key == "recom" else key + "_first/"
        if "remastered" in name or "raw" in name:
            return prefix + name
        return prefix + "original/" + name

    mapping = "".join(f"{name} $$$$ {destination(name)}\n" for name in sorted(paths))
    (folder / "patch-package-map.txt").write_text(mapping, encoding="utf-8")
    (folder / MARKER).write_text(json.dumps(info), encoding="utf-8")


def closed():
    for process in psutil.process_iter(["name"]):
        name = (process.info["name"] or "").upper()
        if name.startswith(("KINGDOM HEARTS FINAL MIX", "KINGDOM HEARTS II FINAL MIX",
                            "KINGDOM HEARTS BIRTH BY SLEEP", "KINGDOM HEARTS RE_CHAIN",
                            "KINGDOM HEARTS HD 1.5+2.5", "KINGDOM HEARTS THEATER",
                            "KINGDOM HEARTS DREAM DROP", "KINGDOM HEARTS HD 2.8")):
            raise ValueError("Close the Kingdom Hearts games and collection launcher first.")


def read_text(path):
    return path.read_text(encoding="utf-8-sig") if path.exists() else ""


def mod_root(game):
    settings = read_text(game / "panacea_settings.txt")
    paths = re.findall(r"(?im)^[ \t]*mod_path[ \t]*=(.*)$", settings)
    if len(paths) > 1:
        raise ValueError("Check duplicate mod_path lines in panacea_settings.txt.")
    root = Path(paths[0].strip().strip('"')) if paths else HOME / "mod"
    if not root.is_absolute() or root == root.parent or root.resolve() != root:
        raise ValueError("Choose a normal absolute Panacea mod folder.")
    return root


def lua_settings(text, root, store, key="kh1"):
    # Change only the selected game table in the shared configuration.
    parsed = tomllib.loads(text)
    scripts = parsed[key]["scripts"]
    target = (root / key / "scripts").as_posix()
    if any(not entry.get("relative") and Path(entry["path"]) != Path(target) for entry in scripts):
        raise ValueError("Another absolute scripts folder is active. Disable it in LuaBackend.toml first.")
    section = re.search(rf"(?ms)^\[{key}\].*?(?=^\[|\Z)", text)
    if not section:
        raise ValueError(f"Missing [{key}] in LuaBackend.toml.")
    block = section[0]
    if not any(not entry.get("relative") for entry in scripts):
        line = 'scripts = [{ path = "scripts/' + key + '/", relative = true }, { path = ' + json.dumps(target)
        line += ', relative = false }]'
        block = re.sub(r"(?m)^scripts\s*=.*$", lambda _: line, block)
    docs = ("My Games/" if store == "Steam" else "") + (
        DDD_COLLECTION if key == "kh3d" else "KINGDOM HEARTS HD 1.5+2.5 ReMIX")
    block = re.sub(r"(?m)^game_docs\s*=.*$", 'game_docs = "' + docs + '"', block)
    updated = text[:section.start()] + block + text[section.end():]
    config = tomllib.loads(updated)[key]
    if not any(Path(item["path"]) == Path(target) for item in config["scripts"]) or config.get("game_docs") != docs:
        raise ValueError("Unrecognized LuaBackend.toml format.")
    return updated.encode()


def loaders(game, root, store, log, key):
    with package("openkh", log) as z:
        files = {game / "DBGHELP.dll": z.read("openkh/Apps/OpenKH.Panacea.dll")}
        for dep in DEPENDENCIES:
            files[game / "dependencies" / (dep + ".dll")] = z.read("openkh/Apps/" + dep + ".dll")
    with package("lua", log) as z:
        files[game / "LuaBackend.dll"] = z.read("DBGHELP.dll")
        config = game / "LuaBackend.toml"
        files[config] = lua_settings(read_text(config) or z.read("LuaBackend.toml").decode("utf-8-sig"), root, store, key)
    panacea = game / "panacea_settings.txt"
    if not re.search(r"(?im)^[ \t]*mod_path[ \t]*=", read_text(panacea)):
        files[panacea] = (read_text(panacea) + f"\nmod_path={root}\n").encode()
    if (game / "version.dll").exists():
        raise ValueError("Check the existing version.dll loader before installing Panacea.")
    for path, data in files.items():
        if path.resolve() != path:
            raise ValueError("Linked game file. Check " + str(path))
        if path.suffix == ".dll" and path.exists() and path.read_bytes() != data:
            raise ValueError("Conflicting loader. Back up and remove it first.\n" + str(path))
    return files


def switch(game, store, seed=None, log=print, key="kh1"):
    game = game.resolve()
    if not (game / PROGRAMS[key]).is_file():
        raise ValueError("Choose the collection folder containing " + PROGRAMS[key])
    closed()
    root = mod_root(game)
    live, backup = root / key, root / (key + ".before-kh-ap")
    if live.resolve() != live or backup.resolve() != backup:
        raise ValueError("Linked game folder. Check your Panacea configuration.")
    managed = (live / MARKER).is_file()
    if seed is None and not managed:
        raise ValueError("No managed mod is active here.")
    if live.exists() and not managed and backup.exists():
        raise ValueError("A previous mod backup is still present. Check " + str(backup))
    files = loaders(game, root, store, log, key) if seed else {}
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix="kh-ap-") as temp:
        stage = Path(temp) / "new"
        if seed:
            log("Building the mod…")
            stage.mkdir()
            build(stage, seed, log, game, key)
        closed()
        if mod_root(game) != root or (live / MARKER).is_file() != managed:
            raise ValueError("The mod folder changed during setup. Try again.")
        old = Path(temp) / "old" if managed else backup
        changed = {}
        moved = False
        try:
            for path, data in files.items():
                before = path.read_bytes() if path.exists() else None
                if before == data:
                    continue
                if before is not None:
                    saved = HOME / "backups" / hashlib.sha256(before).hexdigest() / path.name
                    if not saved.exists():
                        atomic(saved, before)
                atomic(path, data)
                changed[path] = before
            if live.exists():
                live.rename(old)
                moved = True
            if seed:
                stage.rename(live)
            elif backup.exists():
                backup.rename(live)
        except BaseException:
            if moved:
                old.rename(live)
            for path, before in reversed(changed.items()):
                if before is None:
                    path.unlink(missing_ok=True)
                else:
                    atomic(path, before)
            raise
    if seed:
        atomic(pref_file(key), json.dumps({"game": str(game), "store": store}).encode())
        return "Installed " + describe(seed[0])
    return "Mod disabled. Shared loaders remain installed."


def pref_file(key):
    return HOME / ("settings.json" if key in ("kh1", "bbs", "recom") else key + ".json")


def describe(info):
    if info["world"] in ("recom", "kh3d"):
        return GAMES[info["world"]] + " companion"
    return f"seed {info['seed']} for {info['player']}"


def play(game, store, expected=None, key="kh1"):
    closed()
    marker = mod_root(game) / key / MARKER
    if not (game / PROGRAMS[key]).is_file() or not marker.is_file():
        raise ValueError("Install the game mod first.")
    if expected and expected != json.loads(read_text(marker)):
        raise ValueError("Install the selected player's seed before playing.")
    path = game / "panacea_settings.txt"
    lines = [line for line in read_text(path).splitlines() if not line.lower().startswith("quick_launch=")]
    quick = "Recom" if key == "recom" else key
    atomic(path, ("\n".join([*lines, "quick_launch=" + quick, ""])).encode())
    os.startfile((DDD_LAUNCH if key == "kh3d" else LAUNCH)[store])


def detect_game(key="kh1"):
    for drive in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        for library in ("Program Files (x86)/Steam", "Steam", "SteamLibrary"):
            folder = Path(drive + ":/") / library / "steamapps/common" / (DDD_COLLECTION if key == "kh3d" else COLLECTION)
            if (folder / PROGRAMS[key]).is_file():
                return {"game": str(folder), "store": "Steam"}
    manifests = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Epic/EpicGamesLauncher/Data/Manifests"
    for path in manifests.glob("*.item"):
        try:
            folder = Path(json.loads(read_text(path))["InstallLocation"])
            if (folder / PROGRAMS[key]).is_file():
                return {"game": str(folder), "store": "Epic"}
        except (KeyError, ValueError, OSError):
            continue
    return {}


def emulator(key, rom, bizhawk, log):
    rom = rom.resolve()
    if not rom.is_file() or rom.suffix.lower() != (".gba" if key == "com" else ".nds"):
        raise ValueError("Choose the correct ROM for this game.")
    folder = HOME / key
    folder.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    if key == "com":
        if not bizhawk.is_file() or bizhawk.name.lower() != "emuhawk.exe":
            raise ValueError("Select EmuHawk.exe from your BizHawk installation.")
        connector = folder / "connector_khcom.lua"
        atomic(connector, download("com", log).read_bytes())
        command = [str(bizhawk.resolve()), f"--lua={connector}", str(rom)]
    else:
        with package("days", log) as z:
            exe = folder / "MelonMix.exe"
            expected = z.read("MelonMix.exe")
            if not exe.is_file() or exe.read_bytes() != expected:
                atomic(exe, expected)
        command = [str(exe), str(rom)]
    subprocess.Popen(command, cwd=folder, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    atomic(pref_file(key), json.dumps({"rom": str(rom), "emulator": str(bizhawk)}).encode())
    return "Started " + GAMES[key] + ". Connect with the " + CLIENTS[key] + "."


def choose_game(args):
    import tkinter as tk
    from tkinter import ttk

    app = tk.Tk()
    app.title(TITLE)
    app.configure(background="#111b2c")
    tk.Label(app, text=TITLE, bg="#111b2c", fg="#78deeb", font=("Segoe UI Semibold", 18)).pack(pady=18)

    def select(key):
        args.game = key
        app.destroy()

    for key, name in GAMES.items():
        ttk.Button(app, text=name, command=lambda k=key: select(k), width=38, padding=9).pack(padx=24, pady=4)
    tk.Label(app, text="Choose a game to set up or play", bg="#111b2c", fg="white").pack(pady=16)
    app.mainloop()


def window(args):
    import tkinter as tk
    from concurrent.futures import ThreadPoolExecutor
    from tkinter import filedialog, messagebox, ttk

    key = args.game
    pc = key in PROGRAMS
    seeded = key in ("kh1", "bbs")
    app = tk.Tk()
    app.title(TITLE)
    app.minsize(650, 410)
    app.columnconfigure(0, weight=1)
    app.configure(background="#111b2c")
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("TLabel", background="#111b2c", foreground="#dce8ff", font=("Segoe UI", 10))
    style.configure("TButton", font=("Segoe UI", 10), padding=7)
    style.configure("Action.TButton", background="#78deeb", foreground="#14243b")
    style.configure("TEntry", padding=7)
    title = ttk.Label(app, text=GAMES[key], font=("Segoe UI Semibold", 20))
    title.grid(row=0, column=0, sticky="w", padx=24, pady=(20, 3))
    ttk.Label(app, text="ARCHIPELAGO   /   " + CLIENTS.get(key, "KH1 BETA + AP 0.6.8"), foreground="#78deeb").grid(
        row=1, column=0, sticky="w", padx=25, pady=(0, 16))
    prefs = json.loads(read_text(pref_file(key)) or "{}") or (detect_game(key) if pc else {})
    rom = tk.StringVar(value=prefs.get("rom", ""))
    bizhawk = tk.StringVar(value=args.bizhawk or prefs.get("emulator", ""))
    game = tk.StringVar(value=prefs.get("game", ""))
    store = tk.StringVar(value=prefs.get("store", "Steam"))
    patch = tk.StringVar(value=args.seed or "")
    buttons = []

    def field(row, title, value, pick):
        ttk.Label(app, text=title).grid(row=row, column=0, sticky="w", padx=25)
        ttk.Entry(app, textvariable=value).grid(row=row + 1, column=0, sticky="ew", padx=(24, 6), pady=(3, 12))

        def browse():
            if selected := pick():
                value.set(selected)

        button = ttk.Button(app, text="Browse…", command=browse)
        button.grid(row=row + 1, column=1, padx=(0, 24), pady=(3, 12))
        buttons.append(button)

    if pc:
        field(2, "Collection folder", game, lambda: filedialog.askdirectory(mustexist=True))
        if seeded:
            field(4, "Player or generation ZIP", patch, lambda: filedialog.askopenfilename(filetypes=[("Seed", "*.zip")]))
        ttk.Combobox(app, textvariable=store, state="readonly", values=list(LAUNCH), width=10).grid(
            row=0, column=1, padx=(0, 24), pady=(20, 3))
    elif key == "com":
        field(2, "BizHawk", bizhawk, lambda: filedialog.askopenfilename(filetypes=[("BizHawk", "EmuHawk.exe")]))
        field(4, "US Game Boy Advance ROM", rom, lambda: filedialog.askopenfilename(filetypes=[("GBA", "*.gba")]))
    else:
        field(2, "European Nintendo DS ROM", rom, lambda: filedialog.askopenfilename(filetypes=[("DS", "*.nds")]))
    status = tk.StringVar()
    connection = "   ·   ".join(filter(None, [args.player, args.server]))
    instructions = {"0.6.8": "AP 0.6.8 uses the separate KH1 Client. Keep it open while playing.",
                    VERSION: "KH1 beta connects in game. Press F4 after launch."}
    detail = instructions.get(args.world, "Beta uses F4 in game. AP 0.6.8 uses the separate KH1 Client.")
    if key in CLIENTS:
        detail = "Keep the " + CLIENTS[key] + " open to connect to Archipelago."
        if key == "days":
            detail = "Connect KH Days Client to MelonMix at the train station plaza, then to the AP server."
        if key == "kh3d":
            detail += " Run the game once before installing."
    ttk.Label(app, text=detail + "\n" + connection, wraplength=590).grid(
        row=6, columnspan=2, sticky="w", padx=24, pady=5)
    ttk.Label(app, textvariable=status, wraplength=590, foreground="#78deeb").grid(
        row=7, columnspan=2, sticky="w", padx=24, pady=6)
    bar = tk.Frame(app, bg="#111b2c")
    bar.grid(row=8, columnspan=2, sticky="ew", padx=24, pady=(8, 20))
    worker = ThreadPoolExecutor(max_workers=1)

    def show_active(*_):
        try:
            if not pc:
                status.set("The launcher downloads the verified connector." if key == "com"
                           else "The launcher downloads MelonMix AP v0.4. Bring your own ROM.")
                return
            marker = mod_root(Path(game.get())) / key / MARKER
            info = json.loads(read_text(marker) or "{}")
            status.set("Active " + describe(info) if info else "Ready for setup.")
        except (ValueError, OSError, KeyError):
            status.set("Check your game folder and Panacea settings.")

    game.trace_add("write", show_active)
    show_active()

    def run(action):
        folder, platform, archive = Path(game.get()), store.get(), Path(patch.get())
        def progress(message):
            app.after(0, status.set, message)

        try:
            if not pc:
                source = "MelonMix AP v0.4" if key == "days" else "the KHCOM Lua connector in BizHawk"
                prompt = f"Download and run {source} using your own ROM?\n\n{rom.get()}"
                work = (emulator, key, Path(rom.get()), Path(bizhawk.get()), progress)
            else:
                if not game.get() or not (folder / PROGRAMS[key]).is_file():
                    raise ValueError("Select the collection folder containing " + PROGRAMS[key])
                seed = None
                if action != "disable":
                    if not seeded:
                        seed = ({"world": key}, {})
                    elif action == "install" or patch.get() or args.seed:
                        if not archive.is_file():
                            raise ValueError("Choose a player or generation ZIP first.")
                        seed = read_seed(archive, args.player, key)
                        if args.world and seed[0]["world"] != args.world:
                            raise ValueError("This ZIP needs a different client. Check the selected APWorld.")
                if action == "play":
                    play(folder, platform, seed[0] if seed else None, key)
                    return
                if seed:
                    info = seed[0]
                    source = {"0.6.8": "Gicu's generator (.NET 8 x64 required for extraction)",
                              VERSION: "Gicu's KH1 Lua Library and Randomizer",
                              "bbs": "the BBS companion and executable Lua code from your seed ZIP",
                              "kh3d": "LuxMake's KHDDD mod", "recom": "Gicu's Re:CoM companion"}[info["world"]]
                    prompt = (f"Install {describe(info)}?\n\nGame folder\n{folder}\n\nActive mods\n"
                              f"{mod_root(folder) / key}\n\n{instructions.get(info['world'], detail)}\n\n"
                              f"This downloads and runs Panacea, LuaBackend and {source}. "
                              "Only proceed if you trust the room and mods. Any previous unmanaged mod folder "
                              "will be set aside until you disable this mod.")
                else:
                    prompt = "Disable the mod and restore the previous folder? Shared loaders stay installed."
                work = (switch, folder, platform, seed, progress, key)
            if not messagebox.askokcancel(TITLE, prompt):
                return
        except Exception as exc:
            messagebox.showerror(TITLE, str(exc))
            return
        for button in buttons:
            button.configure(state="disabled")
        app.protocol("WM_DELETE_WINDOW", lambda: app.bell())
        status.set("Checking files…")
        future = worker.submit(*work)

        def finish():
            if not future.done():
                app.after(100, finish)
                return
            app.protocol("WM_DELETE_WINDOW", app.destroy)
            for button in buttons:
                button.configure(state="normal")
            try:
                status.set(future.result())
            except Exception as exc:
                status.set("Could not finish setup.")
                messagebox.showerror(TITLE, str(exc))

        finish()

    actions = [("Install seed" if seeded else "Install mod", "install"), ("Play", "play"), ("Disable mod", "disable")]
    for text, action in (actions if pc else [("Launch emulator", "install")]):
        button = ttk.Button(bar, text=text, command=lambda a=action: run(a),
                            style="Action.TButton" if action == "install" else "TButton")
        button.pack(side="left", padx=(0, 8))
        buttons.append(button)
    if args.server:
        def copy_server():
            app.clipboard_clear()
            app.clipboard_append(args.server)

        ttk.Button(bar, text="Copy server", command=copy_server).pack(side="right")
    app.mainloop()
    worker.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--game", choices=GAMES)
    parser.add_argument("--bizhawk")
    parser.add_argument("--seed")
    parser.add_argument("--player", default="")
    parser.add_argument("--server", default="")
    parser.add_argument("--world", choices=["0.6.8", VERSION])
    parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.self_test:
        import tkinter
        test = tkinter.Tk()
        test.withdraw()
        test.destroy()
        if not (Path(__file__).parent / "extractor/Extract.dll").is_file():
            raise SystemExit(1)
    else:
        if not options.game:
            choose_game(options)
        if options.game:
            window(options)
