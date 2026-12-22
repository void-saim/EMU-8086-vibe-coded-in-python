# Engineering Audit (`AUDIT.md`)

> **Status:** Read-only audit completed per **RULE 1**. **No code changes were made in this turn.** Waiting for approval before starting any task.

---

## 0. Compliance Check Against Your Hardening Spec

This project was originally built as an interactive COAL coursework bundle (`fim_monitor.asm` + `emu8086_linux.py` + `emu8086_gui.py`), **not** under the hardening spec above. Below is the exact gap analysis:

- **Scope mismatch:** `emu8086_linux.py` currently includes features marked **out of scope** by RULE 2:
  - `.MODEL SMALL` / `.DATA` / `.CODE` / `SEGMENT` / `ENDS` / `ASSUME` (in addition to `ORG 100h`)
  - DOS file I/O (`INT 21h` `AH=3Ch/3Dh/3Eh/3Fh/40h/41h/42h`)
  - DOS date/time (`INT 21h` `AH=2Ah/2Ch`)
  - PC speaker hardware ports (`IN`/`OUT` on `42h`, `43h`, `61h`)
  - Breakpoints are **not** yet implemented
- **Missing architecture split:** There is no separate `cpu`, `mem`, `bios`, `assembler` package under `src/`; all logic lives in a single 1,515-line module [emu8086_linux.py](file:///home/saim/COAL%20Project/emu8086_linux.py).
- **Missing safety net & tooling:** No `pytest` suite, no golden files, no `pyproject.toml`, no `py.typed`, no CI, no browser/Pyodide build, no `AGENTS.md`, `ARCHITECTURE.md`, `CONTRIBUTING.md`, `LICENSE`, or `.gitignore`.

---

## 1. Baseline Metrics ("Before" Numbers)

Measured in this workspace on Linux (`Python 3.14`):

| Metric | Baseline | Notes |
| :--- | :--- | :--- |
| Automated test count (`pytest`) | **0** | `pytest` not installed; no `tests/` directory exists |
| Coverage % | **N/A (0%)** | `pytest-cov` not installed |
| `ruff` result | **Not run** | `ruff` not installed in environment |
| `mypy --strict` result | **Not run** | `mypy` not installed in environment |
| Core file size | 1,515 lines | Single file [emu8086_linux.py](file:///home/saim/COAL%20Project/emu8086_linux.py) |
| GUI file size | 1,000+ lines | [emu8086_gui.py](file:///home/saim/COAL%20Project/emu8086_gui.py) (GTK 3.0) |

---

## 2. Core Module Side Effects (`emu8086_linux.py`)

Exact lines where [emu8086_linux.py](file:///home/saim/COAL%20Project/emu8086_linux.py) imports or touches `time`/`datetime`, `print`, `sys`, files/`os`, terminal I/O, or network:

### Imports
- Line `11`: `import datetime`
- Line `12`: `import os`
- Line `14`: `import sys`
- Line `15`: `import termios` *(POSIX-only — will break Windows & Pyodide!)*
- Line `16`: `import tty` *(POSIX-only — will break Windows & Pyodide!)*
- Network: **none**

### File / OS Access
- Line `382`: `open(source_path, "r", encoding="utf-8", errors="replace")` in `assemble()`
- Lines `773–776`: `os.sep`, `os.path.isabs`, `os.path.join` in `CPU8086.resolve_dos_path()`
- Line `859`: `open(path, "w+b")` in `INT 21h AH=3Ch` (create file)
- Line `875`: `open(path, py_mode)` in `INT 21h AH=3Dh` (open file)
- Line `927`: `os.remove(path)` in `INT 21h AH=41h` (delete file)
- Lines `1501–1502`: `os.path.abspath`, `os.path.dirname` in `main()`

### `datetime` / `time` Access
- Line `842`: `datetime.datetime.now()` in `INT 21h AH=2Ah` (get date)
- Line `849`: `datetime.datetime.now()` in `INT 21h AH=2Ch` (get time)

### `sys` / `termios` / `tty` / `print` / `input` Access
- Lines `394, 397–398, 402–403, 407–408, 412`: `sys.stdin` / `sys.stdout` in `IOBackend`
- Lines `418–424`: `sys.stdin.fileno()`, `termios.tcgetattr`, `tty.setcbreak`, `termios.tcsetattr` in `IOBackend.read_char()`
- Line `435`: `sys.stdin.readline()` in `IOBackend.read_line()`
- Lines `1030, 1034, 1046, 1049, 1071, 1073, 1075`: `print()` and `input()` in `CPU8086.print_regs()` and `CPU8086.debug_prompt()`
- Line `1507`: `print(f"Assembly Error: {e}", file=sys.stderr)` in `main()`
- Line `1515`: `sys.exit(main())`

---

## 3. Untested Opcodes & Interrupt Subfunctions

Currently **100% of opcodes and interrupts have 0 automated `pytest` tests** (only ad-hoc inline CLI runs were performed previously):

### Opcodes Implemented in `emu8086_linux.py` (all untested by `pytest`)
- **Data transfer:** `MOV` (1110), `LEA` (1113), `XCHG` (1117), `XLAT` (1123), `PUSH` (1127), `POP` (1130), `PUSHF` (1133), `POPF` (1136), `LAHF` (1139), `SAHF` (1142), `IN` (1446), `OUT` (1451)
- **Arithmetic:** `CBW` (1150), `CWD` (1154), `ADD` (1157), `ADC` (1160), `SUB` (1163), `SBB` (1166), `CMP` (1169), `INC` (1172), `DEC` (1177), `NEG` (1182), `MUL` (1300), `IMUL` (1312), `DIV` (1330), `IDIV` (1348)
- **Bitwise:** `AND` (1185), `OR` (1191), `XOR` (1197), `TEST` (1203), `NOT` (1208)
- **Shift/Rotate:** `SHL`/`SAL` (1212), `SHR` (1225), `SAR` (1237), `ROL` (1250), `ROR` (1263), `RCL` (1275), `RCR` (1288)
- **String (with `REP`/`REPE`/`REPZ`/`REPNE`/`REPNZ`):** `MOVSB`/`MOVSW` (983), `STOSB`/`STOSW` (993), `LODSB`/`LODSW` (1001), `CMPSB`/`CMPSW` (1009), `SCASB`/`SCASW` (1017)
- **Control flow:** `CALL` (1370), `RET` (1377), `JMP` direct & indirect (1380), `LOOP` (1389), `LOOPE`/`LOOPZ` (1395), `LOOPNE`/`LOOPNZ` (1401), conditional jumps `JE/JZ/JNE/JNZ/JC/JB/JNAE/JNC/JAE/JNB/JA/JNBE/JBE/JNA/JG/JNLE/JGE/JNL/JL/JNGE/JLE/JNG/JS/JNS/JO/JNO/JP/JPE/JNP/JPO/JCXZ` (1407)
- **Flags / Misc:** `INT` (1435), `CLC` (1456), `STC` (1458), `CMC` (1460), `CLD` (1462), `STD` (1464), `NOP` (1466), `HLT` (1468)

### Interrupt Subfunctions Implemented (all untested by `pytest`)
- **`INT 10h`:** `AH=00h` (780), `AH=02h` (782), `AH=06h` (784), `AH=0Eh` (787)
- **`INT 16h`:** `AH=00h` (792), `AH=01h` (796)
- **`INT 20h`:** Terminate (1443)
- **`INT 21h`:** `AH=01h` (807), `AH=02h` (811), `AH=07h/08h` (816), `AH=09h` (820), `AH=0Ah` (831), `AH=2Ah` (841), `AH=2Ch` (848), `AH=3Ch` (855), `AH=3Dh` (869), `AH=3Eh` (885), `AH=3Fh` (895), `AH=40h` (909), `AH=41h` (923), `AH=42h` (933), `AH=4Ch` (949)

### Supported `emu8086.inc` Pseudo-Op Macros
- `PUTC <arg>` (lines 303–312)
- `PRINT '<str>'` / `PRINT "<str>"` (lines 313–332)
- `PRINTN '<str>'` / `PRINTN "<str>"` (lines 313–332)
- `GOTOXY <col>, <row>` (lines 333–344)
- `DEFINE_*` (silently skipped, lines 249–250)

---

## 4. Missing Files & Infrastructure

| Item | Status |
| :--- | :--- |
| `AGENTS.md` | **Missing** |
| `pyproject.toml` (PEP 621 + PEP 735 dev group) | **Missing** |
| `src/` package layout + `py.typed` | **Missing** |
| `tests/` (unit, hypothesis, corpus, golden, screen, perf, TUI shim) | **Missing** |
| `examples/` directory with golden files | **Missing** (only `fim_monitor.asm` at repo root) |
| `.github/workflows/ci.yml` | **Missing** |
| `scripts/build_wasm.py` + static browser page (`canvas` + 80×25 renderer) | **Missing** |
| `ARCHITECTURE.md`, `CONTRIBUTING.md`, `LICENSE`, `.gitignore` | **Missing** |

---

## 5. Places Where Unsupported Syntax Is Silently Accepted

In [emu8086_linux.py](file:///home/saim/COAL%20Project/emu8086_linux.py):
1. Lines `193–211`: `.MODEL`, `MODEL`, `TITLE`, `NAME`, `INCLUDE`, `ASSUME`, `PUBLIC`, `EXTRN`, `ORG` are silently ignored (even `ORG` value is not honored — code starts at `IP=0`).
2. Lines `249–250`: `DEFINE_*` directives (e.g., `DEFINE_SCAN_NUM`, `DEFINE_PRINT_NUM`) are silently skipped with no implementation.
3. Lines `212–218`: `.STACK` ignores non-integer arguments silently instead of raising `AsmError`.
4. Lines `235–238`: `ENDS` is ignored without checking it matches the open `SEGMENT`.
5. Lines `280–281`: `ENDP` is ignored without checking it matches the open `PROC`.
6. Lines `313–332`: `PRINT`/`PRINTN` with a non-quoted operand silently fall through to instruction parsing instead of giving a clear macro error.
7. Lines `333–344`: `GOTOXY` with != 2 operands silently falls through.
8. Lines `780–788` (`INT 10h`), `792–800` (`INT 16h`), `807–951` (`INT 21h`), `1437–1444` (`INT`): unknown interrupt vectors and unknown `AH` subfunctions are silently ignored as no-ops.
9. Lines `953–971` / `1446–1454`: `IN` on any port other than `61h` silently returns `0`; `OUT` on ports other than `42h`, `43h`, `61h` is a silent no-op.
10. Line `1100`: `REP` prefix on non-string instructions (e.g., `REP ADD`) is silently dropped because only string mnemonics inspect `insn.rep_prefix`.

---

## 6. Intel 8086 Manual Divergences vs. Undefined Flags

### Behavioral Divergences (must NOT be changed without approval — RULE 0)
1. **`INT 16h AH=00h` (lines 792–795):** Always sets `AH = 0` instead of returning the IBM PC keyboard scan code (e.g., `0x48` for Up arrow, `0x50` for Down arrow, `0x4B` Left, `0x4D` Right, `0x1C` Enter).
2. **`INT 10h AH=06h` (lines 784–786):** Only handles `AL == 0` (full screen clear); partial scrolling and `CH:CL`/`DH:DL` window bounds and `BH` attribute are ignored.
3. **`SHL`/`SAL`/`SHR`/`SAR`/`ROL`/`ROR`/`RCL`/`RCR` (lines 1212–1299):** Mask shift count with `& 0x1F` (80186+ behavior). Real Intel 8086 does **not** mask `CL` with `0x1F`.
4. **`IDIV` (lines 1348–1369):** Does not raise/trap on quotient overflow; silently truncates with `& 0xFF` / `& 0xFFFF`. On the 8086/8088 a quotient of 80H (byte) or 8000H (word) is also an overflow (exception 0), so the valid range is **-127..+127** (byte) and **-32767..+32767** (word). The 80286 and later accept -128 / -32768. Sources: [MS-DOS Encyclopedia, Appendix M](https://www.pcjs.org/documents/books/mspl13/msdos/encyclopedia/appendix-m/) and MAME [`i86.cpp`](https://raw.githubusercontent.com/mamedev/mame/master/src/devices/cpu/i86/i86.cpp) (lower bound -0x7F / -0x7FFF when its "8086 MF" flag is 1). **Unverified against Intel:** the Intel manual PDF could not be read, so the user should confirm the boundary. Fix F11 (section 8) is a recommendation, pending approval. Note: F11 was approved by the user with the 8086 range (-127..+127 / -32767..+32767) and is being fixed in Task 16. Related recommendations, also pending approval: non-TTY Enter returns CR with the echo unchanged (F14) and unsized memory shifts use the word default (F6). See 8.6.
5. **`ORG 100h` (line 206):** `IP` is instruction index (`0, 1, 2...`), not byte offset `0x0100`, so `CS:IP` and `CALL`/`RET` return addresses are instruction indices rather than real byte offsets.
6. **`INT 21h AH=09h` / `AH=02h`:** Write directly to `IOBackend` stream rather than maintaining an 80×25 screen cell buffer.
7. **`NEG` (line 1182):** Uses `do_sub(0, op1, 0, size)` — `CF` is `0` if `op1 == 0`, `1` otherwise (matches Intel 8086!), **good**.
8. **Missing `INT 10h AH=0Eh` attribute/cursor wrapping:** Writes raw char instead of advancing an 80×25 cursor with line wrap.

### Undefined Flags (NOT divergences — tests must NOT assert these)
- `MUL` / `IMUL`: `SF`, `ZF`, `AF`, `PF` are undefined on Intel 8086.
- `DIV` / `IDIV`: `CF`, `OF`, `SF`, `ZF`, `AF`, `PF` are all undefined on Intel 8086.
- `AND` / `OR` / `XOR` / `TEST`: `AF` is undefined on Intel 8086.
- `SHL` / `SAL` / `SHR` / `SAR`: `OF` is undefined when count > 1; `AF` is undefined.
- `ROL` / `ROR` / `RCL` / `RCR`: `OF` is undefined when count > 1.

---

## 7. Proposed Fix Plan (Approval Status)

| Item | Proposed Change | Status |
| :--- | :--- | :--- |
| Task 0: `AGENTS.md` | Condense rules 0–3 into `AGENTS.md` | **semantics-safe** |
| Task 1: `pyproject.toml`, `py.typed`, `LICENSE`, `.gitignore`, `src/` layout | Package core with zero runtime deps, `ruff`, `mypy --strict`, `pytest`, `coverage` config; keep top-level compatibility | **semantics-safe** |
| Task 2: Golden characterization tests + Machine API freeze | Snapshot `fim_monitor.asm` + Assignment 4 programs (registers, flags, output) before any edit | **semantics-safe** |
| Task 3: Type annotate core + pass `ruff` & `mypy --strict` | Add type annotations & formatting only; zero logic changes | **semantics-safe** |
| Task 4: Full opcode / Hypothesis / corpus / INT / perf tests + `xfail(strict)` for divergences | Test all in-scope ops; mark Intel divergences `xfail(strict)` with reason | **semantics-safe** |
| Task 5: Cross-platform `readkey()` shim | Extract `termios`/`tty` (lines 418–424) + `msvcrt` Windows path + VT/ANSI + arrow scan codes | **needs approval** *(touches `sys`/`termios` & `INT 16h` scan codes)* |
| Task 6: `.github/workflows/ci.yml` | Matrix `ubuntu-latest`/`windows-latest` × Python 3.11–3.13 + PyInstaller + Pyodide jobs | **semantics-safe** |
| Task 7: `scripts/build_wasm.py` + 80×25 canvas page | Pure-Python wheel + static Pyodide page; verify core imports no POSIX/file modules under Pyodide | **needs approval** *(moving `termios`/`tty`/`os`/`datetime` out of core)* |
| Task 8: `ARCHITECTURE.md`, `CONTRIBUTING.md`, `README.md` | Document pure-core invariant, scope fence, one-mnemonic-one-test rule | **semantics-safe** |
| Out-of-scope features (`INT 21h` file I/O, date/time, PC speaker ports, `.MODEL SMALL`, GTK GUI) | Keep frozen in legacy/CLI adapter, or remove from core? | **needs approval** |

---

**Stopping here per RULE 1.** Please confirm:
1. Approve proceeding with Tasks **0–4** (semantics-safe)?
2. Should `emu8086_linux.py` file I/O, `datetime`, and PC speaker ports stay frozen as-is (so `fim_monitor.asm` continues to work) while moving `termios`/`tty` into the TUI shim for Task 5/7?
3. Note: `pytest`, `ruff`, `mypy`, `hypothesis`, and `build` are not currently installed in this environment — let me know if I should create a `.venv` or if you'll install them.


---

## 8. Emulator Core Bug-Fix Review (spec `emulator-core-bug-fixes`)

> **Status (final, Task 28):** F1 to F12, F14 and F16 to F19 are fixed. F13 and F15 are deferred as known limitations and F20 is declined as a design choice, as recommended and approved (see 8.2). The "Documents only" wording of the original G1 record no longer applies; the fixes were committed task by task. Sections 8.1 to 8.6 below keep the original G1 text where it describes the state before the fixes (for example "unmodified" line numbers).
>
> Source documents: `.kiro/specs/emulator-core-bug-fixes/bugfix.md` (requirements) and `design.md` (fix catalogue F1 to F20). Evidence labels used in this section:
> - **Verified**: read in `emu8086_linux.py` while writing this section (line numbers, code shape).
> - **Unverified**: taken from `bugfix.md` or `design.md` (probe-program results and Intel/DOS claims) and not re-run or re-checked in this task.

### 8.1 Baselines ("before" numbers, recorded by Task 2.1)

| Metric | Baseline | Evidence |
| :--- | :--- | :--- |
| `wc -l emu8086_linux.py` | **1515** lines (re-confirmed when this section was written) | Verified |
| `git diff --stat -- emu8086_linux.py` | **Empty** (no uncommitted change to the core) | Recorded by Task 2.1 |
| `git diff -- emu8086_gui.py .gitignore \| sha256sum` | `4b04d8b331b51529d5a81d0aa57cd7bfc9fe97e8ec2458cafce0b94f88a73a5f` | Recorded by Task 2.1 |
| `git diff --stat -- emu8086_gui.py .gitignore` | `.gitignore` 30 +--, `emu8086_gui.py` 628, 2 files changed, 430 insertions(+), 228 deletions(-) | Recorded by Task 2.1 |
| `python3 -B tests/test_emulator.py` (stdlib runner) | **10/10 pass**. One deviation test (`test_deviation_shift_count_mask`, strict xfail) runs only under pytest | Recorded by Task 2.1 |
| `pytest`, `hypothesis`, `ruff`, `mypy` | **Not installed** for `/usr/bin/python3`. Coverage %, lint count and type-check count **cannot be measured** | Recorded by Task 2.1 |

The older "Baseline Metrics" table in section 1 (0 tests, no `tests/`) is stale: `tests/test_emulator.py` now exists. Section 1 is left as written; this table supersedes it.

### 8.1a Final baseline (Task 28)

Totals reported by each module's stdlib runner (`python3 -B tests/<module>.py`), re-run in Task 28.2. All passed.

| Module | Tests run by the stdlib runner |
| :--- | :--- |
| `tests/test_emulator.py` | 11/11 pass |
| `tests/test_characterization.py` | 35/35 pass |
| `tests/test_fixes.py` | 126/126 pass. The 3 strict-xfail deviation tests are defined only when pytest is importable and are not in this total. |
| `tests/test_golden.py` | 30/30 pass (`fim_monitor.asm` in-process and piped-CLI scenarios, plus the `examples/` CLI runs) |
| Strict-xfail tests | **3**: `test_deviation_f13_has_key_sees_waiting_key`, `test_deviation_f15_scroll_up_called`, `test_deviation_f20_unexecuted_unknown_mnemonic_and_label`. The F5 xfail `test_deviation_shift_count_mask` was removed when F5 was fixed (`test_fix_shift_count_mask` replaces it). |
| Tooling | `ruff`, `mypy`, `pytest` and `hypothesis` were **not installed** for `/usr/bin/python3`. Coverage %, lint and type-check counts were not measured, and the strict-xfail tests run only under pytest. |

### 8.2 Fix table F1 to F20

Class meanings: **semantics-safe** = only a non-`AsmError` crash becomes an `AsmError`; **needs approval** = observable behavior changes (RULE 0). Line numbers are in `emu8086_linux.py` as it is now (1515 lines, unmodified) and were re-read for this section (**Verified**). They shift after every fix commit. The defect descriptions and the "today" behavior come from `bugfix.md`/`design.md` probe runs (**Unverified** here).

| ID | Defect | Req. | Class | Current lines (`emu8086_linux.py`) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| F1 | A taken `LOOP`/`LOOPE`/`LOOPZ`/`LOOPNE`/`LOOPNZ` or `Jcc` with a missing or undefined label raises `KeyError`/`AttributeError` instead of `AsmError`. | 1.5, 2.5 | semantics-safe | `LOOP*` lookups L1393, L1399, L1405 (blocks L1389-1405); `Jcc` lookup L1430-1434 | Fixed in Task 6 |
| F2 | An instruction executed with fewer operands than it needs (`MOV AX`, `INC`, `PUSH`, `INT`, `JMP`, `CALL`, `MUL`, `SHL AX`, `XCHG AX`, `IN AL`, ...) raises `AttributeError`. | 1.6, 2.6 | semantics-safe | `step()` operand unpacking L1090, size inference L1093-1095 | Fixed in Task 7 |
| F3 | A character above U+00FF in a `DB`/`DW` string or a `PRINT`/`PRINTN` string raises `UnicodeEncodeError` instead of `AsmError` (U+FFFD from invalid UTF-8 reaches the same call). | 1.16, 2.16 | semantics-safe | L151 (`expand_data_items`), L321 (`PRINT`/`PRINTN`); file read with `errors="replace"` at L382 | Fixed in Task 8 |
| F4 | `SHR` with count 1 sets OF from the shifted result (always 0) instead of the original MSB. | 1.1, 2.1 | needs approval | L1226-1236 (OF assignment L1233) | Fixed in Task 10 |
| F5 | Shift/rotate count masked with `& 0x1F` (80186+ behavior; the 8086 does not mask). Existing xfail: `test_deviation_shift_count_mask`. | 1.2, 2.2 | needs approval | L1213, L1226, L1238, L1251, L1264, L1276, L1289 | Fixed in Task 11 |
| F6 | An unsized memory operand with a register count (`ROL [BX], CL`) takes its operation size from the count register and works on one byte. | 1.17, 2.17 | needs approval | L1093-1095 (`size = s1 or s2 or 2` at L1095) | Fixed in Task 12 |
| F7 | `RET` with SP at its initial value pops zeroed memory and jumps to instruction index 0, so the program restarts. | 1.3, 2.3 | needs approval | L1377-1378 | Fixed in Task 13 |
| F8 | `RET n` ignores `n` and leaves SP unadjusted. | 1.4, 2.4 | needs approval | L1377-1378 | Fixed in Task 14 |
| F9 | `PUSH SP` pushes the old SP (80286+ behavior); the 8086 pushes SP-2. | 1.9, 2.9 | needs approval | L1127-1128 | Fixed in Task 15 |
| F10 | `LOOP*` rejects a `SHORT` or `NEAR PTR` label prefix that `Jcc`, `JMP` and `CALL` accept. Depends on the F1 helper. | 1.5, 2.5 | Approved | L1389-1405 (after F1) | Fixed in Task 17 |
| F11 | `IDIV` quotient overflow is not detected; the result is truncated with `& 0xFF`/`& 0xFFFF`. `DIV` already raises `DIV overflow`. Boundary recommendation: -127..127 (byte) and -32767..32767 (word). The boundary is **Unverified** (see 8.6). | 1.8, 2.8 | needs approval | L1348-1368 (byte quotient L1356-1359, word quotient L1365-1368) | Fixed in Task 16 |
| F12 | `INT 16h AH=00h` leaves AH=0 instead of the keyboard scan code. Coordinate with the Task 5 `readkey()` shim in section 7. | 1.10, 2.10 | Approved | L792-795 (AH assignment L795) | Fixed in Task 21 |
| F13 | `INT 16h AH=01h` on the CLI never reports a key because `IOBackend.has_key()` returns `False`. **Recommended: defer.** | 1.11, 2.11 | needs approval | L431-433 (`has_key`), L796-800 (`AH=01h`) | Deferred: known limitation (strict xfail `test_deviation_f13_has_key_sees_waiting_key`, pin `test_pin_f13_has_key_always_false`) |
| F14 | Non-TTY Enter is LF (0Ah) while TTY and GUI Enter is CR (0Dh). Recommendation: return CR, keep the echoed byte unchanged. | 1.12, 2.12 | Approved | L410-417 (non-TTY branch), L425-426 (TTY mapping) | Fixed in Task 18 |
| F15 | `INT 10h AH=06h` with AL other than 0 is ignored. **Recommended: defer.** | 1.13, 2.13 | needs approval | L784-786 | Deferred: known limitation (strict xfail `test_deviation_f15_scroll_up_called`, pin `test_pin_f15_scroll_al3_ignored`) |
| F16 | `IOBackend.read_line` returns `""` at end of input, while `read_char` raises `EOFError`; a "read until non-empty" loop never ends on piped input. | 1.18, 2.18 | Approved | L434-439 (`readline` at L435) | Fixed in Task 19 |
| F17 | A run-time `AsmError` under the CLI prints a Python traceback; only `assemble()` is wrapped. Exit status stays 1; only the stderr text changes. | 1.19, 2.19 | Approved | L1494-1511 (`main()`; `cpu.run()` call at L1511) | Fixed in Task 20 |
| F18 | Duplicate labels, PROC names or variables are accepted; the last definition wins. | 1.14, 2.14 | Approved | L272 (variables), L283 (PROC), L292 (labels) | Fixed in Task 22 |
| F19 | Out-of-range immediates are accepted and masked (`MOV AL, 300` gives 2Ch). No assembly-time range check exists. | 1.15, 2.15 | Approved | New post-pass in `assemble_source`; `parse_int_literal` L69-95 | Fixed in Task 23 |
| F20 | An unknown mnemonic or undefined branch/call label is reported only when the line executes. **Recommended: decline.** | 1.7, 2.7 | needs approval | Run-time report at L1471; no assembly-time check exists | Declined: design choice (strict xfail `test_deviation_f20_unexecuted_unknown_mnemonic_and_label`, pin `test_pin_f20_unknown_mnemonic_and_label_unexecuted`) |

User approval (batch): F4, F5, F6, F7, F8, F9, F10, F11, F12, F14, F16, F17, F18, F19 approved; F13, F15 deferred and F20 declined as recommended.

F4 semantic change (approved): OF for SHR with count 1 only (OF = MSB of the original operand); result, CF, ZF, SF, PF unchanged.

F5 semantic change (approved): shift/rotate counts are no longer masked with 0x1F; counts 0-31 unchanged, counts 32-255 now use the full count (8086 behavior).

F6 semantic change (approved): an unsized memory first operand of a shift/rotate with a CL count now operates on a word (like `MOV [BX], 5`), instead of taking the size from CL.

F7 semantic change (approved): a RET executed when SP equals its initial value halts the program with exit code 0 (like a COM program returning to the PSP) instead of restarting at instruction 0. Trade-off: a program that sets SP to exactly the initial value and then runs RET now halts instead of popping.

F8 semantic change (approved): RET n pops the return address and then adds n to SP; plain RET unchanged.

F9 semantic change (approved): PUSH SP pushes SP-2 (8086 behavior); POP SP and every other PUSH unchanged.

F11 semantic change (approved): IDIV raises AsmError 'Line N: IDIV overflow' when the quotient is outside -127..+127 (byte) or -32767..+32767 (word); AX and DX are left unchanged on the fault.

F10 semantic change (approved): LOOP, LOOPE/LOOPZ and LOOPNE/LOOPNZ accept a SHORT or NEAR PTR label prefix, resolved the same way as for Jcc/JMP/CALL (previously `LOOP SHORT L1` failed; after F1 it would raise AsmError). Plain `LOOP label` behavior, CX/flag handling and not-taken paths are unchanged.

F14 semantic change (approved): on non-TTY (piped) input, `IOBackend.read_char` returns CR (0Dh) when the byte read is LF, as the TTY path and the GUI already do; previously it returned LF (0Ah). The echoed byte is unchanged (still the raw LF), so console output for every piped script is identical; only the value delivered in AL changes (0Ah to 0Dh). Non-Enter characters, the TTY path, GUI input and end-of-input `EOFError` are unchanged. Trade-off: a piped program that compared AL with 0Ah to detect Enter would no longer match; `fim_monitor.asm` compares AL only with '1' to '5', so its goldens are unaffected.

F16 semantic change (approved): `IOBackend.read_line` raises `EOFError("End of input stream")` when `sys.stdin.readline()` returns `""` (end of input), as `read_char` already does; previously it returned `""`, indistinguishable from an empty line, so a program that read until non-empty never ended on piped input. A blank line (`"\n"`) is not end of input and still returns `""`; a final line without a newline returns its text; CR/LF stripping is unchanged. Effect on `INT 21h AH=0Ah`: a scripted run that ends inside a line prompt now stops quietly at that point (as it does inside a `read_char` prompt) instead of continuing with an empty line, so a script ending inside the `fim_monitor.asm` filename prompt no longer prints the 'filename cannot be empty' message. Complete scripts and the "empty filename" golden (which supplies a blank line) are unaffected.

F17 semantic change (approved): when `cpu.run()` raises `AsmError` under the CLI (`emu8086_linux.py` `main()`), `main()` prints one line `Runtime Error: <message>` to stderr (for example `Runtime Error: Line 2: Divide by zero`) and returns exit code 1; previously the uncaught exception printed a Python traceback to stderr. The exit code stays 1, and stdout is unchanged (output produced before the fault is still flushed); only the stderr text changes. The existing `Assembly Error:` handling for `assemble()` failures is unchanged, and the core (`CPU8086`, instruction semantics, flags, interrupts) is not touched.

F12 semantic change (approved): `INT 16h AH=00h` returns the US-layout keyboard scan code in AH for known keys (Enter, both CR and LF, 1Ch; Space 39h; Backspace 0Eh; Tab 0Fh; Esc 01h; letters, digits and punctuation, with shifted symbols sharing the code of the unshifted key); previously AH was always 0. AL is unchanged, and characters without a table entry keep AH=0. The GUI backend shares this handler, so its AH changes too. Arrow keys, function keys and other extended scan codes stay out of scope: they depend on the cross-platform `readkey()` shim planned in Task 5 (section 7), which will supply those keys, and F12 only maps characters. Trade-off: a program that relied on AH=0 after `INT 16h AH=00h` now sees the scan code; `fim_monitor.asm` does not use `INT 16h`, so its goldens are unaffected.

F18 semantic change (approved): `assemble_source` raises `AsmError("Line N: Duplicate symbol 'X'")` at assembly time when the same name is defined twice in the label space (labels and PROC names share one space, so a label followed by a PROC of the same name is also rejected) or twice in the variable space; previously the last definition silently won. A label and a variable with the same name stay legal because they are separate spaces. `EQU` redefinition and the internal `__AUTO_STR_n` assignment are untouched. Programs with unique symbols assemble to an identical `Program`; `fim_monitor.asm` and `examples/` contain no duplicates, so their goldens are unaffected. Trade-off: a program that redefines a label or variable and assembles today is now rejected.

F19 semantic change (approved): `assemble_source` gets a post-pass (after the data fixups, before entry-point selection) that raises `AsmError("Line N: Immediate V does not fit in 8 bits")` (or `16 bits`) at assembly time when a literal second operand of MOV, ADD, ADC, SUB, SBB, CMP, AND, OR, XOR or TEST does not fit the size of the first operand; previously the low bits were silently kept (`MOV AL, 300` gave AL=2Ch). Allowed ranges: 8 bit -128..255, 16 bit -32768..65535, so negative values that fit the signed range (`MOV AL, -1`, `-128`, `MOV AX, -32768`), `255`, `'A'` and `0FFFFh` stay valid. The operand size is derived statically, mirroring `CPU8086.infer_op_size` (unknown size defaults to 2). EQU names, `OFFSET x`, `@DATA` and unparsable values are not checked. `PUTC 300` is reported on its own line because its synthetic `MOV` keeps the original line number. Runtime behavior, instruction semantics and flags are unchanged, and sources whose immediates are all in range assemble to an identical `Program`; `fim_monitor.asm` and `examples/` contain no out-of-range immediates, so their goldens are unaffected. Trade-off: a program that relied on silent truncation of an out-of-range literal is now rejected.

#### Recommendations for F13, F15 and F20 (reasons from `design.md`)

- **F13, Recommended: defer.** A correct non-consuming key poll cannot be built on the current input layer. `sys.stdin` is a buffered text stream: after one `read(1)`, further characters sit in Python's buffer where `select` or `VMIN=0` cannot see them, so a polling loop could spin forever on a character that has already arrived. A correct version needs a one-character pushback in `IOBackend` and fd-level reads (`os.read`) for `read_char`, `read_line` and `has_key` together. That replaces the input layer that Task 5 (`readkey()` shim, section 7) already schedules. Keep the pin test and the strict xfail, and record the limitation.
- **F15, Recommended: defer.** No backend keeps an 80x25 cell buffer, so there is no screen to scroll and nowhere to put the attribute from BH (see section 6, items 6 and 8). A faithful scroll needs that screen model. A partial version (a no-op `IOBackend.scroll_up` plus an ANSI scroll region on the CLI) is possible if the user wants it. Keep the pin test and the strict xfail.
- **F20, Recommended: decline.** It needs a `SUPPORTED_MNEMONICS` set that duplicates the `elif` chain in `step()`, plus a synchronization test. It would also reject programs that run to completion today (a typo on a line that never executes). The value is small and the maintenance cost is permanent. Keep today's run-time reporting and record it here as a design choice.

Final disposition (Task 28): `emu8086_linux.py` is unchanged for F13, F15 and F20. Each keeps its pin test and a `@pytest.mark.xfail(strict=True, reason="...")` deviation test in `tests/test_fixes.py` (RULE 3). F13 and F15 are "Deferred: known limitation" and F20 is "Declined: design choice". The `Declined: known divergence` wording from the original plan is not used, because no fix was declined as an Intel divergence.

### 8.3 Report-only items (no code change)

These are documented, not fixed. Each is frozen by RULE 2, is a portability finding, or is a design choice. Evidence labels: **Verified** = code read now; **Unverified** = from `bugfix.md`/`design.md`.

#### Frozen DOS file API (requirements 2.20, 2.21)

| Item | Finding | Lines | Evidence |
| :--- | :--- | :--- | :--- |
| `INT 21h AH=3Dh` access mode 1 truncates | Mode 1 (write) maps to Python mode `"wb"`, which truncates an existing file and creates a missing one. `bugfix.md` records a 5-byte file becoming 0 bytes in a probe run. | L873 (`py_mode`) | Mapping **Verified**; the 5-byte probe is **Unverified** |
| Unchecked DOS paths | `resolve_dos_path` converts `\` to the OS separator and uses an absolute path as given. This section did not check whether `..` is rejected, so path traversal is **Unverified**. There is no sandbox check in the lines read. | L772-776 | Partly **Verified**; `..` behavior **Unverified** |
| Bad `AH=42h` whence | An invalid whence is reported to raise `OSError` from the host seek instead of setting CF. | L933-936 | **Unverified** (only the handler location was read) |
| `AH=3Fh` on a write-only handle | Reported to raise `UnsupportedOperation`. | L895-898 | **Unverified** |

Disposition: leave the code unchanged (frozen legacy features, RULE 2). A pin test documents the mode 1 truncation; it is not a fix.

#### `termios` / `tty` import portability (requirement 2.22)

- `emu8086_linux.py` imports `termios` and `tty` at module top (L15-16, **Verified**). Both are POSIX-only, so importing the module fails with `ImportError` on Windows and under Pyodide (consistent with section 2 above).
- Already tracked in section 7 as Task 5 and Task 7 (`needs approval`). Disposition: imports stay unchanged unless the user approves moving them. Not part of F1 to F20.

#### Silent-acceptance design choices (requirement 2.23)

The following are accepted without a diagnostic. Each is a design choice, undefined behavior or a feature gap outside the scope fence, and the code stays unchanged. Several already appear in section 5.

| Construct | Behavior today | Class | Evidence |
| :--- | :--- | :--- | :--- |
| `ORG` | Ignored; value not honored (code starts at instruction index 0). Also section 6, item 5. | Design choice | L206-208 **Verified** |
| `.MODEL` arguments | Ignored (only `TINY` is checked to set `is_tiny`). | Design choice | L193-196 **Verified** |
| `TITLE`, `NAME`, `INCLUDE`, `ASSUME`, `PUBLIC`, `EXTRN` | Ignored. | Design choice | L193-211 per section 5, item 1; not re-read line by line here |
| `DEFINE_*` | Skipped; not implemented. | Feature gap outside the scope fence | Per section 5, item 2; **Unverified** here |
| `$` and arithmetic in `EQU` | Rejected cleanly with `Invalid EQU value`. | Feature gap | L250-256 **Verified** |
| Unknown `INT` vector or unknown `AH` subfunction | Silent no-op. Existing programs rely on this leniency. | Design choice | Per section 5, item 8; **Unverified** here |
| Divide faults raised as `AsmError` | The emulator has no interrupt vector table, so `DIV`/`IDIV` faults use `AsmError`. | Design choice | `IDIV by zero` at L1350-1351 **Verified**; reasoning from `bugfix.md` |
| `pack_flags` omits reserved bit 1, IF and TF | Not a bug. IF and TF are outside the modeled flags (RULE 2); `PUSHF`/`POPF` round-trip the modeled flags. | Design choice | **Unverified** here (`pack_flags` not re-read) |
| `INT 10h AH=02h` ignores BH | Single text page. | Design choice | **Unverified** here |
| Operand-size mismatch (`MOV AX, BL`), extra operands (`INC AX, 5`, `NOP AX`), immediate shift count other than 1, `REP` on a non-string instruction, `END label` that is not defined | Accepted silently. | Undefined behavior | Requirement 1.23; **Unverified** here (`REP` drop also in section 5, item 10) |

#### Uncommitted GUI diff and missing tools (requirement 2.24)

- **Pre-existing uncommitted diff.** `emu8086_gui.py` and `.gitignore` have uncommitted changes (a large GUI restyle) that predate this spec: 2 files changed, 430 insertions(+), 228 deletions(-); combined diff hash `4b04d8b331b51529d5a81d0aa57cd7bfc9fe97e8ec2458cafce0b94f88a73a5f` (8.1). This work will not touch, stage, commit, stash or revert either file. Every fix commit must keep the hash above unchanged (check C in `tasks.md`).
- **Missing tooling.** `pytest`, `hypothesis`, `ruff` and `mypy` are not installed for `/usr/bin/python3`. Consequences: coverage, `ruff` and `mypy --strict` counts cannot be measured and are not reported; the `test_deviation_*` tests (strict xfail) run only under pytest, so the stdlib runner skips them; Hypothesis property tests need `hypothesis` and are optional in the plan.
- **Unverified lint findings.** `bugfix.md` item 13 (ruff B023, SIM115, SIM105) could not be reproduced because ruff is absent. They are not treated as findings.

### 8.4 Findings with no fix ID

Recorded for completeness (requirement 1.26 asks for an entry for each). All are covered by the F-rows above:

| Finding | Covered by |
| :--- | :--- |
| SHR OF from the shifted result | F4 |
| `RET` at initial SP and `RET n` | F7, F8 |
| `LOOP*` crash on undefined label, missing operand, `SHORT` prefix | F1, F10 |
| Missing-operand `AttributeError` | F2 |
| `PUSH SP` | F9 |
| Non-Latin-1 strings | F3 |
| Shift operation size taken from the count register | F6 |
| `read_line` at end of input | F16 |

### 8.5 Divergence entries in sections 5 and 6 affected by this review

- Section 6, item 3 (shift count mask) is now fix F5; item 4 (IDIV overflow) is fix F11; item 1 (`INT 16h AH=00h`) is fix F12; item 2 (`INT 10h AH=06h`) is fix F15.
- Section 6, item 4 previously stated the IDIV range as `-128..127` / `-32768..32767`. It was corrected in Task 2.3 to -127..+127 / -32767..+32767 (the 8086 rule from `design.md`), with citations and an "unverified against Intel" note.
- Section 1 and the "Missing Files" table in section 4 predate `tests/`, `examples/`, `AGENTS.md`, `pyproject.toml` and other files that now exist. They are left unchanged.

### 8.6 Unverified claims and open questions

- **IDIV boundary.** The 8086 behavior (quotient 80H/8000H is an overflow) comes from `design.md`, which cites the MS-DOS Encyclopedia Appendix M and MAME `i86.cpp`. The Intel manual PDF could not be read, so the boundary is not confirmed against Intel's manual. The user should confirm before F11 is approved.
- **Probe results.** Every "today" result in the table (for example AL=38h for `-200/1`, `LOOP SHORT L1` raising `KeyError`) comes from `bugfix.md`/`design.md` and was not re-run in this task. The pin tests in Task 4 will re-verify them on the unmodified core.
- **Line numbers.** Verified by reading `emu8086_linux.py` for this task, except where a row says otherwise.
- **Three decisions approved** (formerly pending): IDIV boundary (F11, -127..+127 byte and -32767..+32767 word), non-TTY Enter returns CR with the echo unchanged (F14), word default for unsized memory shifts (F6). All three are implemented (Tasks 16, 18, 12). The IDIV boundary is still not checked against the Intel manual PDF (see the first bullet above).
