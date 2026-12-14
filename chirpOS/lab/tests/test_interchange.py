import json
from pathlib import Path
import unittest

from chirpOS.lab.interchange import (
    Derivation, InterchangeError, NativeObservation, ResearchRecord, sha256_hex,
)


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "reference_vectors.json"


class InterchangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_pcm_vector_preserves_exact_native_bytes_and_signed_samples(self):
        vector = self.fixtures["vectors"][0]
        raw = bytes.fromhex(vector["raw_hex"])
        decoded = [int.from_bytes(raw[i:i + 2], "little", signed=True)
                   for i in range(0, len(raw), 2)]
        self.assertEqual(decoded, vector["expected_samples_signed"])
        record = NativeObservation(
            observation_id=vector["id"], raw_data=raw,
            native_format=vector["native_format"],
            native_parameters=vector["native_parameters"],
        )
        self.assertEqual(record.raw_data.hex(), vector["raw_hex"])
        self.assertTrue(record.verify_integrity())

    def test_openchirp_tone_mapping_vector(self):
        vector = self.fixtures["vectors"][1]
        frequencies = [
            vector["base_frequency_hz"] * vector["semitone_ratio"] ** index
            for index in vector["symbol_indices"]
        ]
        self.assertAlmostEqual(frequencies[0], 1760.0)
        self.assertAlmostEqual(frequencies[1], 1864.6550736, delta=0.001)
        self.assertGreater(frequencies[-1], frequencies[0])
        self.assertEqual(vector["symbol_duration_ms"], 85)

    def test_manchester_vector(self):
        vector = self.fixtures["vectors"][2]
        mapping = {"0": "01", "1": "10"}
        encoded = "".join(mapping[bit] for bit in vector["input_bits"])
        self.assertEqual(encoded, vector["encoded_half_bits"])

    def test_ppm_vector(self):
        vector = self.fixtures["vectors"][3]
        self.assertEqual(vector["slot_count"], 2 ** len(vector["encoded_bits"]))
        self.assertEqual(format(vector["slot_index_zero_based"], "02b"),
                         vector["encoded_bits"])

    def test_unknown_profile_is_preserved_not_rejected(self):
        record = NativeObservation("unknown-profile", b"\x00\xff", "bytes.opaque",
                                   profile_id="vendor.unlisted.profile")
        self.assertEqual(record.profile_id, "vendor.unlisted.profile")

    def test_symbol_sequence_is_not_required(self):
        record = NativeObservation("no-symbols", b"\x01\x02", "bytes.opaque")
        manifest = ResearchRecord(record).to_manifest()
        self.assertNotIn("symbol_sequence", manifest["observation"])
        self.assertTrue(record.verify_integrity())

    def test_bad_source_digest_rejected(self):
        with self.assertRaises(InterchangeError):
            NativeObservation("bad-hash", b"abc", "bytes", integrity_sha256="0" * 64)

    def test_derivation_links_to_parent_and_preserves_source(self):
        source = NativeObservation("source", b"abc", "bytes.raw")
        output = b"ABC"
        item = Derivation(
            derivation_id="uppercase-v1", parent_id="source",
            input_sha256=sha256_hex(source.raw_data),
            output_sha256=sha256_hex(output), output_format="text.ascii",
            transformation_id="test.uppercase", transformation_version="1",
            reversibility="lossy", confidence=1.0,
        )
        record = ResearchRecord(source)
        record.add_derivation(item, output)
        self.assertEqual(source.raw_data, b"abc")
        self.assertTrue(record.verify())
        self.assertEqual(record.to_manifest()["derivations"][0]["parent_id"], "source")

    def test_derivation_rejects_wrong_parent_digest(self):
        source = NativeObservation("source", b"abc", "bytes.raw")
        item = Derivation(
            derivation_id="bad", parent_id="source",
            input_sha256="0" * 64, output_sha256=sha256_hex(b"x"),
            output_format="bytes", transformation_id="test",
            transformation_version="1",
        )
        with self.assertRaises(InterchangeError):
            ResearchRecord(source).add_derivation(item, b"x")

    def test_derivation_rejects_output_digest_mismatch(self):
        source = NativeObservation("source", b"abc", "bytes.raw")
        item = Derivation(
            derivation_id="bad", parent_id="source",
            input_sha256=sha256_hex(b"abc"), output_sha256=sha256_hex(b"x"),
            output_format="bytes", transformation_id="test",
            transformation_version="1",
        )
        with self.assertRaises(InterchangeError):
            ResearchRecord(source).add_derivation(item, b"y")


if __name__ == "__main__":
    unittest.main()
