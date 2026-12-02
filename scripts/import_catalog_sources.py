"""Copy reviewed family YAML inputs; never copy derived global or RDS files."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

SCHEMA_ROOT = Path(__file__).resolve().parents[1]
DESTINATION = Path("catalog_sources/global_dataset_catalogs")


def git(root, *args):
    return (
        subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)
        .decode()
        .strip()
    )


def copy_sources(amadeus_root, schema_root=SCHEMA_ROOT):
    amadeus_root, schema_root = (
        Path(amadeus_root).resolve(),
        Path(schema_root).resolve(),
    )
    if (
        git(schema_root, "branch", "--show-current")
        != "validated_global_dataset_catalogs"
    ):
        raise ValueError(
            "Import requires the validated_global_dataset_catalogs branch; no checkout is performed"
        )
    registry = ast.parse(
        (amadeus_root / "validated_catalog_handles/validate_catalogs.py").read_text()
    )
    assignments = [
        node
        for node in registry.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "DATASETS" for t in node.targets)
    ]
    if len(assignments) != 1:
        raise ValueError("Expected one explicit DATASETS registry")
    families = ast.literal_eval(assignments[0].value)
    if not families or len(families) != len(set(families)):
        raise ValueError("Empty or duplicate dataset registry")
    source = amadeus_root / "global_dataset_catalogs"
    expected = {f"{name}.yaml" for name in families}
    found = {p.name for p in source.glob("*.yaml") if p.stem != "global_catalog"}
    if expected != found:
        raise ValueError(
            f"Source membership mismatch: missing={expected - found}, extra={found - expected}"
        )
    target = schema_root / DESTINATION
    if target.exists() and {p.name for p in target.iterdir()} - expected:
        raise ValueError(
            "Unexpected existing destination entries; refusing to remove files"
        )
    entries = []
    for filename in sorted(expected):
        original, copied = source / filename, target / filename
        if original.is_symlink() or not original.is_file():
            raise ValueError(f"Expected a regular source file: {original}")
        if copied.is_symlink() or (
            copied.exists() and copied.read_bytes() != original.read_bytes()
        ):
            raise ValueError(
                f"Destination differs; review explicitly instead of overwriting: {copied}"
            )
        raw = original.read_bytes()
        relative = original.relative_to(amadeus_root).as_posix()
        try:
            versioned = (
                subprocess.check_output(
                    ["git", "-C", str(amadeus_root), "show", f"HEAD:{relative}"],
                    stderr=subprocess.PIPE,
                )
                == raw
            )
        except subprocess.CalledProcessError:
            versioned = False
        entries.append(
            {
                "source_path": relative,
                "destination_path": (DESTINATION / filename).as_posix(),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "size_bytes": len(raw),
                "source_bytes_match_commit": versioned,
            }
        )
    receipt = {
        "source_repository": "NIEHS/amadeus",
        "source_commit": git(amadeus_root, "rev-parse", "HEAD"),
        "destination_repository": "NIEHS/amadeus_schema",
        "destination_branch": "validated_global_dataset_catalogs",
        "files_copied": len(entries),
        "files": entries,
        "excluded": {
            "global_catalog.yaml": "Derived from the family union at build time",
            "*.rds": "Regenerated and verified at build time; not authoring inputs",
            "*.json": "Generated artifacts and reports, not YAML inputs",
        },
    }
    manifest = schema_root / "catalog_sources/copy_manifest.json"
    if manifest.exists() and json.loads(manifest.read_text()) != receipt:
        raise ValueError(
            "An existing migration receipt differs; preserve it and perform a separately reviewed update"
        )
    target.mkdir(parents=True, exist_ok=True)
    for item in entries:
        dest = schema_root / item["destination_path"]
        shutil.copyfile(amadeus_root / item["source_path"], dest)
        if hashlib.sha256(dest.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Copy verification failed: {dest}")
    manifest.write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--amadeus-root", type=Path, required=True)
    args = parser.parse_args()
    result = copy_sources(args.amadeus_root)
    print(
        json.dumps(
            {
                "files_copied": result["files_copied"],
                "manifest": "catalog_sources/copy_manifest.json",
            }
        )
    )


if __name__ == "__main__":
    main()
