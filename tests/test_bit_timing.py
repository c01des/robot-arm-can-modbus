"""SJA1000 bus timing registers: the report values and corrected values."""
import pytest

from armnet.bit_timing import BitTiming, best, decode, solutions

F_OSC = 16e6


def test_report_register_arithmetic():
    # report: BTR0 = (SJW-1)*64 + (BRP-1), BTR1 = (PS2-1)*16 + (PS1+PROP-1)
    assert (4 - 1) * 64 + (8 - 1) == 199 == 0xC7
    assert (4 - 1) * 16 + (4 + 1 - 1) == 52 == 0x34


def test_report_registers_give_100_kbps():
    t = decode(0xC7, 0x34, F_OSC)
    assert (t.brp, t.sjw, t.tseg1, t.tseg2) == (7, 4, 5, 4)
    assert t.tq_s == pytest.approx(1e-6)          # report expects 0.25 us
    assert t.tq_per_bit == 10                      # report expects 8
    assert t.bit_rate_bps == pytest.approx(100e3)  # report targets 50 kbit/s (and 500 kbit/s)
    assert t.sample_point == pytest.approx(0.6)
    assert t.check() == []


def test_report_segment_choice_is_not_8_tq():
    # SYNC 1 + PROP 1 + PS1 4 + PS2 4 = 10 t_q, but TB / TQ = 2 us / 0.25 us = 8
    assert 1 + 1 + 4 + 4 == 10 != round(2e-6 / 0.25e-6)


@pytest.mark.parametrize("rate, btr0, btr1", [(50e3, 0x49, 0x1C), (100e3, 0x44, 0x1C), (500e3, 0x40, 0x1C)])
def test_corrected_settings(rate, btr0, btr1):
    t = best(F_OSC, rate, sample_point=0.875, prop_delay_s=0.2e-6)
    assert (t.btr0, t.btr1) == (btr0, btr1)
    assert t.bit_rate_bps == pytest.approx(rate)
    assert t.sample_point == pytest.approx(0.875)
    assert decode(t.btr0, t.btr1, F_OSC) == t


def test_minimal_fix_keeps_report_segments():
    # same segments as the report (10 t_q, SJW 4), BRP field 15 -> t_q = 2 us -> 50 kbit/s
    t = BitTiming(F_OSC, brp=15, tseg1=5, tseg2=4, sjw=4)
    assert t.bit_rate_bps == pytest.approx(50e3)
    assert (t.btr0, t.btr1) == (0xCF, 0x34)


def test_every_solution_is_exact_and_valid():
    for rate in (50e3, 100e3, 125e3, 250e3, 500e3):
        sols = solutions(F_OSC, rate)
        assert sols
        for t in sols:
            assert t.bit_rate_bps == pytest.approx(rate)
            assert t.check() == []


def test_check_catches_bad_values():
    assert BitTiming(F_OSC, brp=0, tseg1=4, tseg2=1, sjw=1).check()   # TSEG2 < 2, < 8 t_q
    assert BitTiming(F_OSC, brp=0, tseg1=4, tseg2=2, sjw=3).check()   # SJW > PS2
