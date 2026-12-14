import unittest
from chirpOS.lab.interchange import InterchangeRecord, Transformation
from chirpOS.lab.symbols import SymbolTable

class InterchangeTests(unittest.TestCase):
    def test_legacy_symbol_import_is_compatible(self):
        table = SymbolTable("test", {"x": "Ж"})
        self.assertEqual(table.decode(["x"]), "Ж")
        self.assertEqual(table.encode("Ж"), ("x",))

    def test_record_round_trip_preserves_bytes_and_evidence(self):
        original = b"\x00\xffCHIRP\x10"
        record = InterchangeRecord(original_bytes=original, symbol_sequence=("A", "B"),
            modem_id="acoustic.openchirp", profile_id="acoustic.openchirp.gf32", sample_rate_hz=48000,
            signal_metadata={"channels": 1, "sample_format": "s16le"},
            transformations=(Transformation(name="pcm-symbol-demap", stage="decode",
                parameters={"alphabet_bits": 5}, input_sha256="a" * 64, output_sha256="b" * 64),),
            provenance={"kind": "captured", "source": "test-fixture"}, confidence=0.75,
            unresolved_hypotheses=("symbol timing may be offset",))
        restored = InterchangeRecord.from_dict(record.to_dict())
        self.assertEqual(restored.original_bytes, original)
        self.assertEqual(restored.sha256, record.sha256)
        self.assertEqual(restored.symbol_sequence, ("A", "B"))
        self.assertEqual(restored.transformations[0].name, "pcm-symbol-demap")
        self.assertEqual(restored.provenance["kind"], "captured")
        self.assertEqual(restored.unresolved_hypotheses, ("symbol timing may be offset",))

    def test_hash_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            InterchangeRecord(original_bytes=b"data", modem_id="m", profile_id="p", expected_sha256="0" * 64)

    def test_tampered_serialized_hash_is_rejected(self):
        raw = InterchangeRecord(original_bytes=b"data", modem_id="m", profile_id="p").to_dict()
        raw["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            InterchangeRecord.from_dict(raw)

    def test_invalid_confidence_and_sample_rate_are_rejected(self):
        with self.assertRaises(ValueError):
            InterchangeRecord(original_bytes=b"", modem_id="m", profile_id="p", confidence=1.1)
        with self.assertRaises(ValueError):
            InterchangeRecord(original_bytes=b"", modem_id="m", profile_id="p", sample_rate_hz=0)

if __name__ == "__main__":
    unittest.main()
