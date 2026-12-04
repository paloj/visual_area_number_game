#!/usr/bin/env python3
"""Verify a built installer zip end to end on the current operating system.

    python tools/verify_installer.py                 # build, then verify the full zip
    python tools/verify_installer.py --zip PATH      # verify an existing zip
    python tools/verify_installer.py --platforms windows-x64 --zip PATH

Static checks cover every platform in the zip (contents, checksums, hashes, wheel
coverage, permissions, line endings). The runtime checks extract the zip, run the
real setup file for this OS with the internet disabled, and prove that the game
imports and starts. Exit code 0 means the installer is safe to share.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_installer as builder  # noqa: E402

PACKAGE_DIR = builder.PACKAGE_DIR
REQUIRED_ENTRIES = [
    "Setup-Windows.bat", "Setup-Mac.command", "Setup-Linux.sh", "README-FIRST.txt",
    "Start Game.cmd", "Start Game.command", "Start Game.sh", "requirements.txt",
    "visual_game.py", "installer/setup.py", "installer/setup_unix.sh",
    "installer/requirements.lock",
]
FORBIDDEN_PARTS = {".venv", ".runtime", "saves", "dist", "__pycache__", ".git"}
LAUNCH_SECONDS = 6


class Report:
    def __init__(self):
        self.failures = []

    def check(self, condition, message):
        print(("  ok    " if condition else "  FAIL  ") + message)
        if not condition:
            self.failures.append(message)
        return condition


def host_platform():
    arm = platform.machine().lower() in ("arm64", "aarch64")
    if sys.platform == "win32":
        return "windows-x64"
    if sys.platform == "darwin":
        return "macos-arm64" if arm else "macos-x64"
    return "linux-arm64" if arm else "linux-x64"


def wheel_fits(key, filename):
    """True if this wheel can be installed on the given platform key."""
    if key == "windows-x64":
        return filename.endswith("win_amd64.whl")
    if key.startswith("linux"):
        arch = "x86_64" if key.endswith("x64") else "aarch64"
        return "manylinux" in filename and arch in filename
    arch = "x86_64" if key.endswith("x64") else "arm64"
    return "macosx" in filename and (arch in filename or "universal2" in filename)


def wheel_abi_ok(filename, minor):
    python_tag, abi_tag = filename[:-4].split("-")[-3:-1]
    return abi_tag in ("abi3", "none") or (
        python_tag == abi_tag == "cp" + minor.replace(".", ""))


def parse_lock(text):
    """Return {(name, version): set(hashes)} from requirements.lock."""
    pins = {}
    for line in text.replace("\r\n", "\n").replace("\\\n", " ").splitlines():
        head = re.match(r"([A-Za-z0-9_.-]+)==(\S+)", line)
        if head:
            name = re.sub(r"[-_.]+", "-", head.group(1)).lower()
            pins[(name, head.group(2))] = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    return pins


def check_zip(zip_path, platforms, report):
    print(f"Static checks: {zip_path.name}")
    config = json.loads(builder.RUNTIMES_JSON.read_text(encoding="utf-8"))
    with zipfile.ZipFile(zip_path) as archive:
        report.check(archive.testzip() is None, "zip integrity")
        infos = {info.filename: info for info in archive.infolist()}
        report.check(all(n.startswith(PACKAGE_DIR + "/") for n in infos),
                     f"everything is inside {PACKAGE_DIR}/")
        rel = {n[len(PACKAGE_DIR) + 1:]: i for n, i in infos.items()}

        for name in REQUIRED_ENTRIES:
            report.check(name in rel, f"contains {name}")
        bad = [n for n in rel if FORBIDDEN_PARTS & set(Path(n).parts)
               or (Path(n).name.startswith("test_") and Path(n).parent == Path("."))]
        report.check(not bad, f"no dev/user files bundled {bad[:3] or ''}")

        for name, info in rel.items():
            if Path(name).parent == Path(".") and name.endswith((".sh", ".command")):
                report.check(info.external_attr >> 16 & 0o111 == 0o111,
                             f"{name} is executable")
            if name.endswith((".sh", ".command")):
                report.check(b"\r\n" not in archive.read(infos[PACKAGE_DIR + "/" + name]),
                             f"{name} uses LF line endings")
        for name in rel:
            if name.endswith(".bat"):
                data = archive.read(PACKAGE_DIR + "/" + name)
                report.check(data.count(b"\n") == data.count(b"\r\n"),
                             f"{name} uses CRLF line endings")

        pins = parse_lock(archive.read(PACKAGE_DIR + "/installer/requirements.lock").decode())
        report.check(bool(pins), "lock file lists pinned packages")
        wheels = {Path(n).name: archive.read(PACKAGE_DIR + "/" + n)
                  for n in rel if n.startswith("installer/wheels/") and n.endswith(".whl")}
        all_hashes = set().union(*pins.values()) if pins else set()
        for name, data in wheels.items():
            report.check(hashlib.sha256(data).hexdigest() in all_hashes,
                         f"wheel is pinned by hash: {name}")
            report.check(wheel_abi_ok(name, config["python_minor"]),
                         f"wheel matches Python {config['python_minor']}: {name}")
        for key in platforms:
            member = f"installer/runtime/{key}.tar.gz"
            if report.check(member in rel, f"runtime present for {key}"):
                digest = hashlib.sha256(archive.read(PACKAGE_DIR + "/" + member)).hexdigest()
                report.check(digest == config["runtimes"][key]["sha256"],
                             f"runtime checksum matches pin for {key}")
            for (name, version) in pins:
                prefix = name.replace("-", "_") + "-" + version + "-"
                report.check(any(w.lower().startswith(prefix) and wheel_fits(key, w)
                                 for w in wheels), f"{name} {version} wheel for {key}")
        extra = [n for n in rel if n.startswith("installer/runtime/")
                 and Path(n).name.split(".")[0] not in platforms]
        report.check(not extra, f"no unexpected runtimes {extra}")


def extract(zip_path, target):
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            destination = archive.extract(info, target)
            mode = info.external_attr >> 16
            if mode and os.name == "posix":
                os.chmod(destination, mode)
    return Path(target) / PACKAGE_DIR


def clean_env():
    env = dict(os.environ)
    for name in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PIP_FIND_LINKS",
                 "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL"):
        env.pop(name, None)
    env["PIP_NO_INDEX"] = "1"  # setup must not be able to fall back to the internet
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"
    env["PYTHONUTF8"] = "1"
    return env


def run_setup(root, report, label):
    if os.name == "nt":
        cmd, stdin = ["cmd", "/c", "Setup-Windows.bat"], "\r\n"
    elif sys.platform == "darwin":
        cmd, stdin = ["sh", "Setup-Mac.command"], ""
    else:
        cmd, stdin = ["sh", "Setup-Linux.sh"], ""
    result = subprocess.run(cmd, cwd=root, env=clean_env(), input=stdin,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=900, text=True, errors="replace")
    ok = report.check(result.returncode == 0, f"{label}: setup exits with 0")
    report.check("Setup complete" in result.stdout, f"{label}: setup reports success")
    report.check("trying the internet" not in result.stdout,
                 f"{label}: installed fully offline from bundled wheels")
    if not (ok and "Setup complete" in result.stdout):
        print(result.stdout[-3000:])
    return result


def venv_python(root):
    return root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def python_run(root, args, report, label, timeout=120):
    result = subprocess.run([str(venv_python(root)), *args], cwd=root, env=clean_env(),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=timeout, text=True, errors="replace")
    if not report.check(result.returncode == 0, label):
        print(result.stdout[-2000:])
    return result


def check_environment(root, report, label):
    cfg = (root / ".venv" / "pyvenv.cfg").read_text(encoding="utf-8")
    report.check(".runtime" in cfg, f"{label}: .venv is built on the bundled Python")
    result = python_run(root, ["-m", "pip", "list", "--format=freeze"], report,
                        f"{label}: pip list")
    names = {line.split("==")[0].lower().replace("_", "-") for line in result.stdout.split()
             if "==" in line}
    report.check({"pygame-ce", "resvg-py"} <= names and "pygame" not in names,
                 f"{label}: pygame-ce and resvg-py installed, no plain pygame")
    modules = sorted(p.stem for p in root.glob("*.py") if p.stem != "numberadding")
    python_run(root, ["-c", "import importlib; [importlib.import_module(m) for m in "
                      f"{modules!r}]; print('imported', len({modules!r}))"],
               report, f"{label}: every game module imports")
    python_run(root, ["visual_game.py", "--help"], report, f"{label}: visual_game.py --help")


def stop_tree(process):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=30)


def check_launcher(root, report):
    if os.name == "nt":
        cmd = ["cmd", "/c", "Start Game.cmd"]
    elif sys.platform == "darwin":
        cmd = ["sh", "Start Game.command"]
    else:
        cmd = ["sh", "Start Game.sh"]
    process = subprocess.Popen(cmd, cwd=root, env=clean_env(), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               start_new_session=(os.name == "posix"), text=True,
                               errors="replace")
    time.sleep(LAUNCH_SECONDS)
    alive = process.poll() is None
    output = "" if alive else process.stdout.read()
    if alive:
        stop_tree(process)
    report.check(alive, f"start launcher keeps the game running for {LAUNCH_SECONDS}s")
    if not alive:
        print(output[-2000:])


def check_runtime(zip_path, report):
    print(f"Runtime checks on {host_platform()}")
    work = Path(tempfile.mkdtemp(prefix="vag_verify_"))
    try:
        root = extract(zip_path, work)
        run_setup(root, report, "first run")
        if venv_python(root).exists():
            check_environment(root, report, "first run")
            check_launcher(root, report)
            run_setup(root, report, "re-run")
            check_environment(root, report, "re-run")
        else:
            report.check(False, "setup created .venv")
        (root / "saves").mkdir(exist_ok=True)
        marker = root / "saves" / "keep.txt"
        marker.write_text("x")
        run_setup(root, report, "re-run with saves")
        report.check(marker.exists(), "setup leaves the saves folder untouched")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", type=Path, help="installer zip to verify (default: build)")
    parser.add_argument("--platforms", nargs="+", choices=sorted(builder.PLATFORMS),
                        default=list(builder.PLATFORMS),
                        help="platforms the zip is expected to contain")
    parser.add_argument("--static-only", action="store_true",
                        help="skip extracting and running setup")
    args = parser.parse_args()

    zip_path = args.zip or builder.build(args.platforms)
    report = Report()
    check_zip(zip_path, args.platforms, report)
    if not args.static_only:
        if host_platform() in args.platforms:
            check_runtime(zip_path, report)
        else:
            print(f"Skipping runtime checks: zip has no runtime for {host_platform()}")
    print()
    if report.failures:
        print(f"INSTALLER VERIFICATION FAILED ({len(report.failures)} problem(s)):")
        for message in report.failures:
            print("  -", message)
        return 1
    print("INSTALLER VERIFICATION PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
