// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 rtzor (Palimbit)
//
// Trace bench: runs a program image and prints the machine state at the
// start of every instruction, in the format of tools/mcs48_model.py, so
// that tools/run_bench.py can compare the two line by line. It also checks
// the strobes of BUS transfers and the expander.
//
// Plusargs: +rom=FILE (hex, 2048 bytes), +count=N instructions,
//           +mode=M (bit 0: INT activity, bit 1: slow T1), +ce=K (clocks
//           per oscillator period, 1 or more).
`timescale 1ns/1ps
module palim8049_tb;
  reg clk = 1'b0, reset = 1'b1;
  always #5 clk = ~clk;

  reg [7:0] rom [0:2047];
  reg [7:0] ram [0:127];
  reg [7:0] pmem_q, dmem_q;
  wire [11:0] pmem_addr;
  wire [6:0]  dmem_addr;
  wire        dmem_we;
  wire [7:0]  dmem_wdata;
  wire [7:0]  p1_o, p2_o, db_o;
  wire        db_oe, t0_o, t0_oe, ale, rd_n, wr_n, psen_n, prog_n;

  integer count, mode, cediv, cecnt, i, errors;
  reg ce;
  reg [31:0] n;                       // machine cycles since reset
  reg [31:0] h;
  reg [7:0] e_p1, e_p2, e_bus;
  reg e_t0, e_t1, e_int_n;

  // Pin levels outside the chip, a function of the cycle number (same as
  // ext() in tools/mcs48_model.py).
  always @* begin
    h = n * 32'h9E3779B1;
    h = h ^ (h >> 15);
    h = h * 32'h85EBCA6B;
    h = h ^ (h >> 13);
    e_p1 = h[7:0] | h[15:8];
    e_p2 = h[23:16] | h[31:24];
    e_bus = h[11:4];
    e_t0 = h[3];
    e_t1 = (mode & 2) ? n[2] : h[11];
    e_int_n = (mode & 4) ? (n < 32'd200 || n >= 32'd400) : (mode & 1) ? (h[24:20] != 5'd0) : 1'b1;
  end

  palim8049 dut (
    .clk(clk), .ce(ce), .reset(reset),
    .pmem_addr(pmem_addr), .pmem_data(pmem_q),
    .dmem_addr(dmem_addr), .dmem_we(dmem_we), .dmem_wdata(dmem_wdata), .dmem_rdata(dmem_q),
    .p1_i(p1_o & e_p1), .p1_o(p1_o), .p2_i(p2_o & e_p2), .p2_o(p2_o),
    .db_i(db_oe ? db_o : e_bus), .db_o(db_o), .db_oe(db_oe),
    .t0_i(e_t0), .t1_i(e_t1), .int_n(e_int_n),
    .t0_o(t0_o), .t0_oe(t0_oe), .ale(ale), .rd_n(rd_n), .wr_n(wr_n), .psen_n(psen_n), .prog_n(prog_n)
  );

  always @(posedge clk) begin
    pmem_q <= rom[pmem_addr[10:0]];
    dmem_q <= ram[dmem_addr];
    if (dmem_we && !reset) ram[dmem_addr] <= dmem_wdata;
  end

  always @(posedge clk) begin
    if (reset) begin cecnt <= 0; ce <= 1'b0; end
    else begin
      cecnt <= (cecnt + 1 == cediv) ? 0 : cecnt + 1;
      ce <= (cecnt + 1 == cediv) || cediv == 1;
    end
  end

  // ---- trace -------------------------------------------------------------
  reg [31:0] sum;
  integer done, fd;
  always @(posedge clk) begin
    if (reset) n <= 0;
    else if (ce) begin
      if (dut.ph == 4'd14) n <= n + 1;
      if (dut.ph == 4'd0 && !dut.c2) begin
        sum = 0;
        for (i = 0; i < 128; i = i + 1) sum = sum + (i + 1) * ram[i];
        $fdisplay(fd, "%0d %03h %02h %02h %0d%0d %02h %02h %0d%0d%0d %0d%0d%0d%0d%0d %02h %02h %02h%0d %0d%0d %08h",
          n, dut.pc, dut.a, dut.psw, dut.f1, dut.mb, dut.tmr, dut.pre,
          dut.tf, dut.trun, dut.tcnt, dut.iie, dut.tie, dut.tpend, dut.inprog, dut.irq,
          p1_o, p2_o, db_o, db_oe, prog_n, t0_oe, sum);
        done = done + 1;
        if (done == count) begin $fclose(fd); $display("STROBE ERRORS %0d", errors); $finish; end
      end
    end
  end

  // ---- strobe checks (3-4, 3-11) -------------------------------------------
  // RD and WR are low only in the second cycle of INS, OUTL BUS and MOVX;
  // a write has its data on BUS while WR is low; PSEN never goes low.
  always @(posedge clk) if (!reset && ce) begin
    if (!rd_n && !(dut.c2 && (dut.ir == 8'h08 || dut.ir == 8'h80 || dut.ir == 8'h81))) begin
      errors = errors + 1; $display("ERROR RD outside a BUS read, ir=%02h", dut.ir);
    end
    if (!wr_n && !(dut.c2 && (dut.ir == 8'h02 || dut.ir == 8'h90 || dut.ir == 8'h91))) begin
      errors = errors + 1; $display("ERROR WR outside a BUS write, ir=%02h", dut.ir);
    end
    if (!wr_n && !db_oe) begin errors = errors + 1; $display("ERROR WR with BUS floating"); end
    if (!rd_n && (dut.ir == 8'h80 || dut.ir == 8'h81) && db_oe) begin
      errors = errors + 1; $display("ERROR MOVX read with BUS driven");
    end
    if (!psen_n) begin errors = errors + 1; $display("ERROR PSEN active"); end
    if (ale != (dut.ph >= 4'd12)) begin errors = errors + 1; $display("ERROR ALE outside S5"); end
  end

  reg [1023:0] romfile, outfile;
  initial begin
    errors = 0; done = 0;
    if (!$value$plusargs("rom=%s", romfile)) begin $display("ERROR no +rom"); $finish; end
    if (!$value$plusargs("out=%s", outfile)) outfile = "trace.txt";
    if (!$value$plusargs("count=%d", count)) count = 1000;
    if (!$value$plusargs("mode=%d", mode)) mode = 0;
    if (!$value$plusargs("ce=%d", cediv)) cediv = 2;
    for (i = 0; i < 128; i = i + 1) ram[i] = 8'h00;
    $readmemh(romfile, rom);
    fd = $fopen(outfile, "w");
    repeat (4) @(posedge clk);
    reset = 1'b0;
  end

endmodule
