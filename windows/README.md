# 8086 File Integrity Monitor (FIM) & Hash Verifier

> **Windows users:** double-click `install.bat`. See [README_WINDOWS.md](README_WINDOWS.md).

A pure **8086 Assembly** (`emu8086`-compatible) cybersecurity utility built for **Computer Organization & Assembly Language (COAL)**. It computes a 16-bit avalanche rolling checksum over files in 128-byte chunks, persists a baseline snapshot in `baseline.dat`, detects unauthorized tampering, and triggers a two-tone PC speaker hardware alarm on mismatch.

---

## Project Files

| File | Purpose |
| :--- | :--- |
| `fim_monitor.asm` | Complete modular 8086 assembly source (`.MODEL SMALL`, `.STACK 100h`) |
| `emu8086_linux.py` | Native Linux 8086 assembler, CPU/DOS emulator & step-by-step debugger |
| `sample.txt` | Realistic security configuration file for live testing and tampering demos |
| `README.md` | Setup guide, Linux & `emu8086` instructions, demo walkthrough, and COAL viva Q&A |

---

## Running Natively on Linux (CachyOS / Arch)

You can assemble, run, and debug `fim_monitor.asm` directly on Linux without Windows or `emu8086`:

```bash
# Run normally
python3 emu8086_linux.py fim_monitor.asm

# Run with the interactive step-by-step debugger (registers, flags, memory dump)
python3 emu8086_linux.py fim_monitor.asm --debug
```

Inside `--debug` mode:
- `Enter` or `s` — Step into next instruction
- `n` — Step over `CALL`
- `c` — Continue execution
- `m DS:0000` — Dump 16 bytes of memory at segment:offset
- `q` — Quit

---

## Setup & Running in `emu8086` (Windows / Wine)

`emu8086` emulates MS-DOS file I/O inside its virtual `C:\` drive folder on your host machine.

1. **Locate the `emu8086` Virtual Drive:**
   - Default path on Windows:
     ```text
     C:\emu8086\vdrive\C\
     ```
   - *(If you installed `emu8086` elsewhere, open `emu8086` and check **File -> Open** or **Virtual Drive** settings to confirm the `vdrive\C` directory.)*
2. **Copy Test Files:**
   - Copy `sample.txt` into `C:\emu8086\vdrive\C\sample.txt`.
3. **Compile & Run `fim_monitor.asm`:**
   - Open `fim_monitor.asm` in `emu8086`.
   - Click **Compile** (or **Emulate**).
   - If saving an `.exe`, save it into `C:\emu8086\vdrive\C\` so its working directory matches `sample.txt` and `baseline.dat`.
   - Click **Run** in the emulator window.

> **Important:** `INT 21h` file operations look in the current working directory (`vdrive\C\`). Make sure `sample.txt` is placed directly inside `vdrive\C\`, not in a nested subfolder, unless you type the relative path (within the 31-character input limit).

---

## Live Demo Walkthrough

Follow this sequence to demonstrate all 5 menu options cleanly:

1. **Create Baseline Snapshot (`[1]`):**
   - Press `1`.
   - Enter `sample.txt` and press **Enter**.
   - Output:
     `[OK] Baseline saved -> File: sample.txt | Size: 186 bytes | Hash: XXXX`
   - This creates `C:\emu8086\vdrive\C\baseline.dat` containing `sample.txt|XXXX`.

2. **Verify Untampered File (`[2]`):**
   - Press `2`, enter `sample.txt`.
   - Output:
     `[SAFE] INTEGRITY VERIFIED - File matches baseline (Hash: XXXX).`

3. **View Stored Baseline (`[3]`):**
   - Press `3`.
   - Displays the exact `FILENAME|HASH` record read from `baseline.dat`.

4. **Simulate Tampering & Trigger Alert (`[2]`):**
   - Open `C:\emu8086\vdrive\C\sample.txt` in Notepad.
   - Change a single character (for example, `FIREWALL_STATUS=ENABLED` to `FIREWALL_STATUS=DISABLE` or flip one byte) and save.
   - In the running program, press `2` and enter `sample.txt`.
   - Output:
     `[ALERT] TAMPERING DETECTED! Expected: XXXX | Current: YYYY`
   - The PC speaker emits a two-tone security alert via hardware ports `42h`, `43h`, and `61h`.

5. **Quick Hash Calculator (`[4]`):**
   - Press `4` and enter any filename (e.g., `sample.txt` or `baseline.dat`) to inspect its byte size and 16-bit hash without modifying `baseline.dat`.

---

## COAL Viva Q&A Cheat Sheet

### 1. BIOS & DOS Interrupts Used

| Interrupt | Function | Purpose in This Project |
| :--- | :--- | :--- |
| `INT 10h` | `AH = 00h, AL = 03h` | Resets video mode to 80x25 16-color text mode, clearing the screen and homing the cursor. |
| `INT 21h` | `AH = 01h` | Reads a single menu choice character from standard input with echo. |
| `INT 21h` | `AH = 02h` | Prints a single ASCII character from `DL` (used by `PRINT_ASCIIZ` and `PRINT_DEC`). |
| `INT 21h` | `AH = 08h` | Waits for a keypress without echoing it to the screen ("Press any key..."). |
| `INT 21h` | `AH = 09h` | Prints a `$`-terminated string at `DS:DX`. |
| `INT 21h` | `AH = 0Ah` | Buffered keyboard input into `[max_len, act_len, buf...]`. We replace the trailing `0Dh` (CR) at `buf[act_len]` with `00h` (null) to form a valid ASCIIZ filename. |
| `INT 21h` | `AH = 3Ch` | Creates or truncates a file (`CX = 00h` normal attributes) to write `baseline.dat`. |
| `INT 21h` | `AH = 3Dh` | Opens an existing file in read-only mode (`AL = 00h`). Sets Carry Flag (`CF = 1`) if not found. |
| `INT 21h` | `AH = 3Eh` | Closes an open file handle (`BX = handle`). |
| `INT 21h` | `AH = 3Fh` | Reads up to `CX` bytes (128-byte chunks) from file handle `BX` into `DS:DX`. Returns actual bytes read in `AX` (`0` = EOF). |
| `INT 21h` | `AH = 40h` | Writes `CX` bytes from `DS:DX` to file handle `BX` (`baseline.dat`). |
| `INT 21h` | `AH = 4Ch` | Terminates the program cleanly and returns exit code `AL = 00h` to DOS. |

### 2. How the 16-Bit Avalanche Rolling Checksum Works (`PROC COMPUTE_HASH`)

For every byte `BL = [SI]` read from the file (with `CL` holding the low byte of the running byte offset):
1. `ADD DL, BL` — Accumulates the byte into the low byte of `DX`.
2. `ADC DH, 0` — Propagates any arithmetic carry into the high byte `DH`.
3. `ROL DX, 1` — Rotates the 16-bit state left by 1 bit so character order matters (e.g., `"AB"` vs `"BA"` produce different hashes).
4. `XOR DL, BL` — Applies non-linear bit mixing with the input byte.
5. `XOR DH, CL` — Mixes the running byte index into `DH` so repeated identical 128-byte blocks produce distinct hash states.

### 3. Hardware PC Speaker Alarm (`PROC ALARM_BEEP`)

- **Port `43h` (PIT Mode/Command Register):** Writing `0B6h` configures Programmable Interval Timer (8253/8254) Channel 2 for 16-bit binary count, square wave mode (Mode 3), LSB followed by MSB.
- **Port `42h` (PIT Channel 2 Data Register):** Receives the 16-bit frequency divisor (`1,193,180 Hz / target_Hz`), written LSB first (`AL`) then MSB (`AH`).
  - `054Ch` (1356) -> ~880 Hz
  - `07F0h` (2032) -> ~587 Hz
- **Port `61h` (System Control Port B):** Bits `0` and `1` gate PIT Channel 2 to the speaker. We save the original value of port `61h` on the stack, set `OR AL, 03h` to sound the two tones, and restore the exact original byte afterward so the speaker turns off cleanly.

### 4. Key 8086 Instructions & Constraints

- **Why `MOV CL, 4` before `ROL AX, CL`?** The original Intel 8086 only allows an immediate shift/rotate count of `1` (e.g., `ROL DX, 1`). Multi-bit shifts/rotates require the count in `CL`.
- **Why `DIV BX` in `PRINT_DEC`?** 16-bit unsigned division divides `DX:AX` by `BX` (`10`), leaving the quotient in `AX` and remainder (`0..9`) in `DX`. `XOR DX, DX` clears `DX` before each `DIV` to avoid overflow. Pushing remainders onto the stack reverses the digit order so popping prints most-significant digit first.
- **Why `LEA` vs `OFFSET`?** `LEA DX, label` loads the effective offset address of `label` into `DX` cleanly within `.MODEL SMALL`.
- **Why invert conditional jumps over `JMP`?** On 8086, conditional jumps (`JE`, `JC`, `JNE`) are short jumps (`-128` to `+127` bytes). Inverting the condition and branching over a near `JMP` prevents "jump out of range" assembly errors as procedures grow.
