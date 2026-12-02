<!---
This file is used to generate your project datasheet. Keep the section headings.
-->

## How it works

**Frequency Lab** has three parts:

1. **NCO (digital synthesiser).** An 8-bit phase accumulator adds a 6-bit tuning word (FTW) every clock. Its top bit is a square wave: `f_nco = f_clk x FTW / 256` (FTW 0 to 63).
2. **Gated frequency counter.** The chosen signal goes through a 2-flop synchroniser and edge detector. A gate timer opens a window of `256 << gate_sel` clock cycles (256 to 32768). Rising edges in the window are counted in a 16-bit counter. At the end of the window the count is latched and `valid` goes high. `f_measured = count / (gate_cycles x clock_period)`, accurate to +-1 count.
3. **Loopback self-test.** With `src_sel = 1` the NCO feeds the counter inside the chip, so the expected count is `gate_cycles x FTW / 256`. No external signal generator is needed to prove the chip works.

Changing `gate_sel`, `src_sel` or `FTW` restarts the measurement and clears `valid`. `hold = 1` freezes the result so both bytes can be read safely. The external input must be slower than `clk/2`.

## Pin map

| Pin | Dir | Function |
|---|---|---|
| ui_in[0] | in | external signal under test |
| ui_in[3:1] | in | gate_sel: gate = 256 << gate_sel clock cycles |
| ui_in[5:4] | in | byte_sel: 00 count low, 01 count high, 10 status (bit 0 = valid), 11 = 0xA5 ID |
| ui_in[6] | in | src_sel: 0 external signal, 1 internal NCO |
| ui_in[7] | in | hold: 1 freezes the result register |
| uio[5:0] | in | FTW: NCO tuning word |
| uio[6] | out | NCO square-wave output |
| uio[7] | out | valid |
| uo_out[7:0] | out | selected result byte |

## How to test

**Setup:** Tiny Tapeout demo board with this design selected, powered as the board specifies. Clock = 1 MHz. Pulse `rst_n` low for a few clocks, then high. All inputs at the board's logic level.

**Test A: ID check.** Set byte_sel = 11. `uo_out` must read `0xA5`.

**Test B: self-test with no external signal.**
1. Set src_sel = 1, FTW = 25 (uio[5:0] = 011001), gate_sel = 0 (256 cycles), hold = 0, byte_sel = 10.
2. Wait until `uo_out[0]` = 1 (valid).
3. Set hold = 1. Read byte_sel = 00 (low) and 01 (high).
4. Expected: count = 25 (+-1). With gate_sel = 7 (32768 cycles) expected count = 3200 (+-1).
5. Scope uio[6]: expected frequency 1 MHz x 25 / 256 = 97.66 kHz.

**Test C: external signal.** Set src_sel = 0, apply a 100 kHz square wave to ui_in[0], gate_sel = 7. Expected count = 3277 (+-1).

**Test D: no signal.** src_sel = 0, nothing on ui_in[0]. Expected count = 0.

**Pass criteria:** ID = 0xA5, loopback counts match within +-1, count scales with FTW and gate length, count = 0 with no signal.

**Limits:** Input pad and package loading are not characterised. The external input must be below clk/2 (below 500 kHz at 1 MHz clock). Timing is verified only by the template flow at the stated clock.

## External hardware

None for Tests A, B, D. Test C needs a signal source (for example the board microcontroller PWM).
