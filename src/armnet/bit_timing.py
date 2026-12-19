"""SJA1000 bus timing registers (BTR0, BTR1).

Formulas from the SJA1000 data sheet:
    t_q   = 2 * t_clk * (BRP + 1)            BRP = BTR0 bits 5..0
    SJW   = BTR0 bits 7..6 + 1               in t_q
    TSEG1 = BTR1 bits 3..0 + 1               PROP_SEG + PHASE_SEG1, in t_q
    TSEG2 = BTR1 bits 6..4 + 1               PHASE_SEG2, in t_q
    bit   = (1 + TSEG1 + TSEG2) * t_q        1 t_q for SYNC_SEG
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class BitTiming:
    f_osc_hz: float
    brp: int        # register field, 0..63
    tseg1: int      # t_q, 1..16
    tseg2: int      # t_q, 1..8
    sjw: int        # t_q, 1..4
    sam: int = 0    # 0: one sample per bit

    @property
    def tq_s(self):
        return 2 * (self.brp + 1) / self.f_osc_hz

    @property
    def tq_per_bit(self):
        return 1 + self.tseg1 + self.tseg2

    @property
    def bit_time_s(self):
        return self.tq_per_bit * self.tq_s

    @property
    def bit_rate_bps(self):
        return 1 / self.bit_time_s

    @property
    def sample_point(self):
        return (1 + self.tseg1) / self.tq_per_bit

    @property
    def btr0(self):
        return ((self.sjw - 1) << 6) | self.brp

    @property
    def btr1(self):
        return (self.sam << 7) | ((self.tseg2 - 1) << 4) | (self.tseg1 - 1)

    def check(self):
        """Return a list of rule violations (empty if the setting is valid)."""
        errors = []
        if not 0 <= self.brp <= 63:
            errors.append("BRP field must be 0..63")
        if not 1 <= self.tseg1 <= 16:
            errors.append("TSEG1 must be 1..16 t_q")
        if not 2 <= self.tseg2 <= 8:
            errors.append("TSEG2 must be 2..8 t_q (at least 2 t_q for the processing time)")
        if not 1 <= self.sjw <= 4:
            errors.append("SJW must be 1..4 t_q")
        if self.sjw > min(self.tseg1, self.tseg2):
            errors.append("SJW must not exceed PHASE_SEG1 or PHASE_SEG2")
        if not 8 <= self.tq_per_bit <= 25:
            errors.append("bit time must be 8..25 t_q")
        return errors


def decode(btr0, btr1, f_osc_hz):
    """Turn register values into a BitTiming."""
    return BitTiming(f_osc_hz=f_osc_hz, brp=btr0 & 0x3F, sjw=(btr0 >> 6) + 1,
                     tseg1=(btr1 & 0x0F) + 1, tseg2=((btr1 >> 4) & 0x07) + 1, sam=btr1 >> 7)


def solutions(f_osc_hz, bit_rate_bps, prop_delay_s=0.0):
    """All exact, valid settings for a bit rate. TSEG1 must cover the propagation delay."""
    out = []
    for brp in range(64):
        tq = 2 * (brp + 1) / f_osc_hz
        n = round(1 / bit_rate_bps / tq)
        if abs(n * tq * bit_rate_bps - 1) > 1e-9 or not 8 <= n <= 25:
            continue
        for tseg2 in range(2, 9):
            tseg1 = n - 1 - tseg2
            if not 1 <= tseg1 <= 16 or tseg1 * tq < prop_delay_s:
                continue
            t = BitTiming(f_osc_hz, brp, tseg1, tseg2, sjw=min(4, tseg2, tseg1))
            if not t.check():
                out.append(t)
    return out


def best(f_osc_hz, bit_rate_bps, sample_point=0.875, prop_delay_s=0.0):
    """Setting with the sample point closest to the target; more t_q per bit wins a tie."""
    cands = solutions(f_osc_hz, bit_rate_bps, prop_delay_s)
    if not cands:
        raise ValueError("no exact setting for this bit rate")
    return min(cands, key=lambda t: (abs(t.sample_point - sample_point), -t.tq_per_bit))
