"""Golden-transcript harness for fim_monitor.asm (in-process CPU8086 runs).

Helpers reused by later golden sub-tasks:
    run_in_process(script, baseline="fixture") -> dict   run fim_monitor.asm in a temp dir
    serialize(result) -> str                             stable JSON (sorted keys)
    compare(expected, actual) -> str                     "" if equal, else a readable diff
    golden_path(name) / assert_golden(name, result)      tests/golden/fim/<name>.json,
                                                         recording hook via UPDATE_GOLDEN=1

Everything runs in a tempfile.TemporaryDirectory; the workspace root is never written.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from emu8086_linux import CPU8086, IOBackend, assemble  # noqa: E402

GOLDEN_DIR = ROOT / "tests" / "golden"
FIXTURE_DIR = GOLDEN_DIR / "fixtures"
HASH_FILE = GOLDEN_DIR / "fixtures.sha256"
FIM_ASM = ROOT / "fim_monitor.asm"
FIM_GOLDEN_DIR = GOLDEN_DIR / "fim"

MAX_STEPS = 2_000_000
REGS = ("AX", "BX", "CX", "DX", "SI", "DI", "BP", "SP")
SEGS = ("CS", "DS", "ES", "SS")
FLAGS = ("cf", "pf", "af", "zf", "sf", "of", "df")

# baseline selector -> fixture file staged as baseline.dat (None = no baseline.dat)
BASELINES = {"fixture": "baseline.dat", "mismatch": "baseline_mismatch.dat", None: None}


class StepCapExceeded(Exception):
    """Raised when a program runs past MAX_STEPS (runaway guard)."""


class ScriptedIO(IOBackend):
    """In-memory IOBackend with scripted keys/lines; EOFError when a script runs out."""

    def __init__(self, keys: list[str] | None = None, lines: list[str] | None = None) -> None:
        super().__init__(no_clear=True)
        self.output: list[str] = []
        self.cleared = 0
        self.keys = list(keys or [])
        self.lines = list(lines or [])

    def write(self, text: str) -> None:
        self.output.append(text)

    def clear_screen(self) -> None:
        self.cleared += 1

    def read_char(self, echo: bool) -> str:
        if not self.keys:
            raise EOFError
        ch = self.keys.pop(0)
        if echo:
            self.write(ch)
        return ch

    def read_line(self, max_len: int) -> str:
        if not self.lines:
            raise EOFError
        line = self.lines.pop(0)
        return line[: max_len - 1] if max_len > 0 and len(line) >= max_len else line

    @property
    def text(self) -> str:
        return "".join(self.output)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_fixture_hashes() -> None:
    """Assert every fixture listed in fixtures.sha256 matches (paths relative to tests/golden/)."""
    entries = 0
    for raw in HASH_FILE.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        digest, rel = raw.split(None, 1)
        actual = sha256_hex((GOLDEN_DIR / rel.strip().lstrip("*")).read_bytes())
        assert actual == digest, f"fixture {rel} changed: expected {digest}, got {actual}"
        entries += 1
    assert entries > 0, "fixtures.sha256 lists no fixtures"


def _snapshot(cpu: CPU8086, io: ScriptedIO, work: Path, steps: int, eof: bool) -> dict:
    baseline = work / "baseline.dat"
    return {
        "console": io.text,
        "exit_code": cpu.exit_code,
        "halted": cpu.halted,
        "eof": eof,
        "steps": steps,
        "regs": {r: cpu.get_reg(r) for r in REGS},
        "segs": {s: cpu.get_reg(s) for s in SEGS},
        "ip": cpu.ip,
        "flags": {f.upper(): int(getattr(cpu, f)) & 1 for f in FLAGS},
        "baseline_dat": baseline.read_bytes().hex() if baseline.exists() else None,
    }


def run_in_process(script: dict | None = None, baseline: str | None = "fixture",
                   asm_path: Path = FIM_ASM, max_steps: int = MAX_STEPS) -> dict:
    """Run an .asm program (default fim_monitor.asm) in a fresh temp dir.

    script: {"keys": [...single chars...], "lines": [...filename lines...]}
    baseline: "fixture" | "mismatch" | None (which baseline.dat to pre-stage).
    """
    script = script or {}
    check_fixture_hashes()
    if baseline not in BASELINES:
        raise ValueError(f"unknown baseline selector: {baseline!r}")
    with tempfile.TemporaryDirectory(prefix="emu_golden_") as tmp:
        work = Path(tmp)
        shutil.copyfile(asm_path, work / asm_path.name)
        shutil.copyfile(FIXTURE_DIR / "sample.txt", work / "sample.txt")
        if BASELINES[baseline] is not None:
            shutil.copyfile(FIXTURE_DIR / BASELINES[baseline], work / "baseline.dat")
        io = ScriptedIO(keys=script.get("keys"), lines=script.get("lines"))
        cpu = CPU8086(assemble(str(work / asm_path.name)), work_dir=str(work), io=io)
        steps = 0
        eof = False
        try:
            while not cpu.halted:
                if steps >= max_steps:
                    raise StepCapExceeded(f"more than {max_steps} steps")
                cpu.step()
                steps += 1
        except EOFError:
            eof = True
        finally:
            cpu.close()
        return _snapshot(cpu, io, work, steps, eof)


def serialize(result: dict) -> str:
    """Stable text form: sorted keys, fixed indent, trailing newline."""
    return json.dumps(result, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def compare(expected: str, actual: str) -> str:
    """Return "" when equal, else a readable unified diff (console shown verbatim first)."""
    if expected == actual:
        return ""
    parts = []
    try:
        e, a = json.loads(expected), json.loads(actual)
        if e.get("console") != a.get("console"):
            parts.append("console differs:\n  expected: %r\n  actual:   %r" % (e.get("console"), a.get("console")))
    except (ValueError, AttributeError):
        pass
    parts.append("".join(difflib.unified_diff(
        expected.splitlines(keepends=True), actual.splitlines(keepends=True),
        fromfile="expected", tofile="actual")))
    return "\n".join(parts)


def golden_path(name: str, directory: Path = FIM_GOLDEN_DIR) -> Path:
    return directory / f"{name}.json"


def assert_golden(name: str, result: dict, directory: Path = FIM_GOLDEN_DIR) -> None:
    """Compare result with the recorded transcript; UPDATE_GOLDEN=1 (re)records it."""
    actual = serialize(result)
    path = golden_path(name, directory)
    if os.environ.get("UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8", newline="")
        return
    assert path.exists(), f"missing golden {path}; record with UPDATE_GOLDEN=1"
    diff = compare(path.read_text(encoding="utf-8"), actual)
    assert not diff, f"golden mismatch for {name}:\n{diff}"


# --- piped-CLI harness -------------------------------------------------------
# Runs `python3 -B <root>/emu8086_linux.py fim_monitor.asm --no-clear` as a subprocess
# with scripted stdin bytes. Menu keys are one-character reads and filenames are line
# reads, so glue them: b"1sample.txt\nx5" = key '1', line "sample.txt", key 'x', key '5'.
# Every script must end with menu key '5'.
# CLI goldens live in tests/golden/fim_cli/. Encoding: stdout and stderr are stored as
# latin-1 decoded strings (every byte 0-255 maps to one code point, so bytes round-trip
# exactly); baseline.dat is stored as a hex string (or null when absent).

CLI_GOLDEN_DIR = GOLDEN_DIR / "fim_cli"
CLI_TIMEOUT = 30


def run_cli(stdin_bytes: bytes, baseline: str | None = "fixture",
            asm_path: Path = FIM_ASM, timeout: float = CLI_TIMEOUT) -> dict:
    """Run the emulator CLI on fim_monitor.asm in a fresh temp dir with piped stdin."""
    import subprocess

    check_fixture_hashes()
    if baseline not in BASELINES:
        raise ValueError(f"unknown baseline selector: {baseline!r}")
    with tempfile.TemporaryDirectory(prefix="emu_golden_cli_") as tmp:
        work = Path(tmp)
        shutil.copyfile(asm_path, work / asm_path.name)
        shutil.copyfile(FIXTURE_DIR / "sample.txt", work / "sample.txt")
        if BASELINES[baseline] is not None:
            shutil.copyfile(FIXTURE_DIR / BASELINES[baseline], work / "baseline.dat")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "emu8086_linux.py"), asm_path.name, "--no-clear"],
            input=stdin_bytes, capture_output=True, cwd=str(work), env=env, timeout=timeout)
        out = work / "baseline.dat"
        return {
            "stdout": proc.stdout.decode("latin-1"),
            "stderr": proc.stderr.decode("latin-1"),
            "exit_code": proc.returncode,
            "baseline_dat": out.read_bytes().hex() if out.exists() else None,
        }


def assert_cli_golden(name: str, result: dict) -> None:
    assert_golden(name, result, CLI_GOLDEN_DIR)


# --- tests -------------------------------------------------------------------

def test_fixture_hashes() -> None:
    check_fixture_hashes()


def test_serialize_is_stable_and_compare_detects_diff() -> None:
    res = {"b": 1, "a": "x\ny", "console": "hi"}
    text = serialize(res)
    assert text == serialize(dict(reversed(list(res.items()))))
    assert compare(text, text) == ""
    assert compare(text, text.replace("hi", "ho")) != ""


def test_smoke_menu_exit() -> None:
    """Menu key 5 exits cleanly; the banner is printed; the baseline is untouched."""
    res = run_in_process({"keys": ["5"]})
    assert res["exit_code"] == 0 and res["halted"] and not res["eof"], res
    assert "FIM" in res["console"].upper() or "MONITOR" in res["console"].upper(), res["console"]
    assert res["baseline_dat"] == (FIXTURE_DIR / "baseline.dat").read_bytes().hex()


def test_smoke_cli_menu_exit() -> None:
    """Piped CLI: menu key 5 exits 0, banner on stdout, baseline unchanged."""
    res = run_cli(b"5")
    assert res["exit_code"] == 0, res
    assert "FIM" in res["stdout"].upper() or "MONITOR" in res["stdout"].upper(), res["stdout"]
    assert res["baseline_dat"] == (FIXTURE_DIR / "baseline.dat").read_bytes().hex()


# --- fim_monitor scenarios (each run in both harnesses) ----------------------
# One list, defined once as data. Fields:
#   name       golden file stem; tests are test_golden_inproc_<name> / test_golden_cli_<name>
#   keys/lines in-process script (keys feed menu and pause reads; lines feed filename reads)
#   stdin      the same session as piped CLI bytes (menu key glued to the filename line)
#   baseline   baseline.dat staged in the temp dir ("fixture" | "mismatch" | None)
#   expect     substrings that must appear in the console (sanity: the intended branch ran)
#   beeps      expected count of "[PC SPEAKER:" lines
# Enter is sent as "\n" in both harnesses so the sessions stay comparable. In-process
# the scripted key is returned verbatim. In the non-TTY CLI path read_char returns "\r"
# for "\n" (as the TTY path does; fixed F14) but still echoes the raw LF, so the
# menu-Enter echo is LF in both transcripts.

SCENARIOS = [
    {"name": "create_baseline", "keys": ["1", "x", "5"], "lines": ["sample.txt"],
     "stdin": b"1sample.txt\nx5", "baseline": "fixture",
     "expect": ["[OK] Baseline saved -> File: sample.txt"], "beeps": 0},
    {"name": "verify_safe", "keys": ["2", "x", "5"], "lines": ["sample.txt"],
     "stdin": b"2sample.txt\nx5", "baseline": "fixture",
     "expect": ["[SAFE] INTEGRITY VERIFIED"], "beeps": 0},
    {"name": "view_baseline", "keys": ["3", "x", "5"], "lines": [],
     "stdin": b"3x5", "baseline": "fixture",
     "expect": ["--- Stored Baseline Record", "sample.txt|D9E3"], "beeps": 0},
    {"name": "quick_hash", "keys": ["4", "x", "5"], "lines": ["sample.txt"],
     "stdin": b"4sample.txt\nx5", "baseline": "fixture",
     "expect": ["[INFO] File: sample.txt | Size: ", "Hash: "], "beeps": 0},
    {"name": "verify_mismatch_alert", "keys": ["2", "x", "5"], "lines": ["sample.txt"],
     "stdin": b"2sample.txt\nx5", "baseline": "mismatch",
     "expect": ["[ALERT] TAMPERING DETECTED!", "Expected: D9E4"], "beeps": 2},
    {"name": "no_baseline_warning", "keys": ["2", "x", "5"], "lines": ["sample.txt"],
     "stdin": b"2sample.txt\nx5", "baseline": None,
     "expect": ["[WARNING] No baseline.dat found"], "beeps": 0},
    {"name": "file_not_found", "keys": ["4", "x", "5"], "lines": ["missing.txt"],
     "stdin": b"4missing.txt\nx5", "baseline": "fixture",
     "expect": ["[ERROR] File not found or cannot be opened!"], "beeps": 0},
    {"name": "empty_filename", "keys": ["1", "x", "5"], "lines": [""],
     "stdin": b"1\nx5", "baseline": "fixture",
     "expect": ["[ERROR] Filename cannot be empty."], "beeps": 0},
    {"name": "invalid_menu_key", "keys": ["z", "x", "5"], "lines": [],
     "stdin": b"zx5", "baseline": "fixture",
     "expect": ["[ERROR] Invalid selection. Please choose 1-5."], "beeps": 0},
    {"name": "enter_as_pause_key", "keys": ["3", "\n", "5"], "lines": [],
     "stdin": b"3\n5", "baseline": "fixture",
     "expect": ["--- Stored Baseline Record", "Goodbye!"], "beeps": 0},
    {"name": "enter_as_menu_key", "keys": ["\n", "x", "5"], "lines": [],
     "stdin": b"\nx5", "baseline": "fixture",
     "expect": ["[ERROR] Invalid selection. Please choose 1-5."], "beeps": 0},
]


def _check_sanity(sc: dict, console: str) -> None:
    for needle in sc["expect"]:
        assert needle in console, f"{sc['name']}: branch not reached, missing {needle!r} in {console!r}"
    assert console.count("[PC SPEAKER:") == sc["beeps"], (sc["name"], console)
    if sc["beeps"] == 2:
        assert "[PC SPEAKER: 879 Hz]" in console and "[PC SPEAKER: 587 Hz]" in console, console
    assert "Goodbye!" in console, f"{sc['name']}: did not reach menu exit: {console!r}"


def _make_inproc_test(sc: dict):
    def test() -> None:
        res = run_in_process({"keys": sc["keys"], "lines": sc["lines"]}, baseline=sc["baseline"])
        assert res["exit_code"] == 0 and res["halted"] and not res["eof"], res
        _check_sanity(sc, res["console"])
        assert_golden(sc["name"], res)
    test.__name__ = f"test_golden_inproc_{sc['name']}"
    return test


def _make_cli_test(sc: dict):
    def test() -> None:
        res = run_cli(sc["stdin"], baseline=sc["baseline"])
        assert res["exit_code"] == 0 and res["stderr"] == "", res
        _check_sanity(sc, res["stdout"])
        assert_cli_golden(sc["name"], res)
    test.__name__ = f"test_golden_cli_{sc['name']}"
    return test


for _sc in SCENARIOS:
    _t = _make_inproc_test(_sc)
    globals()[_t.__name__] = _t
    _t = _make_cli_test(_sc)
    globals()[_t.__name__] = _t


# --- examples/ CLI goldens ---------------------------------------------------
# Each examples/*.asm is copied to a temp dir and run through the CLI with empty stdin
# (none of the three reads input). Goldens: tests/golden/examples_cli/<name>.json with
# stdout/stderr (latin-1 decoded) and exit_code. Complements (does not replace)
# test_examples_corpus_golden in tests/test_emulator.py.

EXAMPLES_DIR = ROOT / "examples"
EXAMPLES_GOLDEN_DIR = GOLDEN_DIR / "examples_cli"

# name -> (scripted stdin, substring that must appear in stdout, expected exit code)
# stars.asm exits with 42: its last INT 21h/02h leaves AL = '*' (2Ah) and the final
# INT 21h/4Ch uses AL as the exit code (INT 21h/02h returns AL = last character, as in DOS).
EXAMPLES = {
    "hello": (b"", "Hello from 8086!", 0),
    "stars": (b"", "*****\r\n****\r\n**\r\n***\r\n", 42),
    "jump_table": (b"", "Selected 1", 0),
}


def run_example_cli(name: str, stdin_bytes: bytes = b"", timeout: float = CLI_TIMEOUT) -> dict:
    import subprocess

    with tempfile.TemporaryDirectory(prefix="emu_golden_ex_") as tmp:
        work = Path(tmp)
        shutil.copyfile(EXAMPLES_DIR / f"{name}.asm", work / f"{name}.asm")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "emu8086_linux.py"), f"{name}.asm", "--no-clear"],
            input=stdin_bytes, capture_output=True, cwd=str(work), env=env, timeout=timeout)
        return {
            "stdout": proc.stdout.decode("latin-1"),
            "stderr": proc.stderr.decode("latin-1"),
            "exit_code": proc.returncode,
        }


def test_examples_dir_fully_covered() -> None:
    """Every examples/*.asm must have an entry in EXAMPLES (new example => new golden)."""
    found = {p.stem for p in EXAMPLES_DIR.glob("*.asm")}
    assert found == set(EXAMPLES), f"examples/ and EXAMPLES differ: {sorted(found ^ set(EXAMPLES))}"


def _make_example_test(name: str):
    stdin_bytes, needle, code = EXAMPLES[name]

    def test() -> None:
        res = run_example_cli(name, stdin_bytes)
        assert res["exit_code"] == code and res["stderr"] == "", res
        assert needle in res["stdout"], f"{name}: missing {needle!r} in {res['stdout']!r}"
        assert_golden(name, res, EXAMPLES_GOLDEN_DIR)
    test.__name__ = f"test_golden_example_cli_{name}"
    return test


for _name in EXAMPLES:
    _t = _make_example_test(_name)
    globals()[_t.__name__] = _t


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for fn in tests:
        if fn.__name__.startswith("test_deviation_"):
            continue
        fn()
        print(f"PASS  {fn.__name__}")
        passed += 1
    print(f"\n{passed}/{passed} tests passed (stdlib runner).")
