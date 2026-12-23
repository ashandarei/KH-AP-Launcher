"""Build the Windows distribution with a clean Python 3.13 environment."""
import importlib.metadata
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import kh_launcher as kh

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
subprocess.run([sys.executable, "-m", "unittest", "-v"], check=True)
apps = ROOT / "build/openkh/Apps"
with kh.package("openkh", print) as z:
    for name in z.namelist():
        if name.startswith("openkh/Apps/") and name.endswith(".dll"):
            z.extract(name, ROOT / "build")
subprocess.run(["dotnet", "build", "extractor", "-c", "Release", f"-p:OpenKhApps={apps}"], check=True)
command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", "KH-AP-Launcher"]
for name in ("Extract.dll", "Extract.deps.json", "Extract.runtimeconfig.json"):
    command += ["--add-data", f"extractor/bin/Release/net8.0/{name};extractor"]
subprocess.run([*command, "kh_launcher.py"], check=True)
exe = ROOT / "dist/KH-AP-Launcher.exe"
subprocess.run([exe, "--self-test"], timeout=60, check=True)
with zipfile.ZipFile("dist/KH-AP-Launcher-v0.2.0.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.write(exe, exe.name)
    z.write("README.md")
    z.write(Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python.txt")
    for name in ("PyYAML", "psutil", "pyinstaller"):
        dist = importlib.metadata.distribution(name)
        license_file = next(f for f in dist.files if f.name.lower().startswith(("license", "copying")))
        z.write(dist.locate_file(license_file), f"licenses/{name}.txt")
    z.write(Path(sys.base_prefix) / "tcl/tk8.6/license.terms", "licenses/Tcl-Tk.txt")
print("Built", exe)
