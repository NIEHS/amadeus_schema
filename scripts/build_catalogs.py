"""Generate and validate dataset and global catalogs from source YAML.

Read reviewed family YAML and the LinkML schema from this checkout. Use
--json-only for a standalone JSON build or --authoring-root for the full
Amadeus publication build, including RDS and retained scientific evidence.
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

# Update this inventory as part of the scientific review of family additions
# and removals. Disk discovery alone would accept a missing reviewed family.
FAMILIES = (
    "aqs",
    "cropscape",
    "drought",
    "ecoregion",
    "edgar",
    "geos",
    "gmted",
    "goes",
    "gridmet",
    "groads",
    "hms",
    "huc",
    "improve",
    "koppen_geiger",
    "merra2",
    "modis",
    "narr",
    "nei",
    "nlcd",
    "olm",
    "population",
    "prism",
    "terraclimate",
    "tri",
)
SOURCE_DIR = Path("catalog_sources/global_dataset_catalogs")
SCHEMA = Path("src/amadeus_schema/schema/amadeus_schema.yaml")
JSON_SCOPE = {
    "mode": "catalog_json",
    "checks": [
        "strict_saved_json",
        "json_schema_and_version",
        "reviewed_family_inventory",
        "yaml_json_and_global_union_parity",
        "unique_ids_and_closed_references",
        "public_catalog_privacy_and_formats",
    ],
    "rds_round_trip": False,
    "retained_scientific_evidence": False,
}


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


def check_output_path(output, schema_root, authoring_root=None):
    require(
        not output.exists(), "Output already exists; choose a fresh output directory"
    )
    roots = (schema_root,) if authoring_root is None else (schema_root, authoring_root)
    for root in roots:
        require(
            output != root and not root.is_relative_to(output),
            "Output cannot replace a checkout or its parent",
        )
    for name in ("catalog_sources", "src", "scripts", "tests", ".git", ".github"):
        require(
            not output.is_relative_to(schema_root / name),
            f"Output cannot be inside {name}",
        )
    if authoring_root is None:
        return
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
        source = schema_root / SOURCE_DIR
        required = [
            workflow,
            authoring_root / "dataset_spec_objects/catalog_requirements.txt",
            authoring_root / "validated_catalog_handles/validate_catalogs.py",
            schema_root / "catalog_sources/copy_manifest.json",
            schema_root / SCHEMA,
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


def build_json(output, schema_root=ROOT):
    import catalog_json
    from linkml.generators.jsonschemagen import JsonSchemaGenerator

    schema_root = Path(schema_root).resolve()
    output = Path(output).resolve()
    check_output_path(output, schema_root)
    output.mkdir(parents=True)
    report_path = output / "catalog_validation.json"
    report = {"validation_scope": JSON_SCOPE}
    try:
        report["schema_repository_commit"] = git(schema_root, "rev-parse", "HEAD")
        source = schema_root / SOURCE_DIR
        require(
            not (source / "global_catalog.yaml").exists(),
            "Global catalog must be derived from family YAML",
        )
        bundles = catalog_json.load_bundles(source, FAMILIES)
        united = catalog_json.assemble(bundles)
        schema_path = schema_root / SCHEMA
        inputs = [
            *(source / f"{family}.yaml" for family in FAMILIES),
            *schema_path.parent.glob("*.yaml"),
            schema_root / "catalog_sources/requirements.txt",
            schema_root / "scripts/build_catalogs.py",
            schema_root / "scripts/catalog_json.py",
            schema_root / "scripts/validate_formats.py",
            schema_root / "scripts/validate_privacy.py",
            schema_root / "scripts/validate_api_access.py",
        ]
        report["input_sha256"] = {
            path.relative_to(schema_root).as_posix(): digest(path)
            for path in sorted(inputs)
        }
        schema_artifact = output / "amadeus_schema.schema.json"
        schema = json.loads(JsonSchemaGenerator(str(schema_path)).serialize())
        catalog_json.write_json(schema_artifact, schema)
        report.update(catalog_json.schema_identity(output, schema_artifact))
        documents = {
            f"global_dataset_catalogs/{family}.json": bundle
            for family, bundle in bundles.items()
        }
        documents["global_dataset_catalogs/global_catalog.json"] = united
        documents["validated_catalog_handles/global_catalog.json"] = united
        for name, document in documents.items():
            catalog_json.write_json(output / name, document)
        report["strict_json_schema"] = catalog_json.validate_saved_catalogs(
            output,
            schema_artifact=schema_artifact,
            schema=schema_path,
            families=FAMILIES,
            expected=documents,
        )
        report.update(
            status="PASS",
            families=list(bundles),
            global_counts={
                collection: len(united.get(collection, []))
                for collection in catalog_json.COLLECTIONS
            },
        )
        catalog_json.write_json(
            output / "catalog_build_manifest.json",
            {
                **report,
                "generated_sha256": {
                    name: digest(output / name) for name in sorted(documents)
                },
            },
        )
        catalog_json.write_json(report_path, report)
    except Exception as error:
        catalog_json.write_json(
            report_path, {**report, "status": "FAIL", "error": str(error)}
        )
        raise
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--json-only",
        action="store_true",
        help="Build and validate catalog JSON from this schema checkout",
    )
    mode.add_argument(
        "--authoring-root",
        type=Path,
        help="Run full publication validation with the Amadeus tools and evidence checkout",
    )
    parser.add_argument("--output-dir", type=Path, help="Fresh private build output")
    parser.add_argument(
        "--require-clean-toolchain",
        action="store_true",
        help="Require all authoring files to be committed (CI)",
    )
    args = parser.parse_args(argv)
    if args.json_only:
        if args.require_clean_toolchain:
            parser.error("--require-clean-toolchain requires --authoring-root")
        report = build_json(args.output_dir or Path("build/catalog-ci"))
        print(
            f"{report['status']}: {len(report['families'])} families, "
            f"{report['strict_json_schema']['documents_checked']} saved catalog JSON documents"
        )
        return

    output = args.output_dir or ROOT / "build/catalog-ci"
    print(json.dumps(build(args.authoring_root, output, args.require_clean_toolchain)))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)
