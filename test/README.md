# CPU8 simulation tests

Install Icarus Verilog and `pip install -r test/requirements.txt`. Run the
following from the repository root:

```sh
python -m pytest test/test_tools.py
cd test
make -B
python -m cocotb_tools.check_results results.xml
```

The default tests exercise the actual tapeout design: a 40-byte CPU8 with direct
seven-segment output. All eleven cocotb tests use the external loading and I/O
pins. The assembler and board-loader tests run separately with pytest.

The optional smaller RTL configuration can be checked with:

```sh
make -B PROG_WORDS=16
python -m cocotb_tools.check_results results.xml
```

For gate-level simulation, obtain the generated CPU8 netlist from the `tt_submission`
artifact and copy it to `test/gate_level_netlist.v`. With the matching GF180 PDK
installed, run from `test/`:

```sh
GATES=yes make -B
python -m cocotb_tools.check_results results.xml
```

`PDK_ROOT` must point to the PDK installation. Gate-level tests require the matching
`PROG_WORDS` capacity and instantiate the fixed netlist without an RTL parameter override.
The same eleven tests must pass at RTL and gate level. `tb.fst` and `results.xml`
are generated for debugging and CI reporting.
