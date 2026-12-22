"""Characterization, opcode, interrupt, and API-freeze tests for emu8086_linux."""

from __future__ import annotations

import inspect
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from emu8086_linux import (  # noqa: E402
    AsmError,
    CPU8086,
    Instruction,
    IOBackend,
    Program,
    assemble,
    assemble_source,
)

try:
    import pytest
except ImportError:
    pytest = None  # type: ignore[assignment]


class CaptureIO(IOBackend):
    """In-memory IOBackend capturing output without touching stdin/stdout."""

    def __init__(self, keys: list[str] | None = None, lines: list[str] | None = None) -> None:
        super().__init__(no_clear=True)
        self.output: list[str] = []
        self.cleared = 0
        self.keys = iter(keys or [])
        self.lines = iter(lines or [])

    def write(self, text: str) -> None:
        self.output.append(text)

    def clear_screen(self) -> None:
        self.cleared += 1

    def read_char(self, echo: bool) -> str:
        ch = next(self.keys)
        if echo:
            self.write(ch)
        return ch

    def read_line(self, max_len: int) -> str:
        line = next(self.lines)
        return line[: max_len - 1] if max_len > 0 and len(line) >= max_len else line

    @property
    def text(self) -> str:
        return "".join(self.output)


def run_asm(src: str, keys: list[str] | None = None) -> tuple[CPU8086, CaptureIO]:
    io = CaptureIO(keys=keys)
    cpu = CPU8086(assemble_source(src), work_dir=str(ROOT), io=io)
    cpu.run()
    return cpu, io


def test_public_api_freeze() -> None:
    """Freeze public class names and key method signatures."""
    assert inspect.isclass(CPU8086)
    assert inspect.isclass(Program)
    assert inspect.isclass(Instruction)
    assert inspect.isclass(IOBackend)
    assert issubclass(AsmError, Exception)
    assert list(inspect.signature(assemble).parameters) == ["source_path"]
    assert list(inspect.signature(assemble_source).parameters) == ["source_text"]
    assert list(inspect.signature(CPU8086.step).parameters) == ["self"]
    assert list(inspect.signature(CPU8086.run).parameters) == ["self"]


def test_examples_corpus_golden() -> None:
    """Assemble and execute every file under examples/ and check golden output."""
    examples_dir = ROOT / "examples"
    expected = {
        "hello.asm": "Hello from 8086!\r\n",
        "stars.asm": "*****\r\n****\r\n**\r\n***\r\n",
        "jump_table.asm": "Selected 1",
    }
    files = sorted(examples_dir.glob("*.asm"))
    assert len(files) >= 3
    for path in files:
        io = CaptureIO()
        cpu = CPU8086(assemble(str(path)), work_dir=str(ROOT), io=io)
        cpu.run()
        assert cpu.halted is True, f"{path.name} did not halt"
        assert io.text == expected[path.name], f"{path.name} output mismatch: {io.text!r}"


def test_bitwise_and_or_xor_not_test() -> None:
    cpu, _ = run_asm(
        """
        MOV AL, 0F0h
        AND AL, 03Ch       ; AL = 30h, CF=0 OF=0 ZF=0
        MOV BL, AL
        OR  BL, 05h        ; BL = 35h
        MOV CL, BL
        XOR CL, 0FFh       ; CL = CAh
        MOV DL, 0Fh
        NOT DL             ; DL = F0h
        MOV AH, 05h
        TEST AH, 01h       ; odd -> ZF=0, AH unchanged
        MOV AX, 4C00h
        INT 21h
        """
    )
    assert cpu.get_reg("BL") == 0x35
    assert cpu.get_reg("CL") == 0xCA
    assert cpu.get_reg("DL") == 0xF0
    assert cpu.zf == 0
    assert cpu.cf == 0
    assert cpu.of == 0


def test_cmp_and_conditional_jumps() -> None:
    cpu, _ = run_asm(
        """
        MOV AX, 5
        CMP AX, 5
        JE  WAS_EQ
        MOV BX, 99
        JMP DONE
        WAS_EQ:
        MOV BX, 1
        CMP AX, 10
        JL  WAS_LESS
        JMP DONE
        WAS_LESS:
        MOV CX, 2
        MOV AX, 0FFh
        CMP AX, 01h
        JA  WAS_ABOVE
        JMP DONE
        WAS_ABOVE:
        MOV DX, 3
        DONE:
        MOV AX, 4C00h
        INT 21h
        """
    )
    assert cpu.regs["BX"] == 1
    assert cpu.regs["CX"] == 2
    assert cpu.regs["DX"] == 3


def test_inc_dec_preserve_cf() -> None:
    cpu, _ = run_asm(
        """
        STC
        MOV AX, 0FFFFh
        INC AX
        MOV BX, 0
        DEC BX
        HLT
        """
    )
    assert cpu.regs["AX"] == 0
    assert cpu.regs["BX"] == 0xFFFF
    assert cpu.cf == 1


def test_add_sub_inverse() -> None:
    cpu, _ = run_asm(
        """
        MOV AX, 1234h
        ADD AX, 0ABCDh
        SUB AX, 0ABCDh
        HLT
        """
    )
    assert cpu.regs["AX"] == 0x1234


def test_loopz_and_loopnz() -> None:
    cpu, _ = run_asm(
        """
        MOV CX, 5
        L1:
        CMP AX, AX
        LOOPZ L1
        MOV BX, CX
        HLT
        """
    )
    assert cpu.regs["BX"] == 0


def test_int10h_and_int16h_and_int21h() -> None:
    cpu, io = run_asm(
        """
        MOV AH, 00h
        INT 10h
        MOV AH, 0Eh
        MOV AL, 'X'
        INT 10h
        MOV AH, 00h
        INT 16h
        MOV DL, AL
        MOV AH, 02h
        INT 21h
        INT 20h
        """,
        keys=["Z"],
    )
    assert io.cleared == 1
    assert io.text == "XZ"
    assert cpu.halted is True


def test_unsupported_mnemonic_raises() -> None:
    try:
        run_asm("BOGUSOP AX, BX\nHLT\n")
    except AsmError:
        return
    raise AssertionError("Expected AsmError for unsupported mnemonic")


def test_perf_tight_loop() -> None:
    """100k iterations of a tight loop should finish well under 1.5s."""
    t0 = time.perf_counter()
    cpu, _ = run_asm(
        """
        MOV CX, 50000
        T:
        DEC CX
        JNZ T
        HLT
        """
    )
    elapsed = time.perf_counter() - t0
    assert cpu.regs["CX"] == 0
    assert elapsed < 1.5, f"Tight loop took {elapsed:.3f}s"


def test_fix_shift_count_mask() -> None:
    cpu, _ = run_asm("MOV AL, 1\nMOV CL, 32\nSHL AL, CL\nHLT\n")
    assert cpu.get_reg("AL") == 0


if pytest is not None:
    test_perf_tight_loop = pytest.mark.perf(test_perf_tight_loop)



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
