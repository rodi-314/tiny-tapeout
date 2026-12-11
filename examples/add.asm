; Eight bytes. Compute 120 + 1; result 0x79 is the segment pattern for E.
    LDI 120
    MOVB
    LDI 1
    ADDB
    OUT
    HALT
