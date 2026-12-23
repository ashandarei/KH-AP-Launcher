# KH AP Launcher

Set up six Archipelago games on Windows x64. PC games use OpenKH components directly. There is no need to open the Mods Manager. AES can start the separate clients. Standalone users should open their matching world client unless playing the KH1 beta.

## Choose your game

* **Birth by Sleep Final Mix** uses the 1.5+2.5 collection. Install the character's player ZIP and connect the KHBBS Client. Only install a trusted seed, as it includes executable Lua code.
* **Re:Chain of Memories** uses the same collection. Choose **Install mod**, then **Play**. Connect the KHRECOM Client at the title screen. No player ZIP is needed.
* **Dream Drop Distance** uses the HD 2.8 collection. Run the game once first, install the mod and connect the KHDDD Client.
* **Chain of Memories (GBA)** needs BizHawk and your own US .gba file. Select EmuHawk.exe and the ROM, then **Launch emulator**. The launcher supplies the verified Lua connector. Connect the KHCOM Client.
* **358/2 Days (DS)** needs your own European .nds file. Choose **Launch emulator** to download and launch MelonMix AP v0.4. Connect the KH Days Client to MelonMix at the train station plaza and then to your AP server. This emulator integration is experimental.
* **Kingdom Hearts Final Mix** supports two worlds with different clients. See below.

The launcher does not include ROMs. Use the APWorld and client matching the room. The companion downloads come from [BBS](https://github.com/gaithern/KH-BBS-AP-LUA), [Re:CoM](https://github.com/gaithern/KH-RECOM-AP-LUA), [DDD](https://github.com/LuxMake/KHDDD-AP), [CoM](https://github.com/gaithernOrg/ArchipelagoKHCOM/releases/tag/1.0.1) and [MelonMix AP](https://github.com/LanaHIki/KHMelonMixAP/releases/tag/0.4).

## Play Kingdom Hearts Final Mix

1. Close the collection and extract the [Windows release](https://github.com/ashandarei/KH-AP-Launcher/releases/latest) to a writable folder. Run `KH-AP-Launcher.exe`.
2. Confirm the store and the folder containing `KINGDOM HEARTS FINAL MIX.exe`. Choose the player ZIP or a generation ZIP containing one matching KH1 player. AES can fill in the ZIP, player and server.
3. Select **Install seed**. Review the paths and dependencies. Only install from trusted rooms. The mods and generator run code locally.
4. Select **Play** and connect as described below. Close the game before switching players or seeds. This launcher does not switch save files.

| World | Connection | Installation |
|---|---|---|
| Gicu's KH1 beta 1.4.3 | Press **F4** in game and enter the server and slot. No external client is needed. | The launcher installs the KH1 Lua Library, Randomizer and the seed. |
| Archipelago 0.6.8 core | Keep the **KH1 Client** open. AES can launch it for you. | Install the [x64 .NET 8 runtime](https://dotnet.microsoft.com/download/dotnet/8.0/runtime). The launcher reads the required assets from your own collection and runs Gicu's 0.8.7 generator. |

The ZIP filename alone does not identify the version. The launcher checks the player metadata and settings. A multi-player generation without a unique match requires a player ZIP. Other publisher builds are outside this release's scope.

## Files and backups

The launcher reuses the Panacea mod path when configured. Otherwise it uses `%LOCALAPPDATA%\KH AP Launcher\mod`. It installs the shared Panacea and LuaBackend files, updates the KH1 scripts entry, and sets quick launch to KH1 when playing. Conflicting loaders and custom absolute KH1 script folders stop setup. Settings backups and verified downloads are in `%LOCALAPPDATA%\KH AP Launcher`.

The previous mod folder for the selected PC game is set aside, e.g. `kh1.before-kh-ap`. **Disable mod** restores it. Shared loaders stay installed. The managed folder is replaced when switching or disabling a seed. Keep personal mods outside that folder. If you use another mod manager, disable the managed mod before rebuilding elsewhere. No game assets or generated player files are included in this release.

## Sources and build

Inspired by [KH2 AP Launcher](https://github.com/andressj4/kh2-ap-launcher). See the [KH1 setup guide](https://www.kh1fmrando.com/setup_guide) and [core guide](https://github.com/ArchipelagoMW/Archipelago/blob/0.6.8/worlds/kh1/docs/kh1_en.md). The launcher verifies downloads from [OpenKH](https://github.com/OpenKH/OpenKh), [LuaBackend](https://github.com/Sirius902/LuaBackend), [KH1 Lua Library](https://github.com/gaithern/KH1-LUA-LIBRARY), [KH1 Randomizer](https://github.com/gaithern/KH1-RANDOMIZER) and [KH1FM Randomizer](https://github.com/gaithern/KH1FM-RANDOMIZER). The respective upstream licenses apply.

To build on Windows with Python 3.13 x64 and the .NET 8 SDK, run these commands in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-build.txt
.\.venv\Scripts\python build.py
```

The build runs unit tests, compiles the data reader against the pinned OpenKH release and smoke tests the executable. AES starts the launcher with optional `--world`, `--seed`, `--player` and `--server` arguments. No password is accepted.
