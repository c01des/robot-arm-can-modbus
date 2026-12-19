"""Section 2 of the report: DLC, bits per frame, bit budget, minimum bit rate."""
import pytest

from armnet import can_budget as cb


def test_dlc_matches_report():
    assert [m.dlc for m in cb.REPORT_MESSAGES] == [3, 4, 8]


def test_frame_bits_match_report():
    assert [cb.frame_bits(m.dlc) for m in cb.REPORT_MESSAGES] == [71, 79, 111]


def test_cycle_total_matches_report():
    assert cb.cycle_bits() == 483
    assert sum(m.frames for m in cb.REPORT_MESSAGES) == 5


def test_cycle_period_and_min_rate_match_report():
    period = cb.cycle_period_s(arm_period_s=0.1, oversampling=10)
    assert period == pytest.approx(0.01)
    assert period / 483 == pytest.approx(20.70e-6, rel=1e-3)      # report prints 2.07
    assert cb.min_bit_rate(483, period) == pytest.approx(48.3e3)  # report: 48.3 kbps


def test_worst_case_stuffing():
    # stuff bits = floor((34 + 8n - 1) / 4) for a standard frame
    assert [cb.frame_bits(n, stuffing=True) for n in (0, 3, 4, 8)] == [55, 85, 95, 135]
    assert cb.cycle_bits(stuffing=True) == 585


def test_50kbps_has_no_margin():
    period = cb.cycle_period_s()
    assert cb.bus_load(483, period, 50e3) == pytest.approx(0.966)
    assert cb.bus_load(585, period, 50e3) > 1.0                    # does not fit
    assert cb.next_standard_rate(cb.min_bit_rate(585, period)) == 100_000


def test_bad_dlc():
    with pytest.raises(ValueError):
        cb.frame_bits(9)
