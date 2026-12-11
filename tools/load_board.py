"""MicroPython loader for a selected CPU8 project on the Tiny Tapeout demo PCB.

The RP2350 supplies loading and a hardware PWM clock, never CPU memory services.
Requires ttboard firmware with ui_in, uio_out, and uio_oe_pico port objects.
No board is changed just by importing this module. Hardware execution is untested.
"""


def load_program(tt, program, words=32):
    program = bytes(program)
    if not isinstance(words, int) or not 8 <= words <= 128 or not 1 <= len(program) <= words:
        raise ValueError("program must contain 1..capacity bytes; capacity must be 8..128")
    from time import sleep_ms
    from ttboard.mode import RPMode

    # Select the manufactured/FPGA CPU8 project before calling this function.
    # Set all input DIP switches OFF, so the RP can drive the input bus.
    tt.reset_project(True)
    tt.mode = RPMode.ASIC_RP_CONTROL
    tt.uio_oe_pico.value = 0x03  # Only drive LOAD and RUN, the ASIC's two control inputs.
    ctrl = 0
    tt.uio_out.value = ctrl
    tt.ui_in.value = 0
    tt.clock_project_PWM(1_000_000)
    sleep_ms(1)
    tt.reset_project(False)
    sleep_ms(1)
    for instruction in program:
        tt.ui_in.value = instruction
        sleep_ms(1)
        tt.uio_out.value = ctrl | 1
        sleep_ms(1)
        tt.uio_out.value = ctrl
        sleep_ms(1)
    tt.ui_in.value = 0
    tt.uio_out.value = ctrl | 2
    # Return with a free-running hardware clock. No service loop is necessary.
