"""Pin-level tests: load every instruction through the actual synchronized loader."""
import importlib.util
from pathlib import Path
import random
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cpu8_assemble", ROOT / "tools/assemble.py")
assembler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembler)

WORDS = int(os.environ.get("PROG_WORDS", "48"))

async def cycles(dut, n=1):
    await ClockCycles(dut.clk, n)
    await FallingEdge(dut.clk)


async def reset(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    await cycles(dut, 5)
    dut.rst_n.value = 1
    await cycles(dut, 5)
    assert int(dut.uio_oe.value) == 0x90


async def byte(dut, value):
    ctrl = int(dut.uio_in.value) & ~1
    dut.uio_in.value = ctrl
    dut.ui_in.value = value
    await cycles(dut, 4)
    dut.uio_in.value = ctrl | 1
    await cycles(dut, 4)
    dut.uio_in.value = ctrl
    await cycles(dut, 4)


async def load(dut, program):
    dut.uio_in.value = int(dut.uio_in.value) & ~3
    await cycles(dut, 5)
    assert len(program) <= WORDS
    for op, operand in program:
        assert 0 <= operand < 16
        await byte(dut, (op << 4) | operand)
    assert bool(int(dut.uio_out.value) & 0x80) == (len(program) == WORDS)


async def run(dut, inputs=0):
    dut.ui_in.value = inputs
    dut.uio_in.value = int(dut.uio_in.value) | 2
    await cycles(dut, 5)


async def halted(dut, timeout=20000):
    for _ in range(timeout):
        if int(dut.uio_out.value) & 0x10:
            return
        await cycles(dut)
    raise AssertionError("CPU did not halt")


async def value_is(dut, value):
    await cycles(dut)
    assert int(dut.uo_out.value) == value


@cocotb.test()
async def arithmetic_and_raw_display(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    rng = random.Random(314)
    for trial in range(32):
        await reset(dut)
        acc = rng.randrange(256)
        program = [(1, acc >> 4), (1, acc & 15)]
        for _ in range(WORDS - 4):
            op, imm = rng.randrange(2, 6), rng.randrange(16)
            program.append((op, imm))
            acc = {2: acc + imm, 3: acc - imm, 4: acc & imm, 5: acc ^ imm}[op] & 255
        await load(dut, program + [(11, 0), (15, 0)])
        await run(dut)
        await halted(dut)
        await value_is(dut, acc)


@cocotb.test()
async def scratch_register_branch_and_input(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    for value in [0, 1, 0x7F, 0x80, 0xA5, 0xFF]:
        await load(dut, [(10, 0), (6, 0), (1, 0), (1, 0),
                         (7, 0), (7, 0), (11, 0), (15, 0)])
        await run(dut, value)
        await halted(dut)
        await value_is(dut, (value * 2) & 255)
    await load(dut, [(1, 3), (3, 1), (9, 5), (8, 1), (0, 0), (11, 0), (15, 0)])
    await run(dut)
    await halted(dut)
    await value_is(dut, 0)


@cocotb.test()
async def all_segment_patterns(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    for value in range(256):
        await load(dut, [(10, 0), (11, 0), (15, 0)])
        await run(dut, value)
        await halted(dut)
        await value_is(dut, value)


@cocotb.test()
async def loader_boundaries_and_empty_program(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    await run(dut)
    await halted(dut)
    await reset(dut)
    program = [(1, 1), (1, 2)] + [(2, 1)] * (WORDS - 4) + [(11, 0), (15, 0)]
    await load(dut, program)
    await byte(dut, 0x19)  # Full loader ignores bytes; slot zero is preserved.
    await run(dut)
    await halted(dut)
    await value_is(dut, 0x12 + WORDS - 4)
    await load(dut, [(1, 4), (1, 5), (11, 0)])
    await run(dut)
    await halted(dut)  # Falling off the loaded program stops.
    await value_is(dut, 0x45)
    # Loading strobes during execution are ignored.
    await byte(dut, 0xF0)
    await value_is(dut, 0x45)
    # Reset invalidates all loaded instructions, even though memory has no reset.
    await reset(dut)
    await run(dut)
    await halted(dut)
    await value_is(dut, 0)
    if WORDS == 8:
        await load(dut, [(8, 8)])  # Out-of-range jump must halt, not alias slot 0.
        await run(dut)
        await halted(dut)


@cocotb.test()
async def wait_halt_and_clock_enable(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    await load(dut, [(1, 2), (1, 7), (14, 1), (11, 0), (15, 0), (1, 9), (11, 0)])
    await run(dut)
    dut.ena.value = 0
    before = (int(dut.uo_out.value), int(dut.uio_out.value))
    await cycles(dut, 2200)
    assert before == (int(dut.uo_out.value), int(dut.uio_out.value))
    dut.ena.value = 1
    await cycles(dut, 500)
    assert not int(dut.uio_out.value) & 0x10
    assert int(dut.uo_out.value) == 0
    await halted(dut)
    await value_is(dut, 0x27)
    await cycles(dut, 100)
    await value_is(dut, 0x27)


@cocotb.test()
async def unused_pins(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    await load(dut, [(1, 1), (1, 2), (11, 0), (15, 0)])
    await run(dut)
    await halted(dut)
    dut.uio_in.value = int(dut.uio_in.value) | 0xFC
    await cycles(dut, 5)
    await value_is(dut, 0x12)
    assert int(dut.uio_oe.value) == 0x90


@cocotb.test()
async def software_characters_and_segment_chase(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    # Validate the complete SHOW -> loader -> CPU -> physical output-bit path.
    for glyph, expected in [("3", 0x4F), ("b", 0x7C), ("H", 0x76),
                            ("-", 0x40), ("blank", 0), (".", 0x80), ("3.", 0xCF)]:
        data = assembler.assemble(f"SHOW {glyph}\nHALT", words=WORDS)
        await load(dut, [(b >> 4, b & 15) for b in data])
        await run(dut)
        await halted(dut)
        await value_is(dut, expected)
    # Exercise the chase loop without human-scale waits; WAIT itself is tested above.
    data = assembler.assemble((ROOT / "examples/segment_chase.asm").read_text(), words=WORDS)
    data = [0xE0 if b == 0xE6 else b for b in data]
    await load(dut, [(b >> 4, b & 15) for b in data])
    await run(dut)
    observed = []
    for _ in range(100):
        value = int(dut.uo_out.value)
        if not observed or value != observed[-1]:
            observed.append(value)
        if len(observed) == 9:
            break
        await cycles(dut)
    assert observed == [1, 2, 4, 8, 16, 32, 64, 128, 1]


async def load_bytes(dut, program):
    await load(dut, [(value >> 4, value & 15) for value in program])


@cocotb.test()
async def long_jumps_and_last_memory_page(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    if WORDS > 16:
        target = WORDS - 4
        for opcode in (0xC0, 0xD0):
            program = bytearray([0xF0] * WORDS)
            program[:2] = bytes([opcode, target])
            program[target:] = bytes.fromhex("1a 15 b0 f0")
            await load_bytes(dut, program)
            await run(dut)
            await halted(dut)
            await value_is(dut, 0xA5)
    # A false JZ consumes even an invalid target byte, rather than executing it.
    await load_bytes(dut, bytes.fromhex("11 d0 ff b0 f0"))
    await run(dut)
    await halted(dut)
    await value_is(dut, 1)


@cocotb.test()
async def invalid_and_truncated_long_jumps(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    for opcode in (0xC0, 0xD0):
        await reset(dut)
        await load_bytes(dut, bytes([opcode, WORDS]))
        await run(dut)
        await halted(dut)
        await value_is(dut, 0)
        await load_bytes(dut, bytes([opcode]))
        await run(dut)
        await halted(dut)
        await value_is(dut, 0)
        # Even a full program must not wrap a missing long-jump operand to zero.
        await load_bytes(dut, bytes(WORDS - 1) + bytes([opcode]))
        await run(dut)
        await halted(dut)
        await value_is(dut, 0)


@cocotb.test()
async def full_memory_wrap_and_running_write_protection(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    # Fill memory with a program that increments once each full traversal.
    program = bytearray(WORDS)
    program[0:2] = bytes.fromhex("21 b0")
    await load_bytes(dut, program)
    await run(dut)
    await cycles(dut, WORDS * 2)
    assert not int(dut.uio_out.value) & 0x10
    assert int(dut.uo_out.value) in (2, 3)
    # LOAD events while RUN is high must not append executable bytes.
    await load_bytes(dut, bytes.fromhex("15 e1 b0 00"))
    await run(dut)
    for value in bytes.fromhex("18 b0 f0"):
        await byte(dut, value)
    await halted(dut)
    await value_is(dut, 5)


@cocotb.test()
async def extended_jump_pause_and_reload(dut):
    cocotb.start_soon(Clock(dut.clk, 1, unit="us").start())
    await reset(dut)
    target = WORDS - 4
    program = bytearray([0xF0] * WORDS)
    program[:2] = bytes([0xC0, target])
    program[target:] = bytes.fromhex("13 1c b0 f0")
    await load_bytes(dut, program)
    dut.uio_in.value = 2
    await cycles(dut, 3)  # Pause after the long opcode, before its address fetch.
    dut.ena.value = 0
    before = int(dut.uo_out.value)
    await cycles(dut, 20)
    assert int(dut.uo_out.value) == before
    dut.ena.value = 1
    await halted(dut)
    await value_is(dut, 0x3C)
    await load_bytes(dut, bytes.fromhex("14 1f b0 f0"))
    await run(dut)
    await halted(dut)
    await value_is(dut, 0x4F)
