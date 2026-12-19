"""Small Modbus TCP server (function 03 only) for tests and demos."""
import socket
import socketserver
import struct
import threading

from .modbus import handle_pdu, tcp_frame, tcp_parse

MODBUS_PORT = 502


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        while True:
            header = _recv_exact(self.request, 6)
            if header is None:
                return
            length = struct.unpack(">H", header[4:6])[0]
            rest = _recv_exact(self.request, length)
            if rest is None:
                return
            try:
                tid, unit, pdu = tcp_parse(header + rest)
            except ValueError:
                return                                    # drop the connection
            units = self.server.units
            if unit not in units:
                continue                                  # unknown unit: no answer
            self.request.sendall(tcp_frame(tid, unit, handle_pdu(pdu, units[unit])))


def _recv_exact(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            return None
        data += chunk
    return data


class ModbusTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, units, host="127.0.0.1", port=0):
        """`units` maps unit id -> {register address: value}. Port 0 picks a free port."""
        super().__init__((host, port), _Handler)
        self.units = units

    def start(self):
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self.server_address


def request(address, frame, timeout=2.0):
    """Send one Modbus TCP frame and return the reply frame."""
    with socket.create_connection(address, timeout=timeout) as s:
        s.sendall(frame)
        header = _recv_exact(s, 6)
        length = struct.unpack(">H", header[4:6])[0]
        return header + _recv_exact(s, length)
