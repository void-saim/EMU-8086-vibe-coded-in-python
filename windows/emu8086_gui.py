#!/usr/bin/env python3
"""
emu8086_gui.py - Windows IDE & Debugger for 8086 Assembly (Tkinter edition)

Windows port of the GTK 3 "emu8086 Linux" IDE. Uses only the Python standard
library (tkinter ships with the python.org Windows installer), so no extra
packages are needed. Same features: dark/light themes, 8086 syntax
highlighting, live Registers/Flags/Memory/Stack inspector, Virtual DOS
Terminal, syntax guide and student notebook.

Developed by M. Saim - https://github.com/void-saim
"""
import os
import queue
import re
import shutil
import sys
import tempfile
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

LOG_PATH = os.path.join(tempfile.gettempdir(), "emu8086_error.log")


def _ensure_std_streams() -> None:
    """Give the process real std streams when it has no console.

    pythonw.exe (used by the Start Menu/Desktop shortcut and run.bat) and
    PyInstaller --windowed builds start with sys.stdin/stdout/stderr = None.
    The emulator core calls sys.stdin.isatty() when an I/O backend is created,
    which would then raise on every Assemble/Run/Step. Errors go to LOG_PATH.
    """
    if sys.stdin is None:
        sys.stdin = open(os.devnull, encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        try:
            sys.stderr = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
        except OSError:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")


_ensure_std_streams()

from emu8086_linux import AsmError, CPU8086, IOBackend, assemble_source  # noqa: E402

APP_NAME = "emu8086 for Windows"
APP_VERSION = "0.2.1"
AUTHOR = "M. Saim"
GITHUB_URL = "https://github.com/void-saim"
LINKEDIN_URL = "https://www.linkedin.com/in/saim-bhatti-a250b4376"
GITHUB_LABEL = "github.com/void-saim"
LINKEDIN_LABEL = "linkedin.com/in/saim-bhatti-a250b4376"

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

# When frozen with PyInstaller, bundled data files live in sys._MEIPASS.
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ICON_PNG = os.path.join(BASE_DIR, "emu8086_icon.png")
ICON_ICO = os.path.join(BASE_DIR, "emu8086_icon.ico")
LOGO_PNG = os.path.join(BASE_DIR, "emu8086_logo.png")

DARK = {
    "bg": "#0f172a", "surface": "#1e293b", "border": "#334155",
    "fg": "#f1f5f9", "muted": "#94a3b8", "dim": "#64748b",
    "accent": "#6366f1", "accent_hover": "#4f46e5", "link": "#818cf8",
    "text_bg": "#0f172a", "text_fg": "#f1f5f9", "caret": "#f59e0b",
    "btn": "#0f172a", "btn_fg": "#f1f5f9", "btn_hover": "#334155",
    "stop_fg": "#f59e0b",
    "hl_bg": "#452e06", "hl_fg": "#fbbf24", "wait_bg": "#f59e0b", "wait_fg": "#0f172a",
    "syn": {"exec": "#452e06", "kw": "#818cf8", "reg": "#a5b4fc", "str": "#fbbf24",
            "num": "#f59e0b", "cmt": "#64748b", "lbl": "#fcd34d"},
}
LIGHT = {
    "bg": "#f1f5f9", "surface": "#ffffff", "border": "#cbd5e1",
    "fg": "#0f172a", "muted": "#475569", "dim": "#94a3b8",
    "accent": "#4f46e5", "accent_hover": "#4338ca", "link": "#4f46e5",
    "text_bg": "#ffffff", "text_fg": "#0f172a", "caret": "#4f46e5",
    "btn": "#f1f5f9", "btn_fg": "#0f172a", "btn_hover": "#e2e8f0",
    "stop_fg": "#b45309",
    "hl_bg": "#fef3c7", "hl_fg": "#92400e", "wait_bg": "#f59e0b", "wait_fg": "#0f172a",
    "syn": {"exec": "#fef3c7", "kw": "#4f46e5", "reg": "#4338ca", "str": "#b45309",
            "num": "#d97706", "cmt": "#64748b", "lbl": "#92400e"},
}
# The DOS terminal stays dark in both themes (like a real DOS screen).
CONSOLE_BG = "#0f172a"
CONSOLE_FG = "#f1f5f9"


def _documents_dir() -> str:
    """Return the user's real Documents folder (handles OneDrive redirection)."""
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return buf.value
        except Exception:
            pass
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    return docs if os.path.isdir(docs) else os.path.expanduser("~")


def _init_workspace() -> str:
    """On Windows, keep user files in Documents\\emu8086 (writable, survives updates).

    Sample programs are copied there on first run. Elsewhere, use the app folder.
    """
    if sys.platform != "win32":
        return BASE_DIR
    ws = os.path.join(_documents_dir(), "emu8086")
    try:
        os.makedirs(ws, exist_ok=True)
        for name in ("fim_monitor.asm", "sample.txt"):
            src, dst = os.path.join(BASE_DIR, name), os.path.join(ws, name)
            if os.path.isfile(src) and not os.path.exists(dst):
                shutil.copy2(src, dst)
        ex_src, ex_dst = os.path.join(BASE_DIR, "examples"), os.path.join(ws, "examples")
        if os.path.isdir(ex_src) and not os.path.exists(ex_dst):
            shutil.copytree(ex_src, ex_dst)
        return ws
    except OSError:
        return BASE_DIR


def _prepare_windows_process() -> None:
    """Crisp text on high-DPI screens and a proper taskbar icon on Windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MSaim.emu8086.IDE")
    except Exception:
        pass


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


# ---------------------------------------------------------------------------
# Small UI helpers
# ---------------------------------------------------------------------------
def _pick_mono() -> str:
    families = set(tkfont.families())
    for fam in ("Consolas", "Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono", "Courier New"):
        if fam in families:
            return fam
    return "Courier"


def _pick_ui() -> str:
    families = set(tkfont.families())
    for fam in ("Segoe UI", "Cantarell", "DejaVu Sans", "Arial"):
        if fam in families:
            return fam
    return "TkDefaultFont"


def _load_photo(path: str, master: tk.Misc) -> tk.PhotoImage | None:
    if not os.path.isfile(path):
        return None
    try:
        return tk.PhotoImage(master=master, file=path)
    except tk.TclError:
        return None


class Tooltip:
    def __init__(self, widget: tk.Widget, text: str):
        self.widget, self.text = widget, text
        self.tip: tk.Toplevel | None = None
        self._job: str | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _e=None) -> None:
        self._job = self.widget.after(500, self._show)

    def _show(self) -> None:
        if self.tip is not None:
            return
        x = self.widget.winfo_rootx() + 10
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg="#1e293b", fg="#f1f5f9", relief="solid", bd=1,
                 padx=6, pady=3).pack()

    def _hide(self, _e=None) -> None:
        if self._job:
            self.widget.after_cancel(self._job)
            self._job = None
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None


# ---------------------------------------------------------------------------
# Splash screen
# ---------------------------------------------------------------------------
class SplashWindow:
    """Borderless startup splash with logo and author credits."""

    def __init__(self, root: tk.Tk):
        P = DARK
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=P["bg"], highlightthickness=2, highlightbackground=P["accent"])
        try:
            self.win.attributes("-topmost", True)
        except tk.TclError:
            pass
        ui = _pick_ui()
        body = tk.Frame(self.win, bg=P["bg"], padx=40, pady=26)
        body.pack()
        self.logo = _load_photo(LOGO_PNG, self.win) or _load_photo(ICON_PNG, self.win)
        if self.logo is not None:
            tk.Label(body, image=self.logo, bg=P["bg"]).pack(pady=(0, 10))
        tk.Label(body, text=APP_NAME, font=(ui, 18, "bold"), bg=P["bg"], fg=P["fg"]).pack()
        tk.Label(body, text="8086 Assembler, Emulator & Debugger", font=(ui, 10),
                 bg=P["bg"], fg=P["muted"]).pack(pady=(2, 12))
        tk.Label(body, text=f"Developed by {AUTHOR}", font=(ui, 12, "bold"),
                 bg=P["bg"], fg=P["hl_fg"]).pack()
        tk.Label(body, text=f"GitHub:  {GITHUB_URL}", font=(ui, 9), bg=P["bg"], fg=P["link"]).pack(pady=(6, 0))
        tk.Label(body, text=f"LinkedIn:  {LINKEDIN_URL}", font=(ui, 9), bg=P["bg"], fg=P["link"]).pack()
        tk.Label(body, text=f"Version {APP_VERSION}  -  Loading...", font=(ui, 8),
                 bg=P["bg"], fg=P["dim"]).pack(pady=(14, 0))
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        self.win.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
        self.win.update()

    def destroy(self) -> None:
        self.win.destroy()


# ---------------------------------------------------------------------------
# Secondary windows
# ---------------------------------------------------------------------------
class AboutWindow:
    def __init__(self, app: "Emu8086App"):
        P = app.pal
        self.win = tk.Toplevel(app.root)
        self.win.title(f"About {APP_NAME}")
        self.win.transient(app.root)
        self.win.resizable(False, False)
        self.win.configure(bg=P["surface"])
        body = tk.Frame(self.win, bg=P["surface"], padx=36, pady=24)
        body.pack()
        self.logo = _load_photo(ICON_PNG, self.win)
        if self.logo is not None:
            self.logo = self.logo.subsample(2, 2)
            tk.Label(body, image=self.logo, bg=P["surface"]).pack(pady=(0, 8))
        ui = app.ui_family
        tk.Label(body, text=APP_NAME, font=(ui, 16, "bold"), bg=P["surface"], fg=P["fg"]).pack()
        tk.Label(body, text=f"Version {APP_VERSION}", font=(ui, 9), bg=P["surface"], fg=P["muted"]).pack()
        tk.Label(body, text="Educational 8086 assembler, emulator & step-by-step debugger.",
                 font=(ui, 10), bg=P["surface"], fg=P["fg"]).pack(pady=(10, 10))
        tk.Label(body, text=f"Developed by {AUTHOR}", font=(ui, 12, "bold"),
                 bg=P["surface"], fg=P["accent"]).pack()
        for label, url in (("GitHub", GITHUB_URL), ("LinkedIn", LINKEDIN_URL)):
            app.make_link(body, f"{label}: {url}", url, bg=P["surface"]).pack(pady=(4, 0))
        tk.Label(body, text="License: MIT", font=(ui, 9), bg=P["surface"], fg=P["muted"]).pack(pady=(12, 8))
        b = app.make_button(body, "Close", self.win.destroy, "asm")
        b.pack()
        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        app.center_over_root(self.win)
        self.win.grab_set()
        b.focus_set()


class SyntaxGuideWindow:
    """Tabbed Quick Syntax Guide (Beginner -> Intermediate -> Advanced -> Rules)."""

    def __init__(self, app: "Emu8086App"):
        self.win = tk.Toplevel(app.root)
        self.win.title("8086 Quick Syntax Guide")
        self.win.geometry("800x580")
        self.win.transient(app.root)
        app.register(self.win, "bg")
        box = tk.Frame(self.win, padx=8, pady=8)
        app.register(box, "bg")
        box.pack(fill="both", expand=True)
        nb = ttk.Notebook(box)
        nb.pack(fill="both", expand=True)
        for title, content in SYNTAX_GUIDE_TABS:
            frame, txt = app.scrolled_text(nb, font=app.font_mono10, wrap="none")
            app.set_text(txt, content, readonly=True)
            nb.add(frame, text=title)
        app.make_button(box, "Close Guide", self.win.destroy).pack(fill="x", pady=(6, 0))


class TerminalWindow:
    """Detached, large-font Virtual DOS Terminal synced with the main console."""

    def __init__(self, app: "Emu8086App"):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("Virtual DOS Terminal - Large Readable View")
        self.win.geometry("920x620")
        app.register(self.win, "bg")
        root = tk.Frame(self.win, padx=8, pady=8)
        app.register(root, "bg")
        root.pack(fill="both", expand=True)
        frame, self.view = app.scrolled_text(root, role="console", font=app.font_mono13, wrap="char")
        frame.pack(fill="both", expand=True)
        app.set_text(self.view, app.console.get("1.0", "end-1c"), readonly=True)
        self.view.see("end")
        self.view.bind("<Key>", app.on_console_key)
        self.view.bind("<Button-1>", lambda _e: self.view.focus_set())
        bar = tk.Frame(root, pady=6)
        app.register(bar, "bg")
        bar.pack(fill="x")
        self.in_entry = app.make_entry(bar)
        self.in_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.in_entry.bind("<Return>", self.on_send)
        app.make_button(bar, "Send + Enter", self.on_send, "asm").pack(side="left", padx=(6, 0))
        app.make_button(bar, "Clear", app.console_clear).pack(side="left", padx=(6, 0))
        app.bind_shortcuts(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self.close)

    def on_send(self, *_) -> None:
        self.app.send_line(self.in_entry)
        self.view.focus_set()

    def close(self) -> None:
        self.app.popout_term = None
        self.win.destroy()

    def append_text(self, text: str) -> None:
        self.app.text_append(self.view, text)

    def clear_text(self) -> None:
        self.app.set_text(self.view, "", readonly=True)

    def backspace(self) -> None:
        self.app.text_backspace(self.view)


class NotebookWindow:
    """Multi-note persistent student notebook stored in notes/<name>.txt."""

    def __init__(self, app: "Emu8086App", notes_dir: str):
        self.app = app
        self.notes_dir = notes_dir
        os.makedirs(self.notes_dir, exist_ok=True)
        self.current_note_path: str | None = None
        self.paths: list[str] = []

        self.win = tk.Toplevel(app.root)
        self.win.title("Student Notebook - Multiple Notes")
        self.win.geometry("860x560")
        self.win.transient(app.root)
        app.register(self.win, "bg")
        root = tk.Frame(self.win, padx=8, pady=8)
        app.register(root, "bg")
        root.pack(fill="both", expand=True)

        left = app.make_card(root)
        left.pack(side="left", fill="y", padx=(0, 8))
        app.make_title(left, "SAVED NOTES").pack(anchor="w")
        self.new_entry = app.make_entry(left)
        self.new_entry.pack(fill="x", pady=(6, 4), ipady=3)
        self.new_entry.bind("<Return>", self.on_new_note)
        btns = tk.Frame(left)
        app.register(btns, "surface")
        btns.pack(fill="x")
        app.make_button(btns, "+ New Note", self.on_new_note, "asm").pack(side="left", fill="x", expand=True)
        app.make_button(btns, "Delete", self.on_delete_note, "stop").pack(side="left", padx=(4, 0))
        self.listbox = tk.Listbox(left, width=28, exportselection=False, relief="flat",
                                  highlightthickness=1, activestyle="none", font=app.font_ui)
        app.register(self.listbox, "list")
        self.listbox.pack(fill="both", expand=True, pady=(6, 0))
        self.listbox.bind("<<ListboxSelect>>", self.on_row_selected)

        right = app.make_card(root)
        right.pack(side="left", fill="both", expand=True)
        tb = tk.Frame(right)
        app.register(tb, "surface")
        tb.pack(fill="x")
        app.make_label(tb, "Note Name:", font=app.font_mono_bold).pack(side="left")
        self.title_entry = app.make_entry(tb)
        self.title_entry.pack(side="left", fill="x", expand=True, padx=(6, 0), ipady=3)
        frame, self.text = app.scrolled_text(right, font=app.font_mono10, wrap="word", undo=True)
        frame.pack(fill="both", expand=True, pady=6)
        bb = tk.Frame(right)
        app.register(bb, "surface")
        bb.pack(fill="x")
        self.status_lbl = app.make_label(bb, "")
        self.status_lbl.pack(side="left")
        app.make_button(bb, "Save & Close", self.close).pack(side="right")
        app.make_button(bb, "Save Note", lambda: self.save_current_note(), "asm").pack(side="right", padx=(0, 6))
        self.win.bind("<Control-s>", lambda _e: (self.save_current_note(), "break")[1])
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self._ensure_default_note()
        self.refresh_list()

    def close(self) -> None:
        self.save_current_note(refresh=False)
        self.win.destroy()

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
        files = sorted(f for f in os.listdir(self.notes_dir) if f.endswith(".txt"))
        self.paths = [os.path.join(self.notes_dir, f) for f in files]
        self.listbox.delete(0, "end")
        for f in files:
            self.listbox.insert("end", f[:-4])
        if not self.paths:
            return
        idx = 0
        if select_path:
            for i, p in enumerate(self.paths):
                if os.path.abspath(p) == os.path.abspath(select_path):
                    idx = i
                    break
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(idx)
        self.listbox.see(idx)
        target = self.paths[idx]
        if not self.current_note_path or os.path.abspath(target) != os.path.abspath(self.current_note_path):
            self._open_note(target)

    def _open_note(self, path: str) -> None:
        self.current_note_path = path
        self.title_entry.delete(0, "end")
        self.title_entry.insert(0, os.path.basename(path)[:-4])
        with open(path, encoding="utf-8", errors="replace") as f:
            self.app.set_text(self.text, f.read())
        self.text.edit_reset()
        self.status_lbl.configure(text=f"Editing: {os.path.basename(path)}")

    def on_row_selected(self, _e=None) -> None:
        sel = self.listbox.curselection()
        if not sel:
            return
        path = self.paths[sel[0]]
        if self.current_note_path and os.path.abspath(path) == os.path.abspath(self.current_note_path):
            return
        if self.current_note_path:
            self.save_current_note(refresh=False)
        self._open_note(path)

    def on_new_note(self, *_) -> None:
        if self.current_note_path:
            self.save_current_note(refresh=False)
        raw_name = self.new_entry.get().strip()
        self.new_entry.delete(0, "end")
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
        name = os.path.basename(self.current_note_path)[:-4]
        if not messagebox.askyesno("Delete Note", f"Delete note '{name}'?", parent=self.win):
            return
        os.remove(self.current_note_path)
        self.current_note_path = None
        self._ensure_default_note()
        self.refresh_list()

    def save_current_note(self, refresh: bool = True) -> None:
        if not self.current_note_path:
            return
        new_name = self._sanitize_name(self.title_entry.get())
        new_path = os.path.join(self.notes_dir, f"{new_name}.txt")
        if os.path.abspath(new_path) != os.path.abspath(self.current_note_path):
            if not os.path.exists(new_path):
                if os.path.exists(self.current_note_path):
                    os.rename(self.current_note_path, new_path)
                self.current_note_path = new_path
        with open(self.current_note_path, "w", encoding="utf-8") as f:
            f.write(self.text.get("1.0", "end-1c"))
        self.status_lbl.configure(text=f"Saved: {os.path.basename(self.current_note_path)}")
        if refresh:
            self.refresh_list(select_path=self.current_note_path)


# ---------------------------------------------------------------------------
# I/O bridge between the CPU worker thread and the Tk UI
# ---------------------------------------------------------------------------
class GUIIOBackend(IOBackend):
    """Thread-safe I/O bridge. Tk is not thread-safe, so every UI update is queued."""

    def __init__(self, app: "Emu8086App"):
        super().__init__(no_clear=False)
        self.app = app
        self.key_queue: queue.Queue[str | None] = queue.Queue()

    def stop(self) -> None:
        self.key_queue.put(None)

    def push_key(self, ch: str) -> None:
        self.key_queue.put(ch)

    def write(self, text: str) -> None:
        clean = text.replace("\r\n", "\n").replace("\r", "")
        self.app.ui_call(self.app.console_append, clean)

    def clear_screen(self) -> None:
        self.app.ui_call(self.app.console_clear)

    def set_cursor(self, row: int, col: int) -> None:
        pass

    def has_key(self) -> bool:
        return not self.key_queue.empty()

    def read_char(self, echo: bool) -> str:
        self.app.ui_call(self.app.set_waiting_input, True, "Press a key...")
        try:
            ch = self.key_queue.get()
        finally:
            self.app.ui_call(self.app.set_waiting_input, False, "Running")
        if ch is None:
            raise EOFError("Execution stopped")
        if echo:
            self.write("\n" if ch == "\r" else ch)
        return ch

    def read_line(self, max_len: int) -> str:
        self.app.ui_call(self.app.set_waiting_input, True, "Type line & Enter...")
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
                        self.app.ui_call(self.app.console_backspace)
                elif 32 <= ord(ch) < 127:
                    if max_len <= 0 or len(buf) < max_len - 1:
                        buf.append(ch)
                        self.write(ch)
        finally:
            self.app.ui_call(self.app.set_waiting_input, False, "Running")
        return "".join(buf)

    def beep(self, freq_hz: int) -> None:
        self.app.ui_call(self.app.trigger_beep, freq_hz)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class Emu8086App:
    def __init__(self, root: tk.Tk, initial_file: str | None = None):
        self.root = root
        self.workspace = _init_workspace()
        root.title(f"{APP_NAME} - 8086 Assembler & Debugger")
        root.geometry("1280x820")
        root.minsize(960, 600)

        self.dark_mode = True
        self.pal = DARK
        self.mono_family = _pick_mono()
        self.ui_family = _pick_ui()
        self.font_ui = tkfont.Font(root, family=self.ui_family, size=9)
        self.font_ui_bold = tkfont.Font(root, family=self.ui_family, size=9, weight="bold")
        self.font_title = tkfont.Font(root, family=self.ui_family, size=8, weight="bold")
        self.font_mono = tkfont.Font(root, family=self.mono_family, size=11)
        self.font_mono_bold = tkfont.Font(root, family=self.mono_family, size=10, weight="bold")
        self.font_mono_italic = tkfont.Font(root, family=self.mono_family, size=11, slant="italic")
        self.font_mono_kw = tkfont.Font(root, family=self.mono_family, size=11, weight="bold")
        self.font_mono9 = tkfont.Font(root, family=self.mono_family, size=9)
        self.font_mono10 = tkfont.Font(root, family=self.mono_family, size=10)
        self.font_mono13 = tkfont.Font(root, family=self.mono_family, size=13)

        self.style = ttk.Style(root)
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass

        self._themed: list[tuple[tk.Misc, str]] = []
        self.ui_queue: queue.Queue = queue.Queue()

        self.current_file: str | None = None
        self.cpu: CPU8086 | None = None
        self._assembled_src: str | None = None
        self.io: GUIIOBackend | None = None
        self.worker: threading.Thread | None = None
        self.running = False
        self.stop_requested = False
        self.prev_regs: dict[str, int] = {}
        self.changed_regs: set[str] = set()
        self.flag_vals: dict[str, int] = {}
        self._badge_waiting = False
        self._highlight_job: str | None = None
        self.popout_term: TerminalWindow | None = None

        self._build_ui()
        self.apply_theme()
        self.bind_shortcuts(root)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(20, self._pump_ui_queue)

        if initial_file and os.path.isfile(initial_file):
            self.load_file(initial_file)
        else:
            self.load_sample()

    # --- Thread-safe UI scheduling ---
    def ui_call(self, fn, *args) -> None:
        self.ui_queue.put((fn, args))

    def _pump_ui_queue(self) -> None:
        pending_text: list[str] = []
        try:
            for _ in range(5000):
                try:
                    fn, args = self.ui_queue.get_nowait()
                except queue.Empty:
                    break
                if fn == self.console_append:
                    pending_text.append(args[0])
                    continue
                if pending_text:
                    self.console_append("".join(pending_text))
                    pending_text = []
                fn(*args)
            if pending_text:
                self.console_append("".join(pending_text))
        except tk.TclError:
            return
        self.root.after(15, self._pump_ui_queue)

    # --- Themed widget factories ---
    def register(self, widget: tk.Misc, role: str) -> tk.Misc:
        self._themed.append((widget, role))
        self._paint(widget, role)
        return widget

    def _paint(self, w: tk.Misc, role: str) -> None:
        P = self.pal
        if role == "bg":
            w.configure(bg=P["bg"])
        elif role == "surface":
            w.configure(bg=P["surface"])
        elif role == "card":
            w.configure(bg=P["surface"], highlightbackground=P["border"], highlightcolor=P["border"])
        elif role == "label":
            w.configure(bg=P["surface"], fg=P["fg"])
        elif role == "title":
            w.configure(bg=P["surface"], fg=P["muted"])
        elif role == "regname":
            w.configure(bg=P["surface"], fg=P["muted"])
        elif role == "status":
            w.configure(bg=P["surface"], fg=P["muted"])
        elif role == "link":
            w.configure(bg=P["surface"], fg=P["link"], activebackground=P["surface"])
        elif role == "text":
            w.configure(bg=P["text_bg"], fg=P["text_fg"], insertbackground=P["caret"],
                        selectbackground=P["accent"], selectforeground="#ffffff",
                        highlightbackground=P["border"], highlightcolor=P["accent"])
        elif role == "console":
            w.configure(bg=CONSOLE_BG, fg=CONSOLE_FG, insertbackground="#f59e0b",
                        selectbackground="#6366f1", selectforeground="#ffffff",
                        highlightbackground=P["border"], highlightcolor=P["accent"])
        elif role == "entry":
            w.configure(bg=P["text_bg"], fg=P["text_fg"], insertbackground=P["caret"],
                        selectbackground=P["accent"], selectforeground="#ffffff",
                        highlightbackground=P["border"], highlightcolor=P["accent"])
        elif role == "list":
            w.configure(bg=P["text_bg"], fg=P["text_fg"], selectbackground=P["accent"],
                        selectforeground="#ffffff", highlightbackground=P["border"],
                        highlightcolor=P["accent"])
        elif role == "sash":
            w.configure(bg=P["bg"])
        elif role.startswith("btn:"):
            kind = role[4:]
            if kind in ("asm", "run"):
                bg, fg, hov, hov_fg, border = P["accent"], "#ffffff", P["accent_hover"], "#ffffff", P["link"]
            elif kind == "step":
                bg, fg, hov, hov_fg, border = P["surface"], P["fg"], P["btn_hover"], P["fg"], P["accent"]
            elif kind == "stop":
                bg, fg, hov, hov_fg, border = P["surface"], P["stop_fg"], "#f59e0b", "#0f172a", "#f59e0b"
            else:
                bg, fg, hov, hov_fg, border = P["btn"], P["btn_fg"], P["btn_hover"], P["btn_fg"], P["border"]
            w.configure(bg=bg, fg=fg, activebackground=hov, activeforeground=hov_fg,
                        highlightbackground=border, highlightcolor=border)
            w._colors = (bg, fg, hov, hov_fg)  # type: ignore[attr-defined]

    def make_button(self, parent, text: str, cmd, kind: str = "normal", tip: str | None = None) -> tk.Button:
        b = tk.Button(parent, text=text, command=cmd, relief="flat", bd=0, padx=10, pady=4,
                      cursor="hand2", font=self.font_ui_bold, highlightthickness=1)
        self.register(b, f"btn:{kind}")

        def enter(_e):
            c = getattr(b, "_colors", None)
            if c:
                b.configure(bg=c[2], fg=c[3])

        def leave(_e):
            c = getattr(b, "_colors", None)
            if c:
                b.configure(bg=c[0], fg=c[1])

        b.bind("<Enter>", enter, add="+")
        b.bind("<Leave>", leave, add="+")
        if tip:
            Tooltip(b, tip)
        return b

    def make_label(self, parent, text: str, role: str = "label", font=None, **kw) -> tk.Label:
        lbl = tk.Label(parent, text=text, font=font or self.font_ui, **kw)
        self.register(lbl, role)
        return lbl

    def make_title(self, parent, text: str) -> tk.Label:
        return self.make_label(parent, text, role="title", font=self.font_title)

    def make_entry(self, parent) -> tk.Entry:
        e = tk.Entry(parent, relief="flat", highlightthickness=1, font=self.font_ui)
        self.register(e, "entry")
        return e

    def make_card(self, parent) -> tk.Frame:
        f = tk.Frame(parent, padx=8, pady=6, highlightthickness=1)
        self.register(f, "card")
        return f

    def make_link(self, parent, text: str, url: str, bg: str | None = None) -> tk.Label:
        f = tkfont.Font(self.root, family=self.ui_family, size=9, underline=True)
        lbl = tk.Label(parent, text=text, font=f, cursor="hand2")
        if bg is None:
            self.register(lbl, "link")
        else:
            lbl.configure(bg=bg, fg=self.pal["link"])
        lbl.bind("<Button-1>", lambda _e: webbrowser.open(url))
        return lbl

    def scrolled_text(self, parent, role: str = "text", font=None, wrap: str = "none", **kw):
        frame = tk.Frame(parent)
        self.register(frame, "surface")
        txt = tk.Text(frame, font=font or self.font_mono, relief="flat", bd=0, highlightthickness=1,
                      padx=8, pady=6, wrap=wrap, **kw)
        vs = ttk.Scrollbar(frame, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=vs.set)
        txt.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        if wrap == "none":
            hs = ttk.Scrollbar(frame, orient="horizontal", command=txt.xview)
            txt.configure(xscrollcommand=hs.set)
            hs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.register(txt, role)
        return frame, txt

    # --- Text helpers ---
    @staticmethod
    def set_text(txt: tk.Text, content: str, readonly: bool = False) -> None:
        txt.configure(state="normal")
        txt.delete("1.0", "end")
        txt.insert("1.0", content)
        if readonly:
            txt.configure(state="disabled")

    @staticmethod
    def text_append(txt: tk.Text, content: str) -> None:
        txt.configure(state="normal")
        txt.insert("end", content)
        txt.configure(state="disabled")
        txt.see("end")

    @staticmethod
    def text_backspace(txt: tk.Text) -> None:
        if txt.compare("end-1c", ">", "1.0"):
            txt.configure(state="normal")
            txt.delete("end-2c", "end-1c")
            txt.configure(state="disabled")

    def center_over_root(self, win: tk.Toplevel) -> None:
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 3
        win.geometry(f"+{max(0, x)}+{max(0, y)}")

    # --- UI Construction ---
    def _build_ui(self) -> None:
        root = self.root
        self.register(root, "bg")

        # Top action bar
        topbar = tk.Frame(root, padx=8, pady=6)
        self.register(topbar, "surface")
        topbar.pack(side="top", fill="x")
        mb = self.make_button
        for text, cb, kind, tip in (
            ("New", self.on_new, "normal", "New file (Ctrl+N)"),
            ("Open", self.on_open, "normal", "Open .asm file (Ctrl+O)"),
            ("Save", self.on_save, "normal", "Save .asm file (Ctrl+S)"),
            (None, None, None, None),
            ("Assemble  F7", self.on_assemble, "asm", "Assemble source (F7)"),
            ("Run  F5", self.on_run, "run", "Run program (F5)"),
            ("Step  F8", self.on_step, "step", "Single step (F8)"),
            ("Step Over  F9", self.on_step_over, "step", "Step over CALL (F9)"),
            ("Stop", self.on_stop, "stop", "Stop execution"),
            ("Reset", self.on_reset, "normal", "Reset CPU & memory"),
        ):
            if text is None:
                sep = tk.Frame(topbar, width=1)
                self.register(sep, "sash")
                sep.pack(side="left", fill="y", padx=8)
                continue
            mb(topbar, text, cb, kind, tip).pack(side="left", padx=(0, 6))
        self.theme_btn = mb(topbar, "Theme: Light", self.on_toggle_theme, tip="Switch between Dark & Light themes")
        self.theme_btn.pack(side="right")
        mb(topbar, "About", self.on_about, tip="About this app and its author").pack(side="right", padx=(0, 6))
        mb(topbar, "Notebook", self.on_open_notebook, tip="Open persistent student notes").pack(side="right", padx=(0, 6))
        mb(topbar, "Syntax Guide", self.on_open_syntax_guide,
           tip="Open Beginner-to-Advanced 8086 Syntax Guide").pack(side="right", padx=(0, 6))

        # Bottom bars (packed before the panes so they always stay visible)
        credits = tk.Frame(root, pady=3)
        self.register(credits, "surface")
        credits.pack(side="bottom", fill="x")
        inner = tk.Frame(credits)
        self.register(inner, "surface")
        inner.pack()
        self.make_label(inner, f"Developed by {AUTHOR}", role="status", font=self.font_ui_bold).pack(side="left")
        self.make_label(inner, "  |  GitHub: ", role="status").pack(side="left")
        self.make_link(inner, GITHUB_LABEL, GITHUB_URL).pack(side="left")
        self.make_label(inner, "  |  LinkedIn: ", role="status").pack(side="left")
        self.make_link(inner, LINKEDIN_LABEL, LINKEDIN_URL).pack(side="left")

        self.status_lbl = self.make_label(root, "Ready. Press F7 to Assemble or F5 to Run.",
                                          role="status", font=self.font_mono9, anchor="w", padx=10, pady=4)
        self.status_lbl.pack(side="bottom", fill="x")

        # Panes: top (editor | inspector), bottom (terminal)
        vpaned = tk.PanedWindow(root, orient="vertical", sashwidth=6, bd=0, showhandle=False)
        self.register(vpaned, "sash")
        vpaned.pack(side="top", fill="both", expand=True, padx=8, pady=(8, 6))
        hpaned = tk.PanedWindow(vpaned, orient="horizontal", sashwidth=6, bd=0, showhandle=False)
        self.register(hpaned, "sash")
        vpaned.add(hpaned, height=560, stretch="always", minsize=420)

        # Editor card
        editor_card = self.make_card(hpaned)
        self.make_title(editor_card, "ASSEMBLY EDITOR").pack(anchor="w")
        ed_frame, self.editor = self.scrolled_text(editor_card, undo=True, autoseparators=True, maxundo=-1)
        ed_frame.pack(fill="both", expand=True, pady=(2, 0))
        self.editor.configure(tabs=(self.font_mono.measure("    "),))
        # Creation order sets priority: later tags win, so comments override keywords.
        for name in ("kw", "reg", "num", "str", "lbl", "cmt"):
            self.editor.tag_configure(name)
        for name, font in (("kw", self.font_mono_kw), ("lbl", self.font_mono_kw),
                           ("cmt", self.font_mono_italic)):
            self.editor.tag_configure(name, font=font)
        self.editor.tag_configure("exec_line")
        self.editor.tag_lower("exec_line")
        self.editor.bind("<<Modified>>", self.on_editor_changed)
        for seq, fn in (("<Control-o>", self.on_open), ("<Control-O>", self.on_open),
                        ("<Control-n>", self.on_new), ("<Control-N>", self.on_new),
                        ("<Control-s>", self.on_save), ("<Control-S>", self.on_save)):
            self.editor.bind(seq, lambda _e, f=fn: (f(), "break")[1])
        hpaned.add(editor_card, width=740, stretch="always", minsize=300)

        # Inspector card
        right = self.make_card(hpaned)
        self.make_title(right, "REGISTERS").pack(anchor="w")
        reg_grid = tk.Frame(right)
        self.register(reg_grid, "surface")
        reg_grid.pack(anchor="w", pady=(4, 6))
        self.reg_labels: dict[str, tk.Label] = {}
        reg_order = [("AX", "IP"), ("BX", "CS"), ("CX", "DS"), ("DX", "ES"),
                     ("SI", "SS"), ("DI", "BP"), ("SP", None)]
        for r, (r1, r2) in enumerate(reg_order):
            for c, name in ((0, r1), (2, r2)):
                if name is None:
                    continue
                self.make_label(reg_grid, f"{name}:", role="regname", font=self.font_mono_bold,
                                anchor="e").grid(row=r, column=c, sticky="e", padx=(8 if c else 0, 4), pady=2)
                v = tk.Label(reg_grid, text="0000", width=6, font=self.font_mono10, relief="flat",
                             highlightthickness=1, padx=4, pady=1)
                v.grid(row=r, column=c + 1, sticky="w", pady=2)
                self.reg_labels[name] = v

        self.make_title(right, "FLAGS").pack(anchor="w")
        flg = tk.Frame(right)
        self.register(flg, "surface")
        flg.pack(fill="x", pady=(4, 6))
        self.flag_labels: dict[str, tk.Label] = {}
        for i, fname in enumerate(("CF", "ZF", "SF", "OF", "PF", "AF", "DF")):
            lbl = tk.Label(flg, text=f"{fname}=0", font=self.font_mono9, highlightthickness=1, padx=3, pady=2)
            lbl.grid(row=0, column=i, sticky="ew", padx=2)
            flg.columnconfigure(i, weight=1)
            self.flag_labels[fname] = lbl
            self.flag_vals[fname] = 0

        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True)
        mem_tab = tk.Frame(nb)
        self.register(mem_tab, "surface")
        mem_bar = tk.Frame(mem_tab, pady=6)
        self.register(mem_bar, "surface")
        mem_bar.pack(fill="x")
        self.mem_entry = self.make_entry(mem_bar)
        self.mem_entry.insert(0, "DS:0000")
        self.mem_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.mem_entry.bind("<Return>", self.on_inspect_mem)
        self.make_button(mem_bar, "Inspect", self.on_inspect_mem).pack(side="left", padx=(4, 0))
        mframe, self.mem_view = self.scrolled_text(mem_tab, font=self.font_mono9, state="disabled")
        mframe.pack(fill="both", expand=True)
        nb.add(mem_tab, text="Memory")
        sframe, self.stack_view = self.scrolled_text(nb, font=self.font_mono10, state="disabled")
        nb.add(sframe, text="Stack (SS:SP)")
        tframe, self.tips_view = self.scrolled_text(nb, font=self.font_mono9)
        self.set_text(self.tips_view, QUICK_TIPS_TEXT, readonly=True)
        nb.add(tframe, text="Quick Tips")
        hpaned.add(right, width=510, stretch="never", minsize=380)

        # Terminal card
        con = self.make_card(vpaned)
        hdr = tk.Frame(con)
        self.register(hdr, "surface")
        hdr.pack(fill="x")
        self.make_title(hdr, "VIRTUAL DOS TERMINAL").pack(side="left")
        self.input_badge = tk.Label(hdr, text="IDLE", font=self.font_title, padx=8, pady=1, highlightthickness=1)
        self.input_badge.pack(side="left", padx=8)
        self.make_button(hdr, "Clear Terminal", self.console_clear).pack(side="right")
        self.make_button(hdr, "Pop Out Terminal", self.on_open_popout_terminal).pack(side="right", padx=(0, 6))
        cframe, self.console = self.scrolled_text(con, role="console", wrap="char", state="disabled")
        cframe.pack(fill="both", expand=True, pady=6)
        self.console.bind("<Key>", self.on_console_key)
        self.console.bind("<Button-1>", lambda _e: self.console.focus_set())
        in_bar = tk.Frame(con)
        self.register(in_bar, "surface")
        in_bar.pack(fill="x")
        self.in_entry = self.make_entry(in_bar)
        self.in_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.in_entry.bind("<Return>", self.on_send_input)
        Tooltip(self.in_entry, "Terminal Input: type command/filename & press Enter "
                               "(or click inside the terminal above and type)")
        self.make_button(in_bar, "Send + Enter", self.on_send_input, "asm").pack(side="left", padx=(6, 0))
        vpaned.add(con, stretch="always", minsize=140)

    # --- Theme & Syntax Highlighting ---
    def apply_theme(self) -> None:
        self.pal = P = DARK if self.dark_mode else LIGHT
        alive = []
        for w, role in self._themed:
            try:
                self._paint(w, role)
                alive.append((w, role))
            except tk.TclError:
                pass  # widget belonged to a closed window
        self._themed = alive

        s = self.style
        s.configure("TNotebook", background=P["surface"], borderwidth=0, tabmargins=(0, 2, 0, 0))
        s.configure("TNotebook.Tab", background=P["surface"], foreground=P["muted"], padding=(12, 4),
                    borderwidth=0, font=(self.ui_family, 9, "bold"))
        s.map("TNotebook.Tab", background=[("selected", P["bg"])], foreground=[("selected", P["fg"])])
        for orient in ("Vertical", "Horizontal"):
            s.configure(f"{orient}.TScrollbar", background=P["btn_hover"], troughcolor=P["surface"],
                        bordercolor=P["surface"], arrowcolor=P["muted"], lightcolor=P["btn_hover"],
                        darkcolor=P["btn_hover"], gripcount=0)
            s.map(f"{orient}.TScrollbar", background=[("active", P["accent"])])

        syn = P["syn"]
        self.editor.tag_configure("exec_line", background=syn["exec"])
        for tag in ("kw", "reg", "str", "num", "cmt", "lbl"):
            self.editor.tag_configure(tag, foreground=syn[tag])
        self.theme_btn.configure(text="Theme: Light" if self.dark_mode else "Theme: Dark")
        self._paint_regs()
        self._paint_flags()
        self._paint_badge()
        self.highlight_syntax()

    def _paint_regs(self) -> None:
        P = self.pal
        for name, lbl in self.reg_labels.items():
            if name in self.changed_regs:
                lbl.configure(bg=P["hl_bg"], fg=P["hl_fg"], highlightbackground="#f59e0b")
            else:
                lbl.configure(bg=P["text_bg"], fg=P["text_fg"], highlightbackground=P["border"])

    def _paint_flags(self) -> None:
        P = self.pal
        for name, lbl in self.flag_labels.items():
            if self.flag_vals.get(name):
                lbl.configure(bg=P["hl_bg"], fg=P["hl_fg"], highlightbackground="#f59e0b")
            else:
                lbl.configure(bg=P["text_bg"], fg=P["dim"], highlightbackground=P["border"])

    def _paint_badge(self) -> None:
        P = self.pal
        if self._badge_waiting:
            self.input_badge.configure(bg=P["wait_bg"], fg=P["wait_fg"], highlightbackground=P["wait_bg"])
        else:
            self.input_badge.configure(bg=P["text_bg"], fg=P["muted"], highlightbackground=P["border"])

    def on_toggle_theme(self, *_) -> None:
        self.dark_mode = not self.dark_mode
        self.apply_theme()

    def on_about(self, *_) -> None:
        AboutWindow(self)

    def on_open_syntax_guide(self, *_) -> None:
        SyntaxGuideWindow(self)

    def on_open_notebook(self, *_) -> None:
        base_dir = os.path.dirname(self.current_file) if self.current_file else self.workspace
        NotebookWindow(self, os.path.join(base_dir, "notes"))

    def on_editor_changed(self, *_) -> None:
        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        if self._highlight_job is None:
            self._highlight_job = self.root.after(120, self.highlight_syntax)

    def highlight_syntax(self) -> None:
        self._highlight_job = None
        ed = self.editor
        for tag in ("kw", "reg", "str", "num", "cmt", "lbl"):
            ed.tag_remove(tag, "1.0", "end")
        text = ed.get("1.0", "end-1c")
        for line_idx, line in enumerate(text.splitlines(), start=1):
            cmt_idx = -1
            in_sq = in_dq = False
            for i, ch in enumerate(line):
                if ch == "'" and not in_dq:
                    in_sq = not in_sq
                elif ch == '"' and not in_sq:
                    in_dq = not in_dq
                elif ch == ";" and not in_sq and not in_dq:
                    cmt_idx = i
                    break
            code_part = line[:cmt_idx] if cmt_idx != -1 else line
            for pattern, tag in ((KW_RE, "kw"), (REG_RE, "reg"), (NUM_RE, "num"), (STR_RE, "str")):
                for m in pattern.finditer(code_part):
                    ed.tag_add(tag, f"{line_idx}.{m.start()}", f"{line_idx}.{m.end()}")
            lbl_m = re.match(r"^\s*([A-Za-z_@?$][A-Za-z0-9_@?$]*):", code_part)
            if lbl_m:
                ed.tag_add("lbl", f"{line_idx}.{lbl_m.start(1)}", f"{line_idx}.{lbl_m.end(1) + 1}")
            if cmt_idx != -1:
                ed.tag_add("cmt", f"{line_idx}.{cmt_idx}", f"{line_idx}.{len(line)}")

    # --- Global Shortcuts ---
    def bind_shortcuts(self, win: tk.Misc) -> None:
        for seq, fn in (("<F5>", self.on_run), ("<F7>", self.on_assemble), ("<F8>", self.on_step),
                        ("<F9>", self.on_step_over)):
            win.bind(seq, lambda _e, f=fn: (f(), "break")[1])
        if win is self.root:
            for seq, fn in (("<Control-s>", self.on_save), ("<Control-S>", self.on_save),
                            ("<Control-o>", self.on_open), ("<Control-O>", self.on_open),
                            ("<Control-n>", self.on_new), ("<Control-N>", self.on_new)):
                win.bind(seq, lambda _e, f=fn: (f(), "break")[1])

    # --- File Operations ---
    def load_file(self, path: str) -> None:
        self.on_stop()
        self.cpu = None
        with open(path, encoding="utf-8", errors="replace") as f:
            self.set_text(self.editor, f.read())
        self.editor.edit_reset()
        self.editor.mark_set("insert", "1.0")
        self.editor.see("1.0")
        self.current_file = os.path.abspath(path)
        self.root.title(f"{APP_NAME} - {os.path.basename(path)}")
        self.set_status(f"Loaded {self.current_file}")
        self.highlight_syntax()

    def on_new(self, *_) -> None:
        self.on_stop()
        self.cpu = None
        self.current_file = None
        self.set_text(
            self.editor,
            ".MODEL SMALL\n.STACK 100h\n.DATA\n"
            "    msg DB 'Hello 8086!', 0Dh, 0Ah, '$'\n"
            ".CODE\nMAIN PROC\n    MOV AX, @DATA\n    MOV DS, AX\n"
            "    LEA DX, msg\n    MOV AH, 09h\n    INT 21h\n"
            "    MOV AX, 4C00h\n    INT 21h\nMAIN ENDP\nEND MAIN\n",
        )
        self.editor.edit_reset()
        self.root.title(f"{APP_NAME} - Untitled")
        self.set_status("New file created.")
        self.highlight_syntax()

    def load_sample(self) -> None:
        """Show the built-in sample program in an unsaved editor (shown at startup)."""
        self.on_stop()
        self.cpu = None
        self.current_file = None
        self.set_text(self.editor, SAMPLE_PROGRAM)
        self.editor.edit_reset()
        self.root.title(f"{APP_NAME} - Sample Program (unsaved)")
        self.set_status("Sample program loaded. Press F7 to Assemble or F5 to Run. Use Open to load your own file.")
        self.highlight_syntax()

    def _initial_dir(self) -> str:
        return os.path.dirname(self.current_file) if self.current_file else self.workspace

    def on_open(self, *_) -> None:
        fn = filedialog.askopenfilename(
            parent=self.root, title="Open 8086 Assembly File", initialdir=self._initial_dir(),
            filetypes=[("Assembly Files", "*.asm *.ASM"), ("All Files", "*.*")],
        )
        if fn:
            self.load_file(fn)

    def on_save(self, *_) -> None:
        if not self.current_file:
            fn = filedialog.asksaveasfilename(
                parent=self.root, title="Save 8086 Assembly File", initialdir=self._initial_dir(),
                defaultextension=".asm", filetypes=[("Assembly Files", "*.asm"), ("All Files", "*.*")],
            )
            if not fn:
                return
            self.current_file = os.path.abspath(fn)
        try:
            with open(self.current_file, "w", encoding="utf-8") as f:
                f.write(self.editor.get("1.0", "end-1c"))
        except OSError as e:
            messagebox.showerror("Save failed", str(e), parent=self.root)
            return
        self.root.title(f"{APP_NAME} - {os.path.basename(self.current_file)}")
        self.set_status(f"Saved {self.current_file}")

    # --- Terminal & Status Helpers ---
    def set_status(self, msg: str) -> None:
        self.status_lbl.configure(text=msg)

    def set_waiting_input(self, waiting: bool, label_text: str) -> None:
        self.input_badge.configure(text=label_text.upper())
        self._badge_waiting = waiting
        self._paint_badge()

    def on_open_popout_terminal(self, *_) -> None:
        if self.popout_term is not None:
            self.popout_term.win.deiconify()
            self.popout_term.win.lift()
            return
        self.popout_term = TerminalWindow(self)
        self.popout_term.view.focus_set()

    def console_clear(self, *_) -> None:
        self.set_text(self.console, "", readonly=True)
        if self.popout_term is not None:
            self.popout_term.clear_text()

    def console_append(self, text: str) -> None:
        self.text_append(self.console, text)
        if self.popout_term is not None:
            self.popout_term.append_text(text)

    def console_backspace(self) -> None:
        self.text_backspace(self.console)
        if self.popout_term is not None:
            self.popout_term.backspace()

    def trigger_beep(self, freq_hz: int) -> None:
        played = False
        if sys.platform == "win32":
            try:
                import winsound
                f = min(max(int(freq_hz), 37), 32767)
                threading.Thread(target=winsound.Beep, args=(f, 250), daemon=True).start()
                played = True
            except Exception:
                pass
        if not played:
            self.root.bell()
        self.console_append(f"\n[PC SPEAKER ALERT: {freq_hz} Hz]\n")

    def on_console_key(self, event) -> str | None:
        if event.state & 0x4 and event.keysym.lower() in ("c", "a"):
            return None  # allow Ctrl+C copy / Ctrl+A select
        if event.keysym in ("Return", "KP_Enter"):
            ch = "\r"
        elif event.keysym == "BackSpace":
            ch = "\x08"
        elif event.char and len(event.char) == 1 and (ord(event.char) >= 32 or event.char in "\t\x1b"):
            ch = event.char
        else:
            return None  # function keys, arrows, etc.
        if self.io:
            self.io.push_key(ch)
        return "break"

    def send_line(self, entry: tk.Entry) -> None:
        if not self.io:
            return
        text = entry.get()
        entry.delete(0, "end")
        for ch in text:
            self.io.push_key(ch)
        self.io.push_key("\r")

    def on_send_input(self, *_) -> None:
        self.send_line(self.in_entry)
        self.console.focus_set()

    # --- Assembly & Execution ---
    def _assemble_into_cpu(self) -> bool:
        self.on_stop()
        src = self.editor.get("1.0", "end-1c")
        try:
            prog = assemble_source(src)
        except AsmError as e:
            self.set_status(f"Assembly Error: {e}")
            self.console_append(f"\n[ASSEMBLY ERROR] {e}\n")
            return False
        work_dir = os.path.dirname(self.current_file) if self.current_file else self.workspace
        self.io = GUIIOBackend(self)
        self.cpu = CPU8086(prog, work_dir=work_dir, debug=False, io=self.io)
        self._assembled_src = src
        self.prev_regs = {}
        self.console_clear()
        self.set_waiting_input(False, "READY")
        self.refresh_inspector()
        self.set_status(f"Assembled OK: {len(prog.instructions)} instructions, {len(prog.data_bytes)} data bytes.")
        return True

    def _needs_assemble(self) -> bool:
        """Re-assemble when nothing is loaded, the program ended, or the code was edited."""
        return (
            self.cpu is None
            or self.cpu.halted
            or self.editor.get("1.0", "end-1c") != self._assembled_src
        )

    def on_assemble(self, *_) -> None:
        self._assemble_into_cpu()

    def on_reset(self, *_) -> None:
        self._assemble_into_cpu()

    def on_run(self, *_) -> None:
        if self.running:
            return
        if self._needs_assemble():
            if not self._assemble_into_cpu():
                return
        self.running = True
        self.stop_requested = False
        self.set_waiting_input(False, "RUNNING")
        self.set_status("Running... (type directly in Virtual DOS Terminal or use Input bar)")
        self.console.focus_set()

        def worker_fn() -> None:
            try:
                while not self.stop_requested and self.cpu and not self.cpu.halted:
                    self.cpu.step()
            except EOFError:
                pass
            except Exception as e:
                self.ui_call(self.console_append, f"\n[RUNTIME ERROR] {e}\n")
            finally:
                if self.cpu:
                    self.cpu.close()
                self.ui_call(self._on_run_finished)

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
        if self._needs_assemble():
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
        if self._needs_assemble():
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
                    except EOFError:
                        pass
                    except Exception as e:
                        self.ui_call(self.console_append, f"\n[RUNTIME ERROR] {e}\n")
                    finally:
                        self.ui_call(self._on_run_finished)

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
        self.changed_regs = set()
        for name, lbl in self.reg_labels.items():
            val = cur.get(name, 0)
            lbl.configure(text=f"{val:04X}")
            if name in self.prev_regs and self.prev_regs[name] != val:
                self.changed_regs.add(name)
        self.prev_regs = cur
        self._paint_regs()

        self.flag_vals = {
            "CF": self.cpu.cf, "ZF": self.cpu.zf, "SF": self.cpu.sf,
            "OF": self.cpu.of, "PF": self.cpu.pf, "AF": self.cpu.af, "DF": self.cpu.df,
        }
        for fname, fval in self.flag_vals.items():
            self.flag_labels[fname].configure(text=f"{fname}={fval}")
        self._paint_flags()

        self.editor.tag_remove("exec_line", "1.0", "end")
        if not self.cpu.halted and 0 <= self.cpu.ip < len(self.cpu.prog.instructions):
            line_no = self.cpu.prog.instructions[self.cpu.ip].line_no
            if line_no > 0:
                self.editor.tag_add("exec_line", f"{line_no}.0", f"{line_no}.end+1c")
                self.editor.see(f"{line_no}.0")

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
        self.set_text(self.stack_view, "\n".join(lines), readonly=True)

    def on_inspect_mem(self, *_) -> None:
        if not self.cpu:
            return
        txt = self.mem_entry.get().strip()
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
            self.set_text(self.mem_view, "\n".join(lines), readonly=True)
        except Exception as e:
            self.set_text(self.mem_view, f"Invalid address ({e})", readonly=True)

    def on_close(self) -> None:
        self.on_stop()
        self.root.destroy()


def main() -> int:
    initial = sys.argv[1] if len(sys.argv) > 1 else None
    _prepare_windows_process()
    root = tk.Tk()
    root.withdraw()

    def report_error(exc, val, tb) -> None:
        details = "".join(traceback.format_exception(exc, val, tb))
        try:
            sys.stderr.write(details)
            sys.stderr.flush()
        except Exception:
            pass
        messagebox.showerror(
            f"{APP_NAME} - Error",
            f"{exc.__name__}: {val}\n\nDetails were saved to:\n{LOG_PATH}",
            parent=root,
        )

    root.report_callback_exception = report_error
    try:
        if sys.platform == "win32" and os.path.isfile(ICON_ICO):
            root.iconbitmap(default=ICON_ICO)
        else:
            icon = _load_photo(ICON_PNG, root)
            if icon is not None:
                root.iconphoto(True, icon)
                root._icon_ref = icon  # type: ignore[attr-defined]
    except tk.TclError:
        pass

    started = time.monotonic()
    splash = SplashWindow(root)
    app = Emu8086App(root, initial_file=initial)
    remaining = max(0, 2000 - int((time.monotonic() - started) * 1000))

    def finish() -> None:
        splash.destroy()
        root.deiconify()
        root.lift()
        try:
            root.state("zoomed") if sys.platform == "win32" else None
        except tk.TclError:
            pass
        app.editor.focus_set()

    root.after(remaining, finish)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
