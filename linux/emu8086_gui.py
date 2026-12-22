#!/usr/bin/env python3
"""
emu8086_gui.py - Native Linux GTK 3 IDE & Debugger for 8086 Assembly
Modern card-based UI with full Dark & Light theme support, 8086 syntax
highlighting, live Registers/Flags/Memory/Stack inspector, and Virtual DOS Terminal.
"""

import os
import queue
import re
import sys
import threading

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from emu8086_linux import AsmError, CPU8086, IOBackend, assemble_source  # noqa: E402

APP_NAME = "emu8086 Linux"
APP_VERSION = "0.2.0"
AUTHOR = "M. Saim"
GITHUB_URL = "https://github.com/void-saim"
LINKEDIN_URL = "https://www.linkedin.com/in/saim-bhatti-a250b4376"
ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emu8086_icon.svg")
SAMPLE_PROGRAM = """; Sample 8086 program - prints a message and exits.
; Press F7 to assemble, F5 to run, F8 to step one instruction.
.MODEL SMALL
.STACK 100h
.DATA
    msg DB 'Hello 8086!', 0Dh, 0Ah, '$'
.CODE
MAIN PROC
    MOV AX, @DATA     ; load the data segment address
    MOV DS, AX
    LEA DX, msg       ; DX = address of the message
    MOV AH, 09h       ; DOS: print '$'-terminated string
    INT 21h
    MOV AX, 4C00h     ; DOS: exit program
    INT 21h
MAIN ENDP
END MAIN
"""
CREDITS_LINE = (
    f"Developed by {AUTHOR}  |  GitHub: github.com/void-saim  |  "
    "LinkedIn: linkedin.com/in/saim-bhatti-a250b4376"
)


DARK_CSS = b"""
/* 3-color Dark System:
 *   1. Slate Neutrals: #0f172a (canvas), #1e293b (surface), #334155 (border)
 *   2. Indigo Accent:  #6366f1 (primary actions, active tab, selection)
 *   3. Amber Accent:   #f59e0b (changed regs, active flags, IP line, prompts)
 */
window, .main-bg, dialog {
    background-color: #0f172a;
    color: #f1f5f9;
}
headerbar, headerbar.titlebar {
    background-image: none;
    background-color: #1e293b;
    color: #f1f5f9;
    border-bottom: 1px solid #334155;
    box-shadow: none;
}
headerbar .title {
    color: #f1f5f9;
    font-weight: 700;
}
headerbar .subtitle {
    color: #94a3b8;
    font-size: 8.5pt;
}
headerbar button,
headerbar button.titlebutton {
    background-image: none;
    background-color: #334155;
    color: #f1f5f9;
    border: 1px solid #475569;
    border-radius: 5px;
    box-shadow: none;
    min-width: 24px;
    min-height: 24px;
    padding: 2px 6px;
}
headerbar button:hover,
headerbar button.titlebutton:hover {
    background-color: #6366f1;
    color: #ffffff;
    border-color: #818cf8;
}
.topbar {
    background-color: #1e293b;
    border-bottom: 1px solid #334155;
    padding: 6px 10px;
}
.card {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px;
}
.panel-title {
    font-weight: 700;
    font-size: 8.5pt;
    color: #94a3b8;
    padding: 2px 4px 6px 4px;
}
button {
    background-image: none;
    background-color: #0f172a;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 9.5pt;
    font-weight: 600;
    box-shadow: none;
}
button:hover {
    background-color: #334155;
    border-color: #6366f1;
}
button.btn-asm, button.btn-run {
    background-color: #6366f1;
    color: #ffffff;
    border-color: #818cf8;
}
button.btn-asm:hover, button.btn-run:hover {
    background-color: #4f46e5;
}
button.btn-step {
    background-color: #1e293b;
    color: #f1f5f9;
    border-color: #6366f1;
}
button.btn-step:hover {
    background-color: #334155;
}
button.btn-stop {
    background-color: #1e293b;
    color: #f59e0b;
    border-color: #f59e0b;
}
button.btn-stop:hover {
    background-color: #f59e0b;
    color: #0f172a;
}
entry {
    background-image: none;
    background-color: #0f172a;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 5px;
    padding: 5px 8px;
    caret-color: #6366f1;
}
entry:focus {
    border-color: #6366f1;
}
textview, textview text {
    background-color: #0f172a;
    color: #f1f5f9;
    caret-color: #f59e0b;
}
textview text selection {
    background-color: #6366f1;
    color: #ffffff;
}
scrolledwindow, viewport, list, list row {
    background-color: #0f172a;
    color: #f1f5f9;
    border-color: #334155;
}
list row {
    padding: 2px 4px;
    border-bottom: 1px solid #1e293b;
}
list row:hover {
    background-color: #1e293b;
}
list row:selected {
    background-color: #6366f1;
    color: #ffffff;
}
notebook header {
    background-color: #1e293b;
    border-bottom: 1px solid #334155;
}
notebook tab {
    background-color: #1e293b;
    color: #94a3b8;
    padding: 5px 12px;
    border: none;
    font-size: 9pt;
    font-weight: 600;
}
notebook tab:checked {
    background-color: #0f172a;
    color: #f1f5f9;
    border-bottom: 2px solid #6366f1;
}
notebook stack {
    background-color: #1e293b;
}
separator {
    background-color: #334155;
}
.reg-name {
    font-family: monospace;
    font-size: 9.5pt;
    font-weight: 700;
    color: #94a3b8;
}
.reg-val {
    font-family: monospace;
    font-size: 9.5pt;
    background-color: #0f172a;
    color: #f1f5f9;
    padding: 3px 6px;
    border-radius: 4px;
    border: 1px solid #334155;
}
.reg-changed {
    font-family: monospace;
    font-size: 9.5pt;
    background-color: #452e06;
    color: #fbbf24;
    font-weight: bold;
    padding: 3px 6px;
    border-radius: 4px;
    border: 1px solid #f59e0b;
}
.flag-off {
    font-family: monospace;
    font-size: 9pt;
    background-color: #0f172a;
    color: #64748b;
    padding: 3px 4px;
    border-radius: 4px;
    border: 1px solid #334155;
}
.flag-on {
    font-family: monospace;
    font-size: 9pt;
    background-color: #452e06;
    color: #fbbf24;
    font-weight: bold;
    padding: 3px 4px;
    border-radius: 4px;
    border: 1px solid #f59e0b;
}
.status-bar {
    background-color: #1e293b;
    color: #94a3b8;
    padding: 5px 10px;
    font-family: monospace;
    font-size: 9pt;
    border-top: 1px solid #334155;
}
.input-badge-idle {
    background-color: #0f172a;
    color: #94a3b8;
    padding: 1px 8px;
    border-radius: 4px;
    border: 1px solid #334155;
    font-size: 8.5pt;
    font-weight: 600;
}
.input-badge-wait {
    background-color: #f59e0b;
    color: #0f172a;
    padding: 1px 8px;
    border-radius: 4px;
    font-size: 8.5pt;
    font-weight: 700;
}
"""

LIGHT_CSS = b"""
/* 3-color Light System:
 *   1. Slate Neutrals: #f8fafc (canvas), #ffffff (surface), #cbd5e1 (border)
 *   2. Indigo Accent:  #4f46e5 (primary actions, active tab, selection)
 *   3. Amber Accent:   #d97706 (changed regs, active flags, IP line, prompts)
 */
window, .main-bg, dialog {
    background-color: #f8fafc;
    color: #0f172a;
}
headerbar, headerbar.titlebar {
    background-image: none;
    background-color: #ffffff;
    color: #0f172a;
    border-bottom: 1px solid #cbd5e1;
    box-shadow: none;
}
headerbar .title {
    color: #0f172a;
    font-weight: 700;
}
headerbar .subtitle {
    color: #64748b;
    font-size: 8.5pt;
}
headerbar button,
headerbar button.titlebutton {
    background-image: none;
    background-color: #f1f5f9;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    box-shadow: none;
    min-width: 24px;
    min-height: 24px;
    padding: 2px 6px;
}
headerbar button:hover,
headerbar button.titlebutton:hover {
    background-color: #4f46e5;
    color: #ffffff;
    border-color: #4f46e5;
}
.topbar {
    background-color: #ffffff;
    border-bottom: 1px solid #cbd5e1;
    padding: 6px 10px;
}
.card {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px;
}
.panel-title {
    font-weight: 700;
    font-size: 8.5pt;
    color: #64748b;
    padding: 2px 4px 6px 4px;
}
button {
    background-image: none;
    background-color: #f8fafc;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 9.5pt;
    font-weight: 600;
    box-shadow: none;
}
button:hover {
    background-color: #e2e8f0;
    border-color: #4f46e5;
}
button.btn-asm, button.btn-run {
    background-color: #4f46e5;
    color: #ffffff;
    border-color: #4f46e5;
}
button.btn-asm:hover, button.btn-run:hover {
    background-color: #4338ca;
}
button.btn-step {
    background-color: #eef2ff;
    color: #4f46e5;
    border-color: #4f46e5;
}
button.btn-step:hover {
    background-color: #e0e7ff;
}
button.btn-stop {
    background-color: #fffbeb;
    color: #b45309;
    border-color: #d97706;
}
button.btn-stop:hover {
    background-color: #d97706;
    color: #ffffff;
}
entry {
    background-image: none;
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 5px 8px;
}
entry:focus {
    border-color: #4f46e5;
}
textview, textview text {
    background-color: #ffffff;
    color: #0f172a;
    caret-color: #4f46e5;
}
textview text selection {
    background-color: #4f46e5;
    color: #ffffff;
}
scrolledwindow, viewport, list, list row {
    background-color: #ffffff;
    color: #0f172a;
    border-color: #cbd5e1;
}
list row {
    padding: 2px 4px;
    border-bottom: 1px solid #f1f5f9;
}
list row:hover {
    background-color: #f1f5f9;
}
list row:selected {
    background-color: #4f46e5;
    color: #ffffff;
}
notebook header {
    background-color: #ffffff;
    border-bottom: 1px solid #cbd5e1;
}
notebook tab {
    background-color: #ffffff;
    color: #64748b;
    padding: 5px 12px;
    border: none;
    font-size: 9pt;
    font-weight: 600;
}
notebook tab:checked {
    background-color: #f8fafc;
    color: #0f172a;
    border-bottom: 2px solid #4f46e5;
}
notebook stack {
    background-color: #ffffff;
}
separator {
    background-color: #cbd5e1;
}
.reg-name {
    font-family: monospace;
    font-size: 9.5pt;
    font-weight: 700;
    color: #64748b;
}
.reg-val {
    font-family: monospace;
    font-size: 9.5pt;
    background-color: #f8fafc;
    color: #0f172a;
    padding: 3px 6px;
    border-radius: 4px;
    border: 1px solid #cbd5e1;
}
.reg-changed {
    font-family: monospace;
    font-size: 9.5pt;
    background-color: #fef3c7;
    color: #92400e;
    font-weight: bold;
    padding: 3px 6px;
    border-radius: 4px;
    border: 1px solid #d97706;
}
.flag-off {
    font-family: monospace;
    font-size: 9pt;
    background-color: #f8fafc;
    color: #94a3b8;
    padding: 3px 4px;
    border-radius: 4px;
    border: 1px solid #cbd5e1;
}
.flag-on {
    font-family: monospace;
    font-size: 9pt;
    background-color: #fef3c7;
    color: #92400e;
    font-weight: bold;
    padding: 3px 4px;
    border-radius: 4px;
    border: 1px solid #d97706;
}
.status-bar {
    background-color: #ffffff;
    color: #64748b;
    padding: 5px 10px;
    font-family: monospace;
    font-size: 9pt;
    border-top: 1px solid #cbd5e1;
}
.input-badge-idle {
    background-color: #f1f5f9;
    color: #64748b;
    padding: 1px 8px;
    border-radius: 4px;
    border: 1px solid #cbd5e1;
    font-size: 8.5pt;
    font-weight: 600;
}
.input-badge-wait {
    background-color: #d97706;
    color: #ffffff;
    padding: 1px 8px;
    border-radius: 4px;
    font-size: 8.5pt;
    font-weight: 700;
}
"""

KW_RE = re.compile(
    r"\b(MOV|LEA|XCHG|XLAT|PUSH|POP|PUSHF|POPF|LAHF|SAHF|CBW|CWD|ADD|ADC|SUB|SBB|"
    r"INC|DEC|NEG|CMP|MUL|IMUL|DIV|IDIV|AND|OR|XOR|NOT|TEST|SHL|SAL|SHR|SAR|ROL|"
    r"ROR|RCL|RCR|JMP|CALL|RET|LOOP|LOOPE|LOOPZ|LOOPNE|LOOPNZ|JE|JZ|JNE|JNZ|JC|"
    r"JB|JNAE|JNC|JAE|JNB|JA|JNBE|JBE|JNA|JG|JNLE|JGE|JNL|JL|JNGE|JLE|JNG|JS|"
    r"JNS|JO|JNO|JP|JPE|JNP|JPO|JCXZ|INT|IN|OUT|CLC|STC|CMC|CLD|STD|NOP|HLT|"
    r"REP|REPE|REPZ|REPNE|REPNZ|MOVSB|MOVSW|STOSB|STOSW|LODSB|LODSW|CMPSB|SCASB|"
    r"PROC|ENDP|DB|DW|DUP|EQU|ORG|END|OFFSET|BYTE|WORD|PTR|PRINT|PRINTN|PUTC|GOTOXY)\b",
    re.IGNORECASE,
)
REG_RE = re.compile(
    r"\b(AX|BX|CX|DX|AL|AH|BL|BH|CL|CH|DL|DH|SI|DI|BP|SP|CS|DS|ES|SS)\b",
    re.IGNORECASE,
)
STR_RE = re.compile(r"'[^']*'|\"[^\"]*\"")
NUM_RE = re.compile(r"\b(?:0[xX][0-9A-Fa-f]+|[0-9][0-9A-Fa-f]*[hH]|[01]+[bB]|[0-9]+)\b")

QUICK_TIPS_TEXT = """KEYBOARD SHORTCUTS
  F5        Run program
  F7        Assemble source
  F8        Single step (into CALL)
  F9        Step over CALL
  Ctrl+N    New file
  Ctrl+O    Open .asm file
  Ctrl+S    Save .asm file

TERMINAL INPUT TIPS
  - When the badge turns amber (PRESS A KEY / TYPE LINE),
    click inside the Virtual DOS Terminal or use the
    Terminal Input bar below it.
  - Files opened with INT 21h are read from the folder
    where your .asm file is saved.

READING THE INSPECTOR
  - Highlighted register = modified on the last step.
  - Green flag (e.g. ZF=1, CF=1) = active / set.
  - Check Stack (SS:SP) to watch PUSH, POP, and CALL.
"""

SYNTAX_GUIDE_TABS = [
    (
        "Structure & Registers",
        """=== STANDARD .MODEL SMALL STRUCTURE ===
.MODEL SMALL
.STACK 100H
.DATA
    MSG1 DB 'Enter a character: $'
    NUM1 DB ?                   ; Uninitialized byte
    ARR  DB 5, 4, 2, 3          ; Byte array
.CODE
MAIN PROC
    MOV AX, @DATA               ; Load Data Segment address
    MOV DS, AX                  ; Initialize DS before using .DATA

    LEA DX, MSG1
    MOV AH, 09H                 ; Print $-terminated string
    INT 21H

    MOV AH, 4CH                 ; Exit cleanly to DOS
    INT 21H
MAIN ENDP
END MAIN

=== FULL REGISTER NAMES (16-BIT 8086 & 32-BIT x86) ===
Note: emu8086 is 16-bit (AX..SP, IP). 32-bit names (EAX..ESP) are for x86 theory.

  16-bit | 32-bit | 8-bit   | Full Name & Role
  -------+--------+---------+------------------------------------------
  AX     | EAX    | AH, AL  | Accumulator Register (MUL/DIV, AH=func, AL=char)
  BX     | EBX    | BH, BL  | Base Register ([BX] memory base, file handle)
  CX     | ECX    | CH, CL  | Count Register (LOOP counter, CL=shift count)
  DX     | EDX    | DH, DL  | Data Register (DX=string ptr, DL=char, DIV high)
  SI     | ESI    | --      | Source Index (array/string read pointer)
  DI     | EDI    | --      | Destination Index (array/string write pointer)
  BP     | EBP    | --      | Base Pointer (stack frame access [BP+4])
  SP     | ESP    | --      | Stack Pointer (top of stack SS:SP)
  IP     | EIP    | --      | Instruction Pointer (next instruction CS:IP)
  CS, DS, SS, ES            | Code, Data, Stack, Extra Segment Registers

=== FLAGS REGISTER ===
  CF (Carry)      Unsigned overflow / borrow
  ZF (Zero)       1 if result == 0 (or CMP operands are equal)
  SF (Sign)       1 if result is negative (MSB == 1)
  OF (Overflow)   Signed arithmetic overflow
  PF (Parity)     1 if low byte has even number of 1 bits
  AF (Aux Carry)  Carry between bit 3 and bit 4
  DF (Direction)  0 = increment SI/DI (CLD), 1 = decrement (STD)
""",
    ),
    (
        "Bitwise & CMP",
        """=== BITWISE INSTRUCTIONS (AND, OR, XOR, NOT, TEST) ===
Manipulate individual bits in operands (all except NOT update ZF, SF, PF
and clear CF, OF):

  AND dst, src    dst = dst & src
                  Clear bits (masking):
                    AND AL, 0DFh    ; Convert 'a'..'z' -> 'A'..'Z'
                    AND AL, 0Fh     ; Keep only lower 4 bits (nibble)

  OR  dst, src    dst = dst | src
                  Set bits (turn on):
                    OR  AL, 20h     ; Convert 'A'..'Z' -> 'a'..'z'

  XOR dst, src    dst = dst ^ src
                  Toggle bits or zero a register:
                    XOR AX, AX      ; Fast way to set AX = 0
                    XOR AL, 01h     ; Flip bit 0

  NOT dst         dst = ~dst
                  One's complement (flips all bits; flags unchanged).

  TEST op1, op2   Computes (op1 & op2) and sets flags ONLY (no write!):
                    TEST AL, 01h    ; Check if AL is odd/even
                    JZ   EVEN_NUM   ; Jump if bit 0 was 0

=== CMP (COMPARE) ===
  CMP op1, op2    Performs implied subtraction (op1 - op2) without
                  changing op1. Sets ZF, CF, SF, OF, PF, AF for the
                  conditional jump or LOOPZ/LOOPNZ that follows.

  Example (Assignment 4 style):
    MOV AL, NUM1
    CMP AL, NUM2
    JE  EQUAL
    JG  FIRST_GREATER
""",
    ),
    (
        "Jumps & Loops",
        """=== CONDITIONAL JUMPS (AFTER CMP / TEST / ARITHMETIC) ===

1. Flag-Value Jumps:
   JZ  / JNZ    Jump if Zero (ZF=1) / Not Zero (ZF=0)
   JC  / JNC    Jump if Carry (CF=1) / No Carry (CF=0)
   JO  / JNO    Jump if Overflow (OF=1) / No Overflow (OF=0)
   JS  / JNS    Jump if Sign / negative (SF=1) / Non-negative (SF=0)
   JP  / JNP    Jump if Parity Even (PF=1) / Parity Odd (PF=0)

2. Equality & Counter-Zero Jumps:
   JE  (JZ)     Jump if Equal (ZF=1)
   JNE (JNZ)    Jump if Not Equal (ZF=0)
   JCXZ         Jump if CX == 0  (16-bit 8086)
   JECXZ        Jump if ECX == 0 (32-bit 386+)

3. Signed Comparisons (use for signed numbers):
   JG  (JNLE)   Greater          (ZF=0 and SF=OF)
   JGE (JNL)    Greater or Equal (SF=OF)
   JL  (JNGE)   Less             (SF!=OF)
   JLE (JNG)    Less or Equal    (ZF=1 or SF!=OF)

4. Unsigned Comparisons (use for unsigned numbers / addresses):
   JA  (JNBE)   Above            (CF=0 and ZF=0)
   JAE (JNB)    Above or Equal   (CF=0)
   JB  (JNAE)   Below            (CF=1)
   JBE (JNA)    Below or Equal   (CF=1 or ZF=1)

=== CONDITIONAL & COUNTED LOOPS (USES CX) ===
   LOOP   lbl   CX = CX - 1; jump while CX != 0
   LOOPZ  lbl   (LOOPE)  CX = CX - 1; jump while CX != 0 AND ZF == 1
   LOOPNZ lbl   (LOOPNE) CX = CX - 1; jump while CX != 0 AND ZF == 0
""",
    ),
    (
        "Jump Table & Rules",
        """=== INDIRECT JUMP & JUMP TABLE (SWITCH / CASE) ===
Instead of jumping to a fixed label, JMP can jump to an address inside
a register (JMP BX) or a memory word (JMP MENU_TBL[BX]).

Example:
  .DATA
      MENU_TBL DW CASE_0, CASE_1, CASE_2
      M0 DB 'Case 0$'
      M1 DB 'Case 1$'
      M2 DB 'Case 2$'
  .CODE
      MOV BX, 1             ; Choice index (0, 1, or 2)
      SHL BX, 1             ; Multiply by 2 (each DW entry is 2 bytes)
      JMP MENU_TBL[BX]      ; Indirect jump to CASE_1

  CASE_0: LEA DX, M0
          JMP DONE
  CASE_1: LEA DX, M1
          JMP DONE
  CASE_2: LEA DX, M2
  DONE:   MOV AH, 09H
          INT 21H

=== ESSENTIAL 8086 RULES ===
1. Initialize DS:     MOV AX, @DATA  ->  MOV DS, AX
2. Shift/Rotate > 1:  Must load count in CL (MOV CL, 4 -> SHR AX, CL)
3. No PUSH immediate: Use MOV AX, 10 -> PUSH AX
4. No mem-to-mem MOV: Go via register (MOV AL, NUM1 -> MOV NUM2, AL)
5. Size prefixes:     Use BYTE PTR / WORD PTR when no register is present
6. 16-bit DIV prep:   Always XOR DX, DX before DIV BX
7. File I/O errors:   Check JC right after INT 21h 3Ch / 3Dh / 3Fh
8. Reverse POP order: PUSH AX, PUSH BX -> POP BX, POP AX before RET
""",
    ),
]


class SplashWindow(Gtk.Window):
    """Borderless startup splash with logo and author credits."""

    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_decorated(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(440, 360)
        self.set_resizable(False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(24)
        if os.path.isfile(ICON_PATH):
            try:
                from gi.repository import GdkPixbuf
                pb = GdkPixbuf.Pixbuf.new_from_file_at_size(ICON_PATH, 160, 160)
                box.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            except Exception:
                pass
        title = Gtk.Label()
        title.set_markup(f"<span size='x-large' weight='bold'>{APP_NAME}</span>")
        box.pack_start(title, False, False, 0)
        box.pack_start(Gtk.Label(label="8086 Assembler, Emulator & Debugger"), False, False, 0)
        credit = Gtk.Label()
        credit.set_markup(f"<b>Developed by {AUTHOR}</b>")
        box.pack_start(credit, False, False, 6)
        box.pack_start(Gtk.Label(label=f"GitHub: {GITHUB_URL}"), False, False, 0)
        box.pack_start(Gtk.Label(label=f"LinkedIn: {LINKEDIN_URL}"), False, False, 0)
        self.add(box)
        self.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
        self.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))


class SyntaxGuideWindow(Gtk.Window):
    """Tabbed Quick Syntax Guide (Beginner -> Intermediate -> Advanced -> Rules)."""

    def __init__(self, parent: "Emu8086Window"):
        super().__init__(title="8086 Quick Syntax Guide")
        self.set_transient_for(parent)
        self.set_default_size(780, 560)
        hb = Gtk.HeaderBar(title="8086 Quick Syntax Guide", subtitle="Structure, Registers, Bitwise, Jumps & Rules")
        hb.set_show_close_button(True)
        self.set_titlebar(hb)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.get_style_context().add_class("main-bg")
        box.set_border_width(8)
        self.add(box)

        nb = Gtk.Notebook()
        box.pack_start(nb, True, True, 0)

        for title, content in SYNTAX_GUIDE_TABS:
            buf = Gtk.TextBuffer()
            buf.set_text(content)
            tv = Gtk.TextView(buffer=buf)
            tv.set_editable(False)
            tv.set_cursor_visible(False)
            tv.set_left_margin(12)
            tv.set_top_margin(10)
            tv.override_font(Pango.FontDescription("Monospace 10"))
            if parent.dark_mode:
                tv.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
                tv.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))
            else:
                tv.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(1.0, 1.0, 1.0, 1.0))
                tv.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            sc.add(tv)
            nb.append_page(sc, Gtk.Label(label=title))

        close_btn = Gtk.Button(label="Close Guide")
        close_btn.connect("clicked", lambda *_: self.destroy())
        box.pack_end(close_btn, False, False, 0)


class TerminalWindow(Gtk.Window):
    """Detached, large-font Virtual DOS Terminal synced with the main console."""

    def __init__(self, parent: "Emu8086Window"):
        super().__init__(title="Virtual DOS Terminal")
        self.parent_win = parent
        self.set_default_size(920, 620)
        hb = Gtk.HeaderBar(title="Virtual DOS Terminal", subtitle="Large Readable View (INT 10h / INT 21h)")
        hb.set_show_close_button(True)
        self.set_titlebar(hb)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        root.get_style_context().add_class("main-bg")
        root.set_border_width(8)
        self.add(root)

        self.buf = Gtk.TextBuffer()
        start, end = parent.console_buf.get_bounds()
        self.buf.set_text(parent.console_buf.get_text(start, end, True))

        self.view = Gtk.TextView(buffer=self.buf)
        self.view.set_editable(False)
        self.view.set_cursor_visible(True)
        self.view.set_left_margin(12)
        self.view.set_top_margin(10)
        self.view.override_font(Pango.FontDescription("Monospace 13"))
        self.view.connect("key-press-event", parent.on_console_key)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.add(self.view)
        root.pack_start(sc, True, True, 0)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.in_entry = Gtk.Entry()
        self.in_entry.set_placeholder_text("Type input & press Enter (or click inside terminal above)...")
        self.in_entry.connect("activate", self.on_send)
        send_btn = Gtk.Button(label="Send + Enter")
        send_btn.get_style_context().add_class("btn-asm")
        send_btn.connect("clicked", self.on_send)
        clr_btn = Gtk.Button(label="Clear")
        clr_btn.connect("clicked", lambda *_: parent.console_clear())
        bar.pack_start(self.in_entry, True, True, 0)
        bar.pack_start(send_btn, False, False, 0)
        bar.pack_start(clr_btn, False, False, 0)
        root.pack_start(bar, False, False, 0)

        self.connect("destroy", self._on_close)

    def on_send(self, *_) -> None:
        if not self.parent_win.io:
            return
        text = self.in_entry.get_text()
        self.in_entry.set_text("")
        for ch in text:
            self.parent_win.io.push_key(ch)
        self.parent_win.io.push_key("\r")
        self.view.grab_focus()

    def _on_close(self, *_) -> None:
        self.parent_win.popout_term = None

    def append_text(self, text: str) -> None:
        end_iter = self.buf.get_end_iter()
        self.buf.insert(end_iter, text)
        mark = self.buf.create_mark(None, self.buf.get_end_iter(), False)
        self.view.scroll_to_mark(mark, 0.0, True, 0.0, 1.0)
        self.buf.delete_mark(mark)

    def clear_text(self) -> None:
        self.buf.set_text("")

    def backspace(self) -> None:
        end_iter = self.buf.get_end_iter()
        if end_iter.get_offset() > 0:
            prev = end_iter.copy()
            prev.backward_char()
            self.buf.delete(prev, end_iter)


class NotebookWindow(Gtk.Window):
    """Multi-note persistent student notebook stored in notes/<name>.txt."""

    def __init__(self, parent: "Emu8086Window", notes_dir: str):
        super().__init__(title="Student Notebook — Multiple Notes")
        self.set_transient_for(parent)
        self.set_default_size(840, 550)
        hb = Gtk.HeaderBar(title="Student Notebook", subtitle="Multiple Named Notes")
        hb.set_show_close_button(True)
        self.set_titlebar(hb)
        self.parent_win = parent
        self.notes_dir = notes_dir
        os.makedirs(self.notes_dir, exist_ok=True)
        self.current_note_path: str | None = None
        self._loading = False

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        root.get_style_context().add_class("main-bg")
        root.set_border_width(8)
        self.add(root)

        # Left sidebar: Note list + New/Delete
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.set_size_request(220, -1)
        left.get_style_context().add_class("card")
        root.pack_start(left, False, False, 0)

        lbl_list = Gtk.Label(label="SAVED NOTES", xalign=0)
        lbl_list.get_style_context().add_class("panel-title")
        left.pack_start(lbl_list, False, False, 0)

        self.new_entry = Gtk.Entry()
        self.new_entry.set_placeholder_text("New note name...")
        self.new_entry.connect("activate", self.on_new_note)
        left.pack_start(self.new_entry, False, False, 0)

        list_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        add_btn = Gtk.Button(label="+ New Note")
        add_btn.get_style_context().add_class("btn-asm")
        add_btn.connect("clicked", self.on_new_note)
        del_btn = Gtk.Button(label="Delete")
        del_btn.get_style_context().add_class("btn-stop")
        del_btn.connect("clicked", self.on_delete_note)
        list_btns.pack_start(add_btn, True, True, 0)
        list_btns.pack_start(del_btn, False, False, 0)
        left.pack_start(list_btns, False, False, 0)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self.on_row_selected)
        sc_list = Gtk.ScrolledWindow()
        sc_list.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc_list.add(self.listbox)
        left.pack_start(sc_list, True, True, 0)

        # Right editor: Title + Body + Save
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right.get_style_context().add_class("card")
        root.pack_start(right, True, True, 0)

        title_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl_t = Gtk.Label(label="Note Name:")
        lbl_t.get_style_context().add_class("reg-name")
        self.title_entry = Gtk.Entry()
        title_bar.pack_start(lbl_t, False, False, 0)
        title_bar.pack_start(self.title_entry, True, True, 0)
        right.pack_start(title_bar, False, False, 0)

        self.buf = Gtk.TextBuffer()
        tv = Gtk.TextView(buffer=self.buf)
        tv.set_left_margin(10)
        tv.set_top_margin(8)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.override_font(Pango.FontDescription("Monospace 10.5"))
        if parent.dark_mode:
            tv.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            tv.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))
        else:
            tv.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(1.0, 1.0, 1.0, 1.0))
            tv.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))

        sc_tv = Gtk.ScrolledWindow()
        sc_tv.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc_tv.add(tv)
        right.pack_start(sc_tv, True, True, 0)

        btn_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.status_lbl = Gtk.Label(label="", xalign=0)
        save_btn = Gtk.Button(label="Save Note")
        save_btn.get_style_context().add_class("btn-asm")
        save_btn.connect("clicked", lambda *_: self.save_current_note())
        close_btn = Gtk.Button(label="Save & Close")
        close_btn.connect("clicked", lambda *_: (self.save_current_note(), self.destroy()))
        btn_bar.pack_start(self.status_lbl, True, True, 0)
        btn_bar.pack_end(close_btn, False, False, 0)
        btn_bar.pack_end(save_btn, False, False, 0)
        right.pack_end(btn_bar, False, False, 0)

        self.connect("delete-event", lambda *_: (self.save_current_note(), False)[1])
        self._ensure_default_note()
        self.refresh_list()

    def _sanitize_name(self, name: str) -> str:
        clean = re.sub(r"[^A-Za-z0-9 _.-]", "", name).strip()
        return clean or "Untitled"

    def _ensure_default_note(self) -> None:
        files = [f for f in os.listdir(self.notes_dir) if f.endswith(".txt")]
        if not files:
            p = os.path.join(self.notes_dir, "General Notes.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write(
                    "# General COAL Notes\n"
                    "- Use '+ New Note' on the left to create topic-wise notes\n"
                    "  (e.g., Assignment 4, Bitwise Ops, Jumps & Loops, Viva Q&A).\n\n"
                )

    def refresh_list(self, select_path: str | None = None) -> None:
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        files = sorted(f for f in os.listdir(self.notes_dir) if f.endswith(".txt"))
        target_row = None
        for fname in files:
            full = os.path.join(self.notes_dir, fname)
            row = Gtk.ListBoxRow()
            row.note_path = full  # type: ignore[attr-defined]
            lbl = Gtk.Label(label=fname[:-4], xalign=0)
            lbl.set_margin_start(6)
            lbl.set_margin_top(4)
            lbl.set_margin_bottom(4)
            row.add(lbl)
            self.listbox.add(row)
            if select_path and os.path.abspath(full) == os.path.abspath(select_path):
                target_row = row
        self.listbox.show_all()
        if target_row is None and self.listbox.get_children():
            target_row = self.listbox.get_children()[0]
        if target_row is not None:
            self.listbox.select_row(target_row)

    def on_row_selected(self, _lb, row) -> None:
        if row is None:
            return
        if self.current_note_path and not self._loading:
            self.save_current_note(refresh=False)
        self._loading = True
        path = row.note_path  # type: ignore[attr-defined]
        self.current_note_path = path
        self.title_entry.set_text(os.path.basename(path)[:-4])
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            self.buf.set_text(f.read())
        self.status_lbl.set_text(f"Editing: {os.path.basename(path)}")
        self._loading = False

    def on_new_note(self, *_) -> None:
        if self.current_note_path:
            self.save_current_note(refresh=False)
        raw_name = self.new_entry.get_text().strip()
        self.new_entry.set_text("")
        name = self._sanitize_name(raw_name if raw_name else "New Note")
        path = os.path.join(self.notes_dir, f"{name}.txt")
        idx = 2
        while os.path.exists(path):
            path = os.path.join(self.notes_dir, f"{name} ({idx}).txt")
            idx += 1
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# {os.path.basename(path)[:-4]}\n\n")
        self.refresh_list(select_path=path)

    def on_delete_note(self, *_) -> None:
        if not self.current_note_path or not os.path.exists(self.current_note_path):
            return
        os.remove(self.current_note_path)
        self.current_note_path = None
        self._ensure_default_note()
        self.refresh_list()

    def save_current_note(self, refresh: bool = True) -> None:
        if not self.current_note_path:
            return
        new_name = self._sanitize_name(self.title_entry.get_text())
        new_path = os.path.join(self.notes_dir, f"{new_name}.txt")
        if os.path.abspath(new_path) != os.path.abspath(self.current_note_path):
            if not os.path.exists(new_path):
                if os.path.exists(self.current_note_path):
                    os.rename(self.current_note_path, new_path)
                self.current_note_path = new_path
        start, end = self.buf.get_bounds()
        with open(self.current_note_path, "w", encoding="utf-8") as f:
            f.write(self.buf.get_text(start, end, True))
        self.status_lbl.set_text(f"Saved: {os.path.basename(self.current_note_path)}")
        if refresh:
            self._loading = True
            self.refresh_list(select_path=self.current_note_path)
            self._loading = False


class GUIIOBackend(IOBackend):
    """Thread-safe I/O bridge between CPU8086 worker thread and GTK 3 UI."""

    def __init__(self, app: "Emu8086Window"):
        super().__init__(no_clear=False)
        self.app = app
        self.key_queue: queue.Queue[str | None] = queue.Queue()

    def stop(self) -> None:
        self.key_queue.put(None)

    def push_key(self, ch: str) -> None:
        self.key_queue.put(ch)

    def write(self, text: str) -> None:
        clean = text.replace("\r\n", "\n").replace("\r", "")
        GLib.idle_add(self.app.console_append, clean)

    def clear_screen(self) -> None:
        GLib.idle_add(self.app.console_clear)

    def set_cursor(self, row: int, col: int) -> None:
        pass

    def has_key(self) -> bool:
        return not self.key_queue.empty()

    def read_char(self, echo: bool) -> str:
        GLib.idle_add(self.app.set_waiting_input, True, "Press a key...")
        try:
            ch = self.key_queue.get()
        finally:
            GLib.idle_add(self.app.set_waiting_input, False, "Running")
        if ch is None:
            raise EOFError("Execution stopped")
        if echo:
            self.write("\n" if ch == "\r" else ch)
        return ch

    def read_line(self, max_len: int) -> str:
        GLib.idle_add(self.app.set_waiting_input, True, "Type line & Enter...")
        buf: list[str] = []
        try:
            while True:
                ch = self.key_queue.get()
                if ch is None:
                    raise EOFError("Execution stopped")
                if ch in ("\r", "\n"):
                    self.write("\n")
                    break
                if ch in ("\x08", "\x7f"):
                    if buf:
                        buf.pop()
                        GLib.idle_add(self.app.console_backspace)
                elif 32 <= ord(ch) < 127:
                    if max_len <= 0 or len(buf) < max_len - 1:
                        buf.append(ch)
                        self.write(ch)
        finally:
            GLib.idle_add(self.app.set_waiting_input, False, "Running")
        return "".join(buf)

    def beep(self, freq_hz: int) -> None:
        GLib.idle_add(self.app.trigger_beep, freq_hz)


class Emu8086Window(Gtk.Window):
    def __init__(self, initial_file: str | None = None):
        super().__init__(title="emu8086 Linux — 8086 Assembler & Debugger")
        self.set_default_size(1280, 820)
        self.headerbar = Gtk.HeaderBar(title="emu8086 Linux", subtitle="8086 Assembler & Debugger")
        self.headerbar.set_show_close_button(True)
        self.set_titlebar(self.headerbar)

        self.dark_mode = True
        self.css_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            self.css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        self.current_file: str | None = None
        self.cpu: CPU8086 | None = None
        self.io: GUIIOBackend | None = None
        self.worker: threading.Thread | None = None
        self.running = False
        self.stop_requested = False
        self.prev_regs: dict[str, int] = {}
        self._highlight_pending = False
        self.popout_term: TerminalWindow | None = None

        self._build_ui()
        self.apply_theme()
        self.connect("key-press-event", self.on_global_key)
        self.connect("destroy", self.on_destroy)

        if initial_file and os.path.isfile(initial_file):
            self.load_file(initial_file)
        else:
            self.load_sample()

    # --- UI Construction ---
    def _build_ui(self) -> None:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.get_style_context().add_class("main-bg")
        self.add(root)

        # Modern Top Action Bar (custom styled buttons -> 100% readable in both themes)
        topbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        topbar.get_style_context().add_class("topbar")
        root.pack_start(topbar, False, False, 0)

        def make_btn(label: str, cb, css_class: str | None = None, tip: str | None = None) -> Gtk.Button:
            b = Gtk.Button(label=label)
            if css_class:
                b.get_style_context().add_class(css_class)
            if tip:
                b.set_tooltip_text(tip)
            b.connect("clicked", cb)
            return b

        topbar.pack_start(make_btn("New", self.on_new, tip="New file (Ctrl+N)"), False, False, 0)
        topbar.pack_start(make_btn("Open", self.on_open, tip="Open .asm file (Ctrl+O)"), False, False, 0)
        topbar.pack_start(make_btn("Save", self.on_save, tip="Save .asm file (Ctrl+S)"), False, False, 0)

        topbar.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 4)

        topbar.pack_start(make_btn("Assemble  F7", self.on_assemble, "btn-asm", "Assemble source (F7)"), False, False, 0)
        topbar.pack_start(make_btn("Run  F5", self.on_run, "btn-run", "Run program (F5)"), False, False, 0)
        topbar.pack_start(make_btn("Step  F8", self.on_step, "btn-step", "Single step (F8)"), False, False, 0)
        topbar.pack_start(make_btn("Step Over  F9", self.on_step_over, "btn-step", "Step over CALL (F9)"), False, False, 0)
        topbar.pack_start(make_btn("Stop", self.on_stop, "btn-stop", "Stop execution"), False, False, 0)
        topbar.pack_start(make_btn("Reset", self.on_reset, tip="Reset CPU & memory"), False, False, 0)

        self.theme_btn = make_btn("Theme: Light", self.on_toggle_theme, tip="Switch between Dark & Light themes")
        topbar.pack_end(self.theme_btn, False, False, 0)
        topbar.pack_end(make_btn("About", self.on_about, tip="About this app and its author"), False, False, 4)
        topbar.pack_end(make_btn("Notebook", self.on_open_notebook, tip="Open persistent student notes"), False, False, 4)
        topbar.pack_end(make_btn("Syntax Guide", self.on_open_syntax_guide, tip="Open Beginner-to-Advanced 8086 Syntax Guide"), False, False, 4)

        # Main Paned: Top (Editor + Inspector) | Bottom (DOS Terminal)
        vpaned = Gtk.VPaned()
        vpaned.set_position(485)
        vpaned.set_margin_start(8)
        vpaned.set_margin_end(8)
        vpaned.set_margin_top(8)
        vpaned.set_margin_bottom(6)
        root.pack_start(vpaned, True, True, 0)

        hpaned = Gtk.HPaned()
        hpaned.set_position(810)
        vpaned.pack1(hpaned, True, False)

        # --- Left Card: Source Editor ---
        editor_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        editor_card.get_style_context().add_class("card")
        lbl_ed = Gtk.Label(label="ASSEMBLY EDITOR", xalign=0)
        lbl_ed.get_style_context().add_class("panel-title")
        editor_card.pack_start(lbl_ed, False, False, 0)

        self.editor_buf = Gtk.TextBuffer()
        self.exec_tag = self.editor_buf.create_tag("exec_line")
        self.kw_tag = self.editor_buf.create_tag("kw", weight=Pango.Weight.BOLD)
        self.reg_tag = self.editor_buf.create_tag("reg")
        self.str_tag = self.editor_buf.create_tag("str")
        self.num_tag = self.editor_buf.create_tag("num")
        self.cmt_tag = self.editor_buf.create_tag("cmt", style=Pango.Style.ITALIC)
        self.lbl_tag = self.editor_buf.create_tag("lbl", weight=Pango.Weight.BOLD)

        self.editor_buf.connect("changed", self.on_editor_changed)

        self.editor_view = Gtk.TextView(buffer=self.editor_buf)
        self.editor_view.set_cursor_visible(True)
        self.editor_view.override_font(Pango.FontDescription("Monospace 11"))
        self.editor_view.set_left_margin(10)
        self.editor_view.set_right_margin(10)
        self.editor_view.set_top_margin(6)

        ed_scroll = Gtk.ScrolledWindow()
        ed_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        ed_scroll.add(self.editor_view)
        editor_card.pack_start(ed_scroll, True, True, 0)
        hpaned.pack1(editor_card, True, False)

        # --- Right Card: Registers, Flags, Memory & Stack ---
        right_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right_card.get_style_context().add_class("card")
        right_card.set_margin_start(6)

        lbl_reg = Gtk.Label(label="REGISTERS", xalign=0)
        lbl_reg.get_style_context().add_class("panel-title")
        right_card.pack_start(lbl_reg, False, False, 0)

        reg_grid = Gtk.Grid(column_spacing=8, row_spacing=4)
        right_card.pack_start(reg_grid, False, False, 0)

        self.reg_labels: dict[str, Gtk.Label] = {}
        reg_order = [
            ("AX", "IP"), ("BX", "CS"), ("CX", "DS"), ("DX", "ES"),
            ("SI", "SS"), ("DI", "BP"), ("SP", None),
        ]
        for row_idx, (r1, r2) in enumerate(reg_order):
            for col_base, rname in ((0, r1), (2, r2)):
                if rname is None:
                    continue
                k = Gtk.Label(label=f"{rname}:", xalign=1)
                k.get_style_context().add_class("reg-name")
                v = Gtk.Label(label="0000", xalign=0.5)
                v.set_width_chars(6)
                v.get_style_context().add_class("reg-val")
                reg_grid.attach(k, col_base, row_idx, 1, 1)
                reg_grid.attach(v, col_base + 1, row_idx, 1, 1)
                self.reg_labels[rname] = v

        lbl_flg = Gtk.Label(label="FLAGS", xalign=0)
        lbl_flg.get_style_context().add_class("panel-title")
        right_card.pack_start(lbl_flg, False, False, 0)

        flg_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        right_card.pack_start(flg_box, False, False, 0)
        self.flag_labels: dict[str, Gtk.Label] = {}
        for fname in ("CF", "ZF", "SF", "OF", "PF", "AF", "DF"):
            f_lbl = Gtk.Label(label=f"{fname}=0")
            f_lbl.get_style_context().add_class("flag-off")
            flg_box.pack_start(f_lbl, True, True, 0)
            self.flag_labels[fname] = f_lbl

        notebook = Gtk.Notebook()
        right_card.pack_start(notebook, True, True, 0)

        # Tab 1: Memory
        mem_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        mem_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        mem_bar.set_margin_top(6)
        self.mem_entry = Gtk.Entry()
        self.mem_entry.set_text("DS:0000")
        self.mem_entry.connect("activate", self.on_inspect_mem)
        mem_btn = Gtk.Button(label="Inspect")
        mem_btn.connect("clicked", self.on_inspect_mem)
        mem_bar.pack_start(self.mem_entry, True, True, 0)
        mem_bar.pack_start(mem_btn, False, False, 0)
        mem_tab.pack_start(mem_bar, False, False, 0)

        self.mem_buf = Gtk.TextBuffer()
        self.mem_view = Gtk.TextView(buffer=self.mem_buf)
        self.mem_view.set_editable(False)
        self.mem_view.override_font(Pango.FontDescription("Monospace 9"))
        mem_scroll = Gtk.ScrolledWindow()
        mem_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        mem_scroll.add(self.mem_view)
        mem_tab.pack_start(mem_scroll, True, True, 0)
        notebook.append_page(mem_tab, Gtk.Label(label="Memory"))

        # Tab 2: Stack
        self.stack_buf = Gtk.TextBuffer()
        self.stack_view = Gtk.TextView(buffer=self.stack_buf)
        self.stack_view.set_editable(False)
        self.stack_view.override_font(Pango.FontDescription("Monospace 10"))
        stk_scroll = Gtk.ScrolledWindow()
        stk_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        stk_scroll.add(self.stack_view)
        notebook.append_page(stk_scroll, Gtk.Label(label="Stack (SS:SP)"))

        # Tab 3: Quick Tips
        self.tips_buf = Gtk.TextBuffer()
        self.tips_buf.set_text(QUICK_TIPS_TEXT)
        self.tips_view = Gtk.TextView(buffer=self.tips_buf)
        self.tips_view.set_editable(False)
        self.tips_view.set_cursor_visible(False)
        self.tips_view.set_left_margin(8)
        self.tips_view.set_top_margin(6)
        self.tips_view.override_font(Pango.FontDescription("Monospace 9"))
        tips_scroll = Gtk.ScrolledWindow()
        tips_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        tips_scroll.add(self.tips_view)
        notebook.append_page(tips_scroll, Gtk.Label(label="Quick Tips"))

        hpaned.pack2(right_card, False, False)

        # --- Bottom Card: Virtual DOS Terminal ---
        con_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        con_card.get_style_context().add_class("card")
        con_card.set_margin_top(6)

        con_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_con = Gtk.Label(label="VIRTUAL DOS TERMINAL", xalign=0)
        lbl_con.get_style_context().add_class("panel-title")
        con_hdr.pack_start(lbl_con, False, False, 0)

        self.input_badge = Gtk.Label(label="IDLE")
        self.input_badge.get_style_context().add_class("input-badge-idle")
        con_hdr.pack_start(self.input_badge, False, False, 0)

        clr_btn = Gtk.Button(label="Clear Terminal")
        clr_btn.connect("clicked", lambda *_: self.console_clear())
        con_hdr.pack_end(clr_btn, False, False, 0)
        pop_btn = Gtk.Button(label="Pop Out Terminal")
        pop_btn.connect("clicked", self.on_open_popout_terminal)
        con_hdr.pack_end(pop_btn, False, False, 4)
        con_card.pack_start(con_hdr, False, False, 0)

        self.console_buf = Gtk.TextBuffer()
        self.console_view = Gtk.TextView(buffer=self.console_buf)
        self.console_view.set_editable(False)
        self.console_view.set_cursor_visible(True)
        self.console_view.set_left_margin(10)
        self.console_view.set_top_margin(6)
        self.console_view.override_font(Pango.FontDescription("Monospace 11"))
        self.console_view.connect("key-press-event", self.on_console_key)

        con_scroll = Gtk.ScrolledWindow()
        con_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        con_scroll.add(self.console_view)
        con_card.pack_start(con_scroll, True, True, 0)

        in_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.in_entry = Gtk.Entry()
        self.in_entry.set_placeholder_text("Terminal Input: type command/filename & press Enter (or click inside terminal above)...")
        self.in_entry.connect("activate", self.on_send_input)
        send_btn = Gtk.Button(label="Send + Enter")
        send_btn.get_style_context().add_class("btn-asm")
        send_btn.connect("clicked", self.on_send_input)
        in_bar.pack_start(self.in_entry, True, True, 0)
        in_bar.pack_start(send_btn, False, False, 0)
        con_card.pack_start(in_bar, False, False, 0)

        vpaned.pack2(con_card, True, False)

        # Status Bar
        self.status_lbl = Gtk.Label(label="Ready. Press F7 to Assemble or F5 to Run.", xalign=0)
        self.status_lbl.get_style_context().add_class("status-bar")
        root.pack_start(self.status_lbl, False, False, 0)
        credits_lbl = Gtk.Label(label=CREDITS_LINE, xalign=0.5)
        credits_lbl.get_style_context().add_class("status-bar")
        root.pack_start(credits_lbl, False, False, 0)

    # --- Theme & Syntax Highlighting ---
    def apply_theme(self) -> None:
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", self.dark_mode)

        if self.dark_mode:
            self.css_provider.load_from_data(DARK_CSS)
            self.theme_btn.set_label("Theme: Light")
            self.editor_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.editor_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))
            self.mem_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.mem_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))
            self.stack_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.stack_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))
            self.tips_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.tips_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))
            self.console_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.console_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))

            self.exec_tag.set_property("background", "#452e06")
            self.kw_tag.set_property("foreground", "#818cf8")
            self.reg_tag.set_property("foreground", "#a5b4fc")
            self.str_tag.set_property("foreground", "#fbbf24")
            self.num_tag.set_property("foreground", "#f59e0b")
            self.cmt_tag.set_property("foreground", "#64748b")
            self.lbl_tag.set_property("foreground", "#fcd34d")
        else:
            self.css_provider.load_from_data(LIGHT_CSS)
            self.theme_btn.set_label("Theme: Dark")
            self.editor_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(1.0, 1.0, 1.0, 1.0))
            self.editor_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.mem_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(1.0, 1.0, 1.0, 1.0))
            self.mem_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.stack_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(1.0, 1.0, 1.0, 1.0))
            self.stack_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.tips_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(1.0, 1.0, 1.0, 1.0))
            self.tips_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.console_view.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.059, 0.090, 0.165, 1.0))
            self.console_view.override_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(0.945, 0.961, 0.976, 1.0))

            self.exec_tag.set_property("background", "#fef3c7")
            self.kw_tag.set_property("foreground", "#4f46e5")
            self.reg_tag.set_property("foreground", "#4338ca")
            self.str_tag.set_property("foreground", "#b45309")
            self.num_tag.set_property("foreground", "#d97706")
            self.cmt_tag.set_property("foreground", "#64748b")
            self.lbl_tag.set_property("foreground", "#92400e")

        self.highlight_syntax()

    def on_toggle_theme(self, *_) -> None:
        self.dark_mode = not self.dark_mode
        self.apply_theme()

    def on_about(self, *_) -> None:
        dlg = Gtk.AboutDialog(transient_for=self, modal=True)
        dlg.set_program_name(APP_NAME)
        dlg.set_version(APP_VERSION)
        dlg.set_comments("Educational 8086 assembler, emulator & step-by-step debugger.")
        dlg.set_authors([AUTHOR])
        dlg.set_copyright(f"Developed by {AUTHOR}")
        dlg.set_website(GITHUB_URL)
        dlg.set_website_label("GitHub: void-saim")
        dlg.add_credit_section("LinkedIn", [LINKEDIN_URL])
        dlg.set_license_type(Gtk.License.MIT_X11)
        if os.path.isfile(ICON_PATH):
            try:
                from gi.repository import GdkPixbuf
                dlg.set_logo(GdkPixbuf.Pixbuf.new_from_file_at_size(ICON_PATH, 96, 96))
            except Exception:
                pass
        dlg.run()
        dlg.destroy()

    def on_open_syntax_guide(self, *_) -> None:
        win = SyntaxGuideWindow(self)
        win.show_all()

    def on_open_notebook(self, *_) -> None:
        base_dir = os.path.dirname(self.current_file) if self.current_file else os.path.dirname(os.path.abspath(__file__))
        notes_dir = os.path.join(base_dir, "notes")
        win = NotebookWindow(self, notes_dir)
        win.show_all()

    def on_editor_changed(self, *_) -> None:
        if not self._highlight_pending:
            self._highlight_pending = True
            GLib.idle_add(self.highlight_syntax)

    def highlight_syntax(self) -> bool:
        self._highlight_pending = False
        start, end = self.editor_buf.get_bounds()
        for tag in (self.kw_tag, self.reg_tag, self.str_tag, self.num_tag, self.cmt_tag, self.lbl_tag):
            self.editor_buf.remove_tag(tag, start, end)

        text = self.editor_buf.get_text(start, end, True)
        for line_idx, line in enumerate(text.splitlines()):
            cmt_idx = -1
            in_sq = False
            in_dq = False
            for i, ch in enumerate(line):
                if ch == "'" and not in_dq:
                    in_sq = not in_sq
                elif ch == '"' and not in_sq:
                    in_dq = not in_dq
                elif ch == ";" and not in_sq and not in_dq:
                    cmt_idx = i
                    break

            code_part = line[:cmt_idx] if cmt_idx != -1 else line

            def apply_re(pattern, tag):
                for m in pattern.finditer(code_part):
                    it1 = self.editor_buf.get_iter_at_line_offset(line_idx, m.start())
                    it2 = self.editor_buf.get_iter_at_line_offset(line_idx, m.end())
                    self.editor_buf.apply_tag(tag, it1, it2)

            apply_re(KW_RE, self.kw_tag)
            apply_re(REG_RE, self.reg_tag)
            apply_re(NUM_RE, self.num_tag)
            apply_re(STR_RE, self.str_tag)

            lbl_m = re.match(r"^\s*([A-Za-z_@?$][A-Za-z0-9_@?$]*):", code_part)
            if lbl_m:
                it1 = self.editor_buf.get_iter_at_line_offset(line_idx, lbl_m.start(1))
                it2 = self.editor_buf.get_iter_at_line_offset(line_idx, lbl_m.end(1) + 1)
                self.editor_buf.apply_tag(self.lbl_tag, it1, it2)

            if cmt_idx != -1:
                it1 = self.editor_buf.get_iter_at_line_offset(line_idx, cmt_idx)
                it2 = self.editor_buf.get_iter_at_line_offset(line_idx, len(line))
                self.editor_buf.apply_tag(self.cmt_tag, it1, it2)
        return False

    # --- Global Shortcuts ---
    def on_global_key(self, _w, event) -> bool:
        kv = event.keyval
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        if kv == Gdk.KEY_F5:
            self.on_run()
            return True
        if kv == Gdk.KEY_F7:
            self.on_assemble()
            return True
        if kv == Gdk.KEY_F8:
            self.on_step()
            return True
        if kv == Gdk.KEY_F9:
            self.on_step_over()
            return True
        if ctrl and kv == Gdk.KEY_s:
            self.on_save()
            return True
        if ctrl and kv == Gdk.KEY_o:
            self.on_open()
            return True
        if ctrl and kv == Gdk.KEY_n:
            self.on_new()
            return True
        return False

    # --- File Operations ---
    def load_file(self, path: str) -> None:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            self.editor_buf.set_text(f.read())
        self.current_file = os.path.abspath(path)
        self.set_title(f"emu8086 Linux — {os.path.basename(path)}")
        self.set_status(f"Loaded {self.current_file}")

    def on_new(self, *_) -> None:
        self.on_stop()
        self.current_file = None
        self.editor_buf.set_text(
            ".MODEL SMALL\n.STACK 100h\n.DATA\n"
            "    msg DB 'Hello 8086!', 0Dh, 0Ah, '$'\n"
            ".CODE\nMAIN PROC\n    MOV AX, @DATA\n    MOV DS, AX\n"
            "    LEA DX, msg\n    MOV AH, 09h\n    INT 21h\n"
            "    MOV AX, 4C00h\n    INT 21h\nMAIN ENDP\nEND MAIN\n"
        )
        self.set_title("emu8086 Linux — Untitled")
        self.set_status("New file created.")

    def load_sample(self) -> None:
        """Show the built-in sample program in an unsaved editor (shown at startup)."""
        self.current_file = None
        self.editor_buf.set_text(SAMPLE_PROGRAM)
        self.set_title("emu8086 Linux — Sample Program (unsaved)")
        self.set_status("Sample program loaded. Press F7 to Assemble or F5 to Run. Use Open to load your own file.")

    def on_open(self, *_) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Open 8086 Assembly File",
            parent=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("Assembly Files (*.asm)")
        flt.add_pattern("*.asm")
        flt.add_pattern("*.ASM")
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.OK:
            self.load_file(dlg.get_filename())
        dlg.destroy()

    def on_save(self, *_) -> None:
        if not self.current_file:
            dlg = Gtk.FileChooserDialog(
                title="Save 8086 Assembly File",
                parent=self,
                action=Gtk.FileChooserAction.SAVE,
            )
            dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.OK)
            dlg.set_do_overwrite_confirmation(True)
            res = dlg.run()
            fn = dlg.get_filename()
            dlg.destroy()
            if res != Gtk.ResponseType.OK or not fn:
                return
            self.current_file = os.path.abspath(fn)
        start, end = self.editor_buf.get_bounds()
        with open(self.current_file, "w", encoding="utf-8") as f:
            f.write(self.editor_buf.get_text(start, end, True))
        self.set_title(f"emu8086 Linux — {os.path.basename(self.current_file)}")
        self.set_status(f"Saved {self.current_file}")

    # --- Terminal & Status Helpers ---
    def set_status(self, msg: str) -> None:
        self.status_lbl.set_text(msg)

    def set_waiting_input(self, waiting: bool, label_text: str) -> None:
        self.input_badge.set_text(label_text.upper())
        ctx = self.input_badge.get_style_context()
        if waiting:
            ctx.remove_class("input-badge-idle")
            ctx.add_class("input-badge-wait")
        else:
            ctx.remove_class("input-badge-wait")
            ctx.add_class("input-badge-idle")

    def on_open_popout_terminal(self, *_) -> None:
        if self.popout_term is not None:
            self.popout_term.present()
            return
        self.popout_term = TerminalWindow(self)
        self.popout_term.show_all()
        self.popout_term.view.grab_focus()

    def console_clear(self) -> None:
        self.console_buf.set_text("")
        if self.popout_term is not None:
            self.popout_term.clear_text()

    def console_append(self, text: str) -> None:
        end_iter = self.console_buf.get_end_iter()
        self.console_buf.insert(end_iter, text)
        mark = self.console_buf.create_mark(None, self.console_buf.get_end_iter(), False)
        self.console_view.scroll_to_mark(mark, 0.0, True, 0.0, 1.0)
        self.console_buf.delete_mark(mark)
        if self.popout_term is not None:
            self.popout_term.append_text(text)

    def console_backspace(self) -> None:
        end_iter = self.console_buf.get_end_iter()
        if end_iter.get_offset() > 0:
            prev = end_iter.copy()
            prev.backward_char()
            self.console_buf.delete(prev, end_iter)
        if self.popout_term is not None:
            self.popout_term.backspace()

    def trigger_beep(self, freq_hz: int) -> None:
        Gdk.beep()
        self.console_append(f"\n[PC SPEAKER ALERT: {freq_hz} Hz]\n")

    def on_console_key(self, _widget, event) -> bool:
        if not self.io:
            return False
        kv = event.keyval
        if kv in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.io.push_key("\r")
            return True
        if kv == Gdk.KEY_BackSpace:
            self.io.push_key("\x08")
            return True
        if event.string:
            self.io.push_key(event.string)
            return True
        return False

    def on_send_input(self, *_) -> None:
        if not self.io:
            return
        text = self.in_entry.get_text()
        self.in_entry.set_text("")
        for ch in text:
            self.io.push_key(ch)
        self.io.push_key("\r")
        self.console_view.grab_focus()

    # --- Assembly & Execution ---
    def _assemble_into_cpu(self) -> bool:
        self.on_stop()
        start, end = self.editor_buf.get_bounds()
        src = self.editor_buf.get_text(start, end, True)
        try:
            prog = assemble_source(src)
        except AsmError as e:
            self.set_status(f"Assembly Error: {e}")
            self.console_append(f"\n[ASSEMBLY ERROR] {e}\n")
            return False

        work_dir = os.path.dirname(self.current_file) if self.current_file else os.getcwd()
        self.io = GUIIOBackend(self)
        self.cpu = CPU8086(prog, work_dir=work_dir, debug=False, io=self.io)
        self.prev_regs = {}
        self.console_clear()
        self.set_waiting_input(False, "READY")
        self.refresh_inspector()
        self.set_status(f"Assembled OK: {len(prog.instructions)} instructions, {len(prog.data_bytes)} data bytes.")
        return True

    def on_assemble(self, *_) -> None:
        self._assemble_into_cpu()

    def on_reset(self, *_) -> None:
        self._assemble_into_cpu()

    def on_run(self, *_) -> None:
        if self.running:
            return
        if self.cpu is None or self.cpu.halted:
            if not self._assemble_into_cpu():
                return
        self.running = True
        self.stop_requested = False
        self.set_waiting_input(False, "RUNNING")
        self.set_status("Running... (type directly in Virtual DOS Terminal or use Input bar)")
        self.console_view.grab_focus()

        def worker_fn() -> None:
            try:
                while not self.stop_requested and self.cpu and not self.cpu.halted:
                    self.cpu.step()
            except EOFError:
                pass
            except Exception as e:
                GLib.idle_add(self.console_append, f"\n[RUNTIME ERROR] {e}\n")
            finally:
                if self.cpu:
                    self.cpu.close()
                GLib.idle_add(self._on_run_finished)

        self.worker = threading.Thread(target=worker_fn, daemon=True)
        self.worker.start()

    def _on_run_finished(self) -> None:
        self.running = False
        self.set_waiting_input(False, "HALTED" if (self.cpu and self.cpu.halted) else "PAUSED")
        self.refresh_inspector()
        if self.cpu and self.cpu.halted:
            self.set_status(f"Program halted (exit code {self.cpu.exit_code}).")
        else:
            self.set_status("Paused / Stopped.")

    def on_step(self, *_) -> None:
        if self.running:
            return
        if self.cpu is None or self.cpu.halted:
            if not self._assemble_into_cpu():
                return
        try:
            self.cpu.step()
        except Exception as e:
            self.console_append(f"\n[RUNTIME ERROR] {e}\n")
            self.cpu.halted = True
        self.refresh_inspector()
        if self.cpu.halted:
            self.set_waiting_input(False, "HALTED")
            self.set_status(f"Program halted (exit code {self.cpu.exit_code}).")

    def on_step_over(self, *_) -> None:
        if self.running:
            return
        if self.cpu is None or self.cpu.halted:
            if not self._assemble_into_cpu():
                return
        if self.cpu.ip < len(self.cpu.prog.instructions):
            insn = self.cpu.prog.instructions[self.cpu.ip]
            if insn.mnemonic == "CALL":
                target_sp = self.cpu.regs["SP"]
                target_ip = self.cpu.ip + 1
                self.running = True
                self.stop_requested = False

                def step_over_fn() -> None:
                    try:
                        while not self.stop_requested and self.cpu and not self.cpu.halted:
                            self.cpu.step()
                            if self.cpu.ip == target_ip and self.cpu.regs["SP"] == target_sp:
                                break
                    except Exception as e:
                        GLib.idle_add(self.console_append, f"\n[RUNTIME ERROR] {e}\n")
                    finally:
                        GLib.idle_add(self._on_run_finished)

                self.worker = threading.Thread(target=step_over_fn, daemon=True)
                self.worker.start()
                return
        self.on_step()

    def on_stop(self, *_) -> None:
        self.stop_requested = True
        if self.io:
            self.io.stop()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=0.3)
        self.running = False
        self.set_waiting_input(False, "STOPPED")
        if self.cpu:
            self.cpu.close()

    def refresh_inspector(self) -> None:
        if not self.cpu:
            return
        cur = {**self.cpu.regs, **self.cpu.segs, "IP": self.cpu.ip}
        for name, lbl in self.reg_labels.items():
            val = cur.get(name, 0)
            lbl.set_text(f"{val:04X}")
            ctx = lbl.get_style_context()
            if name in self.prev_regs and self.prev_regs[name] != val:
                ctx.remove_class("reg-val")
                ctx.add_class("reg-changed")
            else:
                ctx.remove_class("reg-changed")
                ctx.add_class("reg-val")
        self.prev_regs = cur

        flags = {
            "CF": self.cpu.cf, "ZF": self.cpu.zf, "SF": self.cpu.sf,
            "OF": self.cpu.of, "PF": self.cpu.pf, "AF": self.cpu.af, "DF": self.cpu.df,
        }
        for fname, fval in flags.items():
            lbl = self.flag_labels[fname]
            lbl.set_text(f"{fname}={fval}")
            ctx = lbl.get_style_context()
            ctx.remove_class("flag-on" if fval == 0 else "flag-off")
            ctx.add_class("flag-on" if fval == 1 else "flag-off")

        start, end = self.editor_buf.get_bounds()
        self.editor_buf.remove_tag(self.exec_tag, start, end)
        if not self.cpu.halted and 0 <= self.cpu.ip < len(self.cpu.prog.instructions):
            line_no = self.cpu.prog.instructions[self.cpu.ip].line_no
            if line_no > 0:
                it_start = self.editor_buf.get_iter_at_line(line_no - 1)
                it_end = it_start.copy()
                it_end.forward_to_line_end()
                self.editor_buf.apply_tag(self.exec_tag, it_start, it_end)
                self.editor_view.scroll_to_iter(it_start, 0.2, False, 0.0, 0.5)

        self.on_inspect_mem()
        self.refresh_stack()

    def refresh_stack(self) -> None:
        if not self.cpu:
            return
        ss = self.cpu.segs["SS"]
        sp = self.cpu.regs["SP"]
        lines = []
        for i in range(8):
            addr = (sp + i * 2) & 0xFFFF
            val = self.cpu.read_u16(ss, addr)
            marker = " <- SP" if i == 0 else ""
            lines.append(f"{ss:04X}:{addr:04X}  {val:04X}{marker}")
        self.stack_buf.set_text("\n".join(lines))

    def on_inspect_mem(self, *_) -> None:
        if not self.cpu:
            return
        txt = self.mem_entry.get_text().strip()
        try:
            seg_s, off_s = txt.split(":")
            seg_v = self.cpu.segs[seg_s.upper()] if seg_s.upper() in self.cpu.segs else int(seg_s, 16)
            off_v = int(off_s, 16)
            lines = []
            for row in range(6):
                base = (off_v + row * 16) & 0xFFFF
                bs = [self.cpu.read_u8(seg_v, (base + i) & 0xFFFF) for i in range(16)]
                hexs = " ".join(f"{b:02X}" for b in bs)
                asc = "".join(chr(b) if 32 <= b < 127 else "." for b in bs)
                lines.append(f"{seg_v:04X}:{base:04X}  {hexs}\n           |{asc}|")
            self.mem_buf.set_text("\n".join(lines))
        except Exception as e:
            self.mem_buf.set_text(f"Invalid address ({e})")

    def on_destroy(self, *_) -> None:
        self.on_stop()
        Gtk.main_quit()


def main() -> int:
    initial = sys.argv[1] if len(sys.argv) > 1 else None
    if os.path.isfile(ICON_PATH):
        try:
            Gtk.Window.set_default_icon_from_file(ICON_PATH)
        except Exception:
            pass
    splash = SplashWindow()
    splash.show_all()

    def _start() -> bool:
        win = Emu8086Window(initial_file=initial)
        win.show_all()
        splash.destroy()
        return False

    GLib.timeout_add(2000, _start)
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
