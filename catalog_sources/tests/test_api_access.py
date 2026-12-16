"""AQS access metadata, compatibility, and invalid-routing regression cases."""

import copy
import json
from pathlib import Path
import sys
import unittest

from jsonschema import Draft201909Validator, FormatChecker
from linkml.generators.jsonschemagen import JsonSchemaGenerator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import catalog_json


class APIAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema_path = ROOT / "src/amadeus_schema/schema/amadeus_schema.yaml"
        cls.schema = json.loads(JsonSchemaGenerator(str(cls.schema_path)).serialize())
        cls.validator = Draft201909Validator(cls.schema, format_checker=FormatChecker())
        cls.slots = catalog_json.catalog_slots(cls.schema_path)
        cls.aqs = catalog_json.load(ROOT / "catalog_sources/global_dataset_catalogs/aqs.yaml")

    def validate(self, document):
        catalog_json.validate_document(document, "test", self.validator, self.slots)

    def test_aqs_has_one_primary_and_one_non_executable_secondary_per_product(self):
        self.validate(self.aqs)
        self.assertEqual(len(self.aqs["api_endpoints"]), 2)
        self.assertEqual(len(self.aqs["product_api_bindings"]), 14)
        for product in self.aqs["products"]:
            rows = [r for r in self.aqs["product_api_bindings"] if r["product"] == product["id"]]
            primary = next(r for r in rows if r["role"] == "primary")
            secondary = next(r for r in rows if r["role"] == "secondary")
            self.assertEqual(primary["access_url"], product["access_url"])
            self.assertEqual(primary["adapter_function"], "download_aqs")
            self.assertEqual(secondary["integration_status"], "candidate")
            self.assertEqual(secondary["equivalence_status"], "not_assessed")
            self.assertEqual(secondary["secondary_kind"], "complementary")
            self.assertNotIn("adapter_function", secondary)
            self.assertFalse(secondary["automatic_fallback"])

    def test_legacy_catalog_shape_remains_valid_and_unchanged_by_assembly(self):
        legacy = copy.deepcopy(self.aqs)
        for field in ("api_endpoints", "product_api_bindings"):
            legacy.pop(field)
        self.validate(legacy)
        united = catalog_json.assemble({"legacy": legacy})
        self.assertNotIn("api_endpoints", united)
        self.assertNotIn("product_api_bindings", united)
        self.assertEqual(united["products"], legacy["products"])

    def test_family_global_and_discovery_records_preserve_endpoint_references(self):
        united = catalog_json.assemble({"first": self.aqs, "same_definitions": self.aqs})
        self.assertEqual(united["api_endpoints"], self.aqs["api_endpoints"])
        self.assertEqual(united["product_api_bindings"], self.aqs["product_api_bindings"])
        self.validate(united)
        self.validate(catalog_json.handle(united))

    def test_shared_endpoint_conflicts_are_rejected(self):
        changed = copy.deepcopy(self.aqs)
        changed["api_endpoints"][0]["base_url"] = "https://example.invalid/"
        with self.assertRaisesRegex(ValueError, "Conflicting shared definition"):
            catalog_json.assemble({"first": self.aqs, "changed": changed})

    def test_invalid_bindings_are_rejected(self):
        cases = (
            ("unresolved endpoint", {"endpoint": "amadeus:api_endpoint/missing"}),
            ("unresolved product", {"product": "amadeus:product/missing"}),
            ("tie", {"priority": 1}),
            ("two primaries", {"role": "primary", "secondary_kind": None}),
            ("candidate fallback", {"automatic_fallback": True}),
            ("verified without evidence", {"equivalence_status": "verified", "evidence_reference": None}),
            ("missing kind", {"secondary_kind": None}),
            ("missing assessment", {"equivalence_status": None}),
            ("wrong service path", {"access_url": "https://aqs.epa.gov/aqsweb/airdata/"}),
            ("unimplemented adapter", {"integration_status": "implemented", "adapter_function": None}),
        )
        for label, updates in cases:
            with self.subTest(label=label):
                document = copy.deepcopy(self.aqs)
                document["product_api_bindings"][1].update(updates)
                with self.assertRaises(ValueError):
                    self.validate(document)

    def test_schema_rejects_invalid_field_types_and_enum_values(self):
        for field, value in (("priority", True), ("priority", 0),
                             ("role", "backup"), ("automatic_fallback", "false")):
            with self.subTest(field=field, value=value):
                document = copy.deepcopy(self.aqs)
                document["product_api_bindings"][0][field] = value
                with self.assertRaises(ValueError):
                    self.validate(document)

    def test_dedicated_source_mismatch_and_missing_primary_are_rejected(self):
        document = copy.deepcopy(self.aqs)
        document["data_sources"].append({"id": "amadeus:source/other", "name": "other"})
        document["api_endpoints"][0]["data_source"] = "amadeus:source/other"
        with self.assertRaisesRegex(ValueError, "publisher"):
            self.validate(document)
        document = copy.deepcopy(self.aqs)
        document["product_api_bindings"].pop(0)
        with self.assertRaisesRegex(ValueError, "exactly one primary"):
            self.validate(document)

    def test_shared_services_can_omit_a_dedicated_source(self):
        document = copy.deepcopy(self.aqs)
        document["api_endpoints"][1].pop("data_source")
        self.validate(document)

    def test_authenticated_endpoint_needs_a_mechanism(self):
        document = copy.deepcopy(self.aqs)
        document["api_endpoints"][1]["auth_mechanism"] = None
        with self.assertRaisesRegex(ValueError, "auth_mechanism"):
            self.validate(document)

    def test_verified_equivalent_policy_needs_all_prerequisites(self):
        document = copy.deepcopy(self.aqs)
        binding = document["product_api_bindings"][1]
        # Hypothetical policy only; this test does not assert an actual adapter.
        binding.update(integration_status="implemented", adapter_function="test_adapter",
                       secondary_kind="equivalent_backup", equivalence_status="verified",
                       evidence_reference="https://example.invalid/review", automatic_fallback=True)
        self.validate(document)
        binding["secondary_kind"] = "complementary"
        with self.assertRaisesRegex(ValueError, "automatic fallback"):
            self.validate(document)


if __name__ == "__main__":
    unittest.main()
