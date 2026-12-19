"""CAN 2.0A bit budget for the robot arm data cycle.

Reproduces section 2 of the report: payload size (DLC) per message, bits
per frame, total bits per cycle and the minimum bit rate. Adds what the
report leaves out: worst-case bit stuffing and bus load at standard rates.
"""
import math
from dataclasses import dataclass

# Standard CAN 2.0A data frame without stuffing: SOF 1, ID 11, RTR 1, IDE 1,
# r0 1, DLC 4, CRC 15, CRC delimiter 1, ACK 2, EOF 7, interframe space 3.
OVERHEAD_BITS = 47
# Bits from SOF to the end of the CRC field, the part that is bit stuffed.
STUFFED_HEADER_BITS = 34
STANDARD_RATES_KBPS = (10, 20, 50, 100, 125, 250, 500, 1000)


@dataclass(frozen=True)
class Message:
    name: str
    bits_per_joint: int
    joints: int
    frames: int          # frames of this message in one cycle

    @property
    def payload_bits(self):
        return self.bits_per_joint * self.joints

    @property
    def dlc(self):
        return math.ceil(self.payload_bits / 8)


def frame_bits(dlc, stuffing=False):
    """Bits on the bus for one standard data frame with `dlc` data bytes."""
    if not 0 <= dlc <= 8:
        raise ValueError("DLC must be 0 to 8")
    bits = OVERHEAD_BITS + 8 * dlc
    if stuffing:
        bits += (STUFFED_HEADER_BITS + 8 * dlc - 1) // 4   # worst case
    return bits


# The three messages of the report (section 2a).
REPORT_MESSAGES = (
    Message("consigne (set point)", 8, 3, 1),
    Message("commande (command)", 10, 3, 1),
    Message("position (measurement)", 20, 3, 3),
)


def cycle_bits(messages=REPORT_MESSAGES, stuffing=False):
    return sum(m.frames * frame_bits(m.dlc, stuffing) for m in messages)


def cycle_period_s(arm_period_s=0.1, oversampling=10):
    """Report section 2b: f_max = 1 / T_arm, f_e = 10 f_max, T_e = 1 / f_e."""
    f_max = 1 / arm_period_s
    return 1 / (oversampling * f_max)


def min_bit_rate(bits, period_s):
    """Lowest bit rate that sends `bits` within `period_s`."""
    return bits / period_s


def bus_load(bits, period_s, rate_bps):
    return bits / rate_bps / period_s


def next_standard_rate(rate_bps):
    for r in STANDARD_RATES_KBPS:
        if r * 1000 >= rate_bps:
            return r * 1000
    raise ValueError("above 1 Mbit/s")
