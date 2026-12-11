`default_nettype none
`timescale 1ns / 1ps
`ifndef CPU8_PROG_WORDS
`define CPU8_PROG_WORDS 32
`endif

module tb;
    reg clk=0, rst_n=0, ena=1;
    reg [7:0] ui_in=0, uio_in=0;
    wire [7:0] uo_out, uio_out, uio_oe;

    initial begin
        $dumpfile("tb.fst");
        $dumpvars(1, tb);
    end

`ifdef GL_TEST
    wire VPWR = 1'b1;
    wire VGND = 1'b0;
    tt_um_rodi314_cpu8 user_project (
        .VPWR(VPWR), .VGND(VGND),
`else
    tt_um_rodi314_cpu8 #(.PROG_WORDS(`CPU8_PROG_WORDS)) user_project (
`endif
        .clk(clk), .rst_n(rst_n), .ena(ena),
        .ui_in(ui_in), .uo_out(uo_out),
        .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe)
    );
endmodule
