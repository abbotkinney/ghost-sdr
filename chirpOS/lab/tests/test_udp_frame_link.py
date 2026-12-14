import unittest

from chirpOS.lab.transports.udp_link import (
    UdpFrameError,
    UdpFrameLink,
    validate_frame,
)


class UdpFrameLinkTests(unittest.TestCase):
    def test_loopback_preserves_existing_binary_frame_exactly(self):
        frame = bytes([1, 2, 7, 1]) + (42).to_bytes(8, "little") + bytes([1]) + b"hello"
        with UdpFrameLink() as receiver, UdpFrameLink(peer=receiver.address) as sender:
            self.assertEqual(sender.send(frame), len(frame))
            received = receiver.receive(timeout_s=1.0)
            self.assertEqual(received.frame, frame)
            self.assertEqual(received.peer, sender.address)

    def test_rejects_short_and_oversized_frames(self):
        with self.assertRaises(UdpFrameError):
            validate_frame(b"too short")
        with self.assertRaises(UdpFrameError):
            validate_frame(bytes(1201))

    def test_requires_explicit_peer_for_send(self):
        with UdpFrameLink() as endpoint:
            with self.assertRaises(UdpFrameError):
                endpoint.send(bytes(13))

    def test_context_manager_closes_socket(self):
        endpoint = UdpFrameLink()
        sock = endpoint.socket
        endpoint.close()
        self.assertEqual(sock.fileno(), -1)


if __name__ == "__main__":
    unittest.main()
