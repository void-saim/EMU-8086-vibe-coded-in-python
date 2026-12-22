"""Strict-xfail deviation tests for the emulator-core-bug-fixes spec (Task 4.4).

Each ``test_deviation_*`` asserts the EXPECTED (fixed / Intel-correct) behavior, so
it fails on the unmodified core. They only exist when pytest is installed, where
``xfail(strict=True)`` turns an unexpected pass into a failure. The matching fix
task renames a test to ``test_fix_*`` and removes its markers. The stdlib runner
at the bottom skips every ``test_deviation_*``.
"""

from __future__ import annotations

import io as _io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from emu8086_linux import AsmError, CPU8086, IOBackend, assemble, assemble_source  # noqa: E402
from test_characterization import run_steps  # noqa: E402
from test_emulator import CaptureIO, run_asm  # noqa: E402
from unittest import mock  # noqa: E402

try:
    import pytest
except ImportError:
    pytest = None  # type: ignore[assignment]


def _asm_error(fn, needle: str) -> None:
    """Assert ``fn()`` raises AsmError whose text contains ``needle``."""
    try:
        fn()
    except AsmError as e:
        assert needle in str(e), f"AsmError text {str(e)!r} lacks {needle!r}"
        return
    raise AssertionError(f"expected AsmError containing {needle!r}, nothing raised")


def _flag_state(src: str) -> tuple[int, int, int]:
    cpu, _ = run_asm(src)
    return cpu.get_reg("AL"), cpu.cf, cpu.of


# ---------------------------------------------------------------- F1 (stdlib-runnable)

_LOOP_MNEMONICS = ("LOOP", "LOOPE", "LOOPZ", "LOOPNE", "LOOPNZ")


def test_fix_f1_loop_bad_target_asmerror() -> None:
    _asm_error(lambda: run_asm("MOV CX,2\nLOOP NOPE\nHLT\n"), "Unknown jump target 'NOPE'")
    _asm_error(lambda: run_asm("MOV CX,2\nLOOP\nHLT\n"), "LOOP requires 1 operand(s)")


def test_fix_f1_loop_undefined_label_asmerror() -> None:
    for m in _LOOP_MNEMONICS:
        # Set ZF so the branch is taken: LOOPE/LOOPZ need ZF=1, LOOPNE/LOOPNZ need ZF=0.
        zf = "XOR AX,AX" if m in ("LOOPE", "LOOPZ") else "MOV AX,1\nOR AX,AX"
        src = f"MOV CX,2\n{zf}\n{m} NOPE\nHLT\n"
        line = src.splitlines().index(f"{m} NOPE") + 1
        _asm_error(lambda src=src: run_asm(src), f"Line {line}: Unknown jump target 'NOPE'")


def test_fix_f1_loop_missing_operand_asmerror() -> None:
    for m in _LOOP_MNEMONICS:
        zf = "XOR AX,AX" if m in ("LOOPE", "LOOPZ") else "MOV AX,1\nOR AX,AX"
        src = f"MOV CX,2\n{zf}\n{m}\nHLT\n"
        line = src.splitlines().index(m) + 1
        _asm_error(lambda src=src: run_asm(src), f"Line {line}: {m} requires 1 operand(s)")


def test_fix_f1_loop_not_taken_undefined_label_no_error() -> None:
    cpu, _ = run_asm("MOV CX,1\nLOOP NOPE\nHLT\n")
    assert cpu.regs["CX"] == 0 and cpu.halted


def test_fix_f1_jcc_undefined_label_text_unchanged() -> None:
    _asm_error(lambda: run_asm("XOR AX,AX\nJZ X\nHLT\n"), "Line 2: Unknown jump target 'X'")


def test_fix_f1_jnz_short_still_works() -> None:
    cpu, _ = run_asm("MOV CX,2\nXOR AX,AX\nL1: INC AX\nDEC CX\nJNZ SHORT L1\nHLT\n")
    assert (cpu.regs["AX"], cpu.regs["CX"]) == (2, 0)


# ---------------------------------------------------------------- F2 (stdlib-runnable)

_TWO_OPERAND = ("MOV", "ADD", "ADC", "SUB", "SBB", "CMP", "AND", "OR", "XOR", "TEST",
                "XCHG", "LEA", "SHL", "SAL", "SHR", "SAR", "ROL", "ROR", "RCL", "RCR",
                "IN", "OUT")
_ONE_OPERAND = ("INC", "DEC", "NEG", "NOT", "MUL", "IMUL", "DIV", "IDIV",
                "PUSH", "POP", "CALL", "JMP", "INT")


def test_fix_f2_missing_operand_asmerror() -> None:
    _asm_error(lambda: run_asm("MOV AX\nHLT\n"), "Line 1: MOV requires 2 operand(s)")
    _asm_error(lambda: run_asm("INC\nHLT\n"), "Line 1: INC requires 1 operand(s)")


def test_fix_f2_two_operand_mnemonics_missing_operands() -> None:
    for m in _TWO_OPERAND:
        for text in (m, f"{m} AX"):
            src = f"NOP\n{text}\nHLT\n"  # offending instruction is always line 2
            _asm_error(lambda src=src: run_asm(src), f"Line 2: {m} requires 2 operand(s)")


def test_fix_f2_one_operand_mnemonics_missing_operand() -> None:
    for m in _ONE_OPERAND:
        src = f"NOP\n{m}\nHLT\n"
        _asm_error(lambda src=src: run_asm(src), f"Line 2: {m} requires 1 operand(s)")


def test_fix_f2_unknown_mnemonic_still_unsupported() -> None:
    _asm_error(lambda: run_asm("BOGUSOP AX, BX\nHLT\n"), "Unsupported instruction")


# ---------------------------------------------------------------- F3 (stdlib-runnable)


def test_fix_f3_non_latin1_asmerror() -> None:
    _asm_error(lambda: assemble_source("A DB 'é€'\nHLT\n"), "Line 1")
    _asm_error(lambda: assemble_source("PRINT 'λ'\nHLT\n"), "Line 1")


def test_fix_f3_db_non_latin1_message() -> None:
    _asm_error(
        lambda: assemble_source("NOP\nA DB 'é€'\nHLT\n"),
        "Line 2: Cannot encode character '€' (U+20AC) as a single byte",
    )


def test_fix_f3_dw_non_latin1_message() -> None:
    _asm_error(
        lambda: assemble_source("NOP\nA DW 'λ'\nHLT\n"),
        "Line 2: Cannot encode character 'λ' (U+03BB) as a single byte",
    )


def test_fix_f3_print_non_latin1_message() -> None:
    _asm_error(
        lambda: assemble_source("NOP\nPRINT 'λ'\nHLT\n"),
        "Line 2: Cannot encode character 'λ' (U+03BB) as a single byte",
    )


def test_fix_f3_printn_non_latin1_message() -> None:
    _asm_error(
        lambda: assemble_source("NOP\nNOP\nPRINTN '€'\nHLT\n"),
        "Line 3: Cannot encode character '€' (U+20AC) as a single byte",
    )


def test_fix_f3_invalid_utf8_file_reports_replacement_char() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bad.asm"
        path.write_bytes(b"A DB 'x\xff'\nHLT\n")
        _asm_error(lambda: assemble(str(path)), "U+FFFD")


def test_fix_f3_latin1_e_acute_still_assembles() -> None:
    prog = assemble_source("A DB 'é'\nHLT\n")
    assert bytes(prog.data_bytes[:1]) == b"\xe9"


# ---------------------------------------------------------------- F4 (stdlib-runnable)


def test_fix_f4_shr_of_original_msb() -> None:
    assert _flag_state("MOV AL,80h\nSHR AL,1\nHLT\n") == (0x40, 0, 1)
    cpu, _ = run_asm("MOV AX,8000h\nSHR AX,1\nHLT\n")
    assert (cpu.regs["AX"], cpu.cf, cpu.of) == (0x4000, 0, 1)


def test_fix_f4_shr_7f_of_clear() -> None:
    assert _flag_state("MOV AL,7Fh\nSHR AL,1\nHLT\n") == (0x3F, 1, 0)


def test_fix_f4_shr_word_8000() -> None:
    cpu, _ = run_asm("MOV AX,8000h\nSHR AX,1\nHLT\n")
    assert (cpu.regs["AX"], cpu.cf, cpu.of) == (0x4000, 0, 1)


def test_fix_f4_shr_count2_of_unchanged() -> None:
    # Only count 1 changed: for count 2, OF stays the MSB of the result (0 here).
    assert _flag_state("MOV AL,80h\nMOV CL,2\nSHR AL,CL\nHLT\n") == (0x20, 0, 0)


# ---------------------------------------------------------------- F5 (stdlib-runnable)

def test_fix_f5_shl() -> None:
    cpu, _ = run_asm("MOV AL,1\nMOV CL,32\nSHL AL,CL\nHLT\n")
    assert cpu.get_reg("AL") == 0

def test_fix_f5_sal() -> None:
    cpu, _ = run_asm("MOV AL,1\nMOV CL,32\nSAL AL,CL\nHLT\n")
    assert cpu.get_reg("AL") == 0

def test_fix_f5_shr() -> None:
    cpu, _ = run_asm("MOV AL,80h\nMOV CL,32\nSHR AL,CL\nHLT\n")
    assert cpu.get_reg("AL") == 0

def test_fix_f5_sar() -> None:
    cpu, _ = run_asm("MOV AL,80h\nMOV CL,32\nSAR AL,CL\nHLT\n")
    assert cpu.get_reg("AL") == 0xFF

def test_fix_f5_rol() -> None:
    cpu, _ = run_asm("CLC\nMOV AL,1\nMOV CL,32\nROL AL,CL\nHLT\n")
    assert (cpu.get_reg("AL"), cpu.cf) == (1, 1)

def test_fix_f5_ror() -> None:
    cpu, _ = run_asm("CLC\nMOV AL,80h\nMOV CL,32\nROR AL,CL\nHLT\n")
    assert (cpu.get_reg("AL"), cpu.cf) == (0x80, 1)

def test_fix_f5_rcl() -> None:
    cpu, _ = run_asm("CLC\nMOV AL,1\nMOV CL,32\nRCL AL,CL\nHLT\n")
    assert cpu.get_reg("AL") == 0x20

def test_fix_f5_rcr() -> None:
    cpu, _ = run_asm("CLC\nMOV AL,80h\nMOV CL,32\nRCR AL,CL\nHLT\n")
    assert cpu.get_reg("AL") == 0x04


def _f5_ref(op: str, val: int, cf: int, count: int, bits: int) -> tuple[int, int]:
    """Independent reference: apply the 1-bit operation ``count`` times."""
    mask = (1 << bits) - 1
    msb = 1 << (bits - 1)
    for _ in range(count):
        if op in ("SHL", "SAL"):
            cf, val = (val >> (bits - 1)) & 1, (val << 1) & mask
        elif op == "SHR":
            cf, val = val & 1, val >> 1
        elif op == "SAR":
            cf, val = val & 1, (val >> 1) | (val & msb)
        elif op == "ROL":
            cf = (val >> (bits - 1)) & 1
            val = ((val << 1) & mask) | cf
        elif op == "ROR":
            cf = val & 1
            val = (val >> 1) | (cf << (bits - 1))
        elif op == "RCL":
            out = (val >> (bits - 1)) & 1
            val, cf = ((val << 1) & mask) | cf, out
        elif op == "RCR":
            out = val & 1
            val, cf = (val >> 1) | (cf << (bits - 1)), out
        else:
            raise AssertionError(op)
    return val, cf


_F5_INPUTS = {8: (0x81, 0x96, 0x01, 0x7F), 16: (0x8001, 0x9696, 0x0001, 0x7FFF)}


def _make_f5_case(op: str, count: int, bits: int):
    reg = "AL" if bits == 8 else "AX"

    def case() -> None:
        for val in _F5_INPUTS[bits]:
            for cf0 in (0, 1):
                cpu, _ = run_asm(
                    f"{'STC' if cf0 else 'CLC'}\nMOV {reg},{val:X}h\nMOV CL,{count}\n{op} {reg},CL\nHLT\n"
                )
                exp = _f5_ref(op, val, cf0, count, bits)
                got = (cpu.get_reg(reg), cpu.cf)
                assert got == exp, (
                    f"{op} {reg}={val:#x} CF={cf0} count={count}: got {got}, expected {exp}"
                )

    case.__name__ = case.__qualname__ = f"test_fix_f5_{op.lower()}_count{count}_{bits}bit"
    return case


for _op in ("SHL", "SAL", "SHR", "SAR", "ROL", "ROR", "RCL", "RCR"):
    for _count in (32, 33, 255):
        for _bits in (8, 16):
            _fn = _make_f5_case(_op, _count, _bits)
            globals()[_fn.__name__] = _fn


# ---------------------------------------------------------------- F6 (stdlib-runnable)

_F6_PRE = "MOV BX,10h\nMOV WORD PTR [BX],8001h\nMOV CL,1\n"


def test_fix_f6_unsized_memory_rotate_is_word() -> None:
    cpu, _ = run_asm("MOV BX,10h\nMOV [BX],8001h\nMOV CL,1\nROL [BX],CL\nMOV AX,[BX]\nHLT\n")
    assert (cpu.regs["AX"], cpu.of) == (0x0003, 1)


def test_fix_f6_unsized_equals_word_ptr_form() -> None:
    a, _ = run_asm(_F6_PRE + "ROL [BX],CL\nMOV AX,[BX]\nHLT\n")
    b, _ = run_asm(_F6_PRE + "ROL WORD PTR [BX],CL\nMOV AX,[BX]\nHLT\n")
    assert (a.regs["AX"], a.of, a.cf) == (b.regs["AX"], b.of, b.cf) == (0x0003, 1, 1)


def test_fix_f6_byte_ptr_rotate_stays_byte() -> None:
    cpu, _ = run_asm(_F6_PRE + "ROL BYTE PTR [BX],CL\nMOV AX,[BX]\nHLT\n")
    assert cpu.regs["AX"] == 0x8002
    assert cpu.of == 0


def test_fix_f6_db_variable_rotate_stays_byte() -> None:
    cpu, _ = run_asm("MOV CL,1\nROL V,CL\nMOV AL,V\nMOV AH,0\nHLT\nV DB 81h\n")
    assert cpu.regs["AX"] == 0x0003


def test_fix_f6_dw_variable_rotate_stays_word() -> None:
    cpu, _ = run_asm("MOV CL,1\nROL V,CL\nMOV AX,V\nHLT\nV DW 8001h\n")
    assert (cpu.regs["AX"], cpu.of) == (0x0003, 1)


def test_fix_f6_unsized_shl_memory_is_word() -> None:
    cpu, _ = run_asm(_F6_PRE + "SHL [BX], 1\nMOV AX,[BX]\nHLT\n")
    assert (cpu.regs["AX"], cpu.cf) == (0x0002, 1)


# ---------------------------------------------------------------- F7 (stdlib-runnable)

def test_fix_f7_ret_at_initial_sp_halts() -> None:
    cpu, _ = run_steps("MOV AX,1\nRET\n", 50)
    assert cpu.halted is True


def test_fix_f7_ret_halts_with_exit_code_0() -> None:
    cpu, _ = run_steps("MOV AX,1\nRET\n", 50)
    assert (cpu.halted, cpu.exit_code, cpu.regs["AX"]) == (True, 0, 1)


def test_fix_f7_com_style_program_ends_with_ret() -> None:
    src = "ORG 100h\nMOV AH,02h\nMOV DL,'A'\nINT 21h\nMOV DL,'B'\nINT 21h\nRET\n"
    cpu, io = run_steps(src, 200)
    assert (cpu.halted, cpu.exit_code, io.text) == (True, 0, "AB")


def test_fix_f7_matched_call_ret_unchanged() -> None:
    cpu, _ = run_steps("CALL F\nMOV BX,2\nHLT\nF: MOV AX,1\nRET\n", 50)
    assert (cpu.halted, cpu.regs["AX"], cpu.regs["BX"], cpu.regs["SP"]) == (True, 1, 2, 0x0100)


def test_fix_f7_manually_pushed_return_address_still_returns() -> None:
    src = "MOV AX, OFFSET L\nPUSH AX\nRET\nMOV BX,1\nHLT\nL: MOV BX,2\nHLT\n"
    cpu, _ = run_steps(src, 50)
    assert (cpu.halted, cpu.regs["BX"], cpu.regs["SP"]) == (True, 2, 0x0100)


# ---------------------------------------------------------------- F8 (stdlib-runnable)

def test_fix_f8_ret_n_adjusts_sp() -> None:
    cpu, _ = run_steps("PUSH AX\nCALL F\nHLT\nF: RET 2\n", 50)
    assert cpu.halted is True
    assert cpu.regs["SP"] == 0x0100


def test_fix_f8_plain_ret_does_not_adjust_sp() -> None:
    cpu, _ = run_steps("PUSH AX\nCALL F\nHLT\nF: RET\n", 50)
    assert cpu.halted is True
    assert cpu.regs["SP"] == 0x00FE


def test_fix_f8_ret_4_after_two_pushed_args_restores_sp() -> None:
    cpu, _ = run_steps("PUSH AX\nPUSH BX\nCALL F\nHLT\nF: RET 4\n", 50)
    assert cpu.halted is True
    assert cpu.regs["SP"] == 0x0100


# ---------------------------------------------------------------- F9 (stdlib-runnable)

def test_fix_f9_push_sp_pushes_sp_minus_2() -> None:
    cpu, _ = run_asm("PUSH SP\nPOP AX\nHLT\n")
    assert cpu.regs["AX"] == 0x00FE


def test_fix_f9_other_registers_push_pop_roundtrip() -> None:
    for reg in ("AX", "BX", "CX", "DX", "SI", "DI", "BP"):
        cpu, _ = run_asm(f"MOV {reg},0ABCDh\nPUSH {reg}\nMOV {reg},0\nPOP {reg}\nHLT\n")
        assert cpu.regs[reg] == 0xABCD, reg
        assert cpu.regs["SP"] == 0x0100, reg
    for seg in ("DS", "ES", "SS", "CS"):
        cpu, _ = run_asm(f"PUSH {seg}\nPOP AX\nHLT\n")
        assert cpu.regs["AX"] == cpu.segs[seg], seg


def test_fix_f9_pop_sp_unchanged() -> None:
    cpu, _ = run_asm("MOV AX,1234h\nPUSH AX\nPOP SP\nHLT\n")
    assert cpu.regs["SP"] == 0x1234


# ---------------------------------------------------------------- F11 (stdlib-runnable)

def _idiv_fault(src: str):
    """Run ``src`` expecting an AsmError; return (message, cpu) so registers can be read."""
    cpu = CPU8086(assemble_source(src), work_dir=str(HERE.parent), io=CaptureIO())
    try:
        cpu.run()
    except AsmError as exc:
        return str(exc), cpu
    raise AssertionError("expected AsmError")


def test_fix_f11_idiv_byte_boundary() -> None:
    cpu, _ = run_asm("MOV AX,127\nMOV BL,1\nIDIV BL\nHLT\n")
    assert cpu.get_reg("AL") == 0x7F
    cpu, _ = run_asm("MOV AX,-127\nMOV BL,1\nIDIV BL\nHLT\n")
    assert cpu.get_reg("AL") == 0x81
    _asm_error(lambda: run_asm("MOV AX,128\nMOV BL,1\nIDIV BL\nHLT\n"), "Line 3: IDIV overflow")
    _asm_error(lambda: run_asm("MOV AX,-128\nMOV BL,1\nIDIV BL\nHLT\n"), "Line 3: IDIV overflow")
    _asm_error(lambda: run_asm("MOV AX,-200\nMOV BL,1\nIDIV BL\nHLT\n"), "Line 3: IDIV overflow")
    _asm_error(lambda: run_asm("MOV AX,-128\nMOV BL,-1\nIDIV BL\nHLT\n"), "Line 3: IDIV overflow")


def test_fix_f11_idiv_word_boundary() -> None:
    cpu, _ = run_asm("XOR DX,DX\nMOV AX,7FFFh\nMOV BX,1\nIDIV BX\nHLT\n")
    assert cpu.regs["AX"] == 0x7FFF
    cpu, _ = run_asm("MOV DX,0FFFFh\nMOV AX,8001h\nMOV BX,1\nIDIV BX\nHLT\n")
    assert cpu.regs["AX"] == 0x8001
    _asm_error(lambda: run_asm("XOR DX,DX\nMOV AX,8000h\nMOV BX,1\nIDIV BX\nHLT\n"), "Line 4: IDIV overflow")
    _asm_error(lambda: run_asm("MOV DX,0FFFFh\nMOV AX,8000h\nMOV BX,1\nIDIV BX\nHLT\n"), "Line 4: IDIV overflow")


def test_fix_f11_idiv_fault_leaves_registers_unchanged() -> None:
    msg, cpu = _idiv_fault("MOV AX,-200\nMOV BL,1\nIDIV BL\nHLT\n")
    assert msg == "Line 3: IDIV overflow"
    assert cpu.regs["AX"] == 0xFF38
    msg, cpu = _idiv_fault("MOV DX,0FFFFh\nMOV AX,8000h\nMOV BX,1\nIDIV BX\nHLT\n")
    assert msg == "Line 4: IDIV overflow"
    assert (cpu.regs["AX"], cpu.regs["DX"]) == (0x8000, 0xFFFF)


# ---------------------------------------------------------------- F10 (stdlib-runnable)

# Each LOOP* mnemonic with a ZF-setting instruction so the branch is taken.
_F10_CASES = (
    ("LOOP", "NOP"),
    ("LOOPE", "CMP AX,AX"),
    ("LOOPZ", "CMP AX,AX"),
    ("LOOPNE", "CMP AX,0"),
    ("LOOPNZ", "CMP AX,0"),
)


def test_fix_f10_loop_short_prefix() -> None:
    cpu, _ = run_asm("MOV CX,2\nXOR AX,AX\nL1: INC AX\nLOOP SHORT L1\nHLT\n")
    assert (cpu.regs["AX"], cpu.regs["CX"]) == (2, 0)


def test_fix_f10_loop_family_accepts_short_and_near_ptr() -> None:
    for m, setzf in _F10_CASES:
        for prefix in ("", "SHORT ", "NEAR PTR "):
            src = f"MOV CX,3\nXOR AX,AX\nL1: INC AX\n{setzf}\n{m} {prefix}L1\nHLT\n"
            cpu, _ = run_asm(src)
            assert (cpu.regs["AX"], cpu.regs["CX"]) == (3, 0), (m, prefix)


def test_fix_f10_loop_prefixed_undefined_label_asmerror() -> None:
    _asm_error(lambda: run_asm("MOV CX,2\nLOOP SHORT NOPE\nHLT\n"), "Unknown jump target")


# ---------------------------------------------------------------- F14 (stdlib-runnable)

def test_fix_f14_non_tty_enter_is_cr_and_echoes_lf() -> None:
    out = _io.StringIO()
    with mock.patch.object(sys, "stdin", _io.StringIO("\n")), mock.patch.object(sys, "stdout", out):
        backend = IOBackend()
        assert backend.is_tty is False
        ch = backend.read_char(echo=True)
    assert ch == "\r"
    assert out.getvalue() == "\n"


def test_fix_f14_non_tty_non_enter_and_eof_unchanged() -> None:
    out = _io.StringIO()
    with mock.patch.object(sys, "stdin", _io.StringIO("a")), mock.patch.object(sys, "stdout", out):
        backend = IOBackend()
        assert backend.read_char(echo=True) == "a"
        assert out.getvalue() == "a"
        try:
            backend.read_char(echo=True)
        except EOFError:
            return
    raise AssertionError("expected EOFError at end of input")


def test_fix_f14_tty_enter_unchanged() -> None:
    import emu8086_linux

    fake_in = mock.Mock()
    fake_in.isatty.return_value = True
    fake_in.fileno.return_value = 0
    fake_in.read.return_value = "\n"
    out = _io.StringIO()
    with mock.patch.object(sys, "stdin", fake_in), mock.patch.object(sys, "stdout", out), \
            mock.patch.object(emu8086_linux, "termios"), mock.patch.object(emu8086_linux, "tty"):
        backend = IOBackend()
        assert backend.is_tty is True
        ch = backend.read_char(echo=True)
    assert ch == "\r"
    assert out.getvalue() == "\r"


# ---------------------------------------------------------------- F16 (stdlib-runnable)

def test_fix_f16_read_line_eof_raises() -> None:
    with mock.patch.object(sys, "stdin", _io.StringIO("")):
        backend = IOBackend()
        try:
            result = backend.read_line(32)
        except EOFError:
            return
    raise AssertionError(f"expected EOFError, read_line returned {result!r}")


def test_fix_f16_read_line_empty_line_and_final_line_unchanged() -> None:
    with mock.patch.object(sys, "stdin", _io.StringIO("\nabc\r\nlast")):
        backend = IOBackend()
        assert backend.read_line(32) == ""
        assert backend.read_line(32) == "abc"
        assert backend.read_line(32) == "last"
        try:
            backend.read_line(32)
        except EOFError:
            return
    raise AssertionError("expected EOFError after the last line")


def test_fix_f16_int21_ah0a_eof_mid_prompt_stops_run() -> None:
    src = (
        "ORG 100h\n"
        "MOV DX, OFFSET buf\nMOV AH,0Ah\nINT 21h\nMOV BX,1\nHLT\n"
        "buf DB 8, 0, 8 DUP(0)\n"
    )
    for stdin_text, expect_eof, expect_len in (("hi\n", False, 2), ("\n", False, 0), ("", True, None)):
        cpu = CPU8086(assemble_source(src), work_dir=str(ROOT), io=IOBackend(no_clear=True))
        with mock.patch.object(sys, "stdin", _io.StringIO(stdin_text)):
            cpu.run()  # run() ends quietly on EOFError
        if expect_eof:
            assert cpu.regs["BX"] == 0 and not cpu.halted
        else:
            assert cpu.regs["BX"] == 1 and cpu.halted
            assert cpu.read_u8(cpu.segs["DS"], (cpu.regs["DX"] + 1) & 0xFFFF) == expect_len


# ---------------------------------------------------------------- F17 (stdlib-runnable)

def _run_cli(source: str) -> "subprocess.CompletedProcess[str]":
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "prog.asm").write_text(source)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, "-B", str(ROOT / "emu8086_linux.py"), "prog.asm", "--no-clear"],
            cwd=tmp, env=env, input="", capture_output=True, text=True, timeout=30,
        )


def test_fix_f17_cli_runtime_error_one_line() -> None:
    proc = _run_cli("MOV BL,0\nDIV BL\nHLT\n")
    assert proc.returncode == 1
    assert "Traceback" not in proc.stderr
    assert proc.stderr.strip() == "Runtime Error: Line 2: Divide by zero"
    assert len(proc.stderr.strip().splitlines()) == 1


def test_fix_f17_cli_stdout_unchanged_before_fault() -> None:
    proc = _run_cli("MOV AH,02h\nMOV DL,'A'\nINT 21h\nMOV BL,0\nDIV BL\nHLT\n")
    assert proc.returncode == 1
    assert proc.stdout.startswith("A")
    assert proc.stderr.strip().startswith("Runtime Error:")


def test_fix_f17_cli_assembly_error_still_assembly_error() -> None:
    proc = _run_cli("A DB 'x\nHLT\n")
    assert proc.returncode == 1
    assert proc.stderr.startswith("Assembly Error:")
    assert "Runtime Error" not in proc.stderr


# ---------------------------------------------------------------- F12 (stdlib-runnable)

# US-layout scan codes, written out independently of the implementation table.
# Each entry: (first scan code of the row, unshifted keys, shifted keys).
_F12_ROWS = (
    (0x02, "1234567890-=", "!@#$%^&*()_+"),
    (0x10, "qwertyuiop[]", "QWERTYUIOP{}"),
    (0x1E, "asdfghjkl;'`", 'ASDFGHJKL:"~'),
    (0x2C, "zxcvbnm,./", "ZXCVBNM<>?"),
)


def _f12_read(ch: str) -> tuple[int, int]:
    cpu, _ = run_asm("MOV AH,00h\nINT 16h\nHLT\n", keys=[ch])
    return cpu.get_reg("AL"), cpu.get_reg("AH")


def test_fix_f12_int16_letter_scan_code() -> None:
    assert _f12_read("a") == (ord("a"), 0x1E)
    assert _f12_read("A") == (ord("A"), 0x1E)


def test_fix_f12_int16_every_printable_ascii() -> None:
    expected = {" ": 0x39, "\\": 0x2B, "|": 0x2B}
    for base, plain, shifted in _F12_ROWS:
        for i, (a, b) in enumerate(zip(plain, shifted)):
            expected[a] = expected[b] = base + i
    printable = [chr(c) for c in range(0x20, 0x7F)]
    assert set(expected) == set(printable)
    for ch in printable:
        assert _f12_read(ch) == (ord(ch), expected[ch]), repr(ch)


def test_fix_f12_int16_control_keys() -> None:
    assert _f12_read("\r") == (0x0D, 0x1C)
    assert _f12_read("\n") == (0x0A, 0x1C)
    assert _f12_read("\x08") == (0x08, 0x0E)
    assert _f12_read("\x7f") == (0x7F, 0x0E)
    assert _f12_read("\t") == (0x09, 0x0F)
    assert _f12_read("\x1b") == (0x1B, 0x01)
    assert _f12_read(" ") == (0x20, 0x39)


def test_fix_f12_int16_unknown_character_keeps_ah_zero() -> None:
    assert _f12_read("\x01") == (0x01, 0)
    assert _f12_read("\xe9") == (0xE9, 0)


def test_fix_f12_int16_ah_overwritten_each_call() -> None:
    cpu, _ = run_asm("MOV AH,00h\nINT 16h\nMOV BX,AX\nMOV AH,00h\nINT 16h\nHLT\n", keys=["a", "\x01"])
    assert cpu.regs["BX"] == (0x1E << 8) | ord("a")
    assert cpu.regs["AX"] == 0x01


# ---------------------------------------------------------------- F18 (stdlib-runnable)

def test_fix_f18_duplicate_label() -> None:
    _asm_error(lambda: assemble_source("L1: NOP\nL1: NOP\nHLT\n"), "Line 2: Duplicate symbol 'L1'")
    _asm_error(lambda: assemble_source("l1: NOP\nL1: NOP\nHLT\n"), "Line 2: Duplicate symbol 'L1'")


def test_fix_f18_duplicate_proc() -> None:
    _asm_error(
        lambda: assemble_source("P PROC\nRET\nP ENDP\nP PROC\nRET\nP ENDP\nHLT\n"),
        "Line 4: Duplicate symbol 'P'",
    )


def test_fix_f18_label_then_proc_same_name() -> None:
    _asm_error(lambda: assemble_source("P: NOP\nP PROC\nRET\nP ENDP\nHLT\n"), "Line 2: Duplicate symbol 'P'")
    _asm_error(lambda: assemble_source("P PROC\nRET\nP ENDP\nP: NOP\nHLT\n"), "Line 4: Duplicate symbol 'P'")


def test_fix_f18_duplicate_variable() -> None:
    _asm_error(lambda: assemble_source("A DB 1\nA DB 2\nHLT\n"), "Line 2: Duplicate symbol 'A'")
    _asm_error(lambda: assemble_source("A DB 1\na DW 2\nHLT\n"), "Line 2: Duplicate symbol 'A'")


def test_fix_f18_label_and_variable_same_name_still_assemble() -> None:
    prog = assemble_source("X: NOP\nHLT\nX DB 7\n")
    assert prog.labels["X"] == 0
    assert prog.var_offsets["X"] == 0
    prog = assemble_source("A DB 1\nHLT\nA: NOP\n")
    assert prog.labels["A"] == 1 and prog.var_offsets["A"] == 0


def test_fix_f18_equ_redefinition_untouched() -> None:
    prog = assemble_source("K EQU 1\nK EQU 2\nHLT\n")
    assert prog.equs["K"] == 2


def test_fix_f18_unique_symbols_assemble() -> None:
    prog = assemble_source("A DB 1\nB DW 2\nL1: NOP\nL2: NOP\nP PROC\nRET\nP ENDP\nHLT\n")
    assert prog.labels == {"L1": 0, "L2": 1, "P": 2}
    assert prog.var_offsets == {"A": 0, "B": 1}


_F18_EXAMPLES = {
    "examples/hello.asm": ({"START": 1}, {"MSG": 0}),
    "examples/jump_table.asm": (
        {"MAIN": 0, "CASE_0": 5, "CASE_1": 7, "CASE_2": 9, "SHOW": 10},
        {"MENU_TBL": 0, "M0": 6, "M1": 17, "M2": 28},
    ),
    "examples/stars.asm": ({"MAIN": 0, "OUTER": 4, "INNER": 7}, {"COUNTS": 0, "NL": 4}),
}


def test_fix_f18_examples_symbols_unchanged() -> None:
    for rel, (labels, variables) in _F18_EXAMPLES.items():
        prog = assemble(str(ROOT / rel))
        assert prog.labels == labels, rel
        assert prog.var_offsets == variables, rel


def test_fix_f18_fim_monitor_symbols_unchanged() -> None:
    import hashlib

    prog = assemble(str(ROOT / "fim_monitor.asm"))
    assert (len(prog.labels), len(prog.var_offsets)) == (75, 37)
    digest = hashlib.sha256(
        repr((sorted(prog.labels.items()), sorted(prog.var_offsets.items()))).encode()
    ).hexdigest()
    # Recorded from the unmodified core (HEAD before Task 22).
    assert digest == "763c15a54f38b4e26484d1599e93c999222f35e387dcc491601bf75d4aedb70a"


# ---------------------------------------------------------------- F19 (stdlib-runnable)

def test_fix_f19_out_of_range_immediates_raise() -> None:
    _asm_error(lambda: assemble_source("MOV AL, 300\nHLT\n"), "Line 1: Immediate 300 does not fit in 8 bits")
    _asm_error(lambda: assemble_source("MOV AL, 256\nHLT\n"), "Line 1: Immediate 256 does not fit in 8 bits")
    _asm_error(lambda: assemble_source("NOP\nMOV AL, -129\nHLT\n"), "Line 2: Immediate -129 does not fit in 8 bits")
    _asm_error(lambda: assemble_source("MOV AX, 70000\nHLT\n"), "Line 1: Immediate 70000 does not fit in 16 bits")
    _asm_error(lambda: assemble_source("MOV AX, -32769\nHLT\n"), "does not fit in 16 bits")


def test_fix_f19_in_range_immediates_assemble() -> None:
    for src in (
        "MOV AL,-1", "MOV AL,-128", "MOV AL,255", "MOV AL,'A'", "MOV AL,0FFh",
        "MOV AX,0FFFFh", "MOV AX,-32768", "MOV AX,65535", "MOV AX,300",
    ):
        assemble_source(src + "\nHLT\n")
    cpu, _ = run_asm("MOV AL,-1\nMOV BX,-1\nHLT\n")
    assert cpu.get_reg("AL") == 0xFF
    assert cpu.regs["BX"] == 0xFFFF


def test_fix_f19_equ_named_values_not_checked() -> None:
    prog = assemble_source("K EQU 300\nMOV AL, K\nHLT\n")
    assert prog.equs["K"] == 300


if pytest is not None:

    # ------------------------------------------------------------ F13 - F15

    @pytest.mark.deviation
    @pytest.mark.xfail(strict=True, reason="INT 16h AH=01h must see a waiting key without consuming it")
    def test_deviation_f13_has_key_sees_waiting_key() -> None:
        with mock.patch.object(sys, "stdin", _io.StringIO("x")):
            backend = IOBackend()
            assert backend.has_key() is True
            assert backend.read_char(echo=False) == "x"

    @pytest.mark.deviation
    @pytest.mark.xfail(strict=True, reason="INT 10h AH=06h with AL>0 scrolls the window up by AL lines")
    def test_deviation_f15_scroll_up_called() -> None:
        calls: list[tuple] = []

        class ScrollIO(CaptureIO):
            def scroll_up(self, *args: object) -> None:
                calls.append(args)

        from emu8086_linux import CPU8086

        io = ScrollIO()
        cpu = CPU8086(assemble_source("MOV AH,06h\nMOV AL,3\nINT 10h\nHLT\n"), work_dir=str(ROOT), io=io)
        cpu.run()
        assert len(calls) == 1

    # ------------------------------------------------------------ F18 - F20

    @pytest.mark.deviation
    @pytest.mark.xfail(strict=True, reason="unknown mnemonic or undefined label is rejected at assembly time (F20, if approved)")
    def test_deviation_f20_unexecuted_unknown_mnemonic_and_label() -> None:
        _asm_error(lambda: assemble_source("HLT\nBOGUSOP AX,BX\n"), "Line 2")
        _asm_error(lambda: assemble_source("HLT\nJMP NOWHERE\n"), "Line 2")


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
