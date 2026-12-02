/*
 * Frequency Lab: gated frequency counter + built-in digital synthesiser (NCO)
 * Tiny Tapeout GF180 / TTGF26c        Author: Tejaswee Rowthu
 *
 * 1. NCO (numerically controlled oscillator): an 8-bit phase accumulator adds a
 *    6-bit tuning word (FTW) every clock.  Its MSB is a square wave of
 *        f_nco = f_clk * FTW / 256            (FTW = 0..63)
 * 2. Gated frequency counter: counts rising edges of a chosen signal during a
 *    gate window of (256 << gate_sel) clock cycles and latches a 16-bit result.
 *        f_measured = count / (gate_cycles * T_clk)      (+-1 count)
 * 3. Loopback self-test: src_sel=1 feeds the NCO into the counter inside the
 *    chip, so the expected count is  gate_cycles * FTW / 256  with NO external
 *    signal generator needed.
 *
 * Inputs
 *   ui_in[0]    sig_in   external signal (must be slower than clk/2)
 *   ui_in[3:1]  gate_sel gate = 256 << gate_sel clk cycles (256 .. 32768)
 *   ui_in[5:4]  byte_sel 00: count[7:0]  01: count[15:8]
 *                        10: status {7'b0, valid}   11: 0xA5 (ID byte)
 *   ui_in[6]    src_sel  0 = external sig_in, 1 = internal NCO (loopback)
 *   ui_in[7]    hold     1 = freeze the result register (safe 2-byte read)
 *   uio[5:0]    FTW      NCO tuning word (inputs)
 * Outputs
 *   uo_out[7:0] selected result byte
 *   uio[6]      NCO square-wave output
 *   uio[7]      valid (a full gate has finished since reset / any config change)
 *
 * Changing gate_sel, src_sel or FTW restarts the measurement and clears valid.
 */
`default_nettype none

module tt_um_tejaswee_freqlab (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (1 = output)
    input  wire       ena,      // always 1 when powered, ignore
    input  wire       clk,      // clock
    input  wire       rst_n     // active-low reset
);

  // ---------------------------------------------------------------- inputs
  wire       sig_in   = ui_in[0];
  wire [2:0] gate_sel = ui_in[3:1];
  wire [1:0] byte_sel = ui_in[5:4];
  wire       src_sel  = ui_in[6];
  wire       hold     = ui_in[7];
  wire [5:0] ftw      = uio_in[5:0];

  // ------------------------------------------------------------------ NCO
  reg [7:0] acc;
  always @(posedge clk) begin
    if (!rst_n) acc <= 8'd0;
    else        acc <= acc + {2'b00, ftw};
  end
  wire nco_out = acc[7];

  // ------------------------------------ source mux, synchroniser, edge detect
  wire sig_mux = src_sel ? nco_out : sig_in;

  reg sig_s1, sig_s2, sig_s3;
  reg [9:0] cfg_prev;
  wire cfg_changed = ({src_sel, gate_sel, ftw} != cfg_prev);
  always @(posedge clk) begin
    if (!rst_n) begin
      sig_s1   <= 1'b0;
      sig_s2   <= 1'b0;
      sig_s3   <= 1'b0;
      cfg_prev <= 10'd0;
    end else begin
      cfg_prev <= {src_sel, gate_sel, ftw};
      if (cfg_changed) begin
        // flush: forget any edge still in flight from the old setting
        sig_s1 <= sig_mux;
        sig_s2 <= sig_mux;
        sig_s3 <= sig_mux;
      end else begin
        sig_s1 <= sig_mux;
        sig_s2 <= sig_s1;
        sig_s3 <= sig_s2;
      end
    end
  end
  wire edge_pulse = sig_s2 & ~sig_s3;  // one clk wide pulse per rising edge

  // ------------------------------------------------- gate timer + counter
  reg  [14:0] gate_cnt;
  reg  [15:0] edge_cnt;
  reg  [15:0] result;
  reg         valid;

  wire [14:0] gate_last   = ({7'b0, 8'hFF} << gate_sel) | {7'b0, 8'hFF};
  wire        gate_end    = (gate_cnt == gate_last);

  always @(posedge clk) begin
    if (!rst_n) begin
      gate_cnt <= 15'd0;
      edge_cnt <= 16'd0;
      result   <= 16'd0;
      valid    <= 1'b0;
    end else begin
      if (cfg_changed) begin
        gate_cnt <= 15'd0;
        edge_cnt <= 16'd0;
        valid    <= 1'b0;
      end else if (gate_end) begin
        if (!hold) begin
          result <= edge_cnt + {15'd0, edge_pulse};
          valid  <= 1'b1;
        end
        gate_cnt <= 15'd0;
        edge_cnt <= 16'd0;
      end else begin
        gate_cnt <= gate_cnt + 15'd1;
        edge_cnt <= edge_cnt + {15'd0, edge_pulse};
      end
    end
  end

  // ---------------------------------------------------------- outputs
  reg [7:0] byte_out;
  always @(*) begin
    case (byte_sel)
      2'b00:   byte_out = result[7:0];
      2'b01:   byte_out = result[15:8];
      2'b10:   byte_out = {7'b0, valid};
      default: byte_out = 8'hA5;
    endcase
  end

  assign uo_out  = byte_out;
  assign uio_out = {valid, nco_out, 6'b0};
  assign uio_oe  = 8'b1100_0000;

  wire _unused = &{ena, uio_in[7:6], 1'b0};

endmodule
