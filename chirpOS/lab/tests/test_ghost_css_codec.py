import unittest
import numpy as np

from chirpOS.lab.dsp.ghost_css_codec import (
    GhostCssCodecError,
    decode_stream,
    encode_frame,
)


class GhostCssCodecTests(unittest.TestCase):
    def test_round_trip_preserves_opaque_chirp_bridge_frame(self):
        frame = bytes([1, 2, 7, 1]) + (42).to_bytes(8, "little") + bytes([1]) + b"hello"
        waveform = encode_frame(frame)
        self.assertEqual(decode_stream(waveform), frame)

    def test_round_trip_handles_binary_zeroes_and_full_byte_range(self):
        frame = bytes([1, 2, 7, 1]) + bytes(range(8)) + bytes([4]) + bytes(range(256))
        self.assertEqual(decode_stream(encode_frame(frame)), frame)

    def test_rejects_short_or_non_binary_frame(self):
        with self.assertRaises(GhostCssCodecError):
            encode_frame(b"short")
        with self.assertRaises(GhostCssCodecError):
            encode_frame(bytearray(13))

    def test_rejects_non_complex_or_incomplete_waveform(self):
        with self.assertRaises(GhostCssCodecError):
            decode_stream([0.0, 1.0])
        with self.assertRaises(GhostCssCodecError):
            decode_stream(np.zeros(4097, dtype=complex))


if __name__ == "__main__":
    unittest.main()
