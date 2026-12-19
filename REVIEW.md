# Review notes

This file lists where each part of the repository comes from, what was rebuilt, what was found in the report, and what is still open.

## 1. Sources

| Source | Location | Used for |
|---|---|---|
| Practical activity report "Robotisation d'un bras de robot", 12 pages, PDF | Your semester 3 course folder on the Desktop, outside the Job-Shearch folder (you pointed to it) | All design values, the three driver flowcharts, the Modbus server flowchart, the frame layouts, the network diagram |

The cover names Raja Elhassan and Safae El Barge, 2nd year, academic year 2025/2026. No C file, simulation file or measurement for this project was found.

## 2. What is original and what is rebuilt

| Item | Status |
|---|---|
| Messages, DLC, bit budget, cycle period, bit rate choice, f_osc, register formulas, frame layouts, network architecture | From the report |
| `firmware/sja1000.c`, `sja1000.h`, `sja1000_regs.h` | Rebuilt from the flowcharts and the SJA1000 data sheet register map. The report lists a C section (pages 8 to 10 in its table of contents) that is not in the PDF |
| `src/armnet/`, `scripts/`, `tests/`, figures | Added for this repository |
| Worst-case bit stuffing, bus load, corrected registers, complete Modbus frames | Added analysis, always shown next to the report value |

### Not included

| Item | Reason |
|---|---|
| The report PDF | Contains the supervisor name and school logo; every value used is cited here |
| The `can_init` flowchart image | It appears to come from the controller vendor's application note (English, a different style from your other drawings); its steps are described in text |
| The robot arm picture in the system diagram | Product photo |
| The network and flowchart drawings | Redrawn as Mermaid diagrams in English |

## 3. Findings in the report

| # | Finding | Effect in this repository |
|---|---|---|
| F1 | `T_Bmax = T_e / bits` is printed as 2.07 µs. 10 ms / 483 = 20.7 µs, and the next line (48.3 kbit/s) uses 20.7 µs. | Shown as a typo, factor 10 |
| F2 | "TB = 1/BR = 20 ms" for 50 kbit/s: the unit should be µs. | Shown as a unit typo |
| F3 | The same line then sets `TB = 1 / 500 kbit/s = 2 µs`, and the whole timing design uses 2 µs, that is 500 kbit/s, not the 50 kbit/s chosen above. | Both rates shown; corrected registers given for 50, 100 and 500 kbit/s |
| F4 | `t_q` is written as `2 × (BRP + 1) / f_osc` and as `2 × BRP / f_osc`, and computed as 4 / 16 = 0.25 µs (BRP + 1 = 2). The BTR0 written later uses BRP field 7, which gives 1 µs. | Data sheet formula used: `2 × (BRP + 1) / f_osc` |
| F5 | "PHASE_SEG1 + PHASE_SEG2 = TB/TQ − (T_prop + T_sync) = 8": with 8 time quanta per bit the result is 6. The chosen 4 + 4 then gives 10 time quanta, not 8. | Shown in the bit timing table |
| F6 | `BTR0 = 0xC7`, `BTR1 = 0x34` are computed correctly from the formulas, but at 16 MHz they set 100 kbit/s with a 60 % sample point. | Decoded in `tests/test_bit_timing.py`; corrected values given |
| F7 | Bit stuffing is not counted. In the worst case one cycle is 585 bits, which needs 58.5 kbit/s: 50 kbit/s does not fit in 10 ms. | Added as analysis, marked "added" |
| F8 | The position message is counted as 3 × 20 bits = 60 bits = 8 bytes, which already covers the 3 joints, and then the frame is counted 3 times. If one frame carries all 3 positions, the cycle is 261 bits; if each joint sends its own 20-bit position, each frame is 3 bytes and the cycle is 363 bits. The report's 483 bits is the largest of the three readings. | Report reading kept (483 bits, the safest); the two other readings are noted here only |
| F9 | `f_e = 10 × f_max` is called the Shannon condition. Shannon needs more than 2 × f_max; 10 is a design margin. | Kept as a design choice |
| F10 | The RTU read request uses the broadcast address. Broadcast requests get no reply, so a read cannot be broadcast. | Test shows no reply; complete frame uses slave address 0x01 (test value) |
| F11 | The RTU request `03 01` has no start address and quantity; the response has no function code and no byte count. | Complete frames shown |
| F12 | The TCP frames use length `0004`. The length counts the unit id and the PDU: 6 for the request, 5 for the response. | Test shows the server rejects length 4 |
| F13 | The network uses IP addresses `127.168.70.xx`. The whole 127.0.0.0/8 block is loopback and cannot address other devices. A private block such as 192.168.70.0/24 would work. | Noted only; no IP plan is claimed |
| F14 | In the `can_putd` flowchart both branches say "store the request frame"; the RTR = 0 branch is the data frame (IDs + data). | Driver writes data only for RTR = 0 |
| F15 | The `can_putd` flowchart clears the status register flags. The SJA1000 status register is read only; reading the interrupt register clears the transmit flag. | Driver reads `IR` |
| F16 | The `can_putd` flowchart checks "transmission complete" once. | Driver polls up to `CAN_TX_POLLS` times, then returns `CAN_TX_PENDING` |

## 4. Assumptions

| # | Assumption | Why |
|---|---|---|
| A1 | `12` in the report TCP frames is the unit identifier (0x12), and `01` is register address 1, quantity 1 | Field positions in the report figure |
| A2 | Interframe space is part of the 47-bit overhead | It is the only way to get 47 bits for a standard frame, and the report totals match |
| A3 | The worst-case stuffing formula `floor((34 + 8n − 1) / 4)` | Standard bound for 11-bit identifier frames |
| A4 | Target sample point 87.5 % for the corrected registers | A common choice for CAN at these rates; the report does not give one |
| A5 | TSEG2 at least 2 time quanta, SJW at most 4 and at most TSEG2 | CAN bit timing rules and the SJA1000 register widths |
| A6 | CAN identifiers, OCR, AMR, RTU slave address and register values in tests are test values | The report gives none |

## 5. Tests

| Check | Result |
|---|---|
| `python -m pytest` (Python 3.14, gcc 13.2, Windows 10) | 32 passed ([output](results/test_output.txt)) |
| C checks (`gcc -std=c99 -Wall -Wextra -Werror -pedantic`) | 73 checks, 0 failed |
| CRC-16/MODBUS | Check value 0x4B37 for "123456789" and the frame `01 03 00 00 00 0A C5 CD` |
| Fresh clone and fresh virtual environment | 32 passed; `report_check.py` output identical to the committed files |
| Mermaid diagrams | 4 diagrams render with mermaid-cli 11 |

Not tested: the driver on a real SJA1000; Linux and macOS; other C compilers. The clone URL works only after the repository is published.

## 6. Open questions

None.
