"""Windows launcher for KH1 Final Mix with the beta and AP 0.6.8 worlds."""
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
PACKAGES = {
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


def package(key, log):
    url, expected = PACKAGES[key]
    path = HOME / "downloads" / (expected + ".zip")
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        log("Downloading " + key + "…")
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read(100 << 20)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Download checksum mismatch for " + key)
        atomic(path, data)
    return zipfile.ZipFile(path)


def read_seed(path, player=""):
    if path.stat().st_size > 512 << 20:
        raise ValueError("Choose the individual KH1 player ZIP.")
    with zipfile.ZipFile(path) as z:
        if "archipelago.json" in z.namelist():
            return player_seed(z, player)
        entries = [i for i in z.infolist() if i.filename.lower().endswith(".zip")]
        if len(entries) > 512 or sum(i.file_size for i in entries) > 256 << 20:
            raise ValueError("Choose the individual KH1 player ZIP.")
        matches = []
        for entry in entries:
            if entry.file_size > LIMIT:
                continue
            try:
                with zipfile.ZipFile(io.BytesIO(z.read(entry))) as inner:
                    result = player_seed(inner, player)
            except (KeyError, ValueError, zipfile.BadZipFile):
                continue
            if matches:
                raise ValueError("Multiple KH1 seeds match. Choose a player ZIP.")
            matches.append(result)
        if not matches:
            raise ValueError("No matching KH1 beta or AP 0.6.8 player ZIP in this generation.")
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


def build(folder, seed, log, game):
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
    for key in (() if legacy else ("lib", "core")):
        with package(key, log) as z:
            prefix = z.namelist()[0]
            assets = yaml.safe_load(z.read(prefix + "mod.yml"))["assets"]
            for asset in assets:
                if asset["method"] != "copy" or len(asset["source"]) != 1:
                    raise ValueError("Unsupported KH1 mod operation.")
                put(asset["name"], z.read(prefix + asset["source"][0]["name"]))
    if not legacy:
        for name, data in contents.items():
            put(name, data)

    def destination(name):
        if name.startswith(("scripts/", "dlls/")):
            return "special/" + name
        if "remastered" in name or "raw" in name:
            return "kh1_first/" + name
        return "kh1_first/original/" + name

    mapping = "".join(f"{name} $$$$ {destination(name)}\n" for name in sorted(paths))
    (folder / "patch-package-map.txt").write_text(mapping, encoding="utf-8")
    (folder / MARKER).write_text(json.dumps(info), encoding="utf-8")


def closed():
    for process in psutil.process_iter(["name"]):
        name = (process.info["name"] or "").upper()
        if name.startswith(("KINGDOM HEARTS FINAL MIX", "KINGDOM HEARTS II FINAL MIX",
                            "KINGDOM HEARTS BIRTH BY SLEEP", "KINGDOM HEARTS RE_CHAIN",
                            "KINGDOM HEARTS HD 1.5+2.5", "KINGDOM HEARTS THEATER")):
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


def lua_settings(text, root, store):
    # Change only the KH1 table in the shared configuration.
    parsed = tomllib.loads(text)
    scripts = parsed["kh1"]["scripts"]
    target = (root / "kh1/scripts").as_posix()
    if any(not entry.get("relative") and Path(entry["path"]) != Path(target) for entry in scripts):
        raise ValueError("Another KH1 scripts folder is active. Disable it in LuaBackend.toml first.")
    section = re.search(r"(?ms)^\[kh1\].*?(?=^\[|\Z)", text)
    if not section:
        raise ValueError("Missing [kh1] in LuaBackend.toml.")
    block = section[0]
    if not any(not entry.get("relative") for entry in scripts):
        line = 'scripts = [{ path = "scripts/kh1/", relative = true }, { path = ' + json.dumps(target)
        line += ', relative = false }]'
        block = re.sub(r"(?m)^scripts\s*=.*$", lambda _: line, block)
    docs = ("My Games/" if store == "Steam" else "") + "KINGDOM HEARTS HD 1.5+2.5 ReMIX"
    block = re.sub(r"(?m)^game_docs\s*=.*$", 'game_docs = "' + docs + '"', block)
    updated = text[:section.start()] + block + text[section.end():]
    config = tomllib.loads(updated)["kh1"]
    if not any(Path(item["path"]) == Path(target) for item in config["scripts"]) or config.get("game_docs") != docs:
        raise ValueError("Unrecognized LuaBackend.toml format.")
    return updated.encode()


def loaders(game, root, store, log):
    with package("openkh", log) as z:
        files = {game / "DBGHELP.dll": z.read("openkh/Apps/OpenKH.Panacea.dll")}
        for dep in DEPENDENCIES:
            files[game / "dependencies" / (dep + ".dll")] = z.read("openkh/Apps/" + dep + ".dll")
    with package("lua", log) as z:
        files[game / "LuaBackend.dll"] = z.read("DBGHELP.dll")
        config = game / "LuaBackend.toml"
        files[config] = lua_settings(read_text(config) or z.read("LuaBackend.toml").decode("utf-8-sig"), root, store)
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


def switch(game, store, seed=None, log=print):
    game = game.resolve()
    if not (game / GAME).is_file():
        raise ValueError("Choose the collection folder containing " + GAME)
    closed()
    root = mod_root(game)
    live, backup = root / "kh1", root / "kh1.before-kh-ap"
    if live.resolve() != live or backup.resolve() != backup:
        raise ValueError("Linked KH1 folder. Check your Panacea configuration.")
    managed = (live / MARKER).is_file()
    if seed is None and not managed:
        raise ValueError("No managed KH1 seed is active here.")
    if live.exists() and not managed and backup.exists():
        raise ValueError("A previous KH1 backup is still present. Check " + str(backup))
    files = loaders(game, root, store, log) if seed else {}
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix="kh-ap-") as temp:
        stage = Path(temp) / "new"
        if seed:
            log("Building the KH1 mod…")
            stage.mkdir()
            build(stage, seed, log, game)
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
        atomic(HOME / "settings.json", json.dumps({"game": str(game), "store": store}).encode())
        return "Installed seed " + seed[0]["seed"] + " for " + seed[0]["player"]
    return "KH1 mod disabled. Shared loaders remain installed."


def play(game, store, expected=None):
    closed()
    marker = mod_root(game) / "kh1" / MARKER
    if not (game / GAME).is_file() or not marker.is_file():
        raise ValueError("Install a KH1 seed first.")
    if expected and expected != json.loads(read_text(marker)):
        raise ValueError("Install the selected player's seed before playing.")
    path = game / "panacea_settings.txt"
    lines = [line for line in read_text(path).splitlines() if not line.lower().startswith("quick_launch=")]
    atomic(path, ("\n".join([*lines, "quick_launch=kh1", ""])).encode())
    os.startfile(LAUNCH[store])


def detect_game():
    for drive in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        for library in ("Program Files (x86)/Steam", "Steam", "SteamLibrary"):
            folder = Path(drive + ":/") / library / "steamapps/common" / COLLECTION
            if (folder / GAME).is_file():
                return {"game": str(folder), "store": "Steam"}
    manifests = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Epic/EpicGamesLauncher/Data/Manifests"
    for path in manifests.glob("*.item"):
        try:
            folder = Path(json.loads(read_text(path))["InstallLocation"])
            if (folder / GAME).is_file():
                return {"game": str(folder), "store": "Epic"}
        except (KeyError, ValueError, OSError):
            continue
    return {}


def window(args):
    import tkinter as tk
    from concurrent.futures import ThreadPoolExecutor
    from tkinter import filedialog, messagebox, ttk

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
    title = ttk.Label(app, text="Kingdom Hearts Final Mix", font=("Segoe UI Semibold", 20))
    title.grid(row=0, column=0, sticky="w", padx=24, pady=(20, 3))
    ttk.Label(app, text="ARCHIPELAGO   /   KH1 BETA  " + VERSION + "   +   AP 0.6.8", foreground="#78deeb").grid(
        row=1, column=0, sticky="w", padx=25, pady=(0, 16))
    prefs = json.loads(read_text(HOME / "settings.json") or "{}") or detect_game()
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

    field(2, "Collection folder", game, lambda: filedialog.askdirectory(mustexist=True))
    field(4, "Player or generation ZIP", patch, lambda: filedialog.askopenfilename(filetypes=[("Seed", "*.zip")]))
    ttk.Combobox(app, textvariable=store, state="readonly", values=list(LAUNCH), width=10).grid(
        row=0, column=1, padx=(0, 24), pady=(20, 3))
    status = tk.StringVar()
    connection = "   ·   ".join(filter(None, [args.player, args.server]))
    instructions = {"0.6.8": "AP 0.6.8 uses the separate KH1 Client. Keep it open while playing.",
                    VERSION: "KH1 beta connects in game. Press F4 after launch."}
    detail = instructions.get(args.world, "Beta uses F4 in game. AP 0.6.8 uses the separate KH1 Client.")
    ttk.Label(app, text=detail + "\n" + connection, wraplength=590).grid(
        row=6, columnspan=2, sticky="w", padx=24, pady=5)
    ttk.Label(app, textvariable=status, wraplength=590, foreground="#78deeb").grid(
        row=7, columnspan=2, sticky="w", padx=24, pady=6)
    bar = tk.Frame(app, bg="#111b2c")
    bar.grid(row=8, columnspan=2, sticky="ew", padx=24, pady=(8, 20))
    worker = ThreadPoolExecutor(max_workers=1)

    def show_active(*_):
        try:
            marker = mod_root(Path(game.get())) / "kh1" / MARKER
            info = json.loads(read_text(marker) or "{}")
            status.set(f"Active seed {info['seed']}  ·  {info['player']}  ·  {info['world']}"
                       if info else "Choose a trusted seed to install.")
        except (ValueError, OSError, KeyError):
            status.set("Check your game folder and Panacea settings.")

    game.trace_add("write", show_active)
    show_active()

    def run(action):
        folder, platform, archive = Path(game.get()), store.get(), Path(patch.get())
        try:
            if not game.get() or not (folder / GAME).is_file():
                raise ValueError("Select your 1.5+2.5 collection folder first.")
            seed = read_seed(archive, args.player) if action == "install" or (action == "play" and patch.get()) else None
            if action == "play" and args.seed and not seed:
                raise ValueError("Select your player's seed first.")
            if seed and args.world and seed[0]["world"] != args.world:
                raise ValueError("This ZIP needs a different KH1 client. Check the selected APWorld.")
            if action == "play":
                play(folder, platform, seed[0] if seed else None)
                return
            if seed:
                info = seed[0]
                source = ("Gicu's 0.8.7 mod generator (.NET 8 x64 required for extraction)" if info["world"] == "0.6.8"
                          else "Gicu's KH1 Lua Library and Randomizer")
                prompt = (f"Install seed {info['seed']} for {info['player']}?\n\n"
                          f"Game folder\n{folder}\n\nActive mods\n{mod_root(folder) / 'kh1'}\n\n"
                          f"{instructions[info['world']]}\n\nThis downloads and runs Panacea, LuaBackend and {source}. "
                          "Only proceed if you trust the room and mods. Your previous unmanaged KH1 folder "
                          "will be set aside until you disable the mod.")
            else:
                prompt = "Disable the mod and restore the previous KH1 folder? Shared loaders stay installed."
            if not messagebox.askokcancel(TITLE, prompt):
                return
        except Exception as exc:
            messagebox.showerror(TITLE, str(exc))
            return
        for button in buttons:
            button.configure(state="disabled")
        app.protocol("WM_DELETE_WINDOW", lambda: app.bell())
        status.set("Checking files…")
        future = worker.submit(switch, folder, platform, seed, lambda msg: app.after(0, status.set, msg))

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

    for text, action in (("Install seed", "install"), ("Play KH1", "play"), ("Disable mod", "disable")):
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
        window(options)
