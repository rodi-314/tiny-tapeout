SIM ?= icarus
FST ?= -fst
TOPLEVEL_LANG = verilog
SRC_DIR := $(abspath ../src)
export PROG_WORDS ?= 32
COMPILE_ARGS += -DCPU8_PROG_WORDS=$(PROG_WORDS)

ifeq ($(GATES),yes)
# Set PROG_WORDS to the capacity used to harden this fixed netlist.
SIM_BUILD = sim_build/gl
COMPILE_ARGS += -DGL_TEST -DFUNCTIONAL -DUSE_POWER_PINS -DSIM -DUNIT_DELAY=\#1
VERILOG_SOURCES += $(PDK_ROOT)/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/verilog/primitives.v
VERILOG_SOURCES += $(PDK_ROOT)/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/verilog/gf180mcu_fd_sc_mcu7t5v0.v
VERILOG_SOURCES += $(CURDIR)/gate_level_netlist.v
else
SIM_BUILD = sim_build/rtl-$(PROG_WORDS)
VERILOG_SOURCES += $(SRC_DIR)/cpu8.v
endif

VERILOG_SOURCES += $(CURDIR)/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = test_cpu8
include $(shell cocotb-config --makefiles)/Makefile.sim
