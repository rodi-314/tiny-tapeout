## How it works

CPU8 is a standalone custom 8-bit accumulator processor with 64 bytes of writable
program memory, an 8-bit scratch register, and direct seven-segment output. It
occupies a requested 1x1 GF180 tile and uses a 1 MHz project clock. Programs execute
on the ASIC after loading; no external memory or RP2350 CPU service is required.

Each instruction byte contains a four-bit opcode and four-bit operand. The ISA
supports nibble literals, immediate addition/subtraction/AND/XOR, a scratch
register, absolute and zero-conditional jumps, inputs, outputs, delays, and halt.
Opcodes C and D are long, two-byte jumps using the following byte as the target. Arithmetic wraps modulo 256.

The flip-flop program store has no per-bit reset. A single integrated clock gate
allows shifting only for accepted LOAD events; execution disables writes.
Address translation preserves the external upload order. The program counter wraps only when executing the end of a completely full
program. Fetching past a partially loaded program halts. Program memory is
volatile: power loss or project reset requires reloading. Reset clears the output
latch and scratch register; a new upload without reset preserves them.

### Output

`OUT` copies the accumulator directly to the eight output pins. Bits 0 through 6
drive segments a through g, active high, and bit 7 drives the decimal point. There
is no OLED controller, framebuffer, or hardware character decoder.

The software assembler provides `SHOW glyph`, which emits two literal
instructions followed by OUT. Digits 0-9, hexadecimal A/b/C/d/E/F, several other
simple letters, dashes, blank, and the decimal point can be shown. For example,
`SHOW 3` sends the pattern 0x4f. `LDI 3; OUT` sends the raw pattern 0x03 instead;
it does not decode the number three. One character is visible at a time.

### Instruction set

| Opcode | Assembly | Operation |
| --- | --- | --- |
| 0 | NOP | Advance |
| 1 | LIT n | Shift a nibble into the accumulator |
| 2 | ADDI n | Add the zero-extended immediate |
| 3 | SUBI n | Subtract the zero-extended immediate |
| 4 | ANDI n | AND with the zero-extended immediate |
| 5 | XORI n | XOR with the zero-extended immediate |
| 6 | MOVB | Copy accumulator to scratch register |
| 7 | ADDB | Add scratch register to accumulator |
| 8 | JMP address | Absolute jump |
| 9 | JZ address | Jump if accumulator is zero |
| A | IN | Read synchronized input pins |
| B | OUT | Update raw segment pattern |
| C | Long JMP | Next byte is the absolute jump target |
| D | Long JZ | Consume next byte; jump if accumulator is zero |
| E | WAIT n | Wait 16*n shared 1.024 ms ticks at 1 MHz |
| F | HALT | Stop until RUN goes low or reset |

The assembler's `LDI byte` expands to two LIT instructions. `SHOW glyph` occupies
three program bytes. JMP/JZ automatically use two bytes for addresses above 15;
short jumps remain one byte. Long JZ consumes its address byte even when false.
A missing address byte or a taken out-of-range jump halts. The first WAIT tick
may be partial.

## How to test

Run `python -m pytest test/test_tools.py` from the repository root, then run
`make -B` from `test/` and check results with
`python -m cocotb_tools.check_results results.xml`. The same pin-level tests run
against the hardened netlist with `GATES=yes make -B` when the matching PDK and
`test/gate_level_netlist.v` are available.

For board use, select this CPU8 project and provide a 1 MHz clock. The RP2350 can
load the program and provide a hardware-generated clock; it does not emulate CPU
registers, memory, or instructions after loading.

1. Keep RUN (`uio[1]`) and LOAD (`uio[0]`) low during project reset.
2. Release reset. Present each instruction byte on `ui_in[7:0]`.
3. Hold the byte for four clocks before raising LOAD, then hold LOAD and data for
   four clocks. Keep LOAD low for four clocks before the next byte.
4. After the upload, set RUN high. `uio[4]` indicates halted and `uio[7]` indicates
   program memory full. Excess loading bytes and LOAD edges during RUN are ignored.
5. To upload a replacement, set RUN low, wait at least four clocks, then start
   again at address zero.

The ASIC output-enable mask is 0x90. An RP2350 loader must drive only LOAD and RUN
on the bidirectional header (RP2350 output-enable mask 0x03). The other input pins
are unused. Keep DIP switches OFF while the RP2350 drives the data bus.

A minimal example that displays 3 then halts is `14 1f b0 f0`. The assembler and
MicroPython loading helper are in `tools/`, with programs in `examples/`.

## External hardware

Use the demo board's built-in seven-segment display. No VGA or OLED adapter and
no external memory are needed. Supply a continuous project clock and stable RUN
and LOAD levels. An existing ASIC that does not contain CPU8 cannot be
reprogrammed to add this logic; it must be included in a tapeout or tested on FPGA.
