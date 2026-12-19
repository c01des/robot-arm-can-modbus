"""Modbus TCP server over a real socket on 127.0.0.1."""
import pytest

from armnet import modbus as mb
from armnet.server import ModbusTCPServer, request


@pytest.fixture
def server():
    srv = ModbusTCPServer({0x12: {1: 0x1234, 2: 0x0042}})
    address = srv.start()
    yield address
    srv.shutdown()
    srv.server_close()


def test_read_one_register(server):
    reply = request(server, mb.tcp_frame(7, 0x12, mb.read_request_pdu(1, 1)))
    tid, unit, pdu = mb.tcp_parse(reply)
    assert (tid, unit, pdu) == (7, 0x12, bytes([0x03, 0x02, 0x12, 0x34]))


def test_exception_over_tcp(server):
    reply = request(server, mb.tcp_frame(8, 0x12, mb.read_request_pdu(5, 1)))
    assert mb.tcp_parse(reply)[2] == bytes([0x83, 0x02])
