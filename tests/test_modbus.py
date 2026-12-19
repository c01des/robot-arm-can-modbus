"""Modbus RTU and TCP frames, the report frames, and the server flowchart."""
import pytest

from armnet import modbus as mb

REGS = {1: 0x1234, 2: 0x0042, 3: 7}


def test_crc_known_values():
    assert mb.crc16(b"123456789") == 0x4B37                     # CRC-16/MODBUS check value
    assert mb.rtu_frame(1, mb.read_request_pdu(0, 10)).hex(" ").upper() == "01 03 00 00 00 0A C5 CD"


def test_rtu_read_round_trip():
    req = mb.rtu_frame(0x01, mb.read_request_pdu(1, 1))
    resp = mb.rtu_server(req, 0x01, REGS)
    address, pdu = mb.rtu_check(resp)
    assert address == 0x01 and pdu == bytes([0x03, 0x02, 0x12, 0x34])


def test_broadcast_read_gets_no_reply():
    req = mb.rtu_frame(mb.BROADCAST, mb.read_request_pdu(1, 1))
    assert mb.rtu_server(req, 0x01, REGS) is None


def test_report_rtu_request_is_incomplete():
    # report: [broadcast] 03 01 [CRC]: no start address / quantity, and broadcast
    report = mb.rtu_frame(mb.BROADCAST, bytes([0x03, 0x01]))
    assert mb.rtu_server(report, 0x01, REGS) is None
    _, pdu = mb.rtu_check(mb.rtu_frame(0x01, bytes([0x03, 0x01])))
    assert mb.handle_pdu(pdu, REGS) == bytes([0x83, mb.EXC_ILLEGAL_DATA_VALUE])


def test_wrong_address_and_bad_crc_are_ignored():
    req = mb.rtu_frame(0x02, mb.read_request_pdu(1, 1))
    assert mb.rtu_server(req, 0x01, REGS) is None
    bad = bytearray(mb.rtu_frame(0x01, mb.read_request_pdu(1, 1)))
    bad[-1] ^= 0xFF
    assert mb.rtu_server(bytes(bad), 0x01, REGS) is None


def test_tcp_frames_and_length_field():
    req = mb.tcp_frame(0x0001, 0x12, mb.read_request_pdu(1, 1))
    assert mb.hexs(req) == "00 01 00 00 00 06 12 03 00 01 00 01"
    resp = mb.tcp_frame(0x0001, 0x12, mb.handle_pdu(mb.tcp_parse(req)[2], REGS))
    assert mb.hexs(resp) == "00 01 00 00 00 05 12 03 02 12 34"


def test_report_tcp_length_0004_is_rejected():
    report_request = bytes.fromhex("0001 0000 0004 12 03 01".replace(" ", ""))
    with pytest.raises(ValueError, match="length field 4"):
        mb.tcp_parse(report_request)


@pytest.mark.parametrize("pdu, expected", [
    (bytes([0x06, 0, 1, 0, 5]), bytes([0x86, 0x01])),          # unknown function code
    (mb.read_request_pdu(9, 1), bytes([0x83, 0x02])),          # address not mapped
    (mb.read_request_pdu(1, 0), bytes([0x83, 0x03])),          # quantity 0
    (mb.read_request_pdu(1, 126), bytes([0x83, 0x03])),        # quantity > 125
    (mb.read_request_pdu(1, 3), bytes([0x03, 6, 0x12, 0x34, 0, 0x42, 0, 7])),
])
def test_server_flowchart_branches(pdu, expected):
    assert mb.handle_pdu(pdu, REGS) == expected


def test_execution_failure_gives_exception_04():
    class Broken(dict):
        def __getitem__(self, key):
            raise RuntimeError("sensor read failed")
    assert mb.handle_pdu(mb.read_request_pdu(1, 1), Broken(REGS)) == bytes([0x83, 0x04])
