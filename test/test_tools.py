"""Assembler checks independent of RTL simulation."""
import importlib.util
import inspect
from pathlib import Path
import sys
import time
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cpu8_assemble", ROOT / "tools/assemble.py")
assembler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembler)


def test_chase_labels_and_encoding():
    source = (ROOT / "examples/segment_chase.asm").read_text()
    assert assembler.assemble(source) == bytes.fromhex("11 b0 e6 60 70 90 81")


def test_two_nibble_constant_and_labels_after_pseudoinstruction():
    assert assembler.assemble("LDI 0xe3\nloop: OUT\nJMP loop") == bytes.fromhex("1e 13 b0 82")


@pytest.mark.parametrize("example", ["add", "input", "three", "letters", "segment_chase", "hello"])
def test_examples_fit_default_capacity(example):
    program = assembler.assemble((ROOT / f"examples/{example}.asm").read_text())
    assert 1 <= len(program) <= 64


@pytest.mark.parametrize("source", ["", "NOP\n" * 17, "LIT 16", "LIT -1", "LDI 256",
                                    "JMP 16", "JZ missing", "NOP 1", "ADDI", "NOT", "OLEDC", "OLEDD", "SHOW Q", "x: NOP\nx: HALT"])
def test_reject_unloadable_programs(source):
    with pytest.raises(ValueError):
        assembler.assemble(source, words=16)


def test_full_default_program_capacity():
    capacity = inspect.signature(assembler.assemble).parameters["words"].default
    program = assembler.assemble("NOP\n" * (capacity - 2) + f"JMP {capacity - 2}")
    assert len(program) == capacity
    assert program[-2:] == bytes([0xC0, capacity - 2])


def test_board_loader_sends_bytes_and_leaves_clock_running(monkeypatch):
    spec = importlib.util.spec_from_file_location("cpu8_loader", ROOT / "tools/load_board.py")
    loader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loader)
    monkeypatch.setattr(time, "sleep_ms", lambda ms: None, raising=False)
    mode_module = types.ModuleType("ttboard.mode")
    mode_module.RPMode = types.SimpleNamespace(ASIC_RP_CONTROL=1)
    monkeypatch.setitem(sys.modules, "ttboard.mode", mode_module)

    class Port:
        def __init__(self, callback=lambda old, new: None):
            self._value = 0
            self.callback = callback

        @property
        def value(self):
            return self._value

        @value.setter
        def value(self, value):
            self.callback(self._value, value)
            self._value = value

    class Board:
        def __init__(self):
            self.received = []
            self.ui_in = Port()
            self.uio_oe_pico = Port()
            self.uio_out = Port(self.control_changed)

        def control_changed(self, old, new):
            if new & 1 and not old & 1:
                assert not new & 2
                assert self.uio_oe_pico.value == 0x03
                assert not self.in_reset
                self.received.append(self.ui_in.value)

        def reset_project(self, value):
            self.in_reset = value

        def clock_project_PWM(self, freq):
            self.frequency = freq

    board = Board()
    program = assembler.assemble((ROOT / "examples/three.asm").read_text())
    loader.load_program(board, program)
    assert bytes(board.received) == program
    assert board.uio_out.value == 2  # RUN remains high.
    assert board.frequency == 1_000_000
    assert not board.in_reset


def test_board_loader_rejects_oversized_program_before_touching_hardware():
    spec = importlib.util.spec_from_file_location("cpu8_loader", ROOT / "tools/load_board.py")
    loader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loader)
    with pytest.raises(ValueError):
        loader.load_program(None, bytes(inspect.signature(loader.load_program).parameters["words"].default + 1))


@pytest.mark.parametrize("source, expected", [
    ("SHOW 3", "14 1f b0"),
    ("SHOW b", "17 1c b0"),
    ("SHOW H", "17 16 b0"),
    ("SHOW -", "14 10 b0"),
    ("SHOW blank", "10 10 b0"),
    ("SHOW .", "18 10 b0"),
    ("SHOW 3.", "1c 1f b0"),
    ("SHOW A\nloop: NOP\nJMP loop", "17 17 b0 00 83"),
])
def test_show_patterns_and_label_expansion(source, expected):
    assert assembler.assemble(source) == bytes.fromhex(expected)


def test_compact_eight_byte_configuration():
    with pytest.raises(ValueError):
        assembler.assemble("NOP\n" * 9, words=8)
    with pytest.raises(ValueError):
        assembler.assemble("JMP 8", words=8)


@pytest.mark.parametrize("op, encoding", [("JMP", 0xC0), ("JZ", 0xD0)])
def test_long_jumps(op, encoding):
    assert assembler.assemble(f"{op} 63", words=64) == bytes([encoding, 63])
    with pytest.raises(ValueError):
        assembler.assemble(f"{op} 64", words=64)


def test_forward_jump_relaxation_cascade():
    source = "JMP far\nJMP edge\n" + "NOP\n" * 13 + "edge: NOP\nfar: HALT"
    program = assembler.assemble(source)
    assert len(program) == 19
    assert program[:4] == bytes.fromhex("c0 12 c0 11")


def test_long_backward_jump_and_non_power_of_two_capacity():
    source = "NOP\n" * 20 + "again: ADDI 1\nJMP again"
    program = assembler.assemble(source, words=24)
    assert program[-2:] == bytes.fromhex("c0 14")
    with pytest.raises(ValueError):
        assembler.assemble(source, words=22)


def test_configure_build_preserves_other_settings(tmp_path):
    spec = importlib.util.spec_from_file_location("cpu8_config", ROOT / "tools/configure_build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path / "src").mkdir()
    rtl = "module test #(parameter PROG_WORDS=64) (); endmodule\n"
    config = '{"PL_TARGET_DENSITY_PCT": 94, "CLOCK_PERIOD": 1000}\n'
    (tmp_path / "src/cpu8.v").write_text(rtl)
    (tmp_path / "src/config.json").write_text(config)
    module.configure(tmp_path, 72, 98)
    assert "PROG_WORDS=72" in (tmp_path / "src/cpu8.v").read_text()
    assert '"PL_TARGET_DENSITY_PCT": 98' in (tmp_path / "src/config.json").read_text()
    assert '"CLOCK_PERIOD": 1000' in (tmp_path / "src/config.json").read_text()
    with pytest.raises(ValueError):
        module.configure(tmp_path, 129, 98)
