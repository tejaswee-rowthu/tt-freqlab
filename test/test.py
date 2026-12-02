# cocotb tests for tt_um_tejaswee_freqlab
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

# ui_in = {hold, src_sel, byte_sel[1:0], gate_sel[2:0], sig}
st = {"gate": 0, "byte": 0, "src": 0, "hold": 0, "sig": 0, "ftw": 0}


def apply(dut):
    dut.ui_in.value = (
        (st["hold"] << 7)
        | (st["src"] << 6)
        | (st["byte"] << 4)
        | (st["gate"] << 1)
        | st["sig"]
    )
    dut.uio_in.value = st["ftw"]


def cfg(dut, **kw):
    st.update(kw)
    apply(dut)


async def signal_gen(dut, period):
    half = period // 2
    while True:
        cfg(dut, sig=1)
        await ClockCycles(dut.clk, half)
        cfg(dut, sig=0)
        await ClockCycles(dut.clk, half)


async def reset(dut):
    st.update(gate=0, byte=0, src=0, hold=0, sig=0, ftw=0)
    dut.ena.value = 1
    apply(dut)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 100, unit="ns").start())
    await reset(dut)


async def read_count(dut):
    cfg(dut, byte=0)
    await ClockCycles(dut.clk, 1)
    lo = int(dut.uo_out.value)
    cfg(dut, byte=1)
    await ClockCycles(dut.clk, 1)
    hi = int(dut.uo_out.value)
    return (hi << 8) | lo


def valid(dut):
    return (int(dut.uio_out.value) >> 7) & 1


async def wait_valid(dut, max_cycles):
    for _ in range(max_cycles):
        await RisingEdge(dut.clk)
        if valid(dut):
            return
    raise AssertionError("valid never went high")


@cocotb.test()
async def test_reset_and_id(dut):
    """After reset: count 0, not valid, ID byte 0xA5, correct pin directions."""
    await start(dut)
    assert await read_count(dut) == 0
    cfg(dut, byte=2)
    await ClockCycles(dut.clk, 1)
    assert int(dut.uo_out.value) == 0x00
    cfg(dut, byte=3)
    await ClockCycles(dut.clk, 1)
    assert int(dut.uo_out.value) == 0xA5
    assert int(dut.uio_oe.value) == 0b11000000


@cocotb.test()
async def test_no_signal_counts_zero(dut):
    """No edges -> count 0, valid rises after one gate."""
    await start(dut)
    await wait_valid(dut, 600)
    assert await read_count(dut) == 0


@cocotb.test()
async def test_external_signal(dut):
    """External signal: count ~= gate_cycles / period (+-1)."""
    await start(dut)
    for gate, period in [(0, 8), (1, 8), (2, 8), (1, 4), (1, 16), (1, 32)]:
        await reset(dut)
        g = cocotb.start_soon(signal_gen(dut, period))
        cfg(dut, gate=gate)
        await ClockCycles(dut.clk, 3)
        await wait_valid(dut, 2 * (256 << gate) + 10)
        await ClockCycles(dut.clk, 2)
        n = await read_count(dut)
        exp = (256 << gate) // period
        dut._log.info(f"EXT gate={256 << gate} period={period} count={n} exp={exp}")
        assert abs(n - exp) <= 1, (gate, period, n, exp)
        g.cancel()


@cocotb.test()
async def test_loopback_nco(dut):
    """Internal loopback: count ~= gate_cycles * FTW / 256 (+-1)."""
    await start(dut)
    # an external signal is present but must be ignored when src_sel = 1
    g = cocotb.start_soon(signal_gen(dut, 4))
    for ftw, gate in [(1, 3), (7, 1), (25, 0), (25, 2), (63, 0), (0, 0)]:
        cfg(dut, src=1, ftw=ftw, gate=gate)  # any change restarts measurement
        await ClockCycles(dut.clk, 3)
        assert valid(dut) == 0
        await wait_valid(dut, 2 * (256 << gate) + 10)
        await ClockCycles(dut.clk, 2)
        n = await read_count(dut)
        exp = (256 << gate) * ftw // 256
        dut._log.info(f"LOOP ftw={ftw} gate={256 << gate} count={n} exp={exp}")
        assert abs(n - exp) <= 1, (ftw, gate, n, exp)
    g.cancel()


@cocotb.test()
async def test_nco_pin_frequency(dut):
    """uio_out[6] rising edges over 2560 clk = 2560 * FTW / 256 (+-1)."""
    await start(dut)
    cfg(dut, ftw=10)
    await ClockCycles(dut.clk, 3)
    edges, last = 0, (int(dut.uio_out.value) >> 6) & 1
    for _ in range(2560):
        await RisingEdge(dut.clk)
        cur = (int(dut.uio_out.value) >> 6) & 1
        edges += cur & (1 - last)
        last = cur
    dut._log.info(f"NCO pin edges={edges} exp=100")
    assert abs(edges - 100) <= 1


@cocotb.test()
async def test_hold(dut):
    """hold=1 freezes the result even when the input frequency changes."""
    await start(dut)
    g = cocotb.start_soon(signal_gen(dut, 8))
    await wait_valid(dut, 700)
    await ClockCycles(dut.clk, 300)
    before = await read_count(dut)
    assert abs(before - 32) <= 1
    cfg(dut, hold=1)
    g.cancel()
    g = cocotb.start_soon(signal_gen(dut, 4))
    await ClockCycles(dut.clk, 800)
    assert await read_count(dut) == before
    cfg(dut, hold=0)
    await ClockCycles(dut.clk, 600)
    assert abs(await read_count(dut) - 64) <= 1
    g.cancel()
