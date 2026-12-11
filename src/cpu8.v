// SPDX-License-Identifier: Apache-2.0
`default_nettype none

// Standalone accumulator CPU. All writable storage is on-chip.
module tt_um_rodi314_cpu8 #(parameter PROG_WORDS=32) (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
    localparam PROG_BITS = $clog2(PROG_WORDS);
    reg [7:0] inputs_meta, inputs_sync;
    reg [1:0] ctrl_meta, ctrl;
    reg load_prev, run_prev;
    wire run = ctrl[1];
    wire load_edge = ctrl[0] & ~load_prev;

    always @(posedge clk) begin
        if (!rst_n) begin
            inputs_meta <= 0;
            inputs_sync <= 0;
            ctrl_meta <= 0;
            ctrl <= 0;
            load_prev <= 0;
            run_prev <= 0;
        end else if (ena) begin
            inputs_meta <= ui_in;
            inputs_sync <= inputs_meta;
            ctrl_meta <= uio_in[1:0];
            ctrl <= ctrl_meta;
            load_prev <= ctrl[0];
            run_prev <= run;
        end
    end

    // Compact instruction: high nibble opcode, low nibble operand.
    // LIT shifts one nibble into A, so two LITs construct any 8-bit constant.
    localparam [PROG_BITS:0] WORDS = PROG_WORDS[PROG_BITS:0];
    localparam [7:0] ADDRESS_LIMIT = PROG_WORDS[7:0];
    reg [7:0] program_mem [0:WORDS-1];
    reg [PROG_BITS:0] loaded;
    wire program_write = rst_n && ena && !run && !run_prev && load_edge && loaded < WORDS;
    // All program bits shift on one shared write clock, avoiding a separate
    // gated clock per byte. An integrated gate holds its enable during CLK high.
    wire program_clock;
`ifdef SYNTHESIS
    gf180mcu_fd_sc_mcu7t5v0__icgtp_1 program_clock_gate (
        .CLK(clk), .E(program_write), .TE(1'b0), .Q(program_clock)
    );
`else
    reg program_clock_enable;
    // Behavioral equivalent of the GF180 integrated clock gate for RTL tests.
    /* verilator lint_off LATCH */
    always @* begin
        if (!clk) program_clock_enable = program_write;
    end
    /* verilator lint_on LATCH */
    assign program_clock = clk & program_clock_enable;
`endif
    integer shift_index;
    always @(posedge program_clock) begin
        for (shift_index=PROG_WORDS-1; shift_index>0; shift_index=shift_index-1)
            program_mem[shift_index] <= program_mem[shift_index-1];
        program_mem[0] <= inputs_sync;
    end
    always @(posedge clk) begin
        if (!rst_n) loaded <= 0;
        else if (ena) begin
            if (run_prev && !run) loaded <= 0;
            else if (program_write) begin
                loaded <= loaded + 1'b1;
            end
        end
    end

    // At a 1 MHz chip clock this tick is 1.024 ms. Used by the WAIT instruction.
    reg [9:0] divider;
    wire tick = &divider;
    always @(posedge clk) begin
        if (!rst_n) divider <= 0;
        else if (ena) divider <= divider + 1'b1;
    end

    localparam integer LAST = PROG_WORDS-1;
    localparam [PROG_BITS-1:0] LAST_ADDRESS = LAST[PROG_BITS-1:0];
    reg [PROG_BITS-1:0] pc;
    wire [PROG_BITS-1:0] next_pc = pc == LAST_ADDRESS ? {PROG_BITS{1'b0}} : pc + 1'b1;
    reg [7:0] acc, scratch, display_value, wait_ticks;
    reg halted, branch_pending, branch_taken;
    // Sequential uploads are held newest-first. Translate logical PC so the
    // external upload order and instruction addresses remain unchanged.
    wire [PROG_BITS-1:0] physical_pc = loaded[PROG_BITS-1:0] - 1'b1 - pc;
    wire [7:0] instruction;
    wire [PROG_WORDS-1:0] read_select;
    genvar read_word, read_bit;
    generate
        for (read_word=0; read_word<PROG_WORDS; read_word=read_word+1) begin : read_decoder
            localparam [PROG_BITS-1:0] ADDRESS = read_word[PROG_BITS-1:0];
            assign read_select[read_word] = physical_pc == ADDRESS;
        end
        for (read_bit=0; read_bit<8; read_bit=read_bit+1) begin : read_plane
            wire [PROG_WORDS-1:0] selected_bits;
            for (read_word=0; read_word<PROG_WORDS; read_word=read_word+1) begin : read_cell
                assign selected_bits[read_word] = program_mem[read_word][read_bit] & read_select[read_word];
            end
            assign instruction[read_bit] = |selected_bits;
        end
    endgenerate
    wire [3:0] opcode = instruction[7:4];
    wire [3:0] operand = instruction[3:0];
    wire [7:0] short_target = {4'b0,operand};
    wire invalid_target = short_target >= ADDRESS_LIMIT;
    always @(posedge clk) begin
        if (!rst_n) begin
            pc <= 0;
            acc <= 0;
            scratch <= 0;
            display_value <= 0;
            wait_ticks <= 0;
            halted <= 0;
            branch_pending <= 0;
            branch_taken <= 0;
        end else if (ena) begin
            if (!run) begin
                pc <= 0;
                acc <= 0;
                wait_ticks <= 0;
                halted <= 0;
                branch_pending <= 0;
                branch_taken <= 0;
            end else if (!halted) begin
                if (wait_ticks != 0) begin
                    if (tick) wait_ticks <= wait_ticks - 1'b1;
                end else if ({1'b0, pc} >= loaded) begin
                    // Running off the loaded program stops, rather than executing Xs.
                    halted <= 1;
                end else if (branch_pending) begin
                    branch_pending <= 0;
                    pc <= next_pc;
                    if (branch_taken) begin
                        pc <= instruction[PROG_BITS-1:0];
                        if (instruction >= ADDRESS_LIMIT) halted <= 1;
                    end
                end else begin
                    pc <= next_pc;
                    case (opcode)
                        4'h0: begin end // NOP
                        4'h1: acc <= {acc[3:0], operand};
                        4'h2: acc <= acc + {4'b0, operand};
                        4'h3: acc <= acc - {4'b0, operand};
                        4'h4: acc <= acc & {4'b0, operand};
                        4'h5: acc <= acc ^ {4'b0, operand};
                        4'h6: scratch <= acc;
                        4'h7: acc <= acc + scratch;
                        4'h8: begin
                            pc <= short_target[PROG_BITS-1:0];
                            if (invalid_target) halted <= 1;
                        end
                        4'h9: if (acc == 0) begin
                            pc <= short_target[PROG_BITS-1:0];
                            if (invalid_target) halted <= 1;
                        end
                        4'ha: acc <= inputs_sync;
                        4'hb: display_value <= acc;
                        4'hc: begin // Long JMP: next byte is an absolute address.
                            branch_pending <= 1;
                            branch_taken <= 1;
                            if (pc == LAST_ADDRESS) halted <= 1;
                        end
                        4'hd: begin // Long JZ always consumes its address byte.
                            branch_pending <= 1;
                            branch_taken <= (acc == 0);
                            if (pc == LAST_ADDRESS) halted <= 1;
                        end
                        4'he: wait_ticks <= {operand,4'b0};
                        4'hf: halted <= 1;
                    endcase
                end
            end
        end
    end

    // Bits [6:0] directly drive a..g; bit 7 drives the decimal point.
    // Character encoding is performed by software, with no hardware font table.
    assign uo_out = display_value;
    assign uio_out = {loaded == WORDS, 2'b0, halted, 4'b0};
    assign uio_oe = 8'h90;
    wire _unused = &{uio_in[7:2], 1'b0};
endmodule
