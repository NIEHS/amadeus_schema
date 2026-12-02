"""Generate and validate dataset and global catalogs from source YAML.

Read dataset YAML from this repository's catalog_sources/global_dataset_catalogs
directory and use its LinkML schema. Run the Amadeus generation tools and retained
scientific-evidence checks supplied through --authoring-root. Write catalog
YAML/JSON/RDS, discovery projections, the saved JSON Schema, manifests, validation
reports, and a build log to a fresh output directory.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args):
    return (
        subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)
        .decode()
        .strip()
    )


def pins(path):
    return {
        line.strip()
        for line in path.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


def check_output_path(output, schema_root, authoring_root):
    require(
        not output.exists(), "Output already exists; choose a fresh output directory"
    )
    for root in (schema_root, authoring_root):
        require(
            output != root and not root.is_relative_to(output),
            "Output cannot replace a checkout or its parent",
        )
    for name in ("catalog_sources", "src", "scripts", "tests", ".git", ".github"):
        require(
            not output.is_relative_to(schema_root / name),
            f"Output cannot be inside {name}",
        )
    for name in (
        "global_dataset_catalogs",
        "dataset_spec_objects",
        "R",
        "validated_catalog_handles",
        ".git",
    ):
        require(
            not output.is_relative_to(authoring_root / name),
            f"Output cannot be inside authoring inputs: {name}",
        )


def build(authoring_root, output, require_clean=False, schema_root=ROOT):
    schema_root, authoring_root, output = map(
        lambda p: Path(p).resolve(), (schema_root, authoring_root, output)
    )
    check_output_path(output, schema_root, authoring_root)
    output.mkdir(parents=True)
    report_path = output / "catalog_validation.json"
    try:
        require(
            sys.version_info[:2] == (3, 12),
            "Use Python 3.12 with catalog_sources/requirements.txt",
        )
        require(shutil.which("Rscript"), "Rscript with yaml and jsonlite is required")
        workflow = authoring_root / "dataset_spec_objects/catalog_workflow_2.py"
        source = schema_root / "catalog_sources/global_dataset_catalogs"
        required = [
            workflow,
            authoring_root / "dataset_spec_objects/catalog_requirements.txt",
            authoring_root / "validated_catalog_handles/validate_catalogs.py",
            schema_root / "catalog_sources/copy_manifest.json",
            schema_root / "src/amadeus_schema/schema/amadeus_schema.yaml",
        ]
        missing = [str(p) for p in required if not p.is_file()]
        require(
            not missing,
            "Incomplete authoring/schema checkout; publish the maintained tools and evidence first: "
            + ", ".join(missing),
        )
        require(
            source.is_dir() and any(source.glob("*.yaml")),
            "Missing copied dataset YAML inputs",
        )
        require(
            not (source / "global_catalog.yaml").exists(),
            "Global catalog must be derived, not supplied as an authoring input",
        )
        require(
            not any(source.glob("*.rds")),
            "RDS files are generated outputs, not source inputs",
        )
        configured_pins = pins(schema_root / "catalog_sources/requirements.txt")
        require(
            configured_pins
            == pins(authoring_root / "dataset_spec_objects/catalog_requirements.txt"),
            "Catalog dependency pins differ between the two repositories; review them together",
        )
        for pin in configured_pins:
            package, version = pin.split("==")
            require(
                importlib.metadata.version(package) == version,
                f"Install catalog_sources/requirements.txt; expected {pin}",
            )
        toolchain_commit = git(authoring_root, "rev-parse", "HEAD")
        toolchain_clean = not git(authoring_root, "status", "--porcelain")
        require(
            not require_clean or toolchain_clean,
            "CI requires a clean, pinned authoring checkout including all scientific evidence",
        )
        env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "AMADEUS_CATALOG_SOURCE_DIR": str(source),
            "AMADEUS_CATALOG_SCHEMA_ROOT": str(schema_root),
        }
        probe = (
            "import os; from pathlib import Path; import catalog_workflow_2 as w; "
            "assert w.SOURCES == Path(os.environ['AMADEUS_CATALOG_SOURCE_DIR']).resolve(), 'Toolchain lacks explicit source configuration'; "
            "assert w.SCHEMA_ROOT == Path(os.environ['AMADEUS_CATALOG_SCHEMA_ROOT']).resolve(), 'Toolchain lacks explicit schema configuration'"
        )
        with (output / "build.log").open("w") as log:
            subprocess.run(
                [sys.executable, "-B", "-c", probe],
                cwd=workflow.parent,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(workflow),
                    "generate",
                    "--output-dir",
                    str(output),
                    "--schema-artifact",
                    "amadeus_schema.schema.json",
                ],
                cwd=authoring_root,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        report = json.loads(report_path.read_text())
        manifest_path = output / "catalog_build_manifest.json"
        manifest = json.loads(manifest_path.read_text())
        require(
            report["status"] == "PASS", "Strict workflow did not produce a PASS receipt"
        )
        schema_hash = digest(output / "amadeus_schema.schema.json")
        require(
            schema_hash == manifest["schema_sha256"] == report["schema_sha256"],
            "Saved schema hash mismatch",
        )
        manifest["build_time_producer"] = {
            "schema_repository_commit": git(schema_root, "rev-parse", "HEAD"),
            "schema_repository_clean": not bool(
                git(schema_root, "status", "--porcelain")
            ),
            "authoring_repository_commit": toolchain_commit,
            "authoring_repository_clean": toolchain_clean,
            "source_directory": "catalog_sources/global_dataset_catalogs",
            "migration_receipt_sha256": digest(
                schema_root / "catalog_sources/copy_manifest.json"
            ),
            "build_driver_sha256": digest(Path(__file__)),
            "scope": "Strict saved-artifact, union, privacy, format, references, RDS and retained scientific-evidence checks; no live arrays or new runtime certification.",
        }
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
        )
        return {
            "status": "PASS",
            "output": str(output),
            "schema_sha256": schema_hash,
            "families": len(manifest["families"]),
            "saved_json_documents": report["strict_json_schema"]["documents_checked"],
        }
    except Exception as error:
        prior = json.loads(report_path.read_text()) if report_path.exists() else {}
        report_path.write_text(
            json.dumps(
                {
                    "status": "FAIL",
                    "error": str(error),
                    "workflow_diagnostic": prior,
                    "log": "build.log",
                },
                indent=2,
            )
            + "\n"
        )
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--authoring-root",
        type=Path,
        required=True,
        help="Explicit complete Amadeus tools/evidence checkout",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "build/catalog-ci",
        help="Fresh private build output",
    )
    parser.add_argument(
        "--require-clean-toolchain",
        action="store_true",
        help="Require all authoring files to be committed (CI)",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            build(args.authoring_root, args.output_dir, args.require_clean_toolchain)
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)
