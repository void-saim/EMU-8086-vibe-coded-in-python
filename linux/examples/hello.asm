ORG 100h
JMP START
msg DB 'Hello from 8086!', 0Dh, 0Ah, '$'
START:
    LEA DX, msg
    MOV AH, 09h
    INT 21h
    MOV AX, 4C00h
    INT 21h

