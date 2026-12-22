# Architecture

## Module Map

| File | Responsibility |
| :--- | :--- |
| `emu8086_linux.py` | Core assembler (`assemble`, `assemble_source`), `Program`, `Instruction`, `CPU8086`, and pluggable `IOBackend` + CLI debugger (`main`). |
| `emu8086_gui.py` | Native GTK 3 student IDE: editor with syntax highlighting, Dark/Light themes, live Registers/Flags/Memory/Stack inspector, Virtual DOS Terminal, `Syntax Guide`, and multi-note `Notebook`. |
| `examples/*.asm` | Golden characterization programs exercised by `tests/test_emulator.py`. |
| `tests/test_emulator.py` | Public API freeze, golden output checks, opcode/flag unit tests, `INT 10h/16h/21h` checks, perf test, and `xfail(strict)` Intel divergence markers. |
| `scripts/build_wasm.py` + `web/index.html` | Stages the pure-Python wheel and static 80×25 canvas page for Pyodide. |
| `fim_monitor.asm` | COAL File Integrity Monitor & Hash Verifier project. |

## Pure-Core Invariant (Target)

The `CPU8086` core executes against an abstract `IOBackend` interface (`write`, `clear_screen`, `set_cursor`, `read_char`, `read_line`, `has_key`, `beep`). All UI rendering lives in front ends (`emu8086_gui.py`, `web/index.html`). Existing DOS file I/O, `datetime`, and `termios`/`tty` lines are cataloged in [AUDIT.md](file:///home/saim/COAL%20Project/AUDIT.md) for optional future isolation.

