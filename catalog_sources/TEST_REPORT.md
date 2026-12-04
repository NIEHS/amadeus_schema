# Catalog source migration and build verification

Verified locally on 2026-12-02 on `validated_global_dataset_catalogs`.
Hosted GitHub Actions was not triggered. No commit, push, or publication was made.

This report records the initial migration verification. The workflow has since
been consolidated into `catalog_workflow_2.py`; the current build interface and
deployment prerequisites are documented in [README_catalog_build.md](README_catalog_build.md).

## Results

| Verification | Result |
| --- | --- |
| Exact copied family YAML inventory | 24 files; every source/destination byte and SHA-256 matched |
| Copied RDS or global authoring YAML | None, as requested; these are generated |
| New source-import/build interface tests | 9 passed |
| Maintained generator, strict validator, privacy, format, MERRA-2 and new path tests | 54 tests and 93 subtests passed |
| Build through the local nested schema checkout | PASS |
| Build through a separate temporary schema checkout outside Amadeus | PASS after correcting an existing path-reporting assumption |
| Direct saved JSON validation per build | 26 catalogs; valid schema, strict parsing, formats and exact versions |
| Source/projection model validations | 49 |
| Regenerated RDS objects and round trips | 25 |
| Global union, identity/reference closure, privacy, formats and retained evidence | PASS |
| Schema artifact, manifest and report SHA-256 equality | PASS |
| Generated-file SHA-256 inventory | PASS |
| Standalone versus nested generated JSON/RDS bytes | Identical |
| Full family/global JSON versus existing published full catalogs | Identical |
| Tracked existing `build/catalog/` files | Unchanged |
| Ordinary schema/authoring build defaults | Preserved; new explicit configuration is opt-in |

The global union contains 29 sources, 353 Products, 56 grids, 4,797 canonical
variables, 5,239 bindings, 124 Assets and one privacy profile. No scientific
definitions, collection memberships or metadata-gap flags were changed.

The newly serialized schema artifact hash is:

```text
82115d1162600d0a712814ff6a4bfb7da20e97cfa7fa22a8deb71f77abce5d6b
```

That hash identifies this fresh artifact's exact bytes. The older committed
schema artifact retains its original serialization/hash; schema content and
version are unchanged. Each build validates against its own saved artifact.

## Reproduction

From the Amadeus root:

```sh
.venv-catalog/bin/python -B -m unittest discover \
  -s amadeus_schema/catalog_sources/tests -v

.venv-catalog/bin/python -B -m pytest -q \
  dataset_spec_objects/test_catalog_build_paths.py \
  dataset_spec_objects/test_catalog_workflow.py \
  dataset_spec_objects/test_catalog_workflow_2.py \
  dataset_spec_objects/test_merra2_temporal_review.py \
  dataset_spec_objects/test_privacy_catalogs.py \
  dataset_spec_objects/test_format_metadata.py

# Choose a fresh output path. The verified local build already occupies this one.
.venv-catalog/bin/python -B amadeus_schema/scripts/build_catalogs.py \
  --authoring-root . --output-dir amadeus_schema/build/catalog-ci
```

The local report and log are in `build/catalog-ci/` in the schema checkout.
They and other generated files are ignored by Git. The standalone verification
used a separate local schema clone with the new implementation copied into it;
it explicitly supplied the same Amadeus authoring checkout and ran the full
strict workflow. It did not infer a sibling checkout or disable scientific
checks. The first standalone attempt failed on a report path constrained to the
old parent checkout; the corrected implementation passed. A regression test
now checks both portable paths and preservation of unresolved coherence errors.

## Files introduced or changed

In `amadeus_schema`:

- `catalog_sources/global_dataset_catalogs/*.yaml`: the 24 exact copied inputs.
- `catalog_sources/copy_manifest.json`: full source/destination inventory.
- `catalog_sources/requirements.txt`: matching Python dependency pins.
- `catalog_sources/README_catalog_build.md` and this report: implementation, configuration,
  copy inventory, reproducibility steps and deployment boundaries.
- `catalog_sources/tests/test_build_catalogs.py`: nine interface regressions.
- [Original copy utility](https://github.com/NIEHS/amadeus_schema/blob/5c9d04a685a1216ee3ef26d075be85c802f753f5/scripts/import_catalog_sources.py): performed the controlled initial copy recorded in `copy_manifest.json`.
- `scripts/build_catalogs.py`: fresh-output producer with explicit toolchain.
- `.github/workflows/build-catalogs.yaml`: read-only CI build/artifact producer.
- `project.justfile`: separate `build-catalogs` target.
- `.gitignore`: private build output and local catalog environment exclusions.
- `README.md`: link to the build producer instructions.

In the Amadeus toolchain:

- `dataset_spec_objects/catalog_workflow.py`: optional explicit source/schema
  configuration, correct schema-validator selection, portable input names.
- `validated_catalog_handles/validate_catalogs.py`: matching schema selection
  and portable coherence-checker/schema report names.
- `dataset_spec_objects/test_catalog_build_paths.py`: three path regressions.

Pre-existing modified schema validation scripts were used without editing them.
All original source YAML and RDS files remain in place and unchanged.

## Deployment prerequisites and limits

The checked-out Amadeus commit is not a complete description of its untracked
catalog tools/evidence. Publish a complete reviewed toolchain and set
`CATALOG_AUTHORING_REF` to its immutable commit before activating hosted builds.
CI deliberately fails on a missing/old toolchain, mismatched dependencies,
scientific checks or an invalid pin, rather than using a fallback schema or
skipping evidence. See the [build README](README_catalog_build.md#5-activate-automatic-builds).

This work does not change Amadeus's existing catalog-sync consumer or its
committed-source contract, package/install hooks, runtime `inst/` snapshots,
provider adapters, or old published catalog files. Artifact-based downstream
consumption remains a separate deployment step. Live providers, hosted Actions,
package installation and separate global checkmate validation were not executed
as part of this migration test; no claims about those outcomes are made here.
