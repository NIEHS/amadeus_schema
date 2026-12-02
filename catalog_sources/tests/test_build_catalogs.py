"""Source selection, overwrite protection, and build contract regressions."""

import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCHEMA_ROOT = Path(__file__).resolve().parents[2]


def module(name):
    spec = importlib.util.spec_from_file_location(
        name, SCHEMA_ROOT / "scripts" / f"{name}.py"
    )
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


builder = module("build_catalogs")
importer = module("import_catalog_sources")


class SourceImportTests(unittest.TestCase):
    def fixture(self, root):
        source, dest = root / "amadeus", root / "schema"
        (source / "global_dataset_catalogs").mkdir(parents=True)
        (source / "validated_catalog_handles").mkdir()
        (source / "validated_catalog_handles/validate_catalogs.py").write_text(
            "DATASETS = ('a', 'b')\n"
        )
        for name in ("a", "b", "global_catalog"):
            (source / f"global_dataset_catalogs/{name}.yaml").write_text(
                f"schema_version: '0.1.0'\nname: {name}\n"
            )
            (source / f"global_dataset_catalogs/{name}.rds").write_bytes(b"derived RDS")
            (source / f"global_dataset_catalogs/{name}.json").write_text("{}")
        dest.mkdir()
        return source, dest

    def test_import_copies_only_family_yaml_and_records_both_paths_and_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            source, dest = self.fixture(Path(folder))
            with patch.object(
                importer,
                "git",
                side_effect=lambda root, *args: (
                    "validated_global_dataset_catalogs"
                    if args[0] == "branch"
                    else "a" * 40
                ),
            ):
                receipt = importer.copy_sources(source, dest)
                self.assertEqual(importer.copy_sources(source, dest), receipt)
            copied = dest / importer.DESTINATION
            self.assertEqual({p.name for p in copied.iterdir()}, {"a.yaml", "b.yaml"})
            self.assertEqual(receipt["files_copied"], 2)
            for entry in receipt["files"]:
                original = source / entry["source_path"]
                target = dest / entry["destination_path"]
                self.assertEqual(original.read_bytes(), target.read_bytes())
                self.assertEqual(
                    hashlib.sha256(target.read_bytes()).hexdigest(), entry["sha256"]
                )

    def test_missing_registered_family_aborts_before_any_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            source, dest = self.fixture(Path(folder))
            (source / "global_dataset_catalogs/b.yaml").unlink()
            with patch.object(
                importer, "git", return_value="validated_global_dataset_catalogs"
            ):
                with self.assertRaisesRegex(ValueError, "membership mismatch"):
                    importer.copy_sources(source, dest)
            self.assertFalse((dest / "catalog_sources").exists())

    def test_conflicting_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            source, dest = self.fixture(Path(folder))
            target = dest / importer.DESTINATION
            target.mkdir(parents=True)
            protected = target / "a.yaml"
            protected.write_text("unrelated local edit")
            with patch.object(
                importer, "git", return_value="validated_global_dataset_catalogs"
            ):
                with self.assertRaisesRegex(ValueError, "instead of overwriting"):
                    importer.copy_sources(source, dest)
            self.assertEqual(protected.read_text(), "unrelated local edit")
            self.assertFalse((target / "b.yaml").exists())

    def test_import_refuses_wrong_branch_without_switching_it(self):
        with tempfile.TemporaryDirectory() as folder:
            source, dest = self.fixture(Path(folder))
            with patch.object(importer, "git", return_value="main"):
                with self.assertRaisesRegex(ValueError, "branch"):
                    importer.copy_sources(source, dest)
            self.assertFalse((dest / "catalog_sources").exists())


class BuildContractTests(unittest.TestCase):
    def test_migration_receipt_records_existing_sources_and_checksums(self):
        receipt = json.loads(
            (SCHEMA_ROOT / "catalog_sources/copy_manifest.json").read_text()
        )
        self.assertEqual(receipt["files_copied"], 24)
        paths = {row["destination_path"] for row in receipt["files"]}
        self.assertLessEqual(
            paths,
            {
                p.relative_to(SCHEMA_ROOT).as_posix()
                for p in (SCHEMA_ROOT / importer.DESTINATION).glob("*.yaml")
            },
        )
        # This receipt validates the initial migration. Future reviewed YAML edits
        # are hashed by the build manifest, not silently copied from Amadeus.
        for entry in receipt["files"]:
            self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")

    def test_existing_published_output_cannot_be_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            published = root / "schema/build/catalog"
            published.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "already exists"):
                builder.check_output_path(published, root / "schema", root / "amadeus")

    def test_fresh_output_cannot_be_inside_schema_or_authoring_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path in (
                root / "schema/catalog_sources/output",
                root / "schema/src/output",
                root / "amadeus/dataset_spec_objects/output",
            ):
                with self.subTest(path=path):
                    with self.assertRaises(ValueError):
                        builder.check_output_path(
                            path, root / "schema", root / "amadeus"
                        )

    def test_incomplete_toolchain_fails_and_records_a_failure_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out = root / "result"
            with patch.object(builder.shutil, "which", return_value="Rscript"):
                with self.assertRaisesRegex(
                    ValueError, "Incomplete authoring/schema checkout"
                ):
                    builder.build(
                        root / "missing-tools", out, schema_root=root / "schema"
                    )
            self.assertEqual(
                json.loads((out / "catalog_validation.json").read_text())["status"],
                "FAIL",
            )

    def test_ci_is_read_only_and_requires_a_pinned_clean_toolchain(self):
        import yaml

        workflow = yaml.load(
            (SCHEMA_ROOT / ".github/workflows/build-catalogs.yaml").read_text(),
            Loader=yaml.BaseLoader,
        )
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        steps = workflow["jobs"]["catalogs"]["steps"]
        command = next(
            s["run"]
            for s in steps
            if s.get("name", "").startswith("Generate and strictly")
        )
        self.assertIn("--require-clean-toolchain", command)
        self.assertIn("--authoring-root catalog-toolchain", command)
        pin = next(
            s["run"]
            for s in steps
            if s.get("name") == "Require an immutable toolchain revision"
        )
        self.assertIn("{40}", pin)
        self.assertFalse(any("git push" in s.get("run", "") for s in steps))


if __name__ == "__main__":
    unittest.main()
