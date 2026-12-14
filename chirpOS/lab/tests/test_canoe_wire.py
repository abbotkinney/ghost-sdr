import struct
import unittest

from chirpOS.lab.canoe_wire import (
    HEADER_SIZE, CanoeWireError, pack_observation, unpack_observation,
)


class CanoeWireTests(unittest.TestCase):
    def test_round_trip_and_signed_cfo(self):
        payload = bytes.fromhex("deadbeef")
        frame = pack_observation(1_797_218_400_000, 903_000, -250, 1925, payload)
        self.assertEqual(len(frame), HEADER_SIZE + len(payload))
        self.assertEqual(HEADER_SIZE, 20)
        self.assertEqual(frame[0], 0x01)
        self.assertEqual(frame[19], len(payload))
        self.assertEqual(frame[20:], payload)
        decoded = unpack_observation(frame)
        self.assertEqual(decoded["timestamp_ms"], 1_797_218_400_000)
        self.assertEqual(decoded["frequency_khz"], 903_000)
        self.assertEqual(decoded["cfo_milli_bins"], -250)
        self.assertEqual(decoded["psr_x100"], 1925)
        self.assertEqual(decoded["payload"], payload)

    def test_rejects_truncated_and_trailing_bytes(self):
        frame = pack_observation(1, 2, -3, 4, b"abc")
        with self.assertRaises(CanoeWireError):
            unpack_observation(frame[:-1])
        with self.assertRaises(CanoeWireError):
            unpack_observation(frame + b"extra")

    def test_rejects_unknown_message_type(self):
        frame = bytearray(pack_observation(1, 2, -3, 4, b""))
        frame[0] = 0x02
        with self.assertRaises(CanoeWireError):
            unpack_observation(bytes(frame))

    def test_rejects_field_overflow_and_wrong_payload_type(self):
        with self.assertRaises(CanoeWireError):
            pack_observation(1, 2, 0x80000000, 4, b"x")
        with self.assertRaises(CanoeWireError):
            pack_observation(1, 2, 3, 4, "not-bytes")
        with self.assertRaises(CanoeWireError):
            pack_observation(1, 2, 3, 4, b"x" * 256)


if __name__ == "__main__":
    unittest.main()
