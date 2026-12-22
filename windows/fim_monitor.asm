; ==============================================================================
; PROJECT:  8086 File Integrity Monitor (FIM) & Hash Verifier
; COURSE:   Computer Organization & Assembly Language (COAL)
; TARGET:   Intel 8086 / emu8086 (MS-DOS .MODEL SMALL)
;
; DESCRIPTION:
;   A modular cybersecurity utility that computes a 16-bit avalanche rolling
;   checksum over target files in 128-byte chunks, persists a baseline record
;   to "baseline.dat" (FILENAME.EXT|XXXX), verifies files against the stored
;   baseline, and triggers a two-tone PC speaker hardware alarm on tampering.
; ==============================================================================

.MODEL SMALL
.STACK 100h

.DATA
    ; --- UI Header & Menu Strings (DOS '$' terminated for INT 21h AH=09h) ---
    hdr_line    DB '==================================================', 0Dh, 0Ah, '$'
    hdr_title   DB '   8086 FILE INTEGRITY MONITOR & HASH VERIFIER    ', 0Dh, 0Ah, '$'
    newline_str DB 0Dh, 0Ah, '$'

    menu_str    DB 0Dh, 0Ah
                DB '  [1] Create / Update Baseline Snapshot', 0Dh, 0Ah
                DB '  [2] Verify File Integrity (Scan vs. Baseline)', 0Dh, 0Ah
                DB '  [3] View Stored Baseline Record', 0Dh, 0Ah
                DB '  [4] Quick Hash Calculator (Display Only)', 0Dh, 0Ah
                DB '  [5] Exit', 0Dh, 0Ah, 0Dh, 0Ah
                DB 'Select an option [1-5]: $'

    prompt_file DB 0Dh, 0Ah, 'Enter target filename (e.g. sample.txt): $'
    prompt_wait DB 0Dh, 0Ah, 'Press any key to return to menu...$'
    msg_bye     DB 0Dh, 0Ah, 'Exiting 8086 File Integrity Monitor. Goodbye!', 0Dh, 0Ah, '$'

    ; --- Status, Error & Alert Messages ---
    err_menu    DB 0Dh, 0Ah, '[ERROR] Invalid selection. Please choose 1-5.', 0Dh, 0Ah, '$'
    err_empty   DB 0Dh, 0Ah, '[ERROR] Filename cannot be empty.', 0Dh, 0Ah, '$'
    err_open    DB 0Dh, 0Ah, '[ERROR] File not found or cannot be opened!', 0Dh, 0Ah, '$'
    err_create  DB 0Dh, 0Ah, '[ERROR] Could not create baseline.dat!', 0Dh, 0Ah, '$'
    err_corrupt DB 0Dh, 0Ah, '[ERROR] Corrupt baseline.dat format.', 0Dh, 0Ah, '$'
    warn_nobase DB 0Dh, 0Ah, '[WARNING] No baseline.dat found. Run Option 1 first.', 0Dh, 0Ah, '$'
    notice_name DB 0Dh, 0Ah, '[NOTICE] Entered filename does not match the recorded baseline file.', 0Dh, 0Ah, '$'

    ; --- Formatted Output Fragments ---
    ok_pfx      DB 0Dh, 0Ah, '[OK] Baseline saved -> File: $'
    info_pfx    DB 0Dh, 0Ah, '[INFO] File: $'
    mid_size    DB ' | Size: $'
    mid_bytes   DB ' bytes | Hash: $'

    safe_pfx    DB 0Dh, 0Ah, '[SAFE] INTEGRITY VERIFIED - File matches baseline (Hash: $'
    safe_sfx    DB ').', 0Dh, 0Ah, '$'

    alert_pfx   DB 0Dh, 0Ah, '[ALERT] TAMPERING DETECTED! Expected: $'
    alert_mid   DB ' | Current: $'

    view_hdr    DB 0Dh, 0Ah, '--- Stored Baseline Record (baseline.dat) ---', 0Dh, 0Ah, '$'

    ; --- Buffered Filename Input Structure (INT 21h, AH=0Ah) ---
    fname_max   DB 32               ; Max characters allowed (incl. CR)
    fname_len   DB 0                ; Actual characters typed (excl. CR)
    fname_buf   DB 33 DUP(0)        ; Input buffer + space for ASCIIZ null

    ; --- File I/O & Hashing Buffers ---
    baseline_fn DB 'baseline.dat', 0
    file_handle DW 0
    read_buf    DB 128 DUP(0)       ; 128-byte chunk buffer
    base_rec    DB 64 DUP(0)        ; Record buffer: FILENAME|XXXX\r\n

    ; --- Hash & Size Storage ---
    hash_acc    DW 0                ; Running 16-bit checksum accumulator
    total_bytes DW 0                ; Total bytes processed in file
    last_hash   DW 0
    last_size   DW 0
    hash_hex    DB '0000', 0        ; Shared 4-char uppercase hex buffer
    curr_hex    DB '0000', 0        ; Current computed hex hash (Mode 2)
    exp_hex     DB '0000', 0        ; Expected baseline hex hash (Mode 2)

.CODE

; ==============================================================================
; PROC MAIN
; Entry point. Initializes DS/ES, runs the persistent menu loop, and exits
; cleanly to DOS via INT 21h AH=4Ch.
; ==============================================================================
MAIN PROC
    MOV AX, @DATA
    MOV DS, AX
    MOV ES, AX

MAIN_LOOP:
    CALL CLEAR_SCREEN
    CALL PRINT_HEADER

    LEA DX, menu_str
    MOV AH, 09h
    INT 21h

    ; Read single menu key with echo
    MOV AH, 01h
    INT 21h

    CMP AL, '1'
    JNE MAIN_CHK_2
    CALL CREATE_BASELINE
    JMP MAIN_PAUSE

MAIN_CHK_2:
    CMP AL, '2'
    JNE MAIN_CHK_3
    CALL VERIFY_INTEGRITY
    JMP MAIN_PAUSE

MAIN_CHK_3:
    CMP AL, '3'
    JNE MAIN_CHK_4
    CALL VIEW_BASELINE
    JMP MAIN_PAUSE

MAIN_CHK_4:
    CMP AL, '4'
    JNE MAIN_CHK_5
    CALL QUICK_HASH
    JMP MAIN_PAUSE

MAIN_CHK_5:
    CMP AL, '5'
    JE MAIN_EXIT

    ; Invalid key handler
    LEA DX, err_menu
    MOV AH, 09h
    INT 21h

MAIN_PAUSE:
    LEA DX, prompt_wait
    MOV AH, 09h
    INT 21h

    MOV AH, 08h                     ; Wait for keypress without echo
    INT 21h
    JMP MAIN_LOOP

MAIN_EXIT:
    LEA DX, msg_bye
    MOV AH, 09h
    INT 21h

    MOV AX, 4C00h
    INT 21h
MAIN ENDP

; ==============================================================================
; PROC CLEAR_SCREEN
; Clears the 80x25 console using BIOS Video Interrupt INT 10h (AH=00h, AL=03h).
; Preserves: all registers.
; ==============================================================================
CLEAR_SCREEN PROC
    PUSH AX

    MOV AH, 00h                     ; Set video mode
    MOV AL, 03h                     ; 80x25 16-color text (clears & homes cursor)
    INT 10h

    POP AX
    RET
CLEAR_SCREEN ENDP

; ==============================================================================
; PROC PRINT_HEADER
; Displays the ASCII box banner at the top of the screen.
; Preserves: all registers.
; ==============================================================================
PRINT_HEADER PROC
    PUSH AX
    PUSH DX

    LEA DX, hdr_line
    MOV AH, 09h
    INT 21h

    LEA DX, hdr_title
    MOV AH, 09h
    INT 21h

    LEA DX, hdr_line
    MOV AH, 09h
    INT 21h

    POP DX
    POP AX
    RET
PRINT_HEADER ENDP

; ==============================================================================
; PROC PRINT_ASCIIZ
; Prints a null-terminated (00h) string via DOS INT 21h AH=02h.
; Input:     SI = offset of ASCIIZ string in DS
; Preserves: all registers.
; ==============================================================================
PRINT_ASCIIZ PROC
    PUSH AX
    PUSH DX
    PUSH SI

PA_LOOP:
    MOV DL, [SI]
    CMP DL, 00h
    JE PA_DONE
    MOV AH, 02h
    INT 21h
    INC SI
    JMP PA_LOOP

PA_DONE:
    POP SI
    POP DX
    POP AX
    RET
PRINT_ASCIIZ ENDP

; ==============================================================================
; PROC READ_FILENAME
; Prompts user and reads a filename via DOS buffered input (INT 21h, AH=0Ah).
; Strips trailing CR (0Dh) using act_len and appends ASCIIZ null (00h).
; Output:    AL = 00h on valid input, 01h if empty filename.
;            fname_buf contains strict ASCIIZ filename.
; Preserves: BX, CX, DX, SI, DI.
; ==============================================================================
READ_FILENAME PROC
    PUSH BX
    PUSH DX
    PUSH SI

    LEA DX, prompt_file
    MOV AH, 09h
    INT 21h

    ; Clear previous length and read buffered input
    MOV BYTE PTR fname_len, 0
    LEA DX, fname_max
    MOV AH, 0Ah
    INT 21h

    LEA DX, newline_str
    MOV AH, 09h
    INT 21h

    ; Reject empty input
    CMP BYTE PTR fname_len, 0
    JNE RF_VALID

    LEA DX, err_empty
    MOV AH, 09h
    INT 21h
    MOV AL, 01h
    JMP RF_DONE

RF_VALID:
    ; Replace trailing CR at fname_buf + fname_len with ASCIIZ 00h
    LEA SI, fname_buf
    XOR BX, BX
    MOV BL, fname_len
    ADD SI, BX
    MOV BYTE PTR [SI], 00h
    MOV AL, 00h

RF_DONE:
    POP SI
    POP DX
    POP BX
    RET
READ_FILENAME ENDP

; ==============================================================================
; PROC COMPUTE_HASH
; Opens a file read-only (AH=3Dh, AL=00h), reads in 128-byte chunks (AH=3Fh),
; and computes the 16-bit avalanche rolling checksum across all bytes.
; Input:     DX = offset of ASCIIZ filename in DS
; Output:    AL = 00h on success, 01h on open/read error
;            DX = 16-bit computed hash
;            CX = total bytes processed (unsigned 16-bit)
; Preserves: BX, SI, DI.
; ==============================================================================
COMPUTE_HASH PROC
    PUSH BX
    PUSH SI
    PUSH DI

    ; Open file in read-only mode
    MOV AH, 3Dh
    MOV AL, 00h
    INT 21h
    JNC CH_OPEN_OK
    JMP CH_OPEN_FAIL

CH_OPEN_OK:
    MOV file_handle, AX
    MOV WORD PTR hash_acc, 0000h
    MOV WORD PTR total_bytes, 0000h

CH_READ_LOOP:
    MOV AH, 3Fh
    MOV BX, file_handle
    MOV CX, 128
    LEA DX, read_buf
    INT 21h
    JNC CH_READ_OK
    JMP CH_READ_FAIL

CH_READ_OK:
    CMP AX, 0                       ; AX = 0 means EOF
    JNE CH_PROCESS_CHUNK
    JMP CH_EOF

CH_PROCESS_CHUNK:
    MOV DI, AX                      ; DI = bytes read in this chunk (1..128)
    LEA SI, read_buf
    MOV DX, hash_acc                ; Load running 16-bit checksum

CH_BYTE_LOOP:
    MOV BL, [SI]                    ; Current byte
    MOV CL, BYTE PTR total_bytes    ; Running byte index (low byte)

    ADD DL, BL                      ; 1. Add byte into low byte
    ADC DH, 0                       ; 2. Propagate carry into high byte
    ROL DX, 1                       ; 3. Rotate left (order sensitivity)
    XOR DL, BL                      ; 4. Non-linear bit mixing
    XOR DH, CL                      ; 5. Mix offset so repeated blocks differ

    INC SI
    INC WORD PTR total_bytes
    DEC DI
    JNZ CH_BYTE_LOOP

    MOV hash_acc, DX
    JMP CH_READ_LOOP

CH_EOF:
    MOV AH, 3Eh
    MOV BX, file_handle
    INT 21h

    MOV DX, hash_acc
    MOV CX, total_bytes
    MOV AL, 00h
    JMP CH_DONE

CH_READ_FAIL:
    MOV AH, 3Eh
    MOV BX, file_handle
    INT 21h

CH_OPEN_FAIL:
    XOR DX, DX
    XOR CX, CX
    MOV AL, 01h

CH_DONE:
    POP DI
    POP SI
    POP BX
    RET
COMPUTE_HASH ENDP

; ==============================================================================
; PROC WORD_TO_HEX
; Converts a 16-bit value in DX into a 4-char uppercase ASCII hex string
; stored in hash_hex ('0000', 0). Uses 8086-safe CL-based ROL.
; Input:     DX = 16-bit value
; Output:    hash_hex populated with 4 uppercase hex digits + 00h
; Preserves: all registers.
; ==============================================================================
WORD_TO_HEX PROC
    PUSH AX
    PUSH CX
    PUSH DI

    LEA DI, hash_hex
    MOV CX, 4
    MOV AX, DX

WH_LOOP:
    PUSH CX
    MOV CL, 4
    ROL AX, CL                      ; Bring highest nibble into bits 3..0
    PUSH AX

    AND AL, 0Fh
    CMP AL, 9
    JBE WH_DIGIT
    ADD AL, 7                       ; Adjust 10..15 to 'A'..'F' offset

WH_DIGIT:
    ADD AL, '0'
    MOV [DI], AL
    INC DI

    POP AX
    POP CX
    LOOP WH_LOOP

    MOV BYTE PTR [DI], 00h

    POP DI
    POP CX
    POP AX
    RET
WORD_TO_HEX ENDP

; ==============================================================================
; PROC PRINT_DEC
; Prints an unsigned 16-bit integer in AX as decimal ASCII digits via DIV 10.
; Input:     AX = 16-bit unsigned integer
; Preserves: all registers.
; ==============================================================================
PRINT_DEC PROC
    PUSH AX
    PUSH BX
    PUSH CX
    PUSH DX

    MOV CX, 0
    MOV BX, 10

    CMP AX, 0
    JNE PD_DIV_LOOP

    MOV DL, '0'
    MOV AH, 02h
    INT 21h
    JMP PD_DONE

PD_DIV_LOOP:
    XOR DX, DX
    DIV BX                          ; AX = quotient, DX = remainder (0..9)
    PUSH DX
    INC CX
    CMP AX, 0
    JNE PD_DIV_LOOP

PD_PRINT_LOOP:
    POP DX
    ADD DL, '0'
    MOV AH, 02h
    INT 21h
    LOOP PD_PRINT_LOOP

PD_DONE:
    POP DX
    POP CX
    POP BX
    POP AX
    RET
PRINT_DEC ENDP

; ==============================================================================
; PROC TO_UPPER_AL
; Converts lowercase ASCII 'a'..'z' in AL to uppercase 'A'..'Z'.
; Input/Output: AL
; Preserves: all other registers.
; ==============================================================================
TO_UPPER_AL PROC
    CMP AL, 'a'
    JB TU_DONE
    CMP AL, 'z'
    JA TU_DONE
    SUB AL, 20h
TU_DONE:
    RET
TO_UPPER_AL ENDP

; ==============================================================================
; PROC CREATE_BASELINE
; Mode 1: Computes hash/size of target file and writes FILENAME|HASH\r\n to
; baseline.dat (creating or truncating it).
; Preserves: all registers.
; ==============================================================================
CREATE_BASELINE PROC
    PUSH AX
    PUSH BX
    PUSH CX
    PUSH DX
    PUSH SI
    PUSH DI

    CALL READ_FILENAME
    CMP AL, 00h
    JE CB_HASH_FILE
    JMP CB_DONE

CB_HASH_FILE:
    LEA DX, fname_buf
    CALL COMPUTE_HASH
    CMP AL, 00h
    JE CB_HASH_OK

    LEA DX, err_open
    MOV AH, 09h
    INT 21h
    JMP CB_DONE

CB_HASH_OK:
    MOV last_hash, DX
    MOV last_size, CX
    CALL WORD_TO_HEX                ; Populates hash_hex

    ; Build baseline record in base_rec: "<fname_buf>|<hash_hex>\r\n"
    LEA SI, fname_buf
    LEA DI, base_rec
    XOR CX, CX                      ; CX will hold total record byte count

CB_COPY_NAME:
    MOV AL, [SI]
    CMP AL, 00h
    JE CB_ADD_PIPE
    MOV [DI], AL
    INC SI
    INC DI
    INC CX
    JMP CB_COPY_NAME

CB_ADD_PIPE:
    MOV BYTE PTR [DI], '|'
    INC DI
    INC CX

    LEA SI, hash_hex
CB_COPY_HASH:
    MOV AL, [SI]
    CMP AL, 00h
    JE CB_ADD_CRLF
    MOV [DI], AL
    INC SI
    INC DI
    INC CX
    JMP CB_COPY_HASH

CB_ADD_CRLF:
    MOV BYTE PTR [DI], 0Dh
    INC DI
    MOV BYTE PTR [DI], 0Ah
    INC DI
    ADD CX, 2

    ; Create / truncate baseline.dat (AH=3Ch, CX=00h attributes)
    PUSH CX                         ; Save record length
    MOV AH, 3Ch
    MOV CX, 00h
    LEA DX, baseline_fn
    INT 21h
    JNC CB_WRITE_REC

    POP CX
    LEA DX, err_create
    MOV AH, 09h
    INT 21h
    JMP CB_DONE

CB_WRITE_REC:
    MOV file_handle, AX
    POP CX                          ; Restore record length
    MOV AH, 40h
    MOV BX, file_handle
    LEA DX, base_rec
    INT 21h

    MOV AH, 3Eh
    MOV BX, file_handle
    INT 21h

    ; Print summary: [OK] Baseline saved -> File: X | Size: N bytes | Hash: H
    LEA DX, ok_pfx
    MOV AH, 09h
    INT 21h

    LEA SI, fname_buf
    CALL PRINT_ASCIIZ

    LEA DX, mid_size
    MOV AH, 09h
    INT 21h

    MOV AX, last_size
    CALL PRINT_DEC

    LEA DX, mid_bytes
    MOV AH, 09h
    INT 21h

    LEA SI, hash_hex
    CALL PRINT_ASCIIZ

    LEA DX, newline_str
    MOV AH, 09h
    INT 21h

CB_DONE:
    POP DI
    POP SI
    POP DX
    POP CX
    POP BX
    POP AX
    RET
CREATE_BASELINE ENDP

; ==============================================================================
; PROC VERIFY_INTEGRITY
; Mode 2: Computes live hash of entered filename, reads baseline.dat, checks
; filename match (case-insensitive) and hash match, and sounds ALARM_BEEP on
; tampering.
; Preserves: all registers.
; ==============================================================================
VERIFY_INTEGRITY PROC
    PUSH AX
    PUSH BX
    PUSH CX
    PUSH DX
    PUSH SI
    PUSH DI

    CALL READ_FILENAME
    CMP AL, 00h
    JE VI_HASH_LIVE
    JMP VI_DONE

VI_HASH_LIVE:
    LEA DX, fname_buf
    CALL COMPUTE_HASH
    CMP AL, 00h
    JE VI_LIVE_OK

    LEA DX, err_open
    MOV AH, 09h
    INT 21h
    JMP VI_DONE

VI_LIVE_OK:
    CALL WORD_TO_HEX                ; hash_hex now holds live 4-char hex

    ; Copy hash_hex -> curr_hex (4 chars + null)
    LEA SI, hash_hex
    LEA DI, curr_hex
    MOV CX, 5
VI_COPY_CURR:
    MOV AL, [SI]
    MOV [DI], AL
    INC SI
    INC DI
    LOOP VI_COPY_CURR

    ; Open baseline.dat
    MOV AH, 3Dh
    MOV AL, 00h
    LEA DX, baseline_fn
    INT 21h
    JNC VI_BASE_OPEN_OK

    LEA DX, warn_nobase
    MOV AH, 09h
    INT 21h
    JMP VI_DONE

VI_BASE_OPEN_OK:
    MOV file_handle, AX
    MOV AH, 3Fh
    MOV BX, file_handle
    MOV CX, 63
    LEA DX, base_rec
    INT 21h
    JNC VI_BASE_READ_OK

    MOV AH, 3Eh
    MOV BX, file_handle
    INT 21h
    JMP VI_CORRUPT

VI_BASE_READ_OK:
    PUSH AX                         ; Save bytes read
    MOV AH, 3Eh
    MOV BX, file_handle
    INT 21h
    POP AX

    ; Null-terminate base_rec at bytes read
    LEA SI, base_rec
    ADD SI, AX
    MOV BYTE PTR [SI], 00h

    ; Compare filename in base_rec (up to '|') vs fname_buf (up to 00h)
    LEA SI, base_rec
    LEA DI, fname_buf

VI_CMP_NAME:
    MOV AL, [SI]
    CMP AL, '|'
    JE VI_NAME_DELIM
    CMP AL, 00h
    JNE VI_CHK_USER_END
    JMP VI_CORRUPT                  ; Reached end of record without '|'

VI_CHK_USER_END:
    MOV BL, [DI]
    CMP BL, 00h
    JNE VI_CMP_CHARS
    JMP VI_NAME_MISMATCH            ; Baseline name is longer than entered name

VI_CMP_CHARS:
    CALL TO_UPPER_AL
    XCHG AL, BL
    CALL TO_UPPER_AL
    CMP AL, BL
    JE VI_NEXT_CHAR
    JMP VI_NAME_MISMATCH

VI_NEXT_CHAR:
    INC SI
    INC DI
    JMP VI_CMP_NAME

VI_NAME_DELIM:
    ; Ensure entered filename also ended here
    CMP BYTE PTR [DI], 00h
    JE VI_PARSE_HASH
    JMP VI_NAME_MISMATCH

VI_PARSE_HASH:
    INC SI                          ; Skip '|' to first hex digit
    LEA DI, exp_hex
    MOV CX, 4

VI_COPY_EXP:
    MOV AL, [SI]
    CMP AL, 00h
    JE VI_CORRUPT
    CMP AL, 0Dh
    JE VI_CORRUPT
    CALL TO_UPPER_AL
    MOV [DI], AL
    INC SI
    INC DI
    LOOP VI_COPY_EXP
    MOV BYTE PTR [DI], 00h

    ; Compare exp_hex vs curr_hex (4 characters)
    LEA SI, exp_hex
    LEA DI, curr_hex
    MOV CX, 4

VI_CMP_HASH:
    MOV AL, [SI]
    CMP AL, [DI]
    JNE VI_TAMPERED
    INC SI
    INC DI
    LOOP VI_CMP_HASH

    ; --- Exact Match ---
    LEA DX, safe_pfx
    MOV AH, 09h
    INT 21h

    LEA SI, curr_hex
    CALL PRINT_ASCIIZ

    LEA DX, safe_sfx
    MOV AH, 09h
    INT 21h
    JMP VI_DONE

VI_TAMPERED:
    ; --- Tampering Detected ---
    LEA DX, alert_pfx
    MOV AH, 09h
    INT 21h

    LEA SI, exp_hex
    CALL PRINT_ASCIIZ

    LEA DX, alert_mid
    MOV AH, 09h
    INT 21h

    LEA SI, curr_hex
    CALL PRINT_ASCIIZ

    LEA DX, newline_str
    MOV AH, 09h
    INT 21h

    CALL ALARM_BEEP
    JMP VI_DONE

VI_NAME_MISMATCH:
    LEA DX, notice_name
    MOV AH, 09h
    INT 21h
    JMP VI_DONE

VI_CORRUPT:
    LEA DX, err_corrupt
    MOV AH, 09h
    INT 21h

VI_DONE:
    POP DI
    POP SI
    POP DX
    POP CX
    POP BX
    POP AX
    RET
VERIFY_INTEGRITY ENDP

; ==============================================================================
; PROC VIEW_BASELINE
; Mode 3: Opens baseline.dat, reads stored record, and displays it cleanly.
; Preserves: all registers.
; ==============================================================================
VIEW_BASELINE PROC
    PUSH AX
    PUSH BX
    PUSH CX
    PUSH DX
    PUSH SI

    MOV AH, 3Dh
    MOV AL, 00h
    LEA DX, baseline_fn
    INT 21h
    JNC VB_OPEN_OK

    LEA DX, warn_nobase
    MOV AH, 09h
    INT 21h
    JMP VB_DONE

VB_OPEN_OK:
    MOV file_handle, AX
    MOV AH, 3Fh
    MOV BX, file_handle
    MOV CX, 63
    LEA DX, base_rec
    INT 21h
    JNC VB_READ_OK

    MOV AH, 3Eh
    MOV BX, file_handle
    INT 21h
    LEA DX, err_corrupt
    MOV AH, 09h
    INT 21h
    JMP VB_DONE

VB_READ_OK:
    PUSH AX
    MOV AH, 3Eh
    MOV BX, file_handle
    INT 21h
    POP AX

    LEA SI, base_rec
    ADD SI, AX
    MOV BYTE PTR [SI], 00h

    LEA DX, view_hdr
    MOV AH, 09h
    INT 21h

    LEA SI, base_rec
    CALL PRINT_ASCIIZ

    LEA DX, newline_str
    MOV AH, 09h
    INT 21h

VB_DONE:
    POP SI
    POP DX
    POP CX
    POP BX
    POP AX
    RET
VIEW_BASELINE ENDP

; ==============================================================================
; PROC QUICK_HASH
; Mode 4: Computes and displays file byte size and 16-bit hash without
; modifying baseline.dat.
; Preserves: all registers.
; ==============================================================================
QUICK_HASH PROC
    PUSH AX
    PUSH CX
    PUSH DX
    PUSH SI

    CALL READ_FILENAME
    CMP AL, 00h
    JE QH_DO_HASH
    JMP QH_DONE

QH_DO_HASH:
    LEA DX, fname_buf
    CALL COMPUTE_HASH
    CMP AL, 00h
    JE QH_HASH_OK

    LEA DX, err_open
    MOV AH, 09h
    INT 21h
    JMP QH_DONE

QH_HASH_OK:
    MOV last_size, CX
    CALL WORD_TO_HEX

    LEA DX, info_pfx
    MOV AH, 09h
    INT 21h

    LEA SI, fname_buf
    CALL PRINT_ASCIIZ

    LEA DX, mid_size
    MOV AH, 09h
    INT 21h

    MOV AX, last_size
    CALL PRINT_DEC

    LEA DX, mid_bytes
    MOV AH, 09h
    INT 21h

    LEA SI, hash_hex
    CALL PRINT_ASCIIZ

    LEA DX, newline_str
    MOV AH, 09h
    INT 21h

QH_DONE:
    POP SI
    POP DX
    POP CX
    POP AX
    RET
QUICK_HASH ENDP

; ==============================================================================
; PROC ALARM_BEEP
; Emits a distinct two-tone security alert via PC speaker ports 42h, 43h, 61h.
; Restores port 61h to its original state after the alert.
; Preserves: all registers.
; ==============================================================================
ALARM_BEEP PROC
    PUSH AX
    PUSH BX
    PUSH CX

    ; Save original port 61h state
    IN AL, 61h
    PUSH AX

    ; --- Tone 1: ~880 Hz (1,193,180 / 880 = 1356 = 054Ch) ---
    MOV AL, 0B6h                    ; PIT Channel 2, LSB/MSB, Square Wave
    OUT 43h, AL
    MOV AX, 054Ch
    OUT 42h, AL                     ; Send LSB
    MOV AL, AH
    OUT 42h, AL                     ; Send MSB

    ; Enable speaker (set bits 0 and 1 of port 61h)
    IN AL, 61h
    OR AL, 03h
    OUT 61h, AL

    ; Delay for Tone 1
    MOV BX, 04h
AB_DELAY1_OUTER:
    MOV CX, 0FFFFh
AB_DELAY1_INNER:
    LOOP AB_DELAY1_INNER
    DEC BX
    JNZ AB_DELAY1_OUTER

    ; --- Tone 2: ~587 Hz (1,193,180 / 587 = 2032 = 07F0h) ---
    MOV AL, 0B6h
    OUT 43h, AL
    MOV AX, 07F0h
    OUT 42h, AL                     ; Send LSB
    MOV AL, AH
    OUT 42h, AL                     ; Send MSB

    ; Delay for Tone 2
    MOV BX, 04h
AB_DELAY2_OUTER:
    MOV CX, 0FFFFh
AB_DELAY2_INNER:
    LOOP AB_DELAY2_INNER
    DEC BX
    JNZ AB_DELAY2_OUTER

    ; Restore original port 61h state (disables speaker)
    POP AX
    OUT 61h, AL

    POP CX
    POP BX
    POP AX
    RET
ALARM_BEEP ENDP

END MAIN
