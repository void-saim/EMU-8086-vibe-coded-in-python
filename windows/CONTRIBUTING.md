# Contributing

## Scope Fence
- **In scope:** `ORG 100h` COM programs, existing `.MODEL SMALL` COAL coursework, core 8086 instructions, `INT 10h/16h/20h/21h`, `emu8086.inc` inline macros (`PUTC`, `PRINT`, `PRINTN`, `GOTOXY`), registers, flags, stack, `CALL`/`RET`, single-step, memory/register inspection.
- **Out of scope:** 386+ protected mode, cycle-accurate timing, BIOS ROM images, third-party runtime dependencies in core.

## Rules
1. **One mnemonic, one test:** Every new opcode or interrupt subfunction must ship with a unit test in `tests/test_emulator.py` in the same commit.
2. **Respect undefined flags:** Do not assert flags marked undefined by the Intel 8086 manual.
3. **Document divergences:** Never alter semantics silently to make a test pass; mark known Intel 8086 divergences with `@pytest.mark.xfail(strict=True, reason="...")`.
4. **Run checks locally:**
   ```bash
   python3 tests/test_emulator.py
   ruff check emu8086_linux.py tests/
   mypy --strict emu8086_linux.py
   pytest -m "not perf" --cov=emu8086_linux
   ```

