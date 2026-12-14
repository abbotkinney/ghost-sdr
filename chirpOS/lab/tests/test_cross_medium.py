import unittest

from chirpOS.lab.medium_adapter import (
    AcousticReferenceAdapter, CSSReferenceAdapter, IQPolarity,
    MediumFrame, OpticalReferenceAdapter,
)
from chirpOS.lab.native_frame import (
    HEADER_SIZE, VECTOR_COMMAND, VECTOR_TELEMETRY, NativeFrame,
    NativeFrameError, NativeMessageType,
)


class NativeFrameTests(unittest.TestCase):
    def test_fixed_header_and_round_trip(self):
        raw = VECTOR_TELEMETRY.to_bytes()
        self.assertEqual(HEADER_SIZE, 12)
        self.assertEqual(len(raw), HEADER_SIZE + 2)
        self.assertEqual(raw[:2], b"\x47\x01")
        self.assertEqual(NativeFrame.from_bytes(raw), VECTOR_TELEMETRY)

    def test_rejects_bad_magic_reserved_truncation_and_trailing(self):
        raw = VECTOR_TELEMETRY.to_bytes()
        for candidate in (b"\x00" + raw[1:], raw[:10] + b"\x01" + raw[11:],
                          raw[:-1], raw + b"\x00"):
            with self.subTest(candidate=candidate):
                with self.assertRaises(NativeFrameError):
                    NativeFrame.from_bytes(candidate)

    def test_rejects_boolean_integer_fields(self):
        with self.assertRaises(NativeFrameError):
            NativeFrame(NativeMessageType.TELEMETRY_SHORT, True, 1, b"")
        with self.assertRaises(NativeFrameError):
            NativeFrame(NativeMessageType.TELEMETRY_SHORT, 1, True, b"")
        with self.assertRaises(NativeFrameError):
            NativeFrame(True, 1, 1, b"")

    def test_rejects_unknown_type_as_native_frame_error(self):
        raw = bytearray(VECTOR_TELEMETRY.to_bytes())
        raw[2:4] = b"\xff\xff"
        with self.assertRaises(NativeFrameError):
            NativeFrame.from_bytes(bytes(raw))


class CrossMediumEquivalenceTests(unittest.TestCase):
    def test_all_reference_profiles_preserve_exact_native_bytes(self):
        adapters = (
            CSSReferenceAdapter("2up2dn"), CSSReferenceAdapter("4up"),
            AcousticReferenceAdapter("fsk"), AcousticReferenceAdapter("chirp"),
            OpticalReferenceAdapter("ook"), OpticalReferenceAdapter("ppm"),
        )
        vectors = (
            VECTOR_TELEMETRY.to_bytes(), VECTOR_COMMAND.to_bytes(),
            NativeFrame(NativeMessageType.TEDS_CAPABILITY, 0xffff, 0x12345678,
                        bytes(range(32))).to_bytes(),
            bytes(range(256)) + bytes(range(11)),  # 267-byte maximum native frame
        )
        for original in vectors:
            for adapter in adapters:
                with self.subTest(vector_length=len(original), profile=adapter.phy_profile):
                    frame = adapter.encode(original)
                    recovered, record = adapter.decode(frame)
                    self.assertEqual(recovered, original)
                    self.assertEqual(record.recovered_sha256, __import__("hashlib").sha256(original).hexdigest())
                    self.assertEqual(record.original_sha256, record.recovered_sha256)
                    self.assertTrue(record.hash_match)
                    self.assertTrue(frame.data)

    def test_frame_metadata_is_recursively_immutable(self):
        frame = MediumFrame("test", "profile", "symbols", (1,),
                            metadata={"nested": {"items": [1, 2]}})
        with self.assertRaises(TypeError):
            frame.metadata["new"] = "value"
        with self.assertRaises(TypeError):
            frame.metadata["nested"]["new"] = "value"
        self.assertEqual(frame.metadata["nested"]["items"], (1, 2))

    def test_iq_polarity_metadata_does_not_change_native_bytes(self):
        native = VECTOR_COMMAND.to_bytes()
        updown = CSSReferenceAdapter("2up2dn").encode(native)
        all_up = CSSReferenceAdapter("4up").encode(native)
        self.assertEqual(updown.iq_polarity, IQPolarity.MIXED_2UP_2DN)
        self.assertEqual(all_up.iq_polarity, IQPolarity.NORMAL)
        self.assertNotEqual(updown.data, all_up.data)
        self.assertEqual(CSSReferenceAdapter("2up2dn").decode(updown)[0], native)
        self.assertEqual(CSSReferenceAdapter("4up").decode(all_up)[0], native)

    def test_rejects_nonzero_padding_and_bad_symbols(self):
        # SF10 packing leaves unused low bits in the final symbol for this vector.
        adapter = CSSReferenceAdapter("4up")
        frame = adapter.encode(b"x")
        bad = MediumFrame(frame.medium, frame.phy_profile, frame.representation,
                          frame.data[:-1] + (frame.data[-1] ^ 1,),
                          frame.iq_polarity, frame.metadata)
        with self.assertRaises(ValueError):
            adapter.decode(bad)


if __name__ == "__main__":
    unittest.main()
