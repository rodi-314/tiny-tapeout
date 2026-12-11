// SPDX-License-Identifier: Apache-2.0
// Yosys technology mapping for the intentional positive-enable program latches.
// The GF180 latq cell is non-inverting at its public D/Q pins.
module \$_DLATCH_P_ (input E, D, output Q);
    gf180mcu_fd_sc_mcu7t5v0__latq_1 _TECHMAP_REPLACE_ (.E(E), .D(D), .Q(Q));
endmodule
