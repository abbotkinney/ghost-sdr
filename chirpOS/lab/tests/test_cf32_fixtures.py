import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from chirpOS.lab.tools.generate_cf32_fixtures import export_golden_fixtures


class Cf32FixtureTests(unittest.TestCase):
    def test_generator_writes_portable_iq_and_hash_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest_path = export_golden_fixtures(tmp)
            manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["fixtures"]), 2)
            for item in manifest["fixtures"]:
                raw = (Path(tmp) / item["file"]).read_bytes()
                self.assertEqual(len(raw), item["sample_count"] * 8)
                self.assertEqual(len(raw), item["byte_count"])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), item["sha256"])
                self.assertEqual(item["byte_order"], "little-endian")
                self.assertEqual(item["status"], "synthetic reference vector; not an RF recording")


if __name__ == "__main__":
    unittest.main()
