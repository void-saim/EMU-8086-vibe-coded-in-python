#!/usr/bin/env python3
"""
emu8086_linux.py - Native Linux 8086 Assembler, CPU/DOS Emulator & Debugger
Supports MASM/emu8086 .MODEL SMALL/TINY, ORG 100h, .DATA/.CODE, full 8086
instruction set (including REP/string ops, IMUL/IDIV, CBW/CWD, PUSHF/POPF),
BIOS INT 10h/16h, DOS INT 21h (console + file I/O), PC speaker ports,
and both CLI (--debug) and GUI (IOBackend) execution.
"""

import argparse
import datetime
import os
import re
import sys

if sys.platform == "win32":
    import msvcrt
else:
    import termios
    import tty


# ---------------------------------------------------------------------------
# Helpers for parsing numbers & splitting operands
# ---------------------------------------------------------------------------

def strip_comment(line: str) -> str:
    in_sq = False
    in_dq = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif ch == ";" and not in_sq and not in_dq:
            return line[:i]
    return line


def split_top_level(text: str, sep: str = ",") -> list[str]:
    parts = []
    cur = []
    in_sq = False
    in_dq = False
    depth = 0
    for ch in text:
        if ch == "'" and not in_dq:
            in_sq = not in_sq
            cur.append(ch)
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
            cur.append(ch)
        elif not in_sq and not in_dq:
            if ch in "([":
                depth += 1
                cur.append(ch)
            elif ch in ")]":
                depth = max(0, depth - 1)
                cur.append(ch)
            elif ch == sep and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail or parts:
        parts.append(tail)
    return parts


def parse_int_literal(tok: str) -> int | None:
    t = tok.strip()
    if not t:
        return None
    if len(t) >= 2 and ((t[0] == "'" and t[-1] == "'") or (t[0] == '"' and t[-1] == '"')):
        inner = t[1:-1]
        if len(inner) == 1:
            return ord(inner)
        if len(inner) == 2:
            return (ord(inner[0]) << 8) | ord(inner[1])
        return None
    u = t.upper()
    if u.endswith("H") and re.fullmatch(r"-?[0-9][0-9A-F]*H", u):
        neg = u.startswith("-")
        v = int(u[1:-1] if neg else u[:-1], 16)
        return (-v) & 0xFFFF if neg else v
    if u.startswith("0X") and re.fullmatch(r"0X[0-9A-F]+", u):
        return int(u[2:], 16)
    if u.endswith("B") and re.fullmatch(r"[01]+B", u):
        return int(u[:-1], 2)
    if re.fullmatch(r"-?[0-9]+", u):
        return int(u, 10) & 0xFFFF
    return None


# ---------------------------------------------------------------------------
# Assembler (.DATA, .CODE, ORG, emu8086 macros)
# ---------------------------------------------------------------------------

class AsmError(Exception):
    pass


def _encode_text(s: str, line_no: int) -> bytes:
    for ch in s:
        if ord(ch) > 0xFF:
            raise AsmError(
                f"Line {line_no}: Cannot encode character {ch!r} (U+{ord(ch):04X}) as a single byte"
            )
    return s.encode("latin-1")


class Instruction:
    def __init__(self, mnemonic: str, op1: str | None, op2: str | None,
                 line_no: int, raw: str, rep_prefix: str | None = None):
        self.mnemonic = mnemonic.upper()
        self.op1 = op1
        self.op2 = op2
        self.line_no = line_no
        self.raw = raw
        self.rep_prefix = rep_prefix


class Program:
    def __init__(self):
        self.data_bytes = bytearray()
        self.var_offsets: dict[str, int] = {}
        self.var_sizes: dict[str, int] = {}
        self.equs: dict[str, int] = {}
        self.labels: dict[str, int] = {}
        self.data_fixups: list[tuple[int, str]] = []
        self.instructions: list[Instruction] = []
        self.entry_ip: int = 0
        self.data_seg: int = 0x2000
        self.code_seg: int = 0x1000
        self.stack_size: int = 0x0100
        self.is_tiny: bool = False


def expand_data_items(expr: str, elem_size: int, equs: dict[str, int],
                      fixups: list[tuple[int, str]] | None = None, base_off: int = 0,
                      line_no: int = 0) -> bytes:
    out = bytearray()
    for item in split_top_level(expr):
        if not item:
            continue
        m = re.match(r"^\s*(.+?)\s+DUP\s*\((.*)\)\s*$", item, re.IGNORECASE)
        if m:
            cnt_tok = m.group(1).strip()
            cnt = equs.get(cnt_tok.upper(), parse_int_literal(cnt_tok))
            if cnt is None:
                raise AsmError(f"Invalid DUP count: {cnt_tok}")
            inner = expand_data_items(m.group(2).strip(), elem_size, equs, fixups, base_off + len(out),
                                     line_no=line_no)
            out.extend(inner * cnt)
            continue

        if item.strip() == "?":
            out.extend(b"\x00" * elem_size)
            continue

        if (item.startswith("'") and item.endswith("'")) or (item.startswith('"') and item.endswith('"')):
            s = item[1:-1]
            b = _encode_text(s, line_no)
            if elem_size == 1:
                out.extend(b)
            else:
                val = int.from_bytes(b[:2].ljust(2, b"\x00"), "little")
                out.extend(val.to_bytes(2, "little"))
            continue

        val = equs.get(item.upper(), parse_int_literal(item))
        if val is None:
            if elem_size == 2 and fixups is not None and re.fullmatch(r"[A-Za-z_@?$][A-Za-z0-9_@?$]*", item.strip()):
                fixups.append((base_off + len(out), item.strip().upper()))
                out.extend(b"\x00\x00")
                continue
            raise AsmError(f"Invalid data item: {item}")
        if elem_size == 1:
            out.append(val & 0xFF)
        else:
            out.extend((val & 0xFFFF).to_bytes(2, "little"))
    return bytes(out)


_IMM_CHECKED = frozenset(("MOV", "ADD", "ADC", "SUB", "SBB", "CMP", "AND", "OR", "XOR", "TEST"))


def _signed_literal(tok: str) -> int | None:
    """Parse a literal keeping its sign (parse_int_literal folds negatives to 16 bits)."""
    t = tok.strip()
    neg = t.startswith("-")
    mag = t[1:].strip() if neg else t
    if not mag or mag[0] in "-+":
        return None
    if re.fullmatch(r"[0-9]+", mag):
        v = int(mag, 10)
    else:
        v = parse_int_literal(mag)
        if v is None:
            return None
    return -v if neg else v


def _static_operand_size(op: str | None, var_sizes: dict[str, int]) -> int:
    """Static mirror of CPU8086.infer_op_size; unknown size defaults to 2."""
    if not op:
        return 2
    u = op.strip().upper()
    if u.startswith("BYTE PTR "):
        return 1
    if u.startswith("WORD PTR "):
        return 2
    if u in REG8_LOW or u in REG8_HIGH:
        return 1
    if u in REG16 or u in SEG_REGS:
        return 2
    if u in var_sizes and "[" not in u:
        return var_sizes[u]
    m = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s*\[", u)
    if m and m.group(1) in var_sizes:
        return var_sizes[m.group(1)]
    return 2


def _define_symbol(table: dict[str, int], name: str, value: int, line_no: int) -> None:
    if name in table:
        raise AsmError(f"Line {line_no}: Duplicate symbol '{name}'")
    table[name] = value


def assemble_source(source_text: str) -> Program:
    raw_lines = source_text.splitlines()
    prog = Program()
    section = "CODE"  # Default to CODE for COM-style ORG 100h programs without .CODE
    explicit_section = False
    entry_label = None
    auto_id = 0

    def emit_synthetic(mnemonic: str, op1: str | None = None, op2: str | None = None,
                       line_no: int = 0, raw: str = "") -> None:
        prog.instructions.append(Instruction(mnemonic, op1, op2, line_no, raw))

    for line_no, raw_line in enumerate(raw_lines, start=1):
        clean = strip_comment(raw_line).strip()
        if not clean:
            continue

        upper = clean.upper()

        # Directives
        if upper.startswith(".MODEL") or upper.startswith("MODEL "):
            if "TINY" in upper:
                prog.is_tiny = True
            continue
        if (
            upper.startswith("TITLE ")
            or upper.startswith("NAME ")
            or upper.startswith("INCLUDE ")
            or upper.startswith("ASSUME ")
            or upper.startswith("PUBLIC ")
            or upper.startswith("EXTRN ")
        ):
            continue
        if upper.startswith("ORG "):
            continue
        if upper.startswith(".STACK") or upper.startswith("STACK "):
            parts = clean.split()
            if len(parts) >= 2:
                sz = parse_int_literal(parts[1])
                if sz is not None:
                    prog.stack_size = sz
            continue
        if upper == ".DATA":
            section = "DATA"
            explicit_section = True
            continue
        if upper == ".CODE":
            section = "CODE"
            explicit_section = True
            continue

        seg_m = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s+SEGMENT\b", clean, re.IGNORECASE)
        if seg_m:
            sname = seg_m.group(1).upper()
            if "STACK" in sname or "STACK" in upper:
                section = "STACK"
            elif "CODE" in sname or sname == "CS":
                section = "CODE"
            else:
                section = "DATA"
            explicit_section = True
            continue
        if re.match(r"^[A-Za-z_@?$][A-Za-z0-9_@?$]*\s+ENDS\b", clean, re.IGNORECASE):
            continue
        if section == "STACK":
            continue
        if upper == "END" or upper.startswith("END "):
            parts = clean.split()
            if len(parts) >= 2 and parts[0].upper() == "END":
                entry_label = parts[1].upper()
            break

        # emu8086.inc convenience directives
        if upper.startswith("DEFINE_"):
            continue

        # EQU anywhere
        equ_m = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s+EQU\s+(.+)$", clean, re.IGNORECASE)
        if equ_m:
            val = parse_int_literal(equ_m.group(2).strip())
            if val is None:
                raise AsmError(f"Line {line_no}: Invalid EQU value '{equ_m.group(2)}'")
            prog.equs[equ_m.group(1).upper()] = val
            continue

        # Inline DB/DW in COM-style programs (when no .DATA was used, or in DATA)
        cont_m = re.match(r"^(DB|DW)\s+(.+)$", clean, re.IGNORECASE)
        decl_m = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s+(DB|DW)\s+(.+)$", clean, re.IGNORECASE)

        if section == "DATA" or (not explicit_section and (cont_m or decl_m)):
            if cont_m:
                sz = 1 if cont_m.group(1).upper() == "DB" else 2
                prog.data_bytes.extend(
                    expand_data_items(cont_m.group(2), sz, prog.equs, prog.data_fixups, len(prog.data_bytes),
                                      line_no=line_no)
                )
                continue
            if decl_m:
                name = decl_m.group(1).upper()
                sz = 1 if decl_m.group(2).upper() == "DB" else 2
                _define_symbol(prog.var_offsets, name, len(prog.data_bytes), line_no)
                prog.var_sizes[name] = sz
                prog.data_bytes.extend(
                    expand_data_items(decl_m.group(3), sz, prog.equs, prog.data_fixups, len(prog.data_bytes),
                                      line_no=line_no)
                )
                continue
            raise AsmError(f"Line {line_no}: Unrecognized .DATA line: {clean}")

        # CODE section
        proc_m = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s+PROC\b", clean, re.IGNORECASE)
        if proc_m:
            _define_symbol(prog.labels, proc_m.group(1).upper(), len(prog.instructions), line_no)
            continue
        if re.match(r"^[A-Za-z_@?$][A-Za-z0-9_@?$]*\s+ENDP\b", clean, re.IGNORECASE):
            continue

        # Labels (possibly with instruction on same line)
        while True:
            lbl_m = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s*:(.*)$", clean)
            if lbl_m:
                _define_symbol(prog.labels, lbl_m.group(1).upper(), len(prog.instructions), line_no)
                clean = lbl_m.group(2).strip()
                if not clean:
                    break
            else:
                break
        if not clean:
            continue

        # emu8086.inc inline macros: PUTC, PRINT, PRINTN, GOTOXY
        macro_parts = clean.split(None, 1)
        m_kw = macro_parts[0].upper()
        if m_kw == "PUTC" and len(macro_parts) == 2:
            arg = macro_parts[1].strip()
            emit_synthetic("PUSH", "AX", None, line_no, raw_line)
            emit_synthetic("PUSH", "DX", None, line_no, raw_line)
            emit_synthetic("MOV", "DL", arg, line_no, raw_line)
            emit_synthetic("MOV", "AH", "02h", line_no, raw_line)
            emit_synthetic("INT", "21h", None, line_no, raw_line)
            emit_synthetic("POP", "DX", None, line_no, raw_line)
            emit_synthetic("POP", "AX", None, line_no, raw_line)
            continue
        if m_kw in ("PRINT", "PRINTN") and len(macro_parts) == 2:
            arg = macro_parts[1].strip()
            if (arg.startswith("'") and arg.endswith("'")) or (arg.startswith('"') and arg.endswith('"')):
                auto_id += 1
                lbl = f"__AUTO_STR_{auto_id}"
                prog.var_offsets[lbl] = len(prog.data_bytes)
                prog.var_sizes[lbl] = 1
                s = _encode_text(arg[1:-1], line_no)
                prog.data_bytes.extend(s)
                if m_kw == "PRINTN":
                    prog.data_bytes.extend(b"\r\n")
                prog.data_bytes.extend(b"$")
                emit_synthetic("PUSH", "AX", None, line_no, raw_line)
                emit_synthetic("PUSH", "DX", None, line_no, raw_line)
                emit_synthetic("LEA", "DX", lbl, line_no, raw_line)
                emit_synthetic("MOV", "AH", "09h", line_no, raw_line)
                emit_synthetic("INT", "21h", None, line_no, raw_line)
                emit_synthetic("POP", "DX", None, line_no, raw_line)
                emit_synthetic("POP", "AX", None, line_no, raw_line)
                continue
        if m_kw == "GOTOXY" and len(macro_parts) == 2:
            xy = split_top_level(macro_parts[1])
            if len(xy) == 2:
                emit_synthetic("PUSH", "AX", None, line_no, raw_line)
                emit_synthetic("PUSH", "BX", None, line_no, raw_line)
                emit_synthetic("PUSH", "DX", None, line_no, raw_line)
                emit_synthetic("MOV", "DL", xy[0], line_no, raw_line)
                emit_synthetic("MOV", "DH", xy[1], line_no, raw_line)
                emit_synthetic("MOV", "BH", "00h", line_no, raw_line)
                emit_synthetic("MOV", "AH", "02h", line_no, raw_line)
                emit_synthetic("INT", "10h", None, line_no, raw_line)
                emit_synthetic("POP", "DX", None, line_no, raw_line)
                emit_synthetic("POP", "BX", None, line_no, raw_line)
                emit_synthetic("POP", "AX", None, line_no, raw_line)
                continue

        # Handle REP / REPE / REPZ / REPNE / REPNZ prefix
        rep_prefix = None
        parts = clean.split(None, 1)
        if parts[0].upper() in ("REP", "REPE", "REPZ", "REPNE", "REPNZ") and len(parts) > 1:
            rep_prefix = parts[0].upper()
            clean = parts[1].strip()
            parts = clean.split(None, 1)

        mnemonic = parts[0].upper()
        ops = split_top_level(parts[1]) if len(parts) > 1 else []
        op1 = ops[0] if len(ops) >= 1 and ops[0] != "" else None
        op2 = ops[1] if len(ops) >= 2 and ops[1] != "" else None
        if len(ops) > 2:
            raise AsmError(f"Line {line_no}: Too many operands: {clean}")
        prog.instructions.append(Instruction(mnemonic, op1, op2, line_no, raw_line.rstrip(), rep_prefix))

    for off, lbl in prog.data_fixups:
        if lbl not in prog.labels:
            raise AsmError(f"Undefined label '{lbl}' in data table")
        prog.data_bytes[off:off + 2] = (prog.labels[lbl] & 0xFFFF).to_bytes(2, "little")

    for ins in prog.instructions:
        if ins.mnemonic not in _IMM_CHECKED or ins.op1 is None or ins.op2 is None:
            continue
        val = _signed_literal(ins.op2)
        if val is None:
            continue
        size = _static_operand_size(ins.op1, prog.var_sizes)
        lo, hi = (-128, 255) if size == 1 else (-32768, 65535)
        if not lo <= val <= hi:
            raise AsmError(
                f"Line {ins.line_no}: Immediate {val} does not fit in {size * 8} bits"
            )

    if entry_label and entry_label in prog.labels:
        prog.entry_ip = prog.labels[entry_label]
    elif "MAIN" in prog.labels:
        prog.entry_ip = prog.labels["MAIN"]
    else:
        prog.entry_ip = 0

    return prog


def assemble(source_path: str) -> Program:
    with open(source_path, "r", encoding="utf-8", errors="replace") as f:
        return assemble_source(f.read())


# US-layout keyboard scan codes for INT 16h AH=00h (shifted symbols share the
# code of the unshifted key).
def _build_scan_codes() -> dict:
    table = {"\x1b": 0x01, "\x08": 0x0E, "\x7f": 0x0E, "\t": 0x0F,
             "\r": 0x1C, "\n": 0x1C, "\\": 0x2B, "|": 0x2B, " ": 0x39}
    rows = (
        (0x02, "1234567890-=", "!@#$%^&*()_+"),
        (0x10, "qwertyuiop[]", "QWERTYUIOP{}"),
        (0x1E, "asdfghjkl;'`", 'ASDFGHJKL:"~'),
        (0x2C, "zxcvbnm,./", "ZXCVBNM<>?"),
    )
    for base, plain, shifted in rows:
        for i, (a, b) in enumerate(zip(plain, shifted)):
            table[a] = table[b] = base + i
    return table


_SCAN_CODES = _build_scan_codes()


# ---------------------------------------------------------------------------
# I/O Backend (CLI default + GUI overrideable)
# ---------------------------------------------------------------------------

class IOBackend:
    """Default CLI terminal I/O backend."""
    def __init__(self, no_clear: bool = False):
        self.no_clear = no_clear
        self.is_tty = sys.stdin.isatty()

    def write(self, text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()

    def clear_screen(self) -> None:
        if not self.no_clear:
            sys.stdout.write("\x1b[2J\x1b[H")
            sys.stdout.flush()

    def set_cursor(self, row: int, col: int) -> None:
        if not self.no_clear:
            sys.stdout.write(f"\x1b[{row + 1};{col + 1}H")
            sys.stdout.flush()

    def read_char(self, echo: bool) -> str:
        if not self.is_tty:
            ch = sys.stdin.read(1)
            if not ch:
                raise EOFError("End of input stream")
            if echo:
                self.write(ch)
            return "\r" if ch == "\n" else ch
        if sys.platform == "win32":
            ch = msvcrt.getwch()
        else:
            fd = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            try:
                tty.setcbreak(fd)
                ch = sys.stdin.read(1)
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
        if ch == "\n":
            ch = "\r"
        if echo:
            self.write(ch)
        return ch

    def has_key(self) -> bool:
        return False

    def read_line(self, max_len: int) -> str:
        line = sys.stdin.readline()
        if line == "":
            raise EOFError("End of input stream")
        line = line.rstrip("\r\n")
        if max_len > 0 and len(line) >= max_len:
            line = line[:max_len - 1]
        return line

    def beep(self, freq_hz: int) -> None:
        self.write(f"\a[PC SPEAKER: {freq_hz} Hz]\n")


# ---------------------------------------------------------------------------
# 8086 CPU + DOS/BIOS Emulator
# ---------------------------------------------------------------------------

REG16 = ("AX", "BX", "CX", "DX", "SI", "DI", "BP", "SP")
SEG_REGS = ("CS", "DS", "ES", "SS")
REG8_LOW = {"AL": "AX", "BL": "BX", "CL": "CX", "DL": "DX"}
REG8_HIGH = {"AH": "AX", "BH": "BX", "CH": "CX", "DH": "DX"}

_MIN_OPERANDS: dict[str, int] = {
    **dict.fromkeys(("MOV", "ADD", "ADC", "SUB", "SBB", "CMP", "AND", "OR", "XOR", "TEST",
                     "XCHG", "LEA", "SHL", "SAL", "SHR", "SAR", "ROL", "ROR", "RCL", "RCR",
                     "IN", "OUT"), 2),
    **dict.fromkeys(("INC", "DEC", "NEG", "NOT", "MUL", "IMUL", "DIV", "IDIV",
                     "PUSH", "POP", "CALL", "JMP", "INT"), 1),
}

_SHIFT_ROT: frozenset[str] = frozenset({"SHL", "SAL", "SHR", "SAR", "ROL", "ROR", "RCL", "RCR"})


def parity_even(byte_val: int) -> int:
    return 1 if (bin(byte_val & 0xFF).count("1") % 2 == 0) else 0


class CPU8086:
    def __init__(self, prog: Program, work_dir: str, debug: bool = False,
                 no_clear: bool = False, io: IOBackend | None = None):
        self.prog = prog
        self.work_dir = work_dir
        self.debug = debug
        self.io = io if io is not None else IOBackend(no_clear=no_clear)

        # 1 MB RAM
        self.mem = bytearray(0x100000)
        data_phys = prog.data_seg << 4
        self.mem[data_phys:data_phys + len(prog.data_bytes)] = prog.data_bytes

        # Registers
        self.regs = {r: 0 for r in REG16}
        self.regs["SP"] = prog.stack_size
        self.segs = {
            "CS": prog.code_seg,
            "DS": prog.data_seg,
            "ES": prog.data_seg,
            "SS": 0x3000,
        }
        self.ip = prog.entry_ip

        # Flags
        self.cf = 0
        self.zf = 0
        self.sf = 0
        self.of = 0
        self.pf = 0
        self.af = 0
        self.df = 0

        self.halted = False
        self.exit_code = 0

        # DOS file handles
        self.files: dict[int, object] = {}
        self.next_handle = 5

        # PC Speaker ports
        self.pit_mode = 0
        self.pit_divisor = 0
        self.pit_lsb_next = True
        self.port61 = 0x00

        # CLI Debugger state
        self.step_over_sp: int | None = None
        self.step_over_ip: int | None = None

    # --- Register access ---
    def get_reg(self, name: str) -> int:
        u = name.upper()
        if u in self.regs:
            return self.regs[u] & 0xFFFF
        if u in self.segs:
            return self.segs[u] & 0xFFFF
        if u in REG8_LOW:
            return self.regs[REG8_LOW[u]] & 0xFF
        if u in REG8_HIGH:
            return (self.regs[REG8_HIGH[u]] >> 8) & 0xFF
        raise AsmError(f"Unknown register: {name}")

    def set_reg(self, name: str, val: int) -> None:
        u = name.upper()
        if u in self.regs:
            self.regs[u] = val & 0xFFFF
        elif u in self.segs:
            self.segs[u] = val & 0xFFFF
        elif u in REG8_LOW:
            r = REG8_LOW[u]
            self.regs[r] = (self.regs[r] & 0xFF00) | (val & 0xFF)
        elif u in REG8_HIGH:
            r = REG8_HIGH[u]
            self.regs[r] = (self.regs[r] & 0x00FF) | ((val & 0xFF) << 8)
        else:
            raise AsmError(f"Unknown register: {name}")

    def pack_flags(self) -> int:
        return (
            (self.cf & 1)
            | ((self.pf & 1) << 2)
            | ((self.af & 1) << 4)
            | ((self.zf & 1) << 6)
            | ((self.sf & 1) << 7)
            | ((self.df & 1) << 10)
            | ((self.of & 1) << 11)
        )

    def unpack_flags(self, val: int) -> None:
        self.cf = val & 1
        self.pf = (val >> 2) & 1
        self.af = (val >> 4) & 1
        self.zf = (val >> 6) & 1
        self.sf = (val >> 7) & 1
        self.df = (val >> 10) & 1
        self.of = (val >> 11) & 1

    # --- Memory access ---
    def phys(self, seg: int, off: int) -> int:
        return ((seg << 4) + (off & 0xFFFF)) & 0xFFFFF

    def read_u8(self, seg: int, off: int) -> int:
        return self.mem[self.phys(seg, off)]

    def write_u8(self, seg: int, off: int, val: int) -> None:
        self.mem[self.phys(seg, off)] = val & 0xFF

    def read_u16(self, seg: int, off: int) -> int:
        p = self.phys(seg, off)
        return self.mem[p] | (self.mem[(p + 1) & 0xFFFFF] << 8)

    def write_u16(self, seg: int, off: int, val: int) -> None:
        p = self.phys(seg, off)
        self.mem[p] = val & 0xFF
        self.mem[(p + 1) & 0xFFFFF] = (val >> 8) & 0xFF

    def push16(self, val: int) -> None:
        self.regs["SP"] = (self.regs["SP"] - 2) & 0xFFFF
        self.write_u16(self.segs["SS"], self.regs["SP"], val)

    def pop16(self) -> int:
        val = self.read_u16(self.segs["SS"], self.regs["SP"])
        self.regs["SP"] = (self.regs["SP"] + 2) & 0xFFFF
        return val

    # --- Operand parsing & resolution ---
    def infer_op_size(self, op: str | None) -> int | None:
        if not op:
            return None
        u = op.strip().upper()
        if u.startswith("BYTE PTR "):
            return 1
        if u.startswith("WORD PTR "):
            return 2
        if u in REG8_LOW or u in REG8_HIGH:
            return 1
        if u in self.regs or u in self.segs:
            return 2
        if u in self.prog.var_sizes and "[" not in u:
            return self.prog.var_sizes[u]
        m = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s*\[", u)
        if m and m.group(1) in self.prog.var_sizes:
            return self.prog.var_sizes[m.group(1)]
        return None

    def resolve_mem(self, expr: str) -> tuple[int, int]:
        s = expr.strip()
        u = s.upper()
        if u.startswith("BYTE PTR "):
            s = s[9:].strip()
            u = s.upper()
        elif u.startswith("WORD PTR "):
            s = s[9:].strip()
            u = s.upper()

        seg_override = None
        seg_m = re.match(r"^(CS|DS|ES|SS)\s*:\s*(.+)$", s, re.IGNORECASE)
        if seg_m:
            seg_override = self.segs[seg_m.group(1).upper()]
            s = seg_m.group(2).strip()
            u = s.upper()

        if "[" not in s and u in self.prog.var_offsets:
            seg = seg_override if seg_override is not None else self.segs["DS"]
            return seg, self.prog.var_offsets[u]

        sym_prefix = 0
        m_pref = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)\s*(\[.*\])$", s)
        if m_pref:
            sym = m_pref.group(1).upper()
            if sym not in self.prog.var_offsets:
                raise AsmError(f"Unknown symbol in memory operand: {sym}")
            sym_prefix = self.prog.var_offsets[sym]
            s = m_pref.group(2)

        if not (s.startswith("[") and s.endswith("]")):
            raise AsmError(f"Invalid memory operand: {expr}")

        inner = s[1:-1].strip()
        tokens = re.findall(r"[+-]?[^+-]+", inner)
        offset = sym_prefix
        uses_bp = False
        for tok in tokens:
            t = tok.strip()
            sign = 1
            if t.startswith("+"):
                t = t[1:].strip()
            elif t.startswith("-"):
                sign = -1
                t = t[1:].strip()
            tu = t.upper()
            if tu in self.regs:
                if tu == "BP":
                    uses_bp = True
                offset += sign * self.regs[tu]
            elif tu in self.prog.var_offsets:
                offset += sign * self.prog.var_offsets[tu]
            elif tu in self.prog.equs:
                offset += sign * self.prog.equs[tu]
            else:
                lit = parse_int_literal(t)
                if lit is None:
                    raise AsmError(f"Unknown term '{t}' in [{inner}]")
                offset += sign * lit

        seg = seg_override if seg_override is not None else (self.segs["SS"] if uses_bp else self.segs["DS"])
        return seg, offset & 0xFFFF

    def is_mem_operand(self, op: str) -> bool:
        u = op.strip().upper()
        if u.startswith("BYTE PTR ") or u.startswith("WORD PTR "):
            return True
        if "[" in u or u in self.prog.var_offsets:
            return True
        return False

    def read_operand(self, op: str, size: int) -> int:
        s = op.strip()
        u = s.upper()

        if u == "@DATA":
            return self.prog.data_seg
        if u.startswith("OFFSET "):
            expr = s[7:].strip()
            m_off = re.match(r"^([A-Za-z_@?$][A-Za-z0-9_@?$]*)(?:\s*([+-])\s*(.+))?$", expr)
            if m_off:
                sym = m_off.group(1).upper()
                base = self.prog.var_offsets.get(sym, self.prog.labels.get(sym))
                if base is not None:
                    if m_off.group(2) and m_off.group(3):
                        delta = parse_int_literal(m_off.group(3).strip())
                        if delta is not None:
                            base = base + delta if m_off.group(2) == "+" else base - delta
                    return base & 0xFFFF
            raise AsmError(f"Unknown OFFSET symbol: {expr}")

        if u in self.regs or u in self.segs or u in REG8_LOW or u in REG8_HIGH:
            return self.get_reg(u)

        if self.is_mem_operand(s):
            seg, off = self.resolve_mem(s)
            return self.read_u8(seg, off) if size == 1 else self.read_u16(seg, off)

        if u in self.prog.equs:
            return self.prog.equs[u] & (0xFF if size == 1 else 0xFFFF)

        lit = parse_int_literal(s)
        if lit is not None:
            return lit & (0xFF if size == 1 else 0xFFFF)

        raise AsmError(f"Cannot read operand: {op}")

    def write_operand(self, op: str, size: int, val: int) -> None:
        s = op.strip()
        u = s.upper()
        if u in self.regs or u in self.segs or u in REG8_LOW or u in REG8_HIGH:
            self.set_reg(u, val)
            return
        if self.is_mem_operand(s):
            seg, off = self.resolve_mem(s)
            if size == 1:
                self.write_u8(seg, off, val)
            else:
                self.write_u16(seg, off, val)
            return
        raise AsmError(f"Cannot write to operand: {op}")

    # --- Flag helpers ---
    def set_zsp(self, val: int, size: int) -> None:
        mask = 0xFF if size == 1 else 0xFFFF
        sign_bit = 0x80 if size == 1 else 0x8000
        v = val & mask
        self.zf = 1 if v == 0 else 0
        self.sf = 1 if (v & sign_bit) != 0 else 0
        self.pf = parity_even(v & 0xFF)

    def do_add(self, a: int, b: int, carry_in: int, size: int) -> int:
        mask = 0xFF if size == 1 else 0xFFFF
        sign_bit = 0x80 if size == 1 else 0x8000
        a &= mask
        b &= mask
        res_full = a + b + carry_in
        res = res_full & mask
        self.cf = 1 if res_full > mask else 0
        self.af = 1 if ((a & 0xF) + (b & 0xF) + carry_in) > 0xF else 0
        self.of = 1 if (((~(a ^ b)) & (a ^ res)) & sign_bit) != 0 else 0
        self.set_zsp(res, size)
        return res

    def do_sub(self, a: int, b: int, borrow_in: int, size: int) -> int:
        mask = 0xFF if size == 1 else 0xFFFF
        sign_bit = 0x80 if size == 1 else 0x8000
        a &= mask
        b &= mask
        res_full = a - b - borrow_in
        res = res_full & mask
        self.cf = 1 if res_full < 0 else 0
        self.af = 1 if ((a & 0xF) - (b & 0xF) - borrow_in) < 0 else 0
        self.of = 1 if (((a ^ b) & (a ^ res)) & sign_bit) != 0 else 0
        self.set_zsp(res, size)
        return res

    # --- Interrupts & Ports ---
    def read_asciiz(self, seg: int, off: int) -> str:
        chars = []
        for i in range(512):
            b = self.read_u8(seg, (off + i) & 0xFFFF)
            if b == 0:
                break
            chars.append(chr(b))
        return "".join(chars)

    def resolve_dos_path(self, dos_path: str) -> str:
        p = dos_path.replace("\\", os.sep)
        if os.path.isabs(p):
            return p
        return os.path.join(self.work_dir, p)

    def handle_int10(self) -> None:
        ah = self.get_reg("AH")
        if ah == 0x00:
            self.io.clear_screen()
        elif ah == 0x02:
            self.io.set_cursor(self.get_reg("DH"), self.get_reg("DL"))
        elif ah == 0x06:
            if self.get_reg("AL") == 0:
                self.io.clear_screen()
        elif ah == 0x0E:
            self.io.write(chr(self.get_reg("AL")))

    def handle_int16(self) -> None:
        ah = self.get_reg("AH")
        if ah == 0x00:
            ch = self.io.read_char(echo=False)
            self.set_reg("AL", ord(ch) & 0xFF)
            self.set_reg("AH", _SCAN_CODES.get(ch, 0))
        elif ah == 0x01:
            if self.io.has_key():
                self.zf = 0
            else:
                self.zf = 1

    def handle_int21(self) -> None:
        ah = self.get_reg("AH")
        ds = self.segs["DS"]
        dx = self.regs["DX"]

        if ah == 0x01:
            ch = self.io.read_char(echo=True)
            self.set_reg("AL", ord(ch) & 0xFF)

        elif ah == 0x02:
            ch = chr(self.get_reg("DL"))
            self.io.write(ch)
            self.set_reg("AL", self.get_reg("DL"))

        elif ah in (0x07, 0x08):
            ch = self.io.read_char(echo=False)
            self.set_reg("AL", ord(ch) & 0xFF)

        elif ah == 0x09:
            out = []
            i = 0
            while i < 65536:
                b = self.read_u8(ds, (dx + i) & 0xFFFF)
                if b == ord("$"):
                    break
                out.append(chr(b))
                i += 1
            self.io.write("".join(out))

        elif ah == 0x0A:
            max_len = self.read_u8(ds, dx)
            line = self.io.read_line(max_len)
            if max_len > 0 and len(line) >= max_len:
                line = line[:max_len - 1]
            self.write_u8(ds, (dx + 1) & 0xFFFF, len(line))
            for idx, ch in enumerate(line):
                self.write_u8(ds, (dx + 2 + idx) & 0xFFFF, ord(ch) & 0xFF)
            self.write_u8(ds, (dx + 2 + len(line)) & 0xFFFF, 0x0D)

        elif ah == 0x2A:
            now = datetime.datetime.now()
            self.regs["CX"] = now.year
            self.set_reg("DH", now.month)
            self.set_reg("DL", now.day)
            self.set_reg("AL", (now.weekday() + 1) % 7)

        elif ah == 0x2C:
            now = datetime.datetime.now()
            self.set_reg("CH", now.hour)
            self.set_reg("CL", now.minute)
            self.set_reg("DH", now.second)
            self.set_reg("DL", now.microsecond // 10000)

        elif ah == 0x3C:
            fname = self.read_asciiz(ds, dx)
            path = self.resolve_dos_path(fname)
            try:
                f = open(path, "w+b")
                h = self.next_handle
                self.next_handle += 1
                self.files[h] = f
                self.regs["AX"] = h
                self.cf = 0
            except OSError:
                self.regs["AX"] = 5
                self.cf = 1

        elif ah == 0x3D:
            fname = self.read_asciiz(ds, dx)
            path = self.resolve_dos_path(fname)
            mode_al = self.get_reg("AL") & 0x03
            py_mode = "rb" if mode_al == 0 else ("r+b" if mode_al == 2 else "wb")
            try:
                f = open(path, py_mode)
                h = self.next_handle
                self.next_handle += 1
                self.files[h] = f
                self.regs["AX"] = h
                self.cf = 0
            except OSError:
                self.regs["AX"] = 2
                self.cf = 1

        elif ah == 0x3E:
            h = self.regs["BX"]
            f = self.files.pop(h, None)
            if f is not None:
                f.close()
                self.cf = 0
            else:
                self.regs["AX"] = 6
                self.cf = 1

        elif ah == 0x3F:
            h = self.regs["BX"]
            cnt = self.regs["CX"]
            f = self.files.get(h)
            if f is None:
                self.regs["AX"] = 6
                self.cf = 1
                return
            data = f.read(cnt)
            for i, b in enumerate(data):
                self.write_u8(ds, (dx + i) & 0xFFFF, b)
            self.regs["AX"] = len(data)
            self.cf = 0

        elif ah == 0x40:
            h = self.regs["BX"]
            cnt = self.regs["CX"]
            f = self.files.get(h)
            if f is None:
                self.regs["AX"] = 6
                self.cf = 1
                return
            buf = bytes(self.read_u8(ds, (dx + i) & 0xFFFF) for i in range(cnt))
            written = f.write(buf)
            f.flush()
            self.regs["AX"] = written
            self.cf = 0

        elif ah == 0x41:
            fname = self.read_asciiz(ds, dx)
            path = self.resolve_dos_path(fname)
            try:
                os.remove(path)
                self.cf = 0
            except OSError:
                self.regs["AX"] = 2
                self.cf = 1

        elif ah == 0x42:
            h = self.regs["BX"]
            f = self.files.get(h)
            if f is None:
                self.regs["AX"] = 6
                self.cf = 1
                return
            off = ((self.regs["CX"] << 16) | self.regs["DX"])
            if off & 0x80000000:
                off -= 0x100000000
            whence = self.get_reg("AL")
            pos = f.seek(off, whence)
            self.regs["AX"] = pos & 0xFFFF
            self.regs["DX"] = (pos >> 16) & 0xFFFF
            self.cf = 0

        elif ah == 0x4C:
            self.exit_code = self.get_reg("AL")
            self.halted = True

    def handle_out(self, port: int, val: int) -> None:
        if port == 0x43:
            self.pit_mode = val & 0xFF
            self.pit_lsb_next = True
        elif port == 0x42:
            if self.pit_lsb_next:
                self.pit_divisor = (self.pit_divisor & 0xFF00) | (val & 0xFF)
                self.pit_lsb_next = False
            else:
                self.pit_divisor = (self.pit_divisor & 0x00FF) | ((val & 0xFF) << 8)
                self.pit_lsb_next = True
                if (self.port61 & 0x03) == 0x03 and self.pit_divisor > 0:
                    self.io.beep(1193180 // self.pit_divisor)
        elif port == 0x61:
            was_on = (self.port61 & 0x03) == 0x03
            self.port61 = val & 0xFF
            now_on = (self.port61 & 0x03) == 0x03
            if not was_on and now_on and self.pit_divisor > 0:
                self.io.beep(1193180 // self.pit_divisor)

    # --- String instruction helper ---
    def exec_string_op(self, m: str) -> bool:
        """Execute one iteration of a string op. Returns True if comparison matched (for REPE/REPNE)."""
        step_sz = 2 if m.endswith("W") else 1
        delta = -step_sz if self.df else step_sz
        si = self.regs["SI"]
        di = self.regs["DI"]
        ds = self.segs["DS"]
        es = self.segs["ES"]

        if m in ("MOVSB", "MOVSW"):
            val = self.read_u8(ds, si) if step_sz == 1 else self.read_u16(ds, si)
            if step_sz == 1:
                self.write_u8(es, di, val)
            else:
                self.write_u16(es, di, val)
            self.regs["SI"] = (si + delta) & 0xFFFF
            self.regs["DI"] = (di + delta) & 0xFFFF
            return True

        if m in ("STOSB", "STOSW"):
            if step_sz == 1:
                self.write_u8(es, di, self.get_reg("AL"))
            else:
                self.write_u16(es, di, self.regs["AX"])
            self.regs["DI"] = (di + delta) & 0xFFFF
            return True

        if m in ("LODSB", "LODSW"):
            if step_sz == 1:
                self.set_reg("AL", self.read_u8(ds, si))
            else:
                self.regs["AX"] = self.read_u16(ds, si)
            self.regs["SI"] = (si + delta) & 0xFFFF
            return True

        if m in ("CMPSB", "CMPSW"):
            v1 = self.read_u8(ds, si) if step_sz == 1 else self.read_u16(ds, si)
            v2 = self.read_u8(es, di) if step_sz == 1 else self.read_u16(es, di)
            self.do_sub(v1, v2, 0, step_sz)
            self.regs["SI"] = (si + delta) & 0xFFFF
            self.regs["DI"] = (di + delta) & 0xFFFF
            return self.zf == 1

        if m in ("SCASB", "SCASW"):
            v1 = self.get_reg("AL") if step_sz == 1 else self.regs["AX"]
            v2 = self.read_u8(es, di) if step_sz == 1 else self.read_u16(es, di)
            self.do_sub(v1, v2, 0, step_sz)
            self.regs["DI"] = (di + delta) & 0xFFFF
            return self.zf == 1

        return False

    # --- CLI Debugger UI ---
    def print_regs(self) -> None:
        r = self.regs
        s = self.segs
        print(
            f"AX={r['AX']:04X} BX={r['BX']:04X} CX={r['CX']:04X} DX={r['DX']:04X} | "
            f"SI={r['SI']:04X} DI={r['DI']:04X} BP={r['BP']:04X} SP={r['SP']:04X}"
        )
        print(
            f"CS={s['CS']:04X} DS={s['DS']:04X} ES={s['ES']:04X} SS={s['SS']:04X} | "
            f"CF={self.cf} ZF={self.zf} SF={self.sf} OF={self.of} PF={self.pf} AF={self.af}"
        )

    def debug_prompt(self, insn: Instruction) -> None:
        if self.step_over_sp is not None:
            if self.ip != self.step_over_ip or self.regs["SP"] != self.step_over_sp:
                return
            self.step_over_sp = None
            self.step_over_ip = None

        print(f"\n--- [IP={self.ip:04X} | Line {insn.line_no}] {insn.raw.strip()} ---")
        self.print_regs()
        while True:
            cmd = input("(dbg: [Enter]/s=step, n=next, c=continue, m seg:off, q=quit) > ").strip()
            if cmd in ("", "s"):
                return
            if cmd == "n":
                if insn.mnemonic == "CALL":
                    self.step_over_sp = self.regs["SP"]
                    self.step_over_ip = self.ip + 1
                return
            if cmd == "c":
                self.debug = False
                return
            if cmd == "q":
                self.halted = True
                return
            if cmd.startswith("m "):
                try:
                    seg_s, off_s = cmd[2:].strip().split(":")
                    seg_v = self.segs[seg_s.upper()] if seg_s.upper() in self.segs else int(seg_s, 16)
                    off_v = int(off_s, 16)
                    bs = [self.read_u8(seg_v, (off_v + i) & 0xFFFF) for i in range(16)]
                    hexs = " ".join(f"{b:02X}" for b in bs)
                    asc = "".join(chr(b) if 32 <= b < 127 else "." for b in bs)
                    print(f"{seg_v:04X}:{off_v:04X}  {hexs}  |{asc}|")
                except Exception as e:
                    print(f"Memory dump error: {e}")
            else:
                print("Unknown debugger command.")

    def _resolve_jump(self, insn: Instruction, allow_prefix: bool) -> int:
        op = insn.op1
        if op is None:
            raise AsmError(f"Line {insn.line_no}: {insn.mnemonic} requires 1 operand(s)")
        target = op.strip()
        if allow_prefix:
            target = re.sub(r"^(?:SHORT|NEAR\s+PTR)\s+", "", target, flags=re.IGNORECASE)
        target = target.upper()
        if target not in self.prog.labels:
            raise AsmError(f"Line {insn.line_no}: Unknown jump target '{op}'")
        return self.prog.labels[target]

    # --- Execution Loop ---
    def step(self) -> None:
        if self.ip < 0 or self.ip >= len(self.prog.instructions):
            self.halted = True
            return

        insn = self.prog.instructions[self.ip]
        if self.debug:
            self.debug_prompt(insn)
            if self.halted:
                return

        m = insn.mnemonic
        op1, op2 = insn.op1, insn.op2
        next_ip = self.ip + 1

        need = _MIN_OPERANDS.get(m)
        if need is not None and (op1 is None or (need == 2 and op2 is None)):
            raise AsmError(f"Line {insn.line_no}: {m} requires {need} operand(s)")

        s1 = self.infer_op_size(op1)
        s2 = self.infer_op_size(op2)
        size = s1 or s2 or 2
        if m in _SHIFT_ROT and s1 is None:
            size = 2

        if m in ("MOVSB", "MOVSW", "STOSB", "STOSW", "LODSB", "LODSW", "CMPSB", "CMPSW", "SCASB", "SCASW"):
            if insn.rep_prefix:
                while self.regs["CX"] != 0:
                    self.exec_string_op(m)
                    self.regs["CX"] = (self.regs["CX"] - 1) & 0xFFFF
                    if m in ("CMPSB", "CMPSW", "SCASB", "SCASW"):
                        if insn.rep_prefix in ("REPE", "REPZ", "REP") and self.zf == 0:
                            break
                        if insn.rep_prefix in ("REPNE", "REPNZ") and self.zf == 1:
                            break
            else:
                self.exec_string_op(m)

        elif m == "MOV":
            self.write_operand(op1, size, self.read_operand(op2, size))

        elif m == "LEA":
            _, off = self.resolve_mem(op2)
            self.write_operand(op1, 2, off)

        elif m == "XCHG":
            v1 = self.read_operand(op1, size)
            v2 = self.read_operand(op2, size)
            self.write_operand(op1, size, v2)
            self.write_operand(op2, size, v1)

        elif m == "XLAT":
            al = self.get_reg("AL")
            self.set_reg("AL", self.read_u8(self.segs["DS"], (self.regs["BX"] + al) & 0xFFFF))

        elif m == "PUSH":
            val = self.read_operand(op1, 2)
            if op1.strip().upper() == "SP":
                val = (val - 2) & 0xFFFF
            self.push16(val)

        elif m == "POP":
            self.write_operand(op1, 2, self.pop16())

        elif m == "PUSHF":
            self.push16(self.pack_flags())

        elif m == "POPF":
            self.unpack_flags(self.pop16())

        elif m == "LAHF":
            self.set_reg("AH", self.pack_flags() & 0xFF)

        elif m == "SAHF":
            low = self.get_reg("AH")
            self.cf = low & 1
            self.pf = (low >> 2) & 1
            self.af = (low >> 4) & 1
            self.zf = (low >> 6) & 1
            self.sf = (low >> 7) & 1

        elif m == "CBW":
            al = self.get_reg("AL")
            self.set_reg("AH", 0xFF if (al & 0x80) else 0x00)

        elif m == "CWD":
            self.regs["DX"] = 0xFFFF if (self.regs["AX"] & 0x8000) else 0x0000

        elif m == "ADD":
            self.write_operand(op1, size, self.do_add(self.read_operand(op1, size), self.read_operand(op2, size), 0, size))

        elif m == "ADC":
            self.write_operand(op1, size, self.do_add(self.read_operand(op1, size), self.read_operand(op2, size), self.cf, size))

        elif m == "SUB":
            self.write_operand(op1, size, self.do_sub(self.read_operand(op1, size), self.read_operand(op2, size), 0, size))

        elif m == "SBB":
            self.write_operand(op1, size, self.do_sub(self.read_operand(op1, size), self.read_operand(op2, size), self.cf, size))

        elif m == "CMP":
            self.do_sub(self.read_operand(op1, size), self.read_operand(op2, size), 0, size)

        elif m == "INC":
            saved_cf = self.cf
            self.write_operand(op1, size, self.do_add(self.read_operand(op1, size), 1, 0, size))
            self.cf = saved_cf

        elif m == "DEC":
            saved_cf = self.cf
            self.write_operand(op1, size, self.do_sub(self.read_operand(op1, size), 1, 0, size))
            self.cf = saved_cf

        elif m == "NEG":
            self.write_operand(op1, size, self.do_sub(0, self.read_operand(op1, size), 0, size))

        elif m == "AND":
            res = self.read_operand(op1, size) & self.read_operand(op2, size)
            self.write_operand(op1, size, res)
            self.cf = self.of = 0
            self.set_zsp(res, size)

        elif m == "OR":
            res = self.read_operand(op1, size) | self.read_operand(op2, size)
            self.write_operand(op1, size, res)
            self.cf = self.of = 0
            self.set_zsp(res, size)

        elif m == "XOR":
            res = self.read_operand(op1, size) ^ self.read_operand(op2, size)
            self.write_operand(op1, size, res)
            self.cf = self.of = 0
            self.set_zsp(res, size)

        elif m == "TEST":
            res = self.read_operand(op1, size) & self.read_operand(op2, size)
            self.cf = self.of = 0
            self.set_zsp(res, size)

        elif m == "NOT":
            mask = 0xFF if size == 1 else 0xFFFF
            self.write_operand(op1, size, (~self.read_operand(op1, size)) & mask)

        elif m in ("SHL", "SAL"):
            cnt = self.read_operand(op2, 1)
            v1 = self.read_operand(op1, size)
            bits = 8 if size == 1 else 16
            mask = (1 << bits) - 1
            for _ in range(cnt):
                self.cf = (v1 >> (bits - 1)) & 1
                v1 = (v1 << 1) & mask
            if cnt > 0:
                self.of = self.cf ^ ((v1 >> (bits - 1)) & 1)
                self.set_zsp(v1, size)
            self.write_operand(op1, size, v1)

        elif m == "SHR":
            cnt = self.read_operand(op2, 1)
            v1 = self.read_operand(op1, size)
            bits = 8 if size == 1 else 16
            of_in = (v1 >> (bits - 1)) & 1
            for _ in range(cnt):
                self.cf = v1 & 1
                v1 >>= 1
            if cnt > 0:
                self.of = of_in if cnt == 1 else (v1 >> (bits - 1)) & 1
                self.set_zsp(v1, size)
            self.write_operand(op1, size, v1)

        elif m == "SAR":
            cnt = self.read_operand(op2, 1)
            v1 = self.read_operand(op1, size)
            bits = 8 if size == 1 else 16
            sign = v1 & (1 << (bits - 1))
            for _ in range(cnt):
                self.cf = v1 & 1
                v1 = (v1 >> 1) | sign
            if cnt > 0:
                self.of = 0
                self.set_zsp(v1, size)
            self.write_operand(op1, size, v1)

        elif m == "ROL":
            cnt = self.read_operand(op2, 1)
            v1 = self.read_operand(op1, size)
            bits = 8 if size == 1 else 16
            mask = (1 << bits) - 1
            for _ in range(cnt):
                msb = (v1 >> (bits - 1)) & 1
                v1 = ((v1 << 1) | msb) & mask
                self.cf = msb
            if cnt == 1:
                self.of = self.cf ^ ((v1 >> (bits - 1)) & 1)
            self.write_operand(op1, size, v1)

        elif m == "ROR":
            cnt = self.read_operand(op2, 1)
            v1 = self.read_operand(op1, size)
            bits = 8 if size == 1 else 16
            for _ in range(cnt):
                lsb = v1 & 1
                v1 = (v1 >> 1) | (lsb << (bits - 1))
                self.cf = lsb
            if cnt == 1:
                self.of = ((v1 >> (bits - 1)) ^ (v1 >> (bits - 2))) & 1
            self.write_operand(op1, size, v1)

        elif m == "RCL":
            cnt = self.read_operand(op2, 1)
            v1 = self.read_operand(op1, size)
            bits = 8 if size == 1 else 16
            mask = (1 << bits) - 1
            for _ in range(cnt):
                msb = (v1 >> (bits - 1)) & 1
                v1 = ((v1 << 1) | self.cf) & mask
                self.cf = msb
            if cnt == 1:
                self.of = self.cf ^ ((v1 >> (bits - 1)) & 1)
            self.write_operand(op1, size, v1)

        elif m == "RCR":
            cnt = self.read_operand(op2, 1)
            v1 = self.read_operand(op1, size)
            bits = 8 if size == 1 else 16
            for _ in range(cnt):
                lsb = v1 & 1
                v1 = (v1 >> 1) | (self.cf << (bits - 1))
                self.cf = lsb
            if cnt == 1:
                self.of = ((v1 >> (bits - 1)) ^ (v1 >> (bits - 2))) & 1
            self.write_operand(op1, size, v1)

        elif m == "MUL":
            v = self.read_operand(op1, size)
            if size == 1:
                res = self.get_reg("AL") * v
                self.regs["AX"] = res & 0xFFFF
                self.cf = self.of = 1 if (res >> 8) != 0 else 0
            else:
                res = self.regs["AX"] * v
                self.regs["AX"] = res & 0xFFFF
                self.regs["DX"] = (res >> 16) & 0xFFFF
                self.cf = self.of = 1 if self.regs["DX"] != 0 else 0

        elif m == "IMUL":
            v = self.read_operand(op1, size)
            if size == 1:
                a = self.get_reg("AL")
                sa = a - 256 if a >= 128 else a
                sv = v - 256 if v >= 128 else v
                res = sa * sv
                self.regs["AX"] = res & 0xFFFF
                self.cf = self.of = 0 if (-128 <= res <= 127) else 1
            else:
                a = self.regs["AX"]
                sa = a - 65536 if a >= 32768 else a
                sv = v - 65536 if v >= 32768 else v
                res = sa * sv
                self.regs["AX"] = res & 0xFFFF
                self.regs["DX"] = (res >> 16) & 0xFFFF
                self.cf = self.of = 0 if (-32768 <= res <= 32767) else 1

        elif m == "DIV":
            v = self.read_operand(op1, size)
            if v == 0:
                raise AsmError(f"Line {insn.line_no}: Divide by zero")
            if size == 1:
                q, r = divmod(self.regs["AX"], v)
                if q > 0xFF:
                    raise AsmError(f"Line {insn.line_no}: DIV overflow")
                self.set_reg("AL", q)
                self.set_reg("AH", r)
            else:
                dividend = (self.regs["DX"] << 16) | self.regs["AX"]
                q, r = divmod(dividend, v)
                if q > 0xFFFF:
                    raise AsmError(f"Line {insn.line_no}: DIV overflow")
                self.regs["AX"] = q
                self.regs["DX"] = r

        elif m == "IDIV":
            v = self.read_operand(op1, size)
            if v == 0:
                raise AsmError(f"Line {insn.line_no}: IDIV by zero")
            if size == 1:
                sv = v - 256 if v >= 128 else v
                a = self.regs["AX"]
                sa = a - 65536 if a >= 32768 else a
                q = int(sa / sv)
                if not -127 <= q <= 127:
                    raise AsmError(f"Line {insn.line_no}: IDIV overflow")
                r = sa - q * sv
                self.set_reg("AL", q & 0xFF)
                self.set_reg("AH", r & 0xFF)
            else:
                sv = v - 65536 if v >= 32768 else v
                dividend = (self.regs["DX"] << 16) | self.regs["AX"]
                if dividend & 0x80000000:
                    dividend -= 0x100000000
                q = int(dividend / sv)
                if not -32767 <= q <= 32767:
                    raise AsmError(f"Line {insn.line_no}: IDIV overflow")
                r = dividend - q * sv
                self.regs["AX"] = q & 0xFFFF
                self.regs["DX"] = r & 0xFFFF

        elif m == "CALL":
            target = re.sub(r"^(?:SHORT|NEAR\s+PTR)\s+", "", op1.strip(), flags=re.IGNORECASE).upper()
            if target not in self.prog.labels:
                raise AsmError(f"Line {insn.line_no}: Unknown CALL target '{op1}'")
            self.push16(next_ip)
            next_ip = self.prog.labels[target]

        elif m == "RET":
            if self.regs["SP"] == self.prog.stack_size:
                self.halted = True
            else:
                next_ip = self.pop16()
                if op1 is not None:
                    self.regs["SP"] = (self.regs["SP"] + self.read_operand(op1, 2)) & 0xFFFF

        elif m == "JMP":
            target = re.sub(r"^(?:SHORT|NEAR\s+PTR)\s+", "", op1.strip(), flags=re.IGNORECASE).upper()
            if target in self.prog.labels:
                next_ip = self.prog.labels[target]
            elif target in self.regs or self.is_mem_operand(op1):
                next_ip = self.read_operand(op1, 2)
            else:
                raise AsmError(f"Line {insn.line_no}: Unknown JMP target '{op1}'")

        elif m == "LOOP":
            cx = (self.regs["CX"] - 1) & 0xFFFF
            self.regs["CX"] = cx
            if cx != 0:
                next_ip = self._resolve_jump(insn, allow_prefix=True)

        elif m in ("LOOPE", "LOOPZ"):
            cx = (self.regs["CX"] - 1) & 0xFFFF
            self.regs["CX"] = cx
            if cx != 0 and self.zf == 1:
                next_ip = self._resolve_jump(insn, allow_prefix=True)

        elif m in ("LOOPNE", "LOOPNZ"):
            cx = (self.regs["CX"] - 1) & 0xFFFF
            self.regs["CX"] = cx
            if cx != 0 and self.zf == 0:
                next_ip = self._resolve_jump(insn, allow_prefix=True)

        elif m in (
            "JE", "JZ", "JNE", "JNZ", "JC", "JB", "JNAE", "JNC", "JAE", "JNB",
            "JA", "JNBE", "JBE", "JNA", "JG", "JNLE", "JGE", "JNL", "JL", "JNGE",
            "JLE", "JNG", "JS", "JNS", "JO", "JNO", "JP", "JPE", "JNP", "JPO", "JCXZ"
        ):
            cond = {
                "JE": self.zf == 1, "JZ": self.zf == 1,
                "JNE": self.zf == 0, "JNZ": self.zf == 0,
                "JC": self.cf == 1, "JB": self.cf == 1, "JNAE": self.cf == 1,
                "JNC": self.cf == 0, "JAE": self.cf == 0, "JNB": self.cf == 0,
                "JA": self.cf == 0 and self.zf == 0, "JNBE": self.cf == 0 and self.zf == 0,
                "JBE": self.cf == 1 or self.zf == 1, "JNA": self.cf == 1 or self.zf == 1,
                "JG": self.zf == 0 and self.sf == self.of, "JNLE": self.zf == 0 and self.sf == self.of,
                "JGE": self.sf == self.of, "JNL": self.sf == self.of,
                "JL": self.sf != self.of, "JNGE": self.sf != self.of,
                "JLE": self.zf == 1 or self.sf != self.of, "JNG": self.zf == 1 or self.sf != self.of,
                "JS": self.sf == 1, "JNS": self.sf == 0,
                "JO": self.of == 1, "JNO": self.of == 0,
                "JP": self.pf == 1, "JPE": self.pf == 1,
                "JNP": self.pf == 0, "JPO": self.pf == 0,
                "JCXZ": self.regs["CX"] == 0,
            }[m]
            if cond:
                next_ip = self._resolve_jump(insn, allow_prefix=True)

        elif m == "INT":
            vec = self.read_operand(op1, 1)
            if vec == 0x10:
                self.handle_int10()
            elif vec == 0x16:
                self.handle_int16()
            elif vec == 0x21:
                self.handle_int21()
            elif vec == 0x20:
                self.halted = True

        elif m == "IN":
            port = self.read_operand(op2, 2)
            val = self.port61 if port == 0x61 else 0
            self.write_operand(op1, size, val)

        elif m == "OUT":
            port = self.read_operand(op1, 2)
            val = self.read_operand(op2, size)
            self.handle_out(port, val)

        elif m == "CLC":
            self.cf = 0
        elif m == "STC":
            self.cf = 1
        elif m == "CMC":
            self.cf ^= 1
        elif m == "CLD":
            self.df = 0
        elif m == "STD":
            self.df = 1
        elif m == "NOP":
            pass
        elif m == "HLT":
            self.halted = True
        else:
            raise AsmError(f"Line {insn.line_no}: Unsupported instruction '{m}'")

        self.ip = next_ip

    def close(self) -> None:
        for f in self.files.values():
            try:
                f.close()
            except Exception:
                pass
        self.files.clear()

    def run(self) -> int:
        try:
            while not self.halted:
                self.step()
        except EOFError:
            pass
        finally:
            self.close()
        return self.exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description="Native Linux 8086 Assembler & Emulator")
    parser.add_argument("asm_file", help="Path to .asm source file")
    parser.add_argument("-d", "--debug", action="store_true", help="Launch step-by-step debugger")
    parser.add_argument("--no-clear", action="store_true", help="Disable ANSI screen clearing on INT 10h")
    args = parser.parse_args()
    if sys.platform == "win32":
        os.system("")  # enable ANSI escape codes in the Windows console

    asm_path = os.path.abspath(args.asm_file)
    work_dir = os.path.dirname(asm_path)

    try:
        prog = assemble(asm_path)
    except AsmError as e:
        print(f"Assembly Error: {e}", file=sys.stderr)
        return 1

    cpu = CPU8086(prog, work_dir=work_dir, debug=args.debug, no_clear=args.no_clear)
    try:
        return cpu.run()
    except AsmError as e:
        print(f"Runtime Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
