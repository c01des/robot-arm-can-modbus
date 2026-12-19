"""Modbus RTU and Modbus TCP frames for function 03 (read holding registers).

Only what the report uses: reading registers. A server handler follows the
report's server flowchart: check function code, address, data, execute,
answer or send an exception.
"""
import struct

READ_HOLDING_REGISTERS = 0x03
BROADCAST = 0x00
EXC_ILLEGAL_FUNCTION = 0x01
EXC_ILLEGAL_DATA_ADDRESS = 0x02
EXC_ILLEGAL_DATA_VALUE = 0x03
EXC_SERVER_DEVICE_FAILURE = 0x04


def crc16(data: bytes) -> int:
    """CRC-16/MODBUS: polynomial 0xA001 (reflected 0x8005), initial value 0xFFFF."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


# ---- PDU (same for RTU and TCP) -------------------------------------------

def read_request_pdu(start, quantity):
    return struct.pack(">BHH", READ_HOLDING_REGISTERS, start, quantity)


def read_response_pdu(values):
    return struct.pack(f">BB{len(values)}H", READ_HOLDING_REGISTERS, 2 * len(values), *values)


def exception_pdu(function, code):
    return bytes([function | 0x80, code])


def handle_pdu(pdu, registers):
    """Server side, following the report flowchart. `registers` maps address -> value."""
    if not pdu:
        return exception_pdu(0, EXC_ILLEGAL_FUNCTION)
    function = pdu[0]
    if function != READ_HOLDING_REGISTERS:                        # function code
        return exception_pdu(function, EXC_ILLEGAL_FUNCTION)
    if len(pdu) != 5:
        return exception_pdu(function, EXC_ILLEGAL_DATA_VALUE)
    _, start, quantity = struct.unpack(">BHH", pdu)
    if not 1 <= quantity <= 125:                                  # data coherent
        return exception_pdu(function, EXC_ILLEGAL_DATA_VALUE)
    addresses = range(start, start + quantity)
    if any(a not in registers for a in addresses):                # address correct
        return exception_pdu(function, EXC_ILLEGAL_DATA_ADDRESS)
    try:                                                          # execute
        values = [int(registers[a]) & 0xFFFF for a in addresses]
    except Exception:                                             # execution correct?
        return exception_pdu(function, EXC_SERVER_DEVICE_FAILURE)
    return read_response_pdu(values)


# ---- RTU -------------------------------------------------------------------

def rtu_frame(address, pdu):
    body = bytes([address]) + pdu
    return body + struct.pack("<H", crc16(body))   # CRC low byte first


def rtu_check(frame):
    """Return (address, pdu) or raise ValueError if the frame is bad."""
    if len(frame) < 4:
        raise ValueError("frame too short")
    if struct.unpack("<H", frame[-2:])[0] != crc16(frame[:-2]):
        raise ValueError("bad CRC")
    return frame[0], frame[1:-2]


def rtu_server(frame, my_address, registers):
    """Answer one RTU request. Returns None when no reply may be sent."""
    try:
        address, pdu = rtu_check(frame)
    except ValueError:
        return None                          # bad frame: stay silent
    if address == BROADCAST:
        return None                          # broadcast requests never get a reply
    if address != my_address:
        return None
    return rtu_frame(my_address, handle_pdu(pdu, registers))


# ---- TCP -------------------------------------------------------------------

def tcp_frame(transaction_id, unit_id, pdu):
    """MBAP header: transaction id, protocol id 0, length (unit id + PDU), unit id."""
    return struct.pack(">HHHB", transaction_id, 0, len(pdu) + 1, unit_id) + pdu


def tcp_parse(frame):
    """Return (transaction_id, unit_id, pdu) or raise ValueError."""
    if len(frame) < 8:
        raise ValueError("frame too short")
    tid, proto, length, unit = struct.unpack(">HHHB", frame[:7])
    if proto != 0:
        raise ValueError("protocol id must be 0")
    if length != len(frame) - 6:
        raise ValueError(f"length field {length} does not match {len(frame) - 6} bytes")
    return tid, unit, frame[7:]


def hexs(frame):
    return " ".join(f"{b:02X}" for b in frame)
