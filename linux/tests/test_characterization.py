"""Characterization (pin) tests: record CURRENT behavior of the unmodified core.

Each ``test_pin_fNN_*`` documents one defect from the emulator-core-bug-fixes
spec. A fix commit replaces the matching pin with a ``test_fix_*`` test.
"""

from __future__ import annotations

import io as _io
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from emu8086_linux import AsmError, CPU8086, IOBackend, assemble_source  # noqa: E402
from test_emulator import CaptureIO, run_asm  # noqa: E402


def run_steps(src: str, max_steps: int, keys: list[str] | None = None) -> tuple[CPU8086, CaptureIO]:
    """Run at most ``max_steps`` instructions; never loops forever."""
    io = CaptureIO(keys=keys)
    cpu = CPU8086(assemble_source(src), work_dir=str(ROOT), io=io)
    for _ in range(max_steps):
        if cpu.halted:
            break
        cpu.step()
    return cpu, io


def raises(exc: type[BaseException], fn) -> bool:
    try:
        fn()
    except exc:
        return True
    return False


# ---------------------------------------------------------------- F1 / F2 / F10

def test_pin_f1_loop_not_taken_undefined_label_silent() -> None:
    cpu, _ = run_asm("MOV CX,1\nLOOP NOPE\nHLT\n")
    assert cpu.regs["CX"] == 0 and cpu.halted


# ---------------------------------------------------------------- F4

def test_pin_f4_shr_7f() -> None:
    cpu, _ = run_asm("MOV AL,7Fh\nSHR AL,1\nHLT\n")
    assert (cpu.get_reg("AL"), cpu.cf, cpu.of) == (0x3F, 1, 0)


# ---------------------------------------------------------------- F6

_F6_PRE = "MOV BX,10h\nMOV [BX],8001h\nMOV CL,1\n"


def test_pin_f6_word_ptr_rol_rotates_word() -> None:
    cpu, _ = run_asm(_F6_PRE + "ROL WORD PTR [BX],CL\nMOV AX,[BX]\nHLT\n")
    assert cpu.regs["AX"] == 0x0003


# ---------------------------------------------------------------- F13 / F14 / F16

def test_pin_f13_has_key_always_false() -> None:
    with mock.patch.object(sys, "stdin", _io.StringIO("x")):
        assert IOBackend().has_key() is False


# ---------------------------------------------------------------- F15

def test_pin_f15_scroll_al3_ignored() -> None:
    _, io = run_asm("MOV AH,06h\nMOV AL,3\nINT 10h\nHLT\n")
    assert io.text == ""
    assert io.cleared == 0


# ---------------------------------------------------------------- F18 / F19 / F20

def test_pin_f20_unknown_mnemonic_and_label_unexecuted() -> None:
    cpu, _ = run_asm("HLT\nBOGUSOP AX,BX\nJMP NOWHERE\n")
    assert cpu.halted is True


# ---------------------------------------------------------------- report-only

def test_pin_report_int21_3dh_mode1_truncates_existing_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "data.bin"
        target.write_bytes(b"keep me")
        src = (
            "JMP START\n"
            "FN DB 'data.bin', 0\n"
            "START:\n"
            "LEA DX, FN\n"
            "MOV AX, 3D01h\n"
            "INT 21h\n"
            "HLT\n"
        )
        cpu = CPU8086(assemble_source(src), work_dir=tmp, io=CaptureIO())
        cpu.run()
        assert cpu.cf == 0
        assert target.read_bytes() == b""


# ================================================================ preservation pins
# Task 4.2: behavior that must not move. Observed on the unmodified core.

def _run_error(src: str) -> str:
    try:
        run_asm(src)
    except AsmError as exc:
        return str(exc)
    raise AssertionError("expected AsmError")


def _assemble_error(src: str) -> str:
    try:
        assemble_source(src)
    except AsmError as exc:
        return str(exc)
    raise AssertionError("expected AsmError")


# ---------------------------------------------------------------- DIV / IDIV

def test_keep_div_byte_result() -> None:
    cpu, _ = run_asm("MOV AX,100\nMOV BL,7\nDIV BL\nHLT\n")
    assert (cpu.get_reg("AL"), cpu.get_reg("AH")) == (14, 2)


def test_keep_div_word_result() -> None:
    cpu, _ = run_asm("MOV DX,1\nMOV AX,0\nMOV BX,10h\nDIV BX\nHLT\n")
    assert (cpu.regs["AX"], cpu.regs["DX"]) == (0x1000, 0)


def test_keep_div_error_texts() -> None:
    assert _run_error("MOV BL,0\nDIV BL\nHLT\n") == "Line 2: Divide by zero"
    assert _run_error("MOV AX,1000h\nMOV BL,1\nDIV BL\nHLT\n") == "Line 3: DIV overflow"
    assert _run_error("MOV DX,1\nMOV AX,0\nMOV BX,1\nDIV BX\nHLT\n") == "Line 4: DIV overflow"
    assert _run_error("MOV BL,0\nIDIV BL\nHLT\n") == "Line 2: IDIV by zero"


def test_keep_idiv_in_range_results() -> None:
    cpu, _ = run_asm("MOV AX,-100\nMOV BL,7\nIDIV BL\nHLT\n")
    assert (cpu.get_reg("AL"), cpu.get_reg("AH")) == (0xF2, 0xFE)  # -14 rem -2
    cpu, _ = run_asm("MOV AX,-1000\nCWD\nMOV BX,7\nIDIV BX\nHLT\n")
    assert (cpu.regs["AX"], cpu.regs["DX"]) == (0xFF72, 0xFFFA)  # -142 rem -6


# ---------------------------------------------------------------- CALL/RET, LOOP*, stack, flags

def test_keep_ret_after_matched_call() -> None:
    cpu, _ = run_asm("CALL F\nMOV BX,2\nHLT\nF: MOV AX,1\nRET\n")
    assert (cpu.regs["AX"], cpu.regs["BX"], cpu.regs["SP"]) == (1, 2, 0x0100)


def test_keep_loop_defined_label() -> None:
    cpu, _ = run_asm("MOV CX,3\nXOR AX,AX\nL1: INC AX\nLOOP L1\nHLT\n")
    assert (cpu.regs["AX"], cpu.regs["CX"]) == (3, 0)
    assert (cpu.zf, cpu.sf) == (0, 0)  # LOOP leaves flags from INC AX=3


def test_keep_loope_loopne_defined_label() -> None:
    cpu, _ = run_asm("MOV CX,5\nXOR AX,AX\nL1: INC AX\nCMP AX,2\nLOOPNE L1\nHLT\n")
    assert (cpu.regs["AX"], cpu.regs["CX"], cpu.zf) == (2, 3, 1)
    cpu, _ = run_asm("MOV CX,5\nL1: CMP AX,AX\nLOOPE L1\nHLT\n")
    assert (cpu.regs["CX"], cpu.zf) == (0, 1)
    cpu, _ = run_asm("MOV CX,5\nMOV AX,1\nL1: CMP AX,0\nLOOPZ L1\nHLT\n")
    assert (cpu.regs["CX"], cpu.zf) == (4, 0)
    cpu, _ = run_asm("MOV CX,3\nL1: CMP CX,0\nLOOPNZ L1\nHLT\n")
    assert (cpu.regs["CX"], cpu.zf) == (0, 0)


def test_keep_push_pop_each_register_except_sp() -> None:
    for i, reg in enumerate(["AX", "BX", "CX", "DX", "SI", "DI", "BP"]):
        val = 0x1111 * (i + 1)
        cpu, _ = run_asm(f"MOV {reg},{val}\nPUSH {reg}\nMOV {reg},0\nPOP {reg}\nHLT\n")
        assert cpu.regs[reg] == val, reg
        assert cpu.regs["SP"] == 0x0100, reg


def test_keep_pushf_popf_lahf_sahf() -> None:
    cpu, _ = run_asm("STC\nPUSHF\nCLC\nPOPF\nHLT\n")
    assert cpu.cf == 1 and cpu.regs["SP"] == 0x0100
    cpu, _ = run_asm("STC\nLAHF\nCLC\nSAHF\nHLT\n")
    assert cpu.cf == 1
    cpu, _ = run_asm("MOV AH,0D5h\nSAHF\nMOV AH,0\nLAHF\nHLT\n")
    assert (cpu.cf, cpu.pf, cpu.af, cpu.zf, cpu.sf) == (1, 1, 1, 1, 1)
    # Observed: LAHF leaves reserved bit 1 clear (Intel 8086 reads it as 1, i.e. D7h).
    assert cpu.get_reg("AH") == 0xD5


# ---------------------------------------------------------------- INT 16h / INT 10h / unknown

def test_keep_int16_ah0_al() -> None:
    cpu, _ = run_asm("MOV AH,0\nINT 16h\nHLT\n", keys=["Z"])
    assert cpu.get_reg("AL") == ord("Z")


class _CursorIO(CaptureIO):
    def __init__(self) -> None:
        super().__init__()
        self.cursor: list[tuple[int, int]] = []

    def set_cursor(self, row: int, col: int) -> None:
        self.cursor.append((row, col))


def test_keep_int10_functions() -> None:
    io = _CursorIO()
    cpu = CPU8086(assemble_source(
        "MOV AH,0\nINT 10h\n"
        "MOV AH,2\nMOV DH,5\nMOV DL,7\nINT 10h\n"
        "MOV AH,6\nMOV AL,0\nINT 10h\n"
        "MOV AH,0Eh\nMOV AL,'Q'\nINT 10h\nHLT\n"), work_dir=str(ROOT), io=io)
    cpu.run()
    assert io.cleared == 2
    assert io.cursor == [(5, 7)]
    assert io.text == "Q"


def test_keep_unknown_int_and_ah_are_silent() -> None:
    cpu, io = run_asm("MOV AX,1234h\nINT 33h\nMOV AH,77h\nINT 21h\nINT 10h\nINT 16h\nHLT\n")
    assert cpu.halted and io.text == "" and io.cleared == 0
    assert cpu.regs["AX"] == 0x7734


# ---------------------------------------------------------------- directives / macros / EQU

def test_keep_directives_and_macros_accepted() -> None:
    src = (
        "TITLE demo\nNAME demo\nINCLUDE 'emu8086.inc'\nASSUME CS:CODE, DS:DATA\n"
        "PUBLIC FOO\nEXTRN BAR:NEAR\n"
        ".MODEL SMALL\n.STACK 100h\nORG 100h\n"
        "DEFINE_SCAN_NUM\nDEFINE_PRINT_STRING\n"
        "K EQU 5\n"
        "DSEG SEGMENT\nM DB 'ok$'\nDSEG ENDS\n"
        "CODE SEGMENT\nMAIN PROC\n"
        "PUTC 'A'\nPRINT 'bc'\nPRINTN 'de'\nGOTOXY 3,4\n"
        "MOV AL,K\nHLT\n"
        "MAIN ENDP\nCODE ENDS\nEND MAIN\n"
    )
    cpu, io = run_asm(src)
    assert io.text == "Abcde\r\n"
    assert cpu.get_reg("AL") == 5 and cpu.halted


def test_keep_proc_endp_and_call() -> None:
    cpu, _ = run_asm("CALL P\nHLT\nP PROC\nMOV AX,9\nRET\nP ENDP\n")
    assert cpu.regs["AX"] == 9


def test_keep_equ_literal_forms() -> None:
    cpu, _ = run_asm("A EQU 10\nB EQU 0FFh\nMOV AL,A\nMOV BL,B\nHLT\n")
    assert (cpu.get_reg("AL"), cpu.get_reg("BL")) == (10, 0xFF)


def test_keep_equ_dollar_and_arithmetic_invalid() -> None:
    assert _assemble_error("L EQU $ - M\nHLT\n") == "Line 1: Invalid EQU value '$ - M'"
    assert _assemble_error("N EQU 2+3\nHLT\n") == "Line 1: Invalid EQU value '2+3'"
    assert _assemble_error("N EQU $\nHLT\n") == "Line 1: Invalid EQU value '$'"


# ---------------------------------------------------------------- frozen features

def test_keep_frozen_int21_42h_seek() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = (
            "JMP START\nFN DB 'f.bin',0\nSTART:\n"
            "LEA DX,FN\nMOV AH,3Ch\nINT 21h\nMOV BX,AX\n"
            "MOV AH,40h\nMOV CX,4\nLEA DX,FN\nINT 21h\n"
            "MOV AX,4200h\nMOV CX,0\nMOV DX,2\nINT 21h\n"
            "MOV SI,AX\nMOV DI,DX\nMOV AH,3Eh\nINT 21h\n"
            "HLT\n"
        )
        cpu = CPU8086(assemble_source(src), work_dir=tmp, io=CaptureIO())
        cpu.run()
        assert cpu.cf == 0
        assert (cpu.regs["SI"], cpu.regs["DI"]) == (2, 0)
        assert (Path(tmp) / "f.bin").read_bytes() == b"f.bi"


def test_keep_frozen_int21_42h_bad_handle() -> None:
    cpu, _ = run_asm("MOV BX,99\nMOV AX,4200h\nINT 21h\nHLT\n")
    assert cpu.cf == 1 and cpu.regs["AX"] == 6


def test_keep_frozen_int21_2ah_ranges() -> None:
    cpu, _ = run_asm("MOV AH,2Ah\nINT 21h\nHLT\n")
    assert 1980 <= cpu.regs["CX"] <= 2200
    assert 1 <= cpu.get_reg("DH") <= 12
    assert 1 <= cpu.get_reg("DL") <= 31
    assert 0 <= cpu.get_reg("AL") <= 6


def test_keep_frozen_int21_2ch_ranges() -> None:
    cpu, _ = run_asm("MOV AH,2Ch\nINT 21h\nHLT\n")
    assert 0 <= cpu.get_reg("CH") <= 23
    assert 0 <= cpu.get_reg("CL") <= 59
    assert 0 <= cpu.get_reg("DH") <= 59
    assert 0 <= cpu.get_reg("DL") <= 99


def test_keep_frozen_ports_beep_text() -> None:
    _, io = run_asm(
        "MOV AL,0B6h\nOUT 43h,AL\nMOV AL,0A9h\nOUT 42h,AL\nMOV AL,04h\nOUT 42h,AL\n"
        "IN AL,61h\nOR AL,3\nOUT 61h,AL\nHLT\n"
    )
    assert io.text == "\a[PC SPEAKER: 1000 Hz]\n"  # 1193180 // 04A9h


def test_keep_frozen_port_61h_off_is_silent() -> None:
    _, io = run_asm(
        "MOV AL,0B6h\nOUT 43h,AL\nMOV AL,0A9h\nOUT 42h,AL\nMOV AL,04h\nOUT 42h,AL\n"
        "MOV AL,0\nOUT 61h,AL\nHLT\n"
    )
    assert io.text == ""


# ---------------------------------------------------------------- immediates / strings / sizes

def test_keep_in_range_immediates() -> None:
    cpu, _ = run_asm("MOV AL,'A'\nHLT\n")
    assert cpu.get_reg("AL") == 0x41
    cpu, _ = run_asm("MOV AX,0FFFFh\nHLT\n")
    assert cpu.regs["AX"] == 0xFFFF
    cpu, _ = run_asm("MOV AL,-128\nHLT\n")
    assert cpu.get_reg("AL") == 0x80
    cpu, _ = run_asm("MOV AL,255\nHLT\n")
    assert cpu.get_reg("AL") == 0xFF


def test_keep_latin1_string_db() -> None:
    prog = assemble_source("A DB 'é'\nHLT\n")
    assert bytes(prog.data_bytes[:1]) == b"\xe9"


def test_keep_unsized_mov_and_shl_memory_are_words() -> None:
    cpu, _ = run_asm("MOV BX,10h\nMOV [BX],0FFFFh\nMOV [BX],5\nMOV AX,[BX]\nHLT\n")
    assert cpu.regs["AX"] == 5  # a byte store would leave AH=FFh
    cpu, _ = run_asm("MOV BX,10h\nMOV [BX],0100h\nSHL [BX],1\nMOV AX,[BX]\nHLT\n")
    assert cpu.regs["AX"] == 0x0200  # a byte shift would leave 0100h
    cpu, _ = run_asm("MOV BX,10h\nMOV [BX],8001h\nSHL [BX],1\nMOV AX,[BX]\nHLT\n")
    assert cpu.regs["AX"] == 0x0002 and cpu.cf == 1


def test_keep_shl_preserves_operand_size() -> None:
    cpu, _ = run_asm("MOV AX,0FFFFh\nSHL AL,1\nHLT\n")
    assert cpu.regs["AX"] == 0xFFFE and cpu.cf == 1
    cpu, _ = run_asm("MOV AX,4080h\nSHL AX,1\nHLT\n")
    assert cpu.regs["AX"] == 0x8100 and cpu.cf == 0
    cpu, _ = run_asm("MOV BX,10h\nMOV [BX],0180h\nSHL BYTE PTR [BX],1\nMOV AX,[BX]\nHLT\n")
    assert cpu.regs["AX"] == 0x0100 and cpu.cf == 1
    cpu, _ = run_asm("MOV BX,10h\nMOV [BX],0180h\nSHL WORD PTR [BX],1\nMOV AX,[BX]\nHLT\n")
    assert cpu.regs["AX"] == 0x0300 and cpu.cf == 0


def test_keep_shl_db_dw_variable_size() -> None:
    cpu, _ = run_asm("JMP S\nVB DB 81h\nVW DW 8001h\nS:\nSHL VB,1\nSHL VW,1\n"
                     "MOV AL,VB\nMOV BX,VW\nHLT\n")
    assert (cpu.get_reg("AL"), cpu.regs["BX"]) == (0x02, 0x0002)


# ---------------------------------------------------------------- shift/rotate digest (4.3)
SHIFT_MNEMONICS = ("SHL", "SAL", "SHR", "SAR", "ROL", "ROR", "RCL", "RCR")
BYTE_VALUES = range(256)
# Deterministic word sample: fixed stride 251 over 0..FFFFh plus boundary values.
WORD_SAMPLE = sorted(set(range(0, 0x10000, 251)) | {1, 0x7FFF, 0x8000, 0x8001, 0xFFFE, 0xFFFF})


def shift_digest(mnemonic: str, width: int) -> str:
    """SHA-256 over (result, CF, ZF, SF, PF[, OF]) for each value, count 0..31 and carry-in 0/1.

    ``width`` 8 runs ``OP AL, CL`` over all 256 values; ``width`` 16 runs ``OP AX, CL``
    over WORD_SAMPLE. The program is assembled once; each case resets IP, AX, CX and the
    flags, then calls ``step()``. OF is hashed for every case except SHR with count 1
    (F4 changes exactly that value). AF is never read (undefined after shifts). Counts
    above 31 are not covered, so F5 (count mask) does not affect the digest.
    """
    import hashlib
    reg = "AL" if width == 8 else "AX"
    mask = 0xFF if width == 8 else 0xFFFF
    cpu = CPU8086(assemble_source(f"{mnemonic} {reg}, CL\nHLT\n"), work_dir=str(ROOT), io=CaptureIO())
    values = BYTE_VALUES if width == 8 else WORD_SAMPLE
    skip_of_count = 1 if mnemonic == "SHR" else -1
    h = hashlib.sha256()
    for value in values:
        for count in range(32):
            for cin in (0, 1):
                cpu.ip = 0
                cpu.halted = False
                cpu.regs["AX"] = value
                cpu.regs["CX"] = count
                cpu.cf, cpu.zf, cpu.sf, cpu.of, cpu.pf, cpu.af = cin, 0, 0, 0, 0, 0
                cpu.step()
                rec = f"{cpu.regs['AX'] & mask},{cpu.cf},{cpu.zf},{cpu.sf},{cpu.pf}"
                if count != skip_of_count:
                    rec += f",{cpu.of}"
                h.update(rec.encode() + b";")
    return h.hexdigest()


# Recorded once on the unmodified core. Never regenerate these from the code under test.
SHIFT_DIGEST_EXPECTED: dict[tuple[str, int], str] = {
    ("SHL", 8): "c4016dd5bd626faeb86ae7d674559eacb0699d383c6de6627221aeaeb7f99108",
    ("SHL", 16): "d6024396c9ae84c3b15c3d1e460b3c757eb3e282672b391f516fe8586218e32e",
    ("SAL", 8): "c4016dd5bd626faeb86ae7d674559eacb0699d383c6de6627221aeaeb7f99108",
    ("SAL", 16): "d6024396c9ae84c3b15c3d1e460b3c757eb3e282672b391f516fe8586218e32e",
    ("SHR", 8): "d9ca495d59f0c81d03b7a4a29653f91d101724fd980810cbd1bcfae4bc7c8143",
    ("SHR", 16): "a28e74862bbd106477ba0a9eea30ea203187210030dea92e2f07603b3bb84e9b",
    ("SAR", 8): "bdf3487a073ea6911b7fdaccdba74f40c4db619767a0d686bf5c8dcab6e42476",
    ("SAR", 16): "1f4c12d297aa558eb2752833a98f8476c889ab565f471d7d3354a228c5ea54a2",
    ("ROL", 8): "449698bc390b2e0f625277f591f26ccb7e02b661f7c52bef7198fd49c7ed05be",
    ("ROL", 16): "71720a998e57687198707b8972723e285ae1281c75c067de84ae4da80b6d1886",
    ("ROR", 8): "8af71e044a955be88ec0ace98cef7103711799042678d77b85419a562af5be49",
    ("ROR", 16): "8663ae8718eb868999c89ac8554f923350e7bf7ef960eb03438260866c0264eb",
    ("RCL", 8): "229549ee78faf25b54a88fbf88687c1d0d95e733f9f6e9efcebcbdcfb0f74343",
    ("RCL", 16): "08f7dacfa620e5f92103df6274c726ee3ca2fae01e50683a9339129360cf7fcf",
    ("RCR", 8): "82dd603d7aa4467786f68304ffa81dfcfd4485c5e88ea01ddb757d73b2a2ab5a",
    ("RCR", 16): "f044522643663d6dd2dedc11c2d06cdbeed18ca330dcac3140300d9d4a762232",
}


def test_shift_rotate_digest() -> None:
    for mnemonic in SHIFT_MNEMONICS:
        for width in (8, 16):
            actual = shift_digest(mnemonic, width)
            assert actual == SHIFT_DIGEST_EXPECTED[(mnemonic, width)], (mnemonic, width, actual)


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
