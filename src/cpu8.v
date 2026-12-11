// SPDX-License-Identifier: Apache-2.0
`default_nettype none

// Standalone accumulator CPU. All writable storage is on-chip.
module tt_um_rodi314_cpu8 #(parameter PROG_BITS=4) (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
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
    localparam [PROG_BITS:0] WORDS = {1'b1, {PROG_BITS{1'b0}}};
    reg [7:0] program_mem [0:WORDS-1];
    reg [PROG_BITS:0] loaded;
    always @(posedge clk) begin
        if (!rst_n) loaded <= 0;
        else if (ena) begin
            if (run_prev && !run) loaded <= 0;
            else if (!run && load_edge && loaded < WORDS) begin
                program_mem[loaded[PROG_BITS-1:0]] <= inputs_sync;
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

    reg [PROG_BITS-1:0] pc;
    reg [7:0] acc, scratch, display_value, wait_ticks;
    reg halted;
    wire [7:0] instruction = program_mem[pc];
    wire [3:0] opcode = instruction[7:4];
    wire [3:0] operand = instruction[3:0];
    wire invalid_target = |(operand >> PROG_BITS);
    always @(posedge clk) begin
        if (!rst_n) begin
            pc <= 0;
            acc <= 0;
            scratch <= 0;
            display_value <= 0;
            wait_ticks <= 0;
            halted <= 0;
        end else if (ena) begin
            if (!run) begin
                pc <= 0;
                acc <= 0;
                wait_ticks <= 0;
                halted <= 0;
            end else if (!halted) begin
                if (wait_ticks != 0) begin
                    if (tick) wait_ticks <= wait_ticks - 1'b1;
                end else if ({1'b0, pc} >= loaded) begin
                    // Running off the loaded program stops, rather than executing Xs.
                    halted <= 1;
                end else begin
                    pc <= pc + 1'b1;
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
                            pc <= operand[PROG_BITS-1:0];
                            if (invalid_target) halted <= 1;
                        end
                        4'h9: if (acc == 0) begin
                            pc <= operand[PROG_BITS-1:0];
                            if (invalid_target) halted <= 1;
                        end
                        4'ha: acc <= inputs_sync;
                        4'hb: display_value <= acc;
                        4'hc: halted <= 1; // Reserved instruction
                        4'hd: halted <= 1; // Reserved instruction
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
