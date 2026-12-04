"""Regression tests for the self-contained catalog JSON build."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCHEMA_ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, "path", [str(SCHEMA_ROOT / "scripts"), *sys.path]):
    import build_catalogs as builder
    import catalog_json


class CatalogJsonTests(unittest.TestCase):
    def test_missing_reviewed_family_fails_and_writes_diagnostic(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / "output"
            source = root / builder.SOURCE_DIR
            source.mkdir(parents=True)
            for family in builder.FAMILIES:
                if family != "aqs":
                    (source / f"{family}.yaml").touch()
            with (
                patch.object(builder, "git", return_value="a" * 40),
                self.assertRaisesRegex(ValueError, r"missing: \['aqs'\]"),
            ):
                builder.build_json(output, schema_root=root)
            report = catalog_json.strict_json(output / "catalog_validation.json")
            self.assertEqual(report["status"], "FAIL")
            self.assertEqual(report["schema_repository_commit"], "a" * 40)
            self.assertFalse((output / "catalog_build_manifest.json").exists())

    def test_duplicate_yaml_mapping_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)
            (source / "aqs.yaml").write_text("schema_version: 1\nschema_version: 2\n")
            with self.assertRaisesRegex(ValueError, "Duplicate YAML key"):
                catalog_json.load_bundles(source, ["aqs"])

    def test_saved_json_with_valid_but_changed_content_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            schema = root / "schema.yaml"
            schema.write_text("slots: {}\n")
            schema_artifact = root / "schema.json"
            catalog_json.write_json(
                schema_artifact,
                {
                    "$schema": "https://json-schema.org/draft/2019-09/schema",
                    "version": "1.0.0",
                    "type": "object",
                },
            )
            document = {"schema_version": "1.0.0"}
            expected = {
                f"{directory}/global_catalog.json": document
                for directory in (
                    "global_dataset_catalogs",
                    "validated_catalog_handles",
                )
            }
            for name, model in expected.items():
                catalog_json.write_json(root / name, model)
            changed = root / "validated_catalog_handles/global_catalog.json"
            catalog_json.write_json(changed, {**document, "products": []})
            with self.assertRaisesRegex(ValueError, "differs from the reviewed YAML"):
                catalog_json.validate_saved_catalogs(
                    root,
                    schema_artifact=schema_artifact,
                    schema=schema,
                    families=(),
                    expected=expected,
                )
