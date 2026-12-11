# CPU8: a small processor with direct seven-segment output

This standalone custom 8-bit accumulator CPU stores and executes its program on
chip. It needs no external memory or RP2350 instruction/register service after
loading. It is not RISC-V. The default now has **32 writable instruction bytes**,
one 8-bit scratch register, and an 8-bit output latch. The OLED controller and
hardware hexadecimal decoder have been removed.

The program store is a clock-gated flip-flop shift register. One integrated
GF180 clock gate controls all program bits, avoiding a separate gated clock
branch per byte. The
1x1 tile and 1 MHz clock remain unchanged. The larger layout is being checked by
hardening, gate-level simulation, and precheck; use the latest successful `gds`
workflow result as the physical readiness evidence.

CPU8 is the main design on the `work` branch. `info.yaml` selects
`src/cpu8.v` and top module `tt_um_rodi314_cpu8`, with a 1 MHz clock and one GF180
tile. The `test` workflow runs CPU8 simulations, and `gds` hardens CPU8, runs
precheck, and executes the same pin-level tests against its generated netlist.

## Which characters can it show?

The PCB has one seven-segment digit plus a decimal point. Each of its eight lights
can be controlled independently, allowing 256 patterns, but only a subset look
like recognizable characters. It shows **one character at a time**.

- Digits **0–9** are clear.
- **A, b, C, d, E, F, H, L, P, U** work reasonably well. B and D use lowercase
  shapes to distinguish them from 8 and 0.
- Approximate lowercase **n, o, r, t**, a dash, an underscore, and blank are useful.
- Letters such as **M, W, K, X** cannot be drawn clearly. Some other letters are
  ambiguous with digits. This display cannot show a full readable alphabet.
- The decimal point is independent and can accompany a character.

Character encoding is performed by the assembler, with **no font table in the
ASIC**. For example:

```asm
SHOW 3       ; lights segments a, b, c, d, g
HALT
```

`SHOW 3` becomes two LIT instructions loading `0x4f`, followed by OUT. It consumes
three program bytes. `SHOW b`, `SHOW H`, `SHOW -`, `SHOW blank`, and `SHOW .` are
also supported. Add a trailing dot for the decimal point: `SHOW 3.` sends `0xcf`.
Glyph names are case-insensitive; the physical shapes still have the limitations
above. `examples/letters.asm` cycles through A, b, C using 13 program bytes.

`OUT` sends the **raw accumulator byte**, not a numeric value to decode. Thus
`LDI 3; OUT` lights two segments; it does not display the digit 3. Use SHOW for a
known character, or calculate a segment pattern in your program. Converting an
arbitrary calculated number to decimal/hexadecimal needs software and uses some
of the limited program space.

### Segment mapping

```text
       a
      ---
   f |   | b
      -g-
   e |   | c
      ---   . dp
       d
```

Output bits 0–7 drive **a, b, c, d, e, f, g, dp**, active high, on the documented
v3.2 board. `0x00` blanks the digit; `0xff` lights every segment and the dot. The
output latch holds its pattern while the CPU waits or halts. No external adapter
is required. The dot is program-controlled, not an automatic halt indicator.

## Pins and program loading

| Pin | Direction from ASIC | Function |
| --- | --- | --- |
| `ui_in[7:0]` | Input | Instruction byte during loading; input data for IN |
| `uio[0]` | Input | LOAD strobe, one instruction per rising edge |
| `uio[1]` | Input | RUN: 0 loads/restarts, 1 executes |
| `uio[4]` | Output | Halted, including invalid/truncated instruction |
| `uio[7]` | Output | Program memory full |
| `uio[2:3]`, `uio[5:6]` | Unused inputs | Former display controls/status; no effect |

ASIC output enable is `0x90`. An RP2350 loader drives **only LOAD and RUN**:
`uio_oe_pico = 0x03`. Inputs are synchronized to the chip clock. Hold the data bus
stable at least four clocks before raising LOAD and four clocks afterward, with
LOAD low for at least four clocks between bytes. Use a clean/debounced strobe.

Hold RUN and LOAD low during reset. Release reset, upload sequentially from
address zero, then assert RUN. A falling RUN starts a fresh upload session; wait
four clocks before its first LOAD edge. Full memory ignores additional bytes.
LOAD edges while RUN is high are ignored. Reloading retains the output latch and
scratch register; project reset clears both and invalidates the loaded program.
Memory is volatile: every power cycle or project reset requires a fresh upload.

The intended clock is **1 MHz**. The RP2350 may load the program and supply a
hardware PWM clock, but it runs no CPU service loop afterward. Another suitable
clock source works too. Keep RUN and other control pins at valid levels while
executing. The input DIP switches should be OFF while the RP2350 drives the input
bus; release its bus drivers using the board firmware before using the physical
switches for IN. The board-loading helper has not been tested on real hardware.

## Instructions

Each byte is `{opcode[3:0], operand[3:0]}`. A is the 8-bit accumulator; B is the
8-bit scratch register. Arithmetic wraps modulo 256; there is no carry flag.

| Opcode | Assembly | Operation |
| --- | --- | --- |
| 0 | NOP | Advance |
| 1 | LIT n | A = ((A << 4) or n) & 255 |
| 2 | ADDI n | A = (A + n) & 255 |
| 3 | SUBI n | A = (A - n) & 255 |
| 4 | ANDI n | A = A & zero-extended n |
| 5 | XORI n | A = A xor n |
| 6 | MOVB | B = A |
| 7 | ADDB | A = (A + B) & 255 |
| 8 | JMP address | Absolute jump |
| 9 | JZ address | Jump if A is zero |
| A | IN | A = synchronized input bus |
| B | OUT | Drive the segment pattern in A |
| C | Long JMP | Next byte is the absolute target address |
| D | Long JZ | Consume the next address byte; jump if A is zero |
| E | WAIT n | Wait for 16*n shared 1.024 ms ticks at 1 MHz |
| F | HALT | Stop until RUN goes low or project reset |

The assembler adds **LDI byte** (two LITs) and **SHOW glyph** (two LITs plus OUT).
JMP and JZ use one byte for targets 0–15 and automatically expand to two bytes
for higher addresses. Labels are recomputed until all jump sizes are stable.
Long JZ consumes its address byte even when the branch is not taken. Missing
address bytes and taken jumps outside program capacity halt; long instructions
cannot wrap their missing address byte across the end of memory. Nibble operands are 0–15, jumps target physical
program addresses, and a fetch beyond the uploaded length halts. At the end of a
completely full program, the PC wraps unless the last instruction jumps/halts.
The first shared WAIT tick may be partial; WAIT 0 does not delay execution.

There is no stack, interrupt system, general data RAM, numeric conversion unit,
or C compiler. The available program space is still small. The `PROG_WORDS` parameter selects
the number of instruction bytes, including non-power-of-two capacities. Optional
8- and 16-byte configurations remain tested; the default candidate holds 32.

## Examples and tools

From the repository root:

```sh
python3 tools/assemble.py examples/three.asm
# 14 1f b0 f0
python3 tools/assemble.py examples/letters.asm -o /tmp/letters.bin
```

- `three.asm`: show 3, then halt (4 bytes).
- `letters.asm`: show A, b, C repeatedly (13 bytes).
- `segment_chase.asm`: light each segment and the dot in turn (7 bytes).
- `input.asm`: each input bit controls its corresponding segment (3 bytes).
- `add.asm`: calculate 120 + 1, producing `0x79`, the pattern for E (8 bytes).
- `hello.asm`: repeat H, E, L, L, o with readable delays (21 bytes).

After selecting a manufactured/FPGA CPU8 project with the board firmware, copy
`tools/load_board.py` to the board's MicroPython filesystem and use:

```python
from ttboard.demoboard import DemoBoard
from load_board import load_program
# Select the CPU8 project using the shuttle-specific project API first.
load_program(DemoBoard.get(), bytes.fromhex("14 1f b0 f0"))
```

The helper uses the firmware's ui_in/uio_out/uio_oe_pico ports, reset_project, and
clock_project_PWM APIs. A mock-board test checks loading and pin directions, but
physical use has not been verified. An existing manufactured ASIC cannot have
its logic replaced with this CPU: it requires an FPGA test or a future tapeout.

## Validation and area reproduction

In this cloud machine, from the repository root:

```sh
export PATH=/workspace/tiny-tapeout-venv/bin:/workspace/tt-tools/usr/bin:$PATH
python -m pytest test/test_tools.py
cd test
make -B
python -m cocotb_tools.check_results results.xml
make -B PROG_WORDS=16
python -m cocotb_tools.check_results results.xml
```

The 32-, 16-, and 8-byte configurations run eleven pin-level tests without skips.
They cover arithmetic, all storage addresses, all 256 output patterns, loader
bounds/reload/reset, short and long jumps, truncated address handling, full-memory
wrap, enable/WAIT behavior, active-run write protection, and assembled characters.
Thirty-nine Python tests cover assembly, branch relaxation, capacity checks, the
board-loading helper, and reproducible hardening configuration.

Each accepted LOAD shifts the next byte into the program store. The read-address
translation preserves ordinary sequential upload order and logical program
addresses, including partially loaded programs. There is no per-bit reset or
write-hold mux. Synthesis uses one GF180 `icgtp_1` integrated clock gate with its
test-enable input tied low. RTL simulation uses its low-phase-enable behavioral
equivalent; gate-level tests use the PDK model. Full timing, gate-level tests, and
precheck remain enabled.

With Yosys/ABC on PATH (tested with Debian Yosys 0.52):

```sh
python3 tools/fetch_gf180_lib.py
python3 tools/estimate_area.py --liberty build/gf180-min.lib
```

The fetcher pins the GF180 library revision and verifies its assembled SHA256.
The runner saves its script, full log, and JSON summary in ignored `build/`.
It rejects unmapped generic cells, including storage with unknown area.
The estimate uses minimum-drive cells; hardening adds clock buffers, drive-strength
changes, power/routing overhead, and must confirm fit.

## GDS and gate-level validation

Pushes to this branch run the existing Tiny Tapeout GF180 flow. Its source is
`src/cpu8.v`, selected by `info.yaml`; `src/config.json` constrains the clock to
1000 ns (1 MHz). The default 32-byte CPU is the tapeout candidate. Smaller capacities are optional
RTL test configurations.

The `gds` workflow produces `tt_submission`, including the CPU8 netlist and GDS,
and launches precheck and gate-level tests. See [test/README.md](test/README.md)
for local gate-level commands. Workflow results determine physical readiness;
the area-only estimate above is not a substitute for passing hardening/precheck.

References: [board schematic](https://github.com/TinyTapeout/tt-demo-pcb/blob/main/doc/tt-etr-dbv3.pdf),
[GF180 tile sizes](https://github.com/TinyTapeout/tt-support-tools/blob/main/tech/gf180mcuD/tile_sizes.yaml),
[pinned GF180 cells](https://github.com/google/globalfoundries-pdk-libs-gf180mcu_fd_sc_mcu7t5v0/tree/43beb45e4d323a76239de436db2df6732e9a689b).

The GDS workflow also accepts manual `program_words` and `placement_density`
inputs, so capacity trials build and test the exact corresponding netlist without
changing clock, tile size, verification checks, or the ISA. `PROG_WORDS` is shared
with the gate-level test job so its loader and full-memory tests match the netlist.
