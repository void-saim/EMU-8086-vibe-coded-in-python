# 8086 Assembly Structured Reference Guide (COAL)

A structured guide organized by topic for `emu8086` and COAL coursework.

---

## 1. Program Structure & Full Register Reference

### Standard `.MODEL SMALL` Structure
```asm
.MODEL SMALL
.STACK 100H
.DATA
    MSG1 DB 'Enter a character: $'
    NUM1 DB ?                       ; Uninitialized byte
    ARR  DB 5, 4, 2, 3              ; Byte array
.CODE
MAIN PROC
    MOV AX, @DATA                   ; Load Data Segment address
    MOV DS, AX                      ; Initialize DS before reading .DATA

    LEA DX, MSG1
    MOV AH, 09H                     ; Print $-terminated string
    INT 21H

    MOV AH, 4CH                     ; Exit to DOS
    INT 21H
MAIN ENDP
END MAIN
```

### Full Register Names (16-bit 8086 & 32-bit x86 Equivalents)
> **Note:** `emu8086` emulates the **16-bit 8086 CPU**, so your code uses `AX`–`SP` and `IP` (the 32-bit `EAX`–`ESP`/`EIP` names are shown for x86 theory reference).

| 16-bit (8086) | 32-bit (386+) | 8-bit Halves | Full Name | Primary Role |
| :--- | :--- | :--- | :--- | :--- |
| `AX` | `EAX` | `AH`, `AL` | **Accumulator Register** | Arithmetic (`MUL`/`DIV`), DOS function in `AH`, char in `AL` |
| `BX` | `EBX` | `BH`, `BL` | **Base Register** | Memory base addressing (`[BX]`), file handle |
| `CX` | `ECX` | `CH`, `CL` | **Count Register** | `LOOP` counter (`CX`), multi-bit shift/rotate count (`CL`) |
| `DX` | `EDX` | `DH`, `DL` | **Data Register** | String/buffer offset (`DX`), char out (`DL`), `DIV` high word |
| `SI` | `ESI` | — | **Source Index** | Pointer for reading arrays/strings (`[SI]`) |
| `DI` | `EDI` | — | **Destination Index** | Pointer for writing arrays/strings (`[DI]`) |
| `BP` | `EBP` | — | **Base Pointer** | Accessing stack frames/parameters (`[BP+4]`) |
| `SP` | `ESP` | — | **Stack Pointer** | Top of stack (`SS:SP`) for `PUSH`/`POP`/`CALL`/`RET` |
| `IP` | `EIP` | — | **Instruction Pointer** | Offset of the next instruction (`CS:IP`) |
| `CS`, `DS`, `SS`, `ES` | Same | — | **Code, Data, Stack, Extra Segment** | 16-bit segment base registers |

### Status Flags (`FLAGS` Register)
- **`CF` (Carry Flag):** Unsigned overflow / borrow out of MSB.
- **`ZF` (Zero Flag):** `1` when result is `0` (or `CMP` operands are equal).
- **`SF` (Sign Flag):** `1` when MSB (sign bit) of result is `1` (negative in signed math).
- **`OF` (Overflow Flag):** Signed arithmetic overflow.
- **`PF` (Parity Flag):** `1` when low byte has an even number of `1` bits.
- **`AF` (Auxiliary Carry):** Carry between bit 3 and bit 4 (BCD math).
- **`DF` (Direction Flag):** `0` = increment `SI`/`DI` (`CLD`), `1` = decrement (`STD`).

---

## 2. Bitwise Instructions & `CMP`

### Bitwise Instructions (`AND`, `OR`, `XOR`, `NOT`, `TEST`)
Manipulate individual bits in operands (all except `NOT` update `ZF`, `SF`, `PF` and clear `CF`, `OF`):

| Instruction | Operation | Common Student Use Case |
| :--- | :--- | :--- |
| `AND dst, src` | `dst = dst & src` | **Clear (mask off) bits:** `AND AL, 0DFh` converts `'a'..'z'` to `'A'..'Z'` |
| `OR dst, src` | `dst = dst \| src` | **Set (turn on) bits:** `OR AL, 20h` converts `'A'..'Z'` to `'a'..'z'` |
| `XOR dst, src` | `dst = dst ^ src` | **Toggle bits / Zero register:** `XOR AX, AX` sets `AX = 0` faster than `MOV` |
| `NOT dst` | `dst = ~dst` | **One's complement:** Flips every bit (`0 -> 1`, `1 -> 0`); flags unchanged |
| `TEST op1, op2` | `op1 & op2` *(flags only)* | **Non-destructive bit check:** `TEST AL, 01h` checks if `AL` is odd (`JNZ`) or even (`JZ`) without changing `AL` |

### `CMP` (Compare)
- `CMP op1, op2` performs **implied subtraction** (`op1 - op2`) without modifying `op1`.
- Sets `ZF`, `CF`, `SF`, `OF`, `PF`, `AF` so the next conditional jump knows whether `op1 == op2`, `op1 > op2`, or `op1 < op2`.

---

## 3. Conditional Jumps & Loops

### Jumps Based on Individual Flags
| Jump | Condition | Meaning |
| :--- | :--- | :--- |
| `JZ` / `JNZ` | `ZF = 1` / `ZF = 0` | Jump if Zero / Not Zero |
| `JC` / `JNC` | `CF = 1` / `CF = 0` | Jump if Carry / No Carry (great for file error checks!) |
| `JO` / `JNO` | `OF = 1` / `OF = 0` | Jump if Overflow / No Overflow |
| `JS` / `JNS` | `SF = 1` / `SF = 0` | Jump if Sign (negative) / Not Sign (non-negative) |
| `JP` / `JNP` | `PF = 1` / `PF = 0` | Jump if Parity Even / Parity Odd |

### Equality & Counter Zero Jumps
- `JE` (alias `JZ`): Jump if Equal (`ZF = 1`)
- `JNE` (alias `JNZ`): Jump if Not Equal (`ZF = 0`)
- `JCXZ`: Jump if `CX == 0` *(16-bit 8086)*
- `JECXZ`: Jump if `ECX == 0` *(32-bit 386+, not on 8086)*

### Signed Comparisons (`JG`/`JL` — use after `CMP` on signed numbers)
- `JG` (`JNLE`): Jump if Greater (`ZF = 0` and `SF = OF`)
- `JGE` (`JNL`): Jump if Greater or Equal (`SF = OF`)
- `JL` (`JNGE`): Jump if Less (`SF != OF`)
- `JLE` (`JNG`): Jump if Less or Equal (`ZF = 1` or `SF != OF`)

### Unsigned Comparisons (`JA`/`JB` — use after `CMP` on unsigned numbers / addresses)
- `JA` (`JNBE`): Jump if Above (`CF = 0` and `ZF = 0`)
- `JAE` (`JNB`): Jump if Above or Equal (`CF = 0`)
- `JB` (`JNAE`): Jump if Below (`CF = 1`)
- `JBE` (`JNA`): Jump if Below or Equal (`CF = 1` or `ZF = 1`)

### Loops (`CX` Counter)
- `LOOP label`: Decrements `CX`; jumps to `label` while `CX != 0`.
- `LOOPZ` (`LOOPE`): Decrements `CX`; jumps while `CX != 0` **AND** `ZF = 1`.
- `LOOPNZ` (`LOOPNE`): Decrements `CX`; jumps while `CX != 0` **AND** `ZF = 0`.

---

## 4. Indirect Jump, Jump Table & Essential Rules

### Indirect Jump (`JMP reg` / `JMP [mem]`)
Instead of jumping to a fixed label, `JMP` can jump to an address stored inside a register or memory word.

### Jump Table (Assembly `switch / case`)
Store label addresses in a `DW` table, multiply the index (`0, 1, 2`) by `2` (since each word is 2 bytes), and jump through the table:
```asm
.DATA
    MENU_TBL DW CASE_0, CASE_1, CASE_2
    M0 DB 'Selected 0$'
    M1 DB 'Selected 1$'
    M2 DB 'Selected 2$'
.CODE
MAIN PROC
    MOV AX, @DATA
    MOV DS, AX

    MOV BX, 1                       ; Index = 1 (CASE_1)
    SHL BX, 1                       ; Multiply by 2 bytes per DW entry
    JMP MENU_TBL[BX]                ; Indirect jump to CASE_1

CASE_0:
    LEA DX, M0
    JMP SHOW
CASE_1:
    LEA DX, M1
    JMP SHOW
CASE_2:
    LEA DX, M2
SHOW:
    MOV AH, 09H
    INT 21H
    MOV AH, 4CH
    INT 21H
MAIN ENDP
END MAIN
```

### Essential 8086 Rules
1. **Initialize `DS`:** Always run `MOV AX, @DATA` / `MOV DS, AX` at the start of `MAIN`.
2. **Shift/Rotate > 1:** Load count into `CL` (`MOV CL, 4`, then `SHL AX, CL`).
3. **No `PUSH imm` on 8086:** Load into a register first (`MOV AX, 10` -> `PUSH AX`).
4. **No memory-to-memory `MOV`:** Move via a register (`MOV AL, NUM1` -> `MOV NUM2, AL`).
5. **`BYTE PTR` / `WORD PTR`:** Required when neither operand is a register (`MOV BYTE PTR [SI], 0`).
6. **`DIV` Prep:** Always clear `DX` (`XOR DX, DX`) before 16-bit `DIV`.
7. **Reverse `POP` Order:** `PUSH AX`, `PUSH BX` -> `POP BX`, `POP AX`.
