import socket
import unittest

from chirpOS.lab.transports.ghost_css_udp_echo import process_one, serve
from chirpOS.lab.transports.udp_link import UdpFrameError


class GhostCssUdpEchoTests(unittest.TestCase):
    def test_non_loopback_service_requires_peer_allowlist(self):
        with self.assertRaises(ValueError):
            serve("0.0.0.0", 0)

    def test_rejects_unlisted_udp_sender(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server, \\
             socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            server.bind(("127.0.0.1", 0))
            client.sendto(bytes([1, 2, 7, 1]) + bytes(8) + bytes([1]), server.getsockname())
            with self.assertRaises(UdpFrameError):
                process_one(server, timeout_s=1.0, allowed_peer=("127.0.0.1", 1))

    def test_udp_datagram_passes_through_synthetic_css_and_returns_exact_bytes(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server, \
             socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            server.bind(("127.0.0.1", 0))
            client.bind(("127.0.0.1", 0))
            client.settimeout(5.0)
            frame = bytes([1, 2, 7, 1]) + (42).to_bytes(8, "little") + bytes([1]) + b"echo"
            client.sendto(frame, server.getsockname())
            result = process_one(server, timeout_s=1.0)
            echoed, peer = client.recvfrom(1201)
            self.assertEqual(echoed, frame)
            self.assertEqual(result.frame_bytes, len(frame))
            self.assertEqual(result.peer, client.getsockname())
            self.assertGreater(result.waveform_samples, 0)


if __name__ == "__main__":
    unittest.main()
