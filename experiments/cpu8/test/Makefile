SIM ?= icarus
export PROG_BITS ?= 4
COMPILE_ARGS += -DCPU8_PROG_BITS=$(PROG_BITS)
SIM_BUILD = sim_build/$(PROG_BITS)
TOPLEVEL_LANG = verilog
ROOT := $(abspath ..)
VERILOG_SOURCES = $(ROOT)/rtl/cpu8.v $(ROOT)/test/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = test_cpu8
include $(shell cocotb-config --makefiles)/Makefile.sim
