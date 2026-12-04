"""Source selection, overwrite protection, and build contract regressions."""

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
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


class BuildContractTests(unittest.TestCase):
    def test_cli_preserves_full_build_arguments(self):
        root = Path("amadeus")
        output = Path("output")
        with (
            patch.object(builder, "build", return_value={"status": "PASS"}) as build,
            redirect_stdout(io.StringIO()),
        ):
            builder.main(
                [
                    "--authoring-root",
                    str(root),
                    "--output-dir",
                    str(output),
                    "--require-clean-toolchain",
                ]
            )
        build.assert_called_once_with(root, output, True)

    def test_json_mode_rejects_publication_arguments(self):
        for args in (["--authoring-root", "amadeus"], ["--require-clean-toolchain"]):
            with (
                self.subTest(args=args),
                redirect_stderr(io.StringIO()) as stderr,
                self.assertRaises(SystemExit) as error,
            ):
                builder.main(["--json-only", *args])
            self.assertEqual(error.exception.code, 2)
            self.assertIn("--authoring-root", stderr.getvalue())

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
                for p in (SCHEMA_ROOT / builder.SOURCE_DIR).glob("*.yaml")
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

    def test_json_ci_uses_one_checkout_on_pushes_and_pull_requests(self):
        import yaml

        workflow = yaml.load(
            (SCHEMA_ROOT / ".github/workflows/build-catalogs.yaml").read_text(),
            Loader=yaml.BaseLoader,
        )
        for event in ("push", "pull_request"):
            self.assertIn("catalog_sources/**", workflow["on"][event]["paths"])
            self.assertIn("scripts/catalog_json.py", workflow["on"][event]["paths"])
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        steps = workflow["jobs"]["catalogs"]["steps"]
        checkouts = [
            step
            for step in steps
            if step.get("uses", "").startswith("actions/checkout@")
        ]
        self.assertEqual(len(checkouts), 1)
        self.assertNotIn("repository", checkouts[0]["with"])
        self.assertFalse(any("setup-r@" in step.get("uses", "") for step in steps))
        commands = "\n".join(step.get("run", "") for step in steps)
        self.assertIn(
            "python -B schema-source/scripts/build_catalogs.py --json-only "
            "--output-dir schema-source/build/catalog-ci",
            commands,
        )
        self.assertNotIn("Rscript", commands)
        self.assertNotIn("AUTHORING_REF", str(workflow))
        self.assertNotIn("git push", commands)

    def test_publication_ci_is_manual_read_only_and_requires_a_clean_toolchain(self):
        import yaml

        workflow = yaml.load(
            (SCHEMA_ROOT / ".github/workflows/build-catalogs-full.yaml").read_text(),
            Loader=yaml.BaseLoader,
        )
        self.assertEqual(set(workflow["on"]), {"workflow_dispatch"})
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
