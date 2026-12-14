import unittest

from chirpOS.lab.registry import ProfileRegistry, RegistryError, load_default_registry


class RegistryTests(unittest.TestCase):
    def test_default_registry_loads_and_has_unique_profiles(self):
        registry = load_default_registry()
        self.assertGreaterEqual(len(registry.all()), 10)
        self.assertEqual(len({p.id for p in registry.all()}), len(registry.all()))

    def test_machine_chirp_is_explicitly_unverified(self):
        profile = load_default_registry().get("machine.chirp.2byte")
        self.assertEqual(profile.status, "schema-unverified")
        self.assertEqual(profile.decoder, "blocked-until-authoritative-schema")

    def test_aprs_is_application_not_waveform(self):
        profile = load_default_registry().get("human.aprs")
        self.assertEqual(profile.layer, "application")
        self.assertIn("ax25-ui-payload", profile.medium)

    def test_metadata_does_not_claim_a_decode(self):
        result = load_default_registry().metadata_candidates(medium="audio")
        self.assertEqual(result["classification"], "AMBIGUOUS")
        self.assertEqual(result["basis"], "metadata-filter-only")
        self.assertIn("No waveform", result["warning"])

    def test_unknown_metadata_stays_unknown(self):
        result = load_default_registry().metadata_candidates(medium="unlisted-medium")
        self.assertEqual(result["classification"], "UNKNOWN")

    def test_duplicate_ids_rejected(self):
        raw = {
            "schema_version": 1,
            "profiles": [
                {"id": "x", "name": "X", "family": "machine", "layer": "app",
                 "medium": ["bytes"], "status": "test", "decoder": "none",
                 "description": "x"},
                {"id": "x", "name": "X2", "family": "machine", "layer": "app",
                 "medium": ["bytes"], "status": "test", "decoder": "none",
                 "description": "x"}
            ]
        }
        with self.assertRaises(RegistryError):
            ProfileRegistry.from_dict(raw)


if __name__ == "__main__":
    unittest.main()
