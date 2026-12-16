"""Read, assemble, and validate catalog JSON using the schema checkout."""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path

import yaml
from jsonschema import Draft201909Validator, FormatChecker
from validate_formats import check_catalog_formats
from validate_privacy import check_public_catalog
from validate_api_access import check_api_access

COLLECTIONS = (
    "data_sources",
    "products",
    "grid_definitions",
    "canonical_variables",
    "product_variables",
    "assets",
    "privacy_profiles",
    "api_endpoints",
    "product_api_bindings",
)
HANDLE_FIELDS = (
    "schema_version",
    "data_sources",
    "products",
    "grid_definitions",
    "privacy_profiles",
    "api_endpoints",
    "product_api_bindings",
)
CLASS_COLLECTION = dict(
    zip(
        (
            "DataSource",
            "Product",
            "GridDefinition",
            "CanonicalVariable",
            "ProductVariable",
            "Asset",
            "PrivacyProfile",
            "APIEndpoint",
            "ProductAPIBinding",
        ),
        COLLECTIONS,
    )
)


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate YAML mapping keys instead of silently discarding data."""


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise ValueError(f"Duplicate YAML key: {key!r}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def load(path):
    return yaml.load(Path(path).read_text(), Loader=UniqueLoader)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_bundles(folder, families):
    paths = {
        p.stem: p for p in Path(folder).glob("*.yaml") if p.stem != "global_catalog"
    }
    expected = set(families)
    missing = sorted(expected - paths.keys())
    unexpected = sorted(paths.keys() - expected)
    require(
        not missing and not unexpected,
        "Dataset YAML filenames differ from the DATASETS registry "
        f"(missing: {missing}, unexpected: {unexpected})",
    )
    return {name: load(paths[name]) for name in sorted(paths)}


def assemble(bundles):
    versions = {b.get("schema_version") for b in bundles.values()}
    require(
        len(versions) == 1 and None not in versions,
        "Missing/conflicting schema_version",
    )
    united = {"schema_version": versions.pop()}
    for collection in COLLECTIONS:
        if collection in ("privacy_profiles", "api_endpoints", "product_api_bindings") and not any(
            collection in b for b in bundles.values()
        ):
            continue  # Legacy catalogs retain their original parsed shape.
        records = {}
        for family in sorted(bundles):
            seen = set()
            for record in bundles[family].get(collection) or []:
                identity = record["id"]
                require(
                    identity not in seen,
                    f"Duplicate {collection} ID within {family}: {identity}",
                )
                seen.add(identity)
                require(
                    identity not in records or records[identity] == record,
                    f"Conflicting shared definition: {identity}",
                )
                records[identity] = copy.deepcopy(record)
        united[collection] = list(records.values())
    return united


def handle(bundle):
    return {k: v for k, v in bundle.items() if k in HANDLE_FIELDS}


def check_references(bundle, slots):
    check_public_catalog(bundle)
    check_catalog_formats(bundle)
    check_api_access(bundle)
    indexed = {c: {r["id"]: r for r in bundle.get(c) or []} for c in COLLECTIONS}
    all_ids = [r["id"] for c in COLLECTIONS for r in bundle.get(c) or []]
    require(
        len(all_ids) == len(set(all_ids)),
        "Duplicate ID within/across catalog collections",
    )
    for collection in COLLECTIONS:
        for record in bundle.get(collection) or []:
            for field, value in record.items():
                if value is None:
                    continue
                target = CLASS_COLLECTION.get(slots.get(field, {}).get("range"))
                if target:
                    for ref in value if isinstance(value, list) else [value]:
                        require(
                            ref in indexed[target],
                            f"Unresolved {record['id']}: {field} -> {ref}",
                        )
    for asset in bundle.get("assets", []):
        for identity in asset.get("variables_present", []):
            require(
                indexed["product_variables"][identity]["product"] == asset["product"],
                f"Asset contains a binding from another Product: {asset['id']}",
            )


def strict_json(path):
    """Read UTF-8 JSON, rejecting duplicate keys and non-finite numbers."""

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, f"Duplicate JSON key: {key!r}")
            result[key] = value
        return result

    def number(value):
        parsed = float(value)
        require(math.isfinite(parsed), f"Non-finite JSON number: {value}")
        return parsed

    def constant(value):
        raise ValueError(f"Non-finite JSON constant: {value}")

    try:
        return json.loads(
            Path(path).read_text(encoding="utf-8"),
            object_pairs_hook=pairs,
            parse_constant=constant,
            parse_float=number,
        )
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def artifact_validator(schema_artifact):
    """Validate and load exactly the supplied schema file; never regenerate it."""
    from referencing import Registry

    schema = strict_json(schema_artifact)
    Draft201909Validator.check_schema(schema)
    require(isinstance(schema, dict), "Schema artifact must be an object")
    require(
        schema.get("$schema") == Draft201909Validator.META_SCHEMA["$id"],
        "Schema artifact must declare JSON Schema draft 2019-09",
    )
    require(
        isinstance(schema.get("version"), str) and bool(schema["version"]),
        "Schema artifact must declare a nonempty string version",
    )
    return Draft201909Validator(
        schema,
        format_checker=FormatChecker(),
        registry=Registry(),
    )


def catalog_slots(schema):
    slots = {}
    for path in schema.parent.glob("*.yaml"):
        slots.update(load(path).get("slots", {}))
    return slots


def validate_document(document, name, validator, slots, *, check_version=True):
    require(isinstance(document, dict), f"{name}: catalog must be a JSON object")
    require(
        not set(document) - {"schema_version", *COLLECTIONS},
        f"{name}: public catalogs cannot contain non-catalog collections",
    )
    if check_version:
        require(
            document.get("schema_version") == validator.schema["version"],
            f"{name}: catalog/schema version mismatch",
        )
    errors = list(validator.iter_errors(document))
    require(
        not errors,
        f"{name}: " + "; ".join(f"{list(e.path)}: {e.message}" for e in errors[:5]),
    )
    check_references(document, slots)


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def schema_identity(base, schema_artifact):
    path = Path(schema_artifact).resolve()
    base = Path(base).resolve()
    return {
        "schema_artifact": str(path.relative_to(base))
        if path.is_relative_to(base)
        else str(path),
        "schema_sha256": sha256(path),
    }


def save_generated_schema(path, schema):
    """Keep artifact bytes when the newly generated schema is identical.

    Compare JSON encodings, not Python equality: schema constants true and 1
    are different contracts. Validation still reloads the saved artifact.
    """
    path = Path(path)
    if path.exists() and json.dumps(strict_json(path), sort_keys=True) == json.dumps(
        schema, sort_keys=True
    ):
        return
    write_json(path, schema)


def validate_saved_catalogs(base, *, schema_artifact, schema, families, expected=None):
    """Strictly parse and directly validate every JSON in both catalog folders."""
    base = Path(base)
    validator = artifact_validator(schema_artifact)
    slots = catalog_slots(schema)
    paths = []
    for dirname in ("global_dataset_catalogs", "validated_catalog_handles"):
        folder = base / dirname
        require(folder.is_dir(), f"Missing catalog directory: {folder}")
        # Reports in legacy trees are metadata, not catalog documents.
        paths.extend(
            sorted(
                p
                for p in folder.rglob("*.json")
                if p.name not in {"validation_report.json", "catalog_validation.json"}
            )
        )
        required = {"global_catalog"}
        if dirname == "global_dataset_catalogs":
            required.update(families)
        require(
            required <= {p.stem for p in folder.glob("*.json")},
            f"Missing saved catalog JSON in {folder}",
        )
    files = [path.relative_to(base).as_posix() for path in paths]
    if expected is not None:
        require(set(files) == set(expected), "Unexpected saved catalog JSON inventory")
    for path, name in zip(paths, files):
        document = strict_json(path)
        validate_document(document, path, validator, slots)
        if expected is not None:
            require(
                json.dumps(document, sort_keys=True)
                == json.dumps(expected[name], sort_keys=True),
                f"{path}: saved JSON differs from the reviewed YAML or its global union",
            )
    return {
        "documents_checked": len(files),
        "files": files,
        "schema_valid": True,
        "versions_match": True,
        "strict_parsing": True,
        "format_validation": True,
    }
