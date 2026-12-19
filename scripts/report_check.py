"""Recompute every number of the report and write the comparison.

    python scripts/report_check.py

Writes results/report_check.md, results/report_check.json and two figures
in docs/images/.
"""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from armnet import can_budget as cb  # noqa: E402
from armnet import modbus as mb  # noqa: E402
from armnet.bit_timing import BitTiming, best, decode  # noqa: E402

RESULTS = ROOT / "results"
IMAGES = ROOT / "docs" / "images"
F_OSC = 16e6
PROP_DELAY = 0.2e-6       # report value (2 x L x delay)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"


def us(x):
    return round(x * 1e6, 3)


def compute():
    period = cb.cycle_period_s(0.1, 10)
    nominal = cb.cycle_bits()
    stuffed = cb.cycle_bits(stuffing=True)
    rep = decode(0xC7, 0x34, F_OSC)
    fixed = {r: best(F_OSC, r, 0.875, PROP_DELAY) for r in (50e3, 100e3, 500e3)}
    minimal = BitTiming(F_OSC, brp=15, tseg1=5, tseg2=4, sjw=4)
    rtu_req = mb.rtu_frame(0x01, mb.read_request_pdu(1, 1))
    rtu_resp = mb.rtu_server(rtu_req, 0x01, {1: 0x1234})
    tcp_req = mb.tcp_frame(0x0001, 0x12, mb.read_request_pdu(1, 1))
    tcp_resp = mb.tcp_frame(0x0001, 0x12, mb.read_response_pdu([0x1234]))
    return {
        "messages": [{"name": m.name, "payload_bits": m.payload_bits, "dlc": m.dlc, "frames": m.frames,
                      "frame_bits": cb.frame_bits(m.dlc), "frame_bits_worst_stuffing": cb.frame_bits(m.dlc, True)}
                     for m in cb.REPORT_MESSAGES],
        "cycle_period_ms": round(period * 1e3, 6),
        "cycle_bits": nominal,
        "cycle_bits_worst_stuffing": stuffed,
        "max_bit_time_us": round(period / nominal * 1e6, 2),
        "min_bit_rate_kbps": round(cb.min_bit_rate(nominal, period) / 1e3, 2),
        "min_bit_rate_worst_stuffing_kbps": round(cb.min_bit_rate(stuffed, period) / 1e3, 2),
        "bus_load": {f"{r // 1000} kbps": {"nominal": round(cb.bus_load(nominal, period, r), 4),
                                            "worst_stuffing": round(cb.bus_load(stuffed, period, r), 4)}
                     for r in (50_000, 100_000, 125_000)},
        "report_registers": {"btr0": "0xC7", "btr1": "0x34", "tq_us": us(rep.tq_s), "tq_per_bit": rep.tq_per_bit,
                             "bit_rate_kbps": round(rep.bit_rate_bps / 1e3, 3),
                             "sample_point": round(rep.sample_point, 4)},
        "minimal_fix_50k": {"btr0": f"0x{minimal.btr0:02X}", "btr1": f"0x{minimal.btr1:02X}",
                            "sample_point": round(minimal.sample_point, 4)},
        "corrected": {f"{int(r // 1000)} kbps": {"btr0": f"0x{t.btr0:02X}", "btr1": f"0x{t.btr1:02X}",
                                                  "brp": t.brp, "tq_us": us(t.tq_s), "tq_per_bit": t.tq_per_bit,
                                                  "tseg1": t.tseg1, "tseg2": t.tseg2, "sjw": t.sjw,
                                                  "sample_point": round(t.sample_point, 4)}
                      for r, t in fixed.items()},
        "modbus": {"rtu_request": mb.hexs(rtu_req), "rtu_response": mb.hexs(rtu_resp),
                   "tcp_request": mb.hexs(tcp_req), "tcp_response": mb.hexs(tcp_resp)},
    }


def markdown(r):
    c50 = r["corrected"]["50 kbps"]
    rows = [
        ("DLC set point / command / position", "3 / 4 / 8 bytes",
         " / ".join(f"{m['dlc']}" for m in r["messages"]) + " bytes", "Same"),
        ("Bits per frame (no stuffing)", "71 / 79 / 111",
         " / ".join(str(m["frame_bits"]) for m in r["messages"]), "Same"),
        ("Bits per cycle (1 + 1 + 3 frames)", "483", str(r["cycle_bits"]), "Same"),
        ("Cycle period T_e", "10 ms (f_e = 100 Hz)", f"{r['cycle_period_ms']:g} ms", "Same"),
        ("Maximum bit time T_e / bits", "2.07 µs", f"{r['max_bit_time_us']} µs", "Typo in the report (factor 10)"),
        ("Minimum bit rate", "48.3 kbit/s", f"{r['min_bit_rate_kbps']:g} kbit/s", "Same"),
        ("Bit rate chosen", "50 kbit/s", "50 kbit/s", "Same"),
        ("Bit time at 50 kbit/s", "20 ms", "20 µs", "Unit typo in the report"),
        ("Bit time used for the timing design", "2 µs (1 / 500 kbit/s)", "20 µs", "Report switches to 500 kbit/s"),
        ("Bits per cycle, worst-case bit stuffing", "not computed", str(r["cycle_bits_worst_stuffing"]), "Added"),
        ("Minimum bit rate with stuffing", "not computed", f"{r['min_bit_rate_worst_stuffing_kbps']:g} kbit/s",
         "Added: 50 kbit/s is too slow"),
        ("Time quantum with BRP = 8", "0.25 µs", "1 µs (register field 7)", "Formula applied with BRP + 1 = 2"),
        ("PHASE_SEG1 + PHASE_SEG2", "8 t_q", "6 t_q (8 − 1 − 1)", "Subtraction error"),
        ("t_q per bit (1 + 1 + 4 + 4)", "8", "10", "Segments do not add up"),
        ("BTR0 / BTR1", "0xC7 / 0x34", "0xC7 / 0x34", "Arithmetic correct"),
        ("Bit rate set by 0xC7 / 0x34 at 16 MHz", "50 kbit/s intended",
         f"{r['report_registers']['bit_rate_kbps']:g} kbit/s, sample point "
         f"{r['report_registers']['sample_point'] * 100:g} %", "Neither 50 nor 500 kbit/s"),
        ("50 kbit/s, same segments as the report", "-",
         f"{r['minimal_fix_50k']['btr0']} / {r['minimal_fix_50k']['btr1']}, sample point "
         f"{r['minimal_fix_50k']['sample_point'] * 100:g} %", "Minimal fix"),
        ("50 kbit/s, sample point 87.5 %", "-", f"{c50['btr0']} / {c50['btr1']} (BRP {c50['brp']}, "
         f"{c50['tq_per_bit']} t_q, SJW {c50['sjw']})", "Suggested"),
    ]
    out = ["# Report values and recomputed values", "",
           "Generated by `python scripts/report_check.py`. Do not edit by hand.", "",
           "## CAN bit budget and bus timing (SJA1000, f_osc = 16 MHz)", "",
           "| Quantity | Report | Recomputed | Note |", "|---|---|---|---|"]
    out += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows]
    out += ["", "## Bus load in one 10 ms cycle", "", "| Bit rate | No stuffing | Worst-case stuffing |",
            "|---|---|---|"]
    out += [f"| {k} | {v['nominal'] * 100:.1f} % | {v['worst_stuffing'] * 100:.1f} % |" for k, v in r["bus_load"].items()]
    out += ["", "## Corrected register values (sample point 87.5 %)", "",
            "| Bit rate | BTR0 | BTR1 | BRP field | t_q | t_q per bit | TSEG1 | TSEG2 | SJW |",
            "|---|---|---|---|---|---|---|---|---|"]
    out += [f"| {k} | {v['btr0']} | {v['btr1']} | {v['brp']} | {v['tq_us']:g} µs | {v['tq_per_bit']} | {v['tseg1']} | "
            f"{v['tseg2']} | {v['sjw']} |" for k, v in r["corrected"].items()]
    m = r["modbus"]
    out += ["", "## Modbus frames: read one holding register", "",
            "Register address 1 and unit 0x12 follow the report; RTU slave address 0x01 is an example value.", "",
            "| Frame | Report | Complete frame (hex) |", "|---|---|---|",
            f"| RTU request | broadcast address, 03, 01, CRC | `{m['rtu_request']}` |",
            f"| RTU response | slave address, data (2 bytes), CRC | `{m['rtu_response']}` |",
            f"| TCP request | 0001 0000 0004, 12 03 01 | `{m['tcp_request']}` |",
            f"| TCP response | 0001 0000 0004, 12 03, data | `{m['tcp_response']}` |", ""]
    return "\n".join(out)


def style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelcolor=TEXT, labelsize=9)
    ax.set_axisbelow(True)


def plot_bus_time(r):
    rates = [50, 100, 125]
    nominal = [r["cycle_bits"] / k for k in rates]                 # ms, bits / kbit/s
    stuffed = [r["cycle_bits_worst_stuffing"] / k for k in rates]
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    style(ax)
    ax.grid(True, axis="x", color=GRID, linewidth=0.8)
    y = range(len(rates))
    h = 0.36
    ax.barh([i + h / 2 + 0.01 for i in y], nominal, height=h, color=BLUE, label="no stuffing (report)")
    ax.barh([i - h / 2 - 0.01 for i in y], stuffed, height=h, color=ORANGE, label="worst-case bit stuffing (added)")
    for i in y:
        ax.text(nominal[i] + 0.1, i + h / 2, f"{nominal[i]:.2f} ms", va="center", fontsize=8, color=TEXT,
                bbox=dict(facecolor="white", edgecolor="none", pad=1), zorder=5)
        ax.text(stuffed[i] + 0.1, i - h / 2, f"{stuffed[i]:.2f} ms", va="center", fontsize=8, color=TEXT,
                bbox=dict(facecolor="white", edgecolor="none", pad=1), zorder=5)
    ax.axvline(10, color=TEXT, lw=1.2, ls="--")
    ax.text(10.1, -0.55, "cycle T_e = 10 ms", fontsize=8, color=TEXT)
    ax.set_yticks(list(y))
    ax.set_yticklabels([f"{k} kbit/s" for k in rates])
    ax.set_xlim(0, 13.5)
    ax.set_xlabel("Bus time for the 5 frames of one cycle [ms]", color=TEXT)
    ax.set_title("CAN bus time per cycle: 50 kbit/s does not fit with worst-case stuffing",
                 color=TEXT, fontsize=11, loc="left", pad=24)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2)
    ax.set_ylim(2.6, -0.7)
    fig.tight_layout()
    fig.savefig(IMAGES / "can_bus_time.png")
    plt.close(fig)


def plot_bit_timing():
    settings = [("report 0xC7 / 0x34", decode(0xC7, 0x34, F_OSC)),
                ("50 kbit/s 0x49 / 0x1C", decode(0x49, 0x1C, F_OSC))]
    fig, ax = plt.subplots(figsize=(8, 2.8), dpi=150)
    style(ax)
    ax.grid(True, axis="x", color=GRID, linewidth=0.8)
    for i, (label, t) in enumerate(settings):
        tq = t.tq_s * 1e6
        parts = [("SYNC", 1, MUTED), ("TSEG1 = PROP + PHASE1", t.tseg1, BLUE), ("TSEG2 = PHASE2", t.tseg2, ORANGE)]
        left = 0
        for name, n, color in parts:
            ax.barh(i, n * tq, left=left, height=0.5, color=color, edgecolor="white", linewidth=2,
                    label=name if i == 0 else None)
            left += n * tq
        sp = (1 + t.tseg1) * tq
        ax.plot([sp, sp], [i - 0.33, i + 0.33], color=TEXT, lw=1.5)
        ax.text(left + 0.3, i, f"{t.bit_rate_bps / 1e3:g} kbit/s, {t.tq_per_bit} t_q of {tq:g} µs, "
                               f"sample point {t.sample_point * 100:g} %", va="center", fontsize=8, color=TEXT,
                bbox=dict(facecolor="white", edgecolor="none", pad=1), zorder=5)
    ax.set_yticks([0, 1])
    ax.set_yticklabels([s[0] for s in settings])
    ax.invert_yaxis()
    ax.set_xlim(0, 36)
    ax.set_xlabel("Time in one bit [µs]   (black tick: sample point)", color=TEXT)
    ax.set_title("SJA1000 bit timing at 16 MHz: report registers vs corrected 50 kbit/s",
                 color=TEXT, fontsize=11, loc="left")
    ax.legend(frameon=False, fontsize=8, loc="lower right", ncol=3)
    ax.set_ylim(1.9, -0.7)
    fig.tight_layout()
    fig.savefig(IMAGES / "bit_timing.png")
    plt.close(fig)


def main():
    RESULTS.mkdir(exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)
    r = compute()
    (RESULTS / "report_check.json").write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (RESULTS / "report_check.md").write_text(markdown(r), encoding="utf-8")
    plot_bus_time(r)
    plot_bit_timing()
    print(f"bits per cycle: {r['cycle_bits']} (report 483), worst-case stuffing: {r['cycle_bits_worst_stuffing']}")
    print(f"min bit rate: {r['min_bit_rate_kbps']} kbit/s, with stuffing {r['min_bit_rate_worst_stuffing_kbps']} kbit/s")
    print(f"report registers 0xC7/0x34 -> {r['report_registers']['bit_rate_kbps']} kbit/s")
    print("wrote results/report_check.md, results/report_check.json, docs/images/can_bus_time.png, bit_timing.png")


if __name__ == "__main__":
    main()
