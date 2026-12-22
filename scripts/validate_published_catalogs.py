"""Validate the exact JSON snapshot that Amadeus copies from this commit."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_catalogs import FAMILIES, ROOT, SCHEMA
from catalog_json import (
    artifact_validator,
    catalog_slots,
    require,
    strict_json,
    validate_document,
)


CATALOG_DIR = "build/catalog/"
SCHEMA_FILE = "amadeus_schema.schema.json"
REPORTS = {
    "catalog_build_manifest.json",
    "catalog_validation.json",
    "metadata_gap_report.json",
}
REQUIRED_FILES = {
    SCHEMA_FILE,
    "global_dataset_catalogs/global_catalog.json",
    "validated_catalog_handles/global_catalog.json",
    *(f"global_dataset_catalogs/{family}.json" for family in FAMILIES),
}


def read_git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def validate_snapshot(destination, commit):
    entries = read_git("ls-tree", "-rz", commit, "--", CATALOG_DIR)
    paths = []
    # Match the receiver's selection, including mixed-case JSON extensions.
    for entry in entries.split(b"\0")[:-1]:
        metadata, name = entry.split(b"\t", 1)
        relative = os.fsdecode(name).removeprefix(CATALOG_DIR)
        if relative in REPORTS or not relative.lower().endswith(".json"):
            continue
        mode, kind, blob = metadata.decode("ascii").split()
        require(
            kind == "blob" and mode in {"100644", "100755"},
            f"Expected a regular catalog file at {relative}",
        )
        path = destination / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(read_git("cat-file", "blob", blob))
        paths.append(relative)

    missing = REQUIRED_FILES.difference(paths)
    require(not missing, "Missing published JSON: " + ", ".join(sorted(missing)))
    validator = artifact_validator(destination / SCHEMA_FILE)
    slots = catalog_slots(ROOT / SCHEMA)
    for relative in paths:
        if relative != SCHEMA_FILE:
            document = strict_json(destination / relative)
            validate_document(document, relative, validator, slots)
    return len(paths) - 1


def main():
    commit = read_git("rev-parse", "HEAD").decode("ascii").strip()
    with TemporaryDirectory(prefix="published-catalogs-") as staging:
        count = validate_snapshot(Path(staging), commit)
    print(f"Validated committed schema and {count} catalog JSON files at {commit}.")


if __name__ == "__main__":
    main()
