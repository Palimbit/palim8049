// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 rtzor (Palimbit)
//
// 8049 single-chip microcomputer (MCS-48 family).
//
// Page references are to the MCS-48 Family of Single Chip Microcomputers
// User's Manual, Intel, 1980; docs/spec.md gives the details.
//
// Timing: one oscillator period per ce pulse. A state is three periods and a
// machine cycle five states, S1 to S5, so fifteen periods (2-9, 2-10). ph
// counts the fifteen periods of the cycle: S1 is ph 0-2, S2 3-5, S3 6-8,
// S4 9-11 and S5 12-14. Every instruction takes one or two cycles (4-5).
//
// The 2 KB program memory and the 128-byte data memory are outside the
// module. Both are read with one clock of latency: the address is stable for
// at least one clock before the data is taken.
module palim8049 (
  input  wire        clk,
  input  wire        ce,            // one pulse per oscillator period
  input  wire        reset,         // RESET pin, active high, synchronous

  output wire [11:0] pmem_addr,     // program memory address
  input  wire [7:0]  pmem_data,

  output wire [6:0]  dmem_addr,     // data memory (registers, stack, RAM)
  output wire        dmem_we,
  output wire [7:0]  dmem_wdata,
  input  wire [7:0]  dmem_rdata,

  input  wire [7:0]  p1_i,          // pin levels of port 1
  output reg  [7:0]  p1_o,          // port 1 output latch
  input  wire [7:0]  p2_i,          // pin levels of port 2
  output reg  [7:0]  p2_o,          // port 2 output latch
  input  wire [7:0]  db_i,          // BUS pin levels
  output reg  [7:0]  db_o,
  output reg         db_oe,         // BUS driven

  input  wire        t0_i,
  input  wire        t1_i,
  input  wire        int_n,
  output wire        t0_o,          // state clock on T0 after ENT0 CLK
  output reg         t0_oe,
  output wire        ale,
  output wire        rd_n,
  output wire        wr_n,
  output wire        psen_n,
  output reg         prog_n
);
  // ---------------------------------------------------------------------
  // Machine state
  reg  [3:0]  ph;                    // oscillator period within the cycle
  reg         c2;                    // second cycle of a two-cycle instruction
  reg  [7:0]  ir;                    // instruction register
  reg  [7:0]  t;                     // operand: register, data memory or immediate byte
  reg  [6:0]  ra;                    // data memory address
  reg  [7:0]  a;                     // accumulator
  reg  [11:0] pc;
  reg         cy, ac, f0, bs, f1;
  reg  [2:0]  sp;
  reg         mb;                    // memory bank flip-flop (DBF), 3-2
  reg         cond;                  // branch condition
  reg  [7:0]  tmr;
  reg  [4:0]  pre;                   // timer prescaler, divides cycles by 32
  reg         trun, tcnt, tf, tpend, tie, t1d;
  reg         iie, inprog, intff, irq, ivec;

  wire [7:0]  psw = {cy, ac, f0, bs, 1'b1, sp};    // bit 3 reads as one, 2-6
  wire [3:0]  hi = ir[7:4];
  wire [3:0]  lo = ir[3:0];

  // ---------------------------------------------------------------------
  // Decoding
  wire regop   = ir[3] | (ir[2:1] == 2'b00);       // Rr or @Ri operand
  wire indir   = ~ir[3] & (ir[2:1] == 2'b00) & ~(hi == 4'h8 | hi == 4'h9);
  wire jmpcall = lo == 4'h4;
  wire call    = jmpcall & ir[4];
  wire ret     = ir == 8'h83 | ir == 8'h93;
  wire lookup  = ir == 8'hA3 | ir == 8'hB3 | ir == 8'hE3;  // MOVP, JMPP, MOVP3
  wire cjump   = lo == 4'h6 | (lo == 4'h2 & ir[4]);
  wire djnz    = hi == 4'hE & ir[3];
  wire movx    = (hi == 4'h8 | hi == 4'h9) & ir[3:1] == 3'b000;
  wire expand  = ir[3:2] == 2'b11 & (hi == 4'h0 | hi == 4'h3 | hi == 4'h8 | hi == 4'h9);
  wire portrow = ir[3] & ~ir[2] & (hi == 4'h0 | hi == 4'h3 | hi == 4'h8 | hi == 4'h9);

  // Two-cycle instructions (4-5): immediate operands, jumps, calls, returns,
  // table lookups and all input/output.
  wire two = (lo == 4'h3) | jmpcall | cjump | ir == 8'h02 |
             ((lo[3:1] == 3'b000) & (hi == 4'h8 | hi == 4'h9 | hi == 4'hB)) |
             (ir[3] & (hi == 4'h0 | hi == 4'h3 | hi == 4'h8 | hi == 4'h9 | hi == 4'hB | hi == 4'hE));
  // Two-byte instructions: the second byte is fetched in the second cycle.
  wire twobyte = (lo == 4'h3 & (hi <= 4'h5 | hi == 4'hD)) | jmpcall | cjump |
                 ((lo[3:1] == 3'b000 | ir[3]) & hi == 4'hB) | djnz |
                 ((hi == 4'h8 | hi == 4'h9) & ir[3:2] == 2'b10);
  // Data memory writes in the execute state.
  wire wrc = ((hi == 4'h1 | hi == 4'h2 | hi == 4'hA | hi == 4'hB) & regop) |
             (hi == 4'h3 & ir[3:1] == 3'b000) | (hi == 4'hC & ir[3]);

  wire bus_rd = ir == 8'h08 | (movx & ~ir[4]);            // INS, MOVX A,@Ri
  wire bus_wr = ir == 8'h02 | (movx & ir[4]);             // OUTL BUS, MOVX @Ri,A
  wire last = c2 | ~two;
  wire tick = ce;

  // ---------------------------------------------------------------------
  // Arithmetic
  // One adder serves ADD, ADDC, INC A, DEC A and DA A. Decimal adjust
  // (4-14) adds 06h if the low digit exceeds nine or AC is set, and 60h if
  // the high digit, after any carry from the low one, exceeds nine or C is
  // set; a carry out of either step sets C.
  wire       cin    = (hi == 4'h7 | ir == 8'h13) & cy;     // ADDC
  wire       da_lo  = (a[3:0] > 4'd9) | ac;
  wire       da_hi  = (a[7:4] > 4'd9) | cy | (a[7:4] == 4'd9 & a[3:0] > 4'd9);
  wire [7:0] addend = ir == 8'h57 ? {1'b0, da_hi, da_hi, 2'b00, da_lo, da_lo, 1'b0} :
                      ir == 8'h17 ? 8'h01 : ir == 8'h07 ? 8'hFF : t;
  wire [8:0] sum    = {1'b0, a} + {1'b0, addend} + {8'd0, cin};
  wire       sum_ac = sum[4] ^ a[4] ^ t[4];
  wire [7:0] t_step = t + (hi == 4'h1 ? 8'h01 : 8'hFF);    // INC, or DEC and DJNZ
  // Value read in the second cycle: program memory table, BUS or a port.
  wire [7:0] inval  = lookup ? pmem_data : bus_rd ? db_i : expand ? {4'd0, p2_i[3:0]} :
                      ir[1] ? p2_i : p1_i;

  wire [10:0] pc_inc = pc[10:0] + 11'd1;           // bit 11 does not count, 2-6
  wire [3:0]  stk    = {1'b0, sp} + 4'd4;           // 8 + 2 * SP, 2-6
  wire [3:0]  stk_m1 = {1'b0, sp - 3'd1} + 4'd4;
  wire        pc11   = mb & ~inprog;                 // forced to 0 in interrupt service, 3-2
  wire [11:0] pc_jump = {pc11 & ~irq, ir[7:5], t};   // JMP, CALL, interrupt vector

  // ---------------------------------------------------------------------
  // Memory ports
  assign pmem_addr  = (c2 & lookup & ph != 4'd0 & ~ph[3]) ? {ir[6] ? 4'b0011 : pc[11:8], a} : pc;
  assign dmem_addr  = ra;
  wire   push_lo    = c2 & call & ph == 4'd5;
  wire   push_hi    = c2 & call & ph == 4'd6;
  assign dmem_we    = (ph == 4'd10 & (last ? wrc : (djnz & ~c2))) | push_lo | push_hi;
  assign dmem_wdata = push_lo ? pc[7:0] : push_hi ? {psw[7:4], pc[11:8]} : t;

  // ---------------------------------------------------------------------
  // Strobes (3-11). ALE once per cycle in S5; RD and WR in S1-S2 of the
  // second cycle of the BUS transfers. The program never leaves the internal
  // 2 KB, so PSEN stays inactive.
  assign ale    = ph >= 4'd12;
  assign rd_n   = ~(c2 & bus_rd & ph <= 4'd5);
  assign wr_n   = ~(c2 & bus_wr & ph <= 4'd5);
  assign psen_n = 1'b1;
  assign t0_o   = ph == 4'd0 | ph == 4'd3 | ph == 4'd6 | ph == 4'd9 | ph == 4'd12;

  // Interrupt request at the end of an instruction (2-7, 2-8): external
  // first, then the timer; none while one is in progress.
  wire want = ~inprog & ((iie & intff) | (tie & tpend));

  // Timer/event counter input (2-9): prescaler carry or a high-to-low
  // transition on T1 seen at successive S4 samples.
  wire tinc = trun & (tcnt ? (t1d & ~t1_i) : (pre == 5'd31));

  always @(posedge clk) begin
    if (reset) begin
      // Reset (2-12): PC, SP, register bank, memory bank, BUS floating,
      // ports high, interrupts off, timer stopped, timer flag, F0, F1 and the
      // T0 clock cleared. The timer register keeps its value.
      ph <= 4'd0; c2 <= 1'b0; ir <= 8'h00; pc <= 12'd0; sp <= 3'd0;
      bs <= 1'b0; mb <= 1'b0; f0 <= 1'b0; f1 <= 1'b0;
      db_oe <= 1'b0; p1_o <= 8'hFF; p2_o <= 8'hFF; prog_n <= 1'b1;
      iie <= 1'b0; tie <= 1'b0; tpend <= 1'b0; inprog <= 1'b0; irq <= 1'b0;
      trun <= 1'b0; tf <= 1'b0; t0_oe <= 1'b0;
    end else if (tick) begin
      ph <= (ph == 4'd14) ? 4'd0 : ph + 4'd1;

      // ---- S1: fetch ----------------------------------------------------
      if (ph == 4'd0) begin
        if (!c2) begin
          ir <= irq ? 8'h14 : pmem_data;              // interrupt: CALL to 3 or 7
          if (irq) begin
            inprog <= 1'b1;
            if (ivec) tpend <= 1'b0;                  // the timer call clears its request
          end
        end else begin
          t <= irq ? {5'd0, ivec, 2'b11} : pmem_data; // second byte or vector
          if (ir == 8'h93) inprog <= 1'b0;            // RETR, second cycle (2-8)
        end
      end
      if (!c2 && ph == 4'd1) ra <= {2'b00, bs, bs, ir[3] ? ir[2:0] : {2'b00, ir[0]}};
      if (!c2 && ph == 4'd3 && indir) ra <= dmem_rdata[6:0];

      // ---- S2: program counter, operand -----------------------------------
      if (ph == 4'd3) begin
        if (!irq && (!c2 || twobyte)) pc[10:0] <= pc_inc;
      end
      if (!c2 && ph == 4'd5) t <= dmem_rdata;

      // ---- returns (first cycle) ------------------------------------------
      if (!c2 && ret) begin
        if (ph == 4'd6) ra <= {2'b00, stk_m1, 1'b1};
        if (ph == 4'd8) begin t <= dmem_rdata; ra[0] <= 1'b0; sp <= sp - 3'd1; end
        if (ph == 4'd10) begin
          pc <= {t[3:0], dmem_rdata};
          if (ir[4]) {cy, ac, f0, bs} <= t[7:4];      // RETR
        end
      end

      // ---- calls (second cycle) -------------------------------------------
      if (c2 && call) begin
        if (ph == 4'd4) ra <= {2'b00, stk, 1'b0};
        if (ph == 4'd5) ra[0] <= 1'b1;
        if (ph == 4'd6) begin
          sp <= sp + 3'd1;
          pc <= pc_jump;
        end
      end

      // ---- S3: conditions, BUS address, expander nibble -------------------
      if (!c2 && ph == 4'd6) begin
        if (cjump) case (lo)
          4'h2: cond <= a[ir[7:5]];                   // JBb
          default:
            case (hi)
              4'h1: begin cond <= tf; tf <= 1'b0; end // JTF clears the flag
              4'h2: cond <= ~t0_i;
              4'h3: cond <= t0_i;
              4'h4: cond <= ~t1_i;
              4'h5: cond <= t1_i;
              4'h7: cond <= f1;
              4'h8: cond <= ~int_n;
              4'h9: cond <= a != 8'd0;
              4'hB: cond <= f0;
              4'hC: cond <= a == 8'd0;
              4'hE: cond <= ~cy;
              4'hF: cond <= cy;
              default: cond <= 1'b0;
            endcase
        endcase
        if (movx) begin db_o <= t; db_oe <= 1'b1; end
        if (expand) begin
          p2_o[3:0] <= {ir[7], ir[4], ir[1:0]};       // instruction code and port, 3-6
          prog_n <= 1'b0;
        end
      end

      // ---- S2 of the second cycle: inputs -----------------------------------
      if (c2 && ph == 4'd5) begin
        // MOVP, MOVP3, INS, MOVX read, IN, MOVD A,P
        if ((lookup & ~ir[4]) | bus_rd | (portrow & hi == 4'h0 & ir[1:0] != 2'b00) | (expand & hi == 4'h0))
          a <= inval;
        if (lookup && ir[4]) t <= pmem_data;                    // JMPP @A: new PC low byte
        if (expand && hi == 4'h0) prog_n <= 1'b1;
      end

      // ---- S4: timer, execute ---------------------------------------------
      if (ph == 4'd9) begin
        t1d <= t1_i;
        if (trun && !tcnt) pre <= pre + 5'd1;
        if (tinc) begin
          tmr <= tmr + 8'd1;
          if (tmr == 8'hFF) begin tf <= 1'b1; if (tie) tpend <= 1'b1; end
        end
        if (!c2 && djnz) begin t <= t_step; cond <= t != 8'd1; end
        if (!c2 && expand && hi != 4'h0) p2_o[3:0] <= a[3:0];     // expander data
        if (c2 && (((cjump | djnz) & cond) | (lookup & ir[4]))) pc[7:0] <= t;
        if (c2 && jmpcall && !call) pc <= pc_jump;
        if (c2 && movx) db_oe <= 1'b0;
        if (c2 && portrow && ir[1:0] == 2'b00 && hi[3]) begin  // ANL/ORL BUS,#data
          db_o <= ir[4] ? (db_o & t) : (db_o | t);
        end
        if (c2 && portrow && ir[1:0] != 2'b00 && hi[3]) begin  // ANL/ORL Pp,#data
          if (ir[1]) p2_o <= ir[4] ? (p2_o & t) : (p2_o | t);
          else       p1_o <= ir[4] ? (p1_o & t) : (p1_o | t);
        end
        if (last) begin
          casez (ir)
            8'h03, 8'h13, 8'b0110_1???, 8'b0110_000?, 8'b0111_1???, 8'b0111_000?: begin
              a <= sum[7:0]; cy <= sum[8]; ac <= sum_ac;           // ADD, ADDC (AC from bit 3)
            end
            8'h53, 8'b0101_1???, 8'b0101_000?: a <= a & t;          // ANL
            8'h43, 8'b0100_1???, 8'b0100_000?: a <= a | t;          // ORL
            8'hD3, 8'b1101_1???, 8'b1101_000?: a <= a ^ t;          // XRL
            8'h27: a <= 8'd0;
            8'h37: a <= ~a;
            8'h23, 8'b1111_1???, 8'b1111_000?: a <= t;              // MOV A,...
            8'b1010_1???, 8'b1010_000?: t <= a;                     // MOV Rr/@Ri,A
            8'b0010_1???, 8'b0010_000?: begin a <= t; t <= a; end   // XCH
            8'b0011_000?: begin a[3:0] <= t[3:0]; t[3:0] <= a[3:0]; end  // XCHD
            8'b0001_1???, 8'b0001_000?, 8'b1100_1???: t <= t_step;  // INC Rr/@Ri, DEC Rr
            8'h17, 8'h07: a <= sum[7:0];                            // INC A, DEC A
            8'h47: a <= {a[3:0], a[7:4]};
            8'h57: begin a <= sum[7:0]; cy <= cy | sum[8]; end
            8'hE7: a <= {a[6:0], a[7]};
            8'hF7: {cy, a} <= {a, cy};
            8'h77: a <= {a[0], a[7:1]};
            8'h67: {a, cy} <= {cy, a};
            8'h97: cy <= 1'b0;
            8'hA7: cy <= ~cy;
            8'h85: f0 <= 1'b0;
            8'h95: f0 <= ~f0;
            8'hA5: f1 <= 1'b0;
            8'hB5: f1 <= ~f1;
            8'hC7: a <= psw;
            8'hD7: {cy, ac, f0, bs, sp} <= {a[7:4], a[2:0]};
            8'h42: a <= tmr;
            8'h62: tmr <= a;
            8'h05: iie <= 1'b1;
            8'h15: iie <= 1'b0;
            8'h25: tie <= 1'b1;
            8'h35: begin tie <= 1'b0; tpend <= 1'b0; end
            8'hC5: bs <= 1'b0;
            8'hD5: bs <= 1'b1;
            8'hE5: mb <= 1'b0;
            8'hF5: mb <= 1'b1;
            8'h75: t0_oe <= 1'b1;
            default: ;
          endcase
        end
      end

      // ---- S5: port outputs, timer control, interrupt sample --------------
      if (ph == 4'd12) begin
        if (!c2 && (ir == 8'h39 || ir == 8'h3A)) begin               // OUTL Pp,A
          if (ir[1]) p2_o <= a; else p1_o <= a;
        end
        if (!c2 && ir == 8'h02) begin db_o <= a; db_oe <= 1'b1; end  // OUTL BUS,A
        if (!c2 && expand) begin
          if (hi == 4'h0) p2_o[3:0] <= 4'hF;           // expander read: lines float
          else prog_n <= 1'b1;                         // expander write: data strobe
        end
        if (ir == 8'h55) begin trun <= 1'b1; tcnt <= 1'b0; pre <= 5'd0; end  // STRT T
        if (ir == 8'h45) begin trun <= 1'b1; tcnt <= 1'b1; end               // STRT CNT
        if (ir == 8'h65) trun <= 1'b0;                                       // STOP TCNT
        if (c2 || !two) intff <= ~int_n;               // not in the first of two cycles
      end

      // ---- end of cycle ---------------------------------------------------
      if (ph == 4'd14) begin
        c2 <= ~last;
        if (!c2 && movx) begin db_o <= a; db_oe <= ir[4]; end  // BUS data or floating for the transfer
        if (last) begin
          irq  <= want;
          ivec <= ~(iie & intff);
        end
      end
    end
  end

  // Registers that reset does not touch start from zero in simulation and
  // in the FPGA.
  initial begin
    a = 8'd0; t = 8'd0; ra = 7'd0; cy = 1'b0; ac = 1'b0; cond = 1'b0;
    tmr = 8'd0; pre = 5'd0; tcnt = 1'b0; t1d = 1'b0; intff = 1'b0; ivec = 1'b0;
    db_o = 8'd0;
  end
endmodule
