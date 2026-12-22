# AGENTS.md — Engineering Rules

Condensed rules for automated and human contributors working on this repository.

## RULE 0 — Semantics Are Frozen
- Do **not** change instruction behavior, register/flag logic, interrupt handling, or screen output without explicit approval.
- Do **not** rename public modules, classes (`CPU8086`, `Program`, `Instruction`, `IOBackend`, `AsmError`), or the public API.
- Any unavoidable semantic change must be listed in `AUDIT.md` and approved first.

## RULE 1 — Audit Before Changing Core
- Document baseline metrics (test count, coverage %, `ruff`, `mypy --strict`), side effects, and divergences in `AUDIT.md` before modifying core modules.

## RULE 2 — Scope Fence
- **In scope:** `ORG 100h` COM programs & existing `.MODEL SMALL` COAL programs, `INT 10h` (`00h/02h/06h/0Eh`), `INT 21h` (`01h/02h/07h/08h/09h/0Ah/4Ch`), `INT 16h` (`00h/01h`), `INT 20h`, `emu8086.inc` macros (`PUTC`, `PRINT`, `PRINTN`, `GOTOXY`), general-purpose registers, flags (`CF PF AF ZF SF OF DF`), stack, `CALL`/`RET`, single-step, memory/register inspection.
- **Frozen legacy features:** DOS file I/O (`3Ch–42h`), date/time (`2Ah/2Ch`), PC speaker ports (`42h/43h/61h`), and GTK 3 GUI are kept intact for `fim_monitor.asm` and student use; do not expand them inside the pure core.
- **Out of scope:** 386+, protected mode, real timing/cycle counts, BIOS images.

## RULE 3 — Anti-Drift
- Zero new third-party runtime dependencies in core.
- Every new mnemonic or interrupt requires a test in the same commit.
- Never change semantics just to turn a test green; mark known Intel 8086 divergences with `@pytest.mark.xfail(strict=True, reason="...")`.
- Keep changes minimal and scoped to the task at hand.

