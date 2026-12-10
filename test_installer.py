"""Fast, offline guards for the installer configuration.

These catch drift (new dependency, renamed platform, bad pin) on every test run.
The full end-to-end check is tools/verify_installer.py.
"""
import ast
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))

import build_installer as builder  # noqa: E402
import verify_installer as verifier  # noqa: E402

IMPORT_TO_PACKAGE = {"pygame": "pygame-ce", "resvg_py": "resvg-py"}


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_names():
    names = set()
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            names.add(normalize(re.split(r"[<>=!~;\[ ]", line)[0]))
    return names


def game_modules():
    return [p for p in ROOT.glob("*.py")
            if not p.name.startswith("test_")]


class DependencyCoverageTests(unittest.TestCase):
    def test_installer_excludes_archive_and_keeps_platform_launchers(self):
        names={p.name for p in builder.project_files()}
        self.assertNotIn('numberadding.py',names)
        self.assertNotIn('legacy',names)
        self.assertTrue({'Start Game.cmd','Start Game.sh','Start Game.command'}<=names)

    def test_every_third_party_import_is_a_declared_requirement(self):
        local = {p.stem for p in ROOT.glob("*.py")}
        declared = requirement_names()
        missing = {}
        for path in game_modules():
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                         else [node.module] if isinstance(node, ast.ImportFrom)
                         and node.level == 0 and node.module else [])
                for full in names:
                    top = full.split(".")[0]
                    if top in sys.stdlib_module_names or top in local:
                        continue
                    package = IMPORT_TO_PACKAGE.get(top)
                    if package is None or package not in declared:
                        missing.setdefault(top, []).append(path.name)
        self.assertFalse(missing, "Third-party imports not covered by requirements.txt and "
                         "the installer (see installer/SPEC.md, 'Adding a runtime dependency'): "
                         f"{missing}")


class PinTests(unittest.TestCase):
    def test_runtime_pins_cover_every_platform(self):
        config = json.loads(builder.RUNTIMES_JSON.read_text(encoding="utf-8"))
        self.assertEqual(set(config["runtimes"]), set(builder.PLATFORMS))
        for key, entry in config["runtimes"].items():
            self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$", key)
            self.assertIn(builder.PLATFORMS[key]["triple"], entry["file"])
            self.assertIn(f"cpython-{config['python_minor']}.", entry["file"])
            self.assertIn(config["release"], entry["file"])

    def test_lock_pins_every_requirement_with_hashes(self):
        pins = verifier.parse_lock(builder.LOCK.read_text(encoding="utf-8"))
        self.assertTrue({n for n, _ in pins} >= requirement_names())
        for pin, hashes in pins.items():
            self.assertGreaterEqual(len(hashes), len(builder.PLATFORMS) - 1, pin)

    def test_lock_versions_satisfy_requirements_txt(self):
        try:
            from packaging.requirements import Requirement
        except ImportError:
            self.skipTest("packaging is not installed")
        pins = {n: v for n, v in verifier.parse_lock(
            builder.LOCK.read_text(encoding="utf-8"))}
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                requirement = Requirement(line)
                version = pins[normalize(requirement.name)]
                self.assertIn(version, requirement.specifier, requirement.name)

    def test_lock_file_uses_lf_line_endings(self):
        self.assertNotIn(b"\r", builder.LOCK.read_bytes())
        self.assertNotIn(b"\r", builder.RUNTIMES_JSON.read_bytes())


class LayoutTests(unittest.TestCase):
    def test_launchers_and_setup_files_exist(self):
        for name in builder.SETUP_LAUNCHERS + ["setup.py", "setup_unix.sh", "SPEC.md"]:
            self.assertTrue((builder.INSTALLER / name).is_file(), name)
        for name in verifier.REQUIRED_ENTRIES:
            exists = ((ROOT / name).exists() or (builder.INSTALLER / name).exists()
                      or (builder.INSTALLER / Path(name).name).exists())
            self.assertTrue(exists, name)

    def test_launchers_know_every_platform_key(self):
        scripts = (builder.INSTALLER / "setup_unix.sh").read_text(encoding="utf-8")
        scripts += (builder.INSTALLER / "Setup-Windows.bat").read_text(encoding="utf-8")
        for key in builder.PLATFORMS:
            self.assertIn(key, scripts)

    def test_project_files_exclude_dev_and_user_files(self):
        names = {p.name for p in builder.project_files()}
        self.assertTrue({"visual_game.py", "requirements.txt", "Start Game.cmd",
                         "Start Game.sh", "Start Game.command"} <= names)
        self.assertFalse({n for n in names if n.startswith("test_")
                          or n in builder.EXCLUDED_ROOT or n.endswith(".zip")})

    def test_every_game_module_is_shipped(self):
        shipped = {p.name for p in builder.project_files()}
        for path in game_modules():
            self.assertIn(path.name, shipped)


class VerifierHelperTests(unittest.TestCase):
    def test_wheel_fits_matches_only_the_right_platform(self):
        win = "x-1-cp312-cp312-win_amd64.whl"
        arm_linux = "x-1-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl"
        mac_universal = "x-1-cp312-cp312-macosx_10_13_universal2.whl"
        self.assertTrue(verifier.wheel_fits("windows-x64", win))
        self.assertFalse(verifier.wheel_fits("linux-x64", win))
        self.assertTrue(verifier.wheel_fits("linux-arm64", arm_linux))
        self.assertFalse(verifier.wheel_fits("linux-x64", arm_linux))
        self.assertTrue(verifier.wheel_fits("macos-arm64", mac_universal))
        self.assertTrue(verifier.wheel_fits("macos-x64", mac_universal))
        self.assertFalse(verifier.wheel_fits("windows-x64", mac_universal))

    def test_wheel_abi_must_match_bundled_python(self):
        self.assertTrue(verifier.wheel_abi_ok("x-1-cp312-cp312-win_amd64.whl", "3.12"))
        self.assertTrue(verifier.wheel_abi_ok("x-1-cp310-abi3-win_amd64.whl", "3.12"))
        self.assertFalse(verifier.wheel_abi_ok("x-1-cp311-cp311-win_amd64.whl", "3.12"))

    def test_parse_lock_handles_continuations_and_crlf(self):
        text = "# c\r\nfoo_bar==1.0 \\\r\n    --hash=sha256:" + "a" * 64 + " \\\r\n    --hash=sha256:" + "b" * 64 + "\r\n"
        self.assertEqual(verifier.parse_lock(text),
                         {("foo-bar", "1.0"): {"a" * 64, "b" * 64}})


if __name__ == "__main__":
    unittest.main()
