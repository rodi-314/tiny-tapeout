; Seven bytes. Light a, b, c, d, e, f, g, then the decimal point in turn.
reset:
    LIT 1
loop:
    OUT
    WAIT 6
    MOVB
    ADDB
    JZ reset
    JMP loop
