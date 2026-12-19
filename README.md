# CAN and Modbus Network for a 3-Joint Robot Arm

> Design study of the networks of a robot arm: a CAN 2.0A bus with an SJA1000 controller for the joints, Modbus RTU and Modbus TCP for supervision. Every calculation of the report is recomputed, the missing C driver is rebuilt from the flowcharts, and both are tested.

![C](https://img.shields.io/badge/C99-SJA1000%20driver-blue)
![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![Tests](https://img.shields.io/badge/tests-32%20Python%20%2B%2073%20C%20checks-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-design%20study%202025%2F2026-lightgrey)

**Project status.** Practical activity report at ENSAM Rabat, Electrical Energy and Digital Industries program, 2nd year, academic year 2025/2026, done as a team of two (Raja Elhassan and Safae El Barge). The report is a paper design: flowcharts, bit timing calculations, frame layouts and a network diagram. It lists a C programming section that is not in the document, and it shows no test on hardware. This repository keeps the report's design, **recomputes every number**, **rebuilds the C driver** from the three flowcharts, and tests it on a PC against a register-level mock of the SJA1000. Nothing here ran on a real CAN bus.

---

## 2. Overview

### Short Explanation

Each joint of the arm (shoulder, elbow, wrist) has a motor and sensors. A CAN bus carries set points and commands to the joints and position measurements back. A control unit per arm talks Modbus RTU to a PLC, and the PLCs talk Modbus TCP to a central computer. The report sizes the CAN bus and writes the Modbus frames; this repository checks that work and turns it into code.

```mermaid
flowchart LR
    PC["Central computer"] ---|"Modbus TCP, port 502"| PLC1["PLC 1"]
    PC ---|"Modbus TCP"| PLC2["PLC 2"]
    PLC1 ---|"Modbus RTU"| UC1["Arm 1 control unit<br/>SJA1000"]
    PLC2 ---|"Modbus RTU"| UC2["Arm 2 control unit<br/>SJA1000"]
    UC1 ---|"CAN 2.0A"| J1["shoulder, elbow, wrist"]
    UC2 ---|"CAN 2.0A"| J2["shoulder, elbow, wrist"]
```

| | |
|---|---|
| **Problem** | Move set points, commands and measurements of 3 joints every 10 ms on CAN, and supervise two arms over Modbus. |
| **Solution in the report** | CAN 2.0A at 50 kbit/s, SJA1000 in BasicCAN mode with three C functions (`can_init`, `can_putd`, `can_getd`), Modbus RTU between control unit and PLC, Modbus TCP to the computer. |
| **Added here** | A calculator that recomputes the bit budget and the timing registers, the C driver with 73 host-side checks, Modbus frame builders and a small Modbus TCP server, 32 Python tests. |

### Key results

| Result | Value | Source |
|---|---|---|
| Bit budget of the report | 483 bits per 10 ms cycle and 48.3 kbit/s minimum: both reproduced exactly | [report_check.md](results/report_check.md) |
| Worst-case bit stuffing (not in the report) | 585 bits per cycle, so 58.5 kbit/s minimum: 50 kbit/s is too slow, 100 kbit/s gives 58.5 % bus load | [report_check.md](results/report_check.md) |
| Timing registers of the report | `BTR0 = 0xC7`, `BTR1 = 0x34` set **100 kbit/s** at 16 MHz, not the 50 kbit/s intended | `tests/test_bit_timing.py` |
| Corrected registers for 50 kbit/s | `0x49 / 0x1C`, 16 time quanta, sample point 87.5 % | [report_check.md](results/report_check.md) |
| C driver | 3 functions rebuilt from the flowcharts, 73 checks pass against the SJA1000 mock | `tests/c/` |
| Modbus frames | Complete RTU and TCP frames for "read one register"; the report frames miss fields | `tests/test_modbus.py` |

---

## 3. Table of contents

1. [CAN and Modbus Network for a 3-Joint Robot Arm](#can-and-modbus-network-for-a-3-joint-robot-arm)
2. [Overview](#2-overview)
3. [Table of contents](#3-table-of-contents)
4. [Key concepts](#4-key-concepts)
5. [Architecture](#5-architecture)
6. [How it works](#6-how-it-works)
7. [Project structure](#7-project-structure)
8. [How to run](#8-how-to-run)
9. [Results](#9-results)
10. [Configuration reference](#10-configuration-reference)
11. [Design decisions and limitations](#11-design-decisions-and-limitations)
12. [Possible extensions and FAQ](#12-possible-extensions-and-faq)
13. [Author and license](#13-author-and-license)

---

## 4. Key concepts

### Short Explanation

CAN sends short frames of up to 8 data bytes. The bit rate must be high enough to send every frame of a cycle before the next cycle starts. The SJA1000 builds each bit from small time slices, the time quanta, and two registers set how many there are.

| Concept | Meaning in this project |
|---|---|
| DLC | Data length code: number of data bytes in a frame, 0 to 8. |
| Frame bits | A standard (11-bit identifier) data frame is 47 + 8 × DLC bits, interframe space included, before bit stuffing. |
| Bit stuffing | After 5 equal bits the sender adds one opposite bit. In the worst case a standard frame grows by (34 + 8 × DLC − 1) / 4 bits, rounded down. |
| Bus load | Bus time used by one cycle divided by the cycle period. |
| Time quantum `t_q` | SJA1000: `t_q = 2 × (BRP + 1) / f_osc`. A bit is `1 + TSEG1 + TSEG2` time quanta. |
| Sample point | Where in the bit the controller reads the bus: `(1 + TSEG1) / (1 + TSEG1 + TSEG2)`. |
| BTR0, BTR1 | `BTR0 = (SJW − 1) × 64 + BRP`, `BTR1 = SAM × 128 + (TSEG2 − 1) × 16 + (TSEG1 − 1)`. |
| BasicCAN | The SJA1000 mode with the simpler register set (the other mode is PeliCAN). |
| Modbus PDU and ADU | The PDU is function code + data. RTU adds the slave address and a CRC. TCP adds a 7-byte MBAP header. |

---

## 5. Architecture

### Short Explanation

Two independent parts: the CAN side (calculator in Python, driver in C) and the Modbus side (frames and a server in Python). The C driver talks to the controller only through `sja_read()` and `sja_write()`, so the same file runs against the mock on a PC or against the real chip on a board.

```mermaid
flowchart TB
    subgraph CAN["CAN side"]
        BUD["src/armnet/can_budget.py<br/>DLC, frame bits, bus load"]
        BT["src/armnet/bit_timing.py<br/>BTR0 / BTR1 encode, decode, search"]
        DRV["firmware/sja1000.c<br/>can_init, can_putd, can_getd"]
        MOCK["tests/c/sja1000_mock.c<br/>register-level SJA1000 model"]
        DRV -->|"sja_read / sja_write"| MOCK
    end
    subgraph MB["Modbus side"]
        FR["src/armnet/modbus.py<br/>CRC-16, RTU and TCP frames,<br/>server flowchart"]
        SRV["src/armnet/server.py<br/>Modbus TCP server"]
        FR --> SRV
    end
    CHK["scripts/report_check.py"] --> BUD
    CHK --> BT
    CHK --> FR
    CHK --> OUT["results/report_check.md<br/>docs/images/*.png"]
```

| Part | Role |
|---|---|
| `firmware/` | SJA1000 register map and the driver, C99, no compiler-specific code |
| `src/armnet/` | Calculator and Modbus code, Python standard library only |
| `tests/c/` | SJA1000 mock and C checks |
| `tests/` | Python tests; one of them builds and runs the C checks |

---

## 6. How it works

### Short Explanation

The CAN budget follows the report step by step. The C functions follow the report flowcharts box by box. The Modbus server follows the report's server flowchart: check function code, address and data, execute, then reply or send an exception.

### CAN bit budget (report section 2)

| Message | Data | DLC | Frames per cycle | Bits per frame |
|---|---|---|---|---|
| Set point | 3 joints × 8 bits = 24 bits | 3 | 1 | 71 |
| Command | 3 joints × 10 bits = 30 bits | 4 | 1 | 79 |
| Position | 3 joints × 20 bits = 60 bits | 8 | 3 | 111 |
| **Cycle** | | | **5** | **483** |

The arm period is 0.1 s, so `f_max = 10 Hz`. The report samples 10 times faster, `f_e = 100 Hz`, so one cycle is 10 ms. 483 bits in 10 ms need at least 48.3 kbit/s; the report picks 50 kbit/s.

### Driver functions (report section 1)

```mermaid
flowchart TB
    subgraph putd["can_putd"]
        P1{"SR bit 2<br/>TX buffer free?"} -->|no| PB["return CAN_BUSY"]
        P1 -->|yes| P2["write ID, RTR, DLC<br/>data bytes only if RTR = 0"]
        P2 --> P3["CMR bit 0: transmit"]
        P3 --> P4{"SR bit 3<br/>complete?"}
        P4 -->|yes| P5["read IR to clear the flag<br/>return CAN_OK"]
        P4 -->|"no, after N polls"| P6["return CAN_TX_PENDING"]
    end
    subgraph getd["can_getd"]
        G1{"SR bit 0<br/>frame received?"} -->|no| GN["return CAN_NO_FRAME"]
        G1 -->|yes| G2["copy RX buffer"]
        G2 --> G3["CMR bit 2: release buffer"]
        G3 --> G4["read IR to clear the flag<br/>return CAN_OK"]
    end
```

`can_init` follows the configuration flowchart: disable the host interrupt, enter reset mode and wait for it, write the clock divider (BasicCAN), acceptance code and mask, bus timing and output control, return to operating mode and wait for it, then enable interrupts if asked.

### Modbus server (report section 4)

| Flowchart box | Check in `handle_pdu` | Exception if it fails |
|---|---|---|
| Function code | Only 03, read holding registers | 01 illegal function |
| Data coherent | Quantity 1 to 125, PDU length 5 | 03 illegal data value |
| Address correct | Every address is in the register map | 02 illegal data address |
| Execution correct | Reading the values raises no error | 04 server device failure |

On RTU, a frame with a bad CRC, another slave address, or the broadcast address 0 gets no reply.

---

## 7. Project structure

### Short Explanation

`firmware/` is the code that would go on the control unit. The rest checks it and recomputes the report.

```text
robot-arm-can-modbus/
├── firmware/
│   ├── sja1000.h           driver API
│   ├── sja1000.c           can_init, can_putd, can_getd
│   └── sja1000_regs.h      BasicCAN register map and bits
├── src/armnet/
│   ├── can_budget.py       DLC, frame bits, stuffing, bus load
│   ├── bit_timing.py       BTR0 / BTR1 encode, decode, search
│   ├── modbus.py           CRC-16, RTU and TCP frames, server logic
│   └── server.py           Modbus TCP server
├── tests/
│   ├── c/                  SJA1000 mock and C checks
│   └── test_*.py           32 Python tests
├── scripts/report_check.py report vs recomputed values, figures
├── results/                report_check.md / .json, test output
├── docs/images/            figures
├── REVIEW.md               sources, findings, assumptions
├── requirements.txt
└── LICENSE
```

---

## 8. How to run

### Short Explanation

You need Python 3.11 or newer. The C test runs if `gcc` or `cc` is on the PATH and is skipped otherwise.

### Install and test

```bash
git clone https://github.com/c01des/robot-arm-can-modbus.git
cd robot-arm-can-modbus
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
```

Expected output: `32 passed`.

### C checks alone

```bash
gcc -std=c99 -Wall -Wextra -Werror -pedantic -Ifirmware -Itests/c \
    firmware/sja1000.c tests/c/sja1000_mock.c tests/c/test_sja1000.c -o test_sja1000
./test_sja1000
```

Expected output: `73 checks, 0 failed`.

### Recompute the report

```bash
python scripts/report_check.py
```

This writes `results/report_check.md`, `results/report_check.json` and the two figures in `docs/images/`.

### Compute registers for another bit rate

```python
from armnet.bit_timing import best        # run with src/ on the path
t = best(16e6, 125e3, sample_point=0.875)
print(hex(t.btr0), hex(t.btr1), t.tq_per_bit, t.sample_point)
```

---

## 9. Results

### Short Explanation

The report's arithmetic for the bit budget is right. The bit timing part mixes two bit rates and a wrong time quantum, and its registers give 100 kbit/s. With worst-case bit stuffing, 50 kbit/s cannot carry one cycle in 10 ms.

### Bus time per cycle

![Bus time of one cycle at 50, 100 and 125 kbit/s, with and without worst-case stuffing](docs/images/can_bus_time.png)

| Bit rate | Bus load, no stuffing | Bus load, worst-case stuffing |
|---|---|---|
| 50 kbit/s (report) | 96.6 % | 117.0 % |
| 100 kbit/s | 48.3 % | 58.5 % |
| 125 kbit/s | 38.6 % | 46.8 % |

### Bit timing

![Bit segments of the report registers and of the corrected 50 kbit/s registers](docs/images/bit_timing.png)

| | Report | Recomputed |
|---|---|---|
| Maximum bit time `T_e / 483` | 2.07 µs | 20.7 µs (factor 10 typo; the 48.3 kbit/s result uses 20.7) |
| Bit time at 50 kbit/s | 20 ms | 20 µs |
| Bit time used for the timing | 2 µs (500 kbit/s) | 20 µs for 50 kbit/s |
| `t_q` with the BRP of `BTR0` | 0.25 µs | 1 µs |
| Time quanta per bit | 8 | 10 (1 + 1 + 4 + 4) |
| Bit rate of `0xC7 / 0x34` | 50 kbit/s intended | 100 kbit/s, sample point 60 % |
| 50 kbit/s registers | - | `0xCF / 0x34` (same segments) or `0x49 / 0x1C` (sample point 87.5 %) |

The full table is in [results/report_check.md](results/report_check.md).

### Modbus frames

| Frame | Report | Complete frame (hex) |
|---|---|---|
| RTU request | broadcast address, `03`, `01`, CRC | `01 03 00 01 00 01 D5 CA` |
| RTU response | slave address, 2 data bytes, CRC | `01 03 02 12 34 B5 33` |
| TCP request | `0001 0000 0004`, `12 03 01` | `00 01 00 00 00 06 12 03 00 01 00 01` |
| TCP response | `0001 0000 0004`, `12 03`, data | `00 01 00 00 00 05 12 03 02 12 34` |

`0x1234` is a test value. The report frames miss the start address and quantity (request) and the byte count (response). The TCP length field counts the unit identifier and the PDU: 6 for this request, 5 for the response.

### Tests

| Group | Tests | What is checked |
|---|---|---|
| CAN budget | 7 | Every number of report section 2, stuffing, bus load |
| Bit timing | 9 | Report arithmetic, decoding of the report registers, corrected settings, rule checks |
| Modbus frames | 13 | CRC check values, RTU and TCP round trips, broadcast and bad CRC, report frames, every server flowchart branch |
| Modbus TCP server | 2 | Read and exception over a real socket on 127.0.0.1 |
| C driver | 1 test, 73 checks | Init in reset mode, mode timeout, data and remote frames, busy, pending, receive queue, acceptance filter, round trip of the 5 frames of a cycle |

---

## 10. Configuration reference

### Short Explanation

The design values come from the report. The few values the report does not give are test values and are marked as such.

| Setting | Value | Source |
|---|---|---|
| Arm period `T_bras` | 0.1 s | Report |
| Oversampling `f_e / f_max` | 10 | Report |
| SJA1000 oscillator | 16 MHz | Report |
| Propagation delay `2 L ρ` | 0.2 µs | Report (cable length and delay per metre not given) |
| Target sample point | 87.5 % | Choice for the corrected registers |
| Output control `OCR` | `0x1A` (normal mode, push-pull) | Test value |
| Acceptance mask `AMR` | `0xFF` (accept all) | Test value |
| CAN identifiers | `0x100`, `0x101`, `0x181` to `0x183` | Test values; the report gives none |
| Modbus unit / register | unit `0x12`, register 1 | Report frames |
| Modbus RTU slave address | `0x01` | Test value (report used broadcast) |
| Modbus TCP port | 502 | Report |
| Mode-change and TX poll limits | 1000 reads | `CAN_MODE_RETRIES`, `CAN_TX_POLLS` in `sja1000.h` |

---

## 11. Design decisions and limitations

### Short Explanation

The aim was to keep the report's design and show where it holds and where it does not, without silently changing it. Report values and recomputed values always appear side by side.

### Design decisions

- **Recompute, do not overwrite.** `scripts/report_check.py` prints both columns. The report's own frame and timing choices stay visible in the tests.
- **Driver behind two functions.** `sja_read()` and `sja_write()` are the only hardware access, so the driver runs unchanged against the mock.
- **Mock enforces chip rules.** Timing and filter registers can only be written in reset mode, the transmit buffer is locked in reset mode, status is read only, reading `IR` clears it. A driver that broke these rules would fail the checks.
- **Bounded waits.** The flowcharts loop until the mode changes. The driver gives up after `CAN_MODE_RETRIES` reads and returns an error, so a dead controller cannot hang the program.
- **Standard library only for Modbus.** No Modbus package, so every byte of the frames is visible in `modbus.py`.

### Limitations

- **No hardware.** Neither the report nor this repository ran the driver on an SJA1000.
- **Rebuilt code.** The C section of the report is missing. The driver follows the flowcharts, but it is not the original code.
- **Polling only on the host.** Interrupt enable bits are written, but no interrupt service routine is written or tested.
- **Read only on Modbus.** Function 03 is the only function, as in the report. Commands to the arm over Modbus are not designed.
- **No error handling on CAN.** Bus-off, error counters and data overrun are not handled; the report does not cover them.

---

## 12. Possible extensions and FAQ

### Short Explanation

The next steps are to run the driver on real hardware and to close the gaps the report leaves open: interrupts, errors and the write side of Modbus.

```mermaid
flowchart LR
    A["Port sja_read / sja_write<br/>to a board"] --> B["Interrupt service routine<br/>for RX and TX"]
    B --> C["Bus-off and overrun<br/>handling"]
    C --> D["Modbus write functions<br/>06 / 16 for set points"]
```

- Map `sja_read()` and `sja_write()` to the board bus and repeat the checks on real hardware.
- Add an interrupt service routine that calls `can_getd()` on the receive interrupt.
- Handle bus-off and data overrun (`SR` bits 7 and 1, `CMR` bit 3).

### FAQ

**Is the C code from the report?** No. The report's table of contents lists a C section, but the pages are not in the document. The code here is rebuilt from the three flowcharts.

**Why does the report end up at 100 kbit/s?** Its `BTR0` uses a BRP field of 7, so `t_q = 2 × 8 / 16 MHz = 1 µs`, and its segments add up to 10 time quanta: 10 µs per bit.

**Is 50 kbit/s wrong?** It covers the 483 bits of the report, with 3.4 % to spare. With worst-case bit stuffing one cycle needs 585 bits, which takes 11.7 ms at 50 kbit/s. 100 kbit/s, the next standard rate, leaves margin.

**Why not reply to a broadcast read?** In Modbus, a broadcast request never gets a reply, so a read sent to address 0 returns nothing. A read must go to one slave.

---

## 13. Author and license

**Raja Elhassan** ([c01des](https://github.com/c01des))

Original report: Raja Elhassan and Safae El Barge. The calculator, the rebuilt driver, the tests and the documentation in this repository: Raja Elhassan.

Released under the [MIT License](LICENSE).
