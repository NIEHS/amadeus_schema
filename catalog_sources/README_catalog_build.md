# Build validated catalogs from reviewed dataset YAML

This is the first producer-side migration step on
`amadeus_schema:validated_global_dataset_catalogs`. The **24 family YAML files**
in `global_dataset_catalogs/` are the inputs for this schema-repository build.
The global catalog, JSON catalogs, discovery projections, and RDS files are
generated. No source files were moved, removed, or edited by the copy operation.

The original Amadeus directory is named `global_dataset_catalogs/` (plural).
No `dataset_spec_objects/` directory or provider arrays are copied into this
repository. The existing scientific authoring tools and retained evidence remain
in an explicitly supplied, versioned Amadeus checkout.

## 1. Copied inputs and ownership

`copy_manifest.json` documents every copied file's source and destination paths,
size, SHA-256, source repository/commit, destination branch, and whether its
bytes actually matched the source commit. It is an **initial migration receipt**,
not a command to overwrite subsequent reviewed edits.

The initial import copied 24 YAML files, totaling 11,342,870 bytes. None of those
working-tree YAML files matched the corresponding source HEAD blob. Consequently,
the recorded source commit alone cannot reproduce this migration: the copied
bytes and their hashes are the evidence. Commit the reviewed copies in this
repository to make them available to clean CI checkouts.

Paths in the table are relative to their respective repository roots:

<!-- BEGIN COPY INVENTORY -->
| Source in Amadeus | Destination in amadeus_schema |
| --- | --- |
| `global_dataset_catalogs/aqs.yaml` | `catalog_sources/global_dataset_catalogs/aqs.yaml` |
| `global_dataset_catalogs/cropscape.yaml` | `catalog_sources/global_dataset_catalogs/cropscape.yaml` |
| `global_dataset_catalogs/drought.yaml` | `catalog_sources/global_dataset_catalogs/drought.yaml` |
| `global_dataset_catalogs/ecoregion.yaml` | `catalog_sources/global_dataset_catalogs/ecoregion.yaml` |
| `global_dataset_catalogs/edgar.yaml` | `catalog_sources/global_dataset_catalogs/edgar.yaml` |
| `global_dataset_catalogs/geos.yaml` | `catalog_sources/global_dataset_catalogs/geos.yaml` |
| `global_dataset_catalogs/gmted.yaml` | `catalog_sources/global_dataset_catalogs/gmted.yaml` |
| `global_dataset_catalogs/goes.yaml` | `catalog_sources/global_dataset_catalogs/goes.yaml` |
| `global_dataset_catalogs/gridmet.yaml` | `catalog_sources/global_dataset_catalogs/gridmet.yaml` |
| `global_dataset_catalogs/groads.yaml` | `catalog_sources/global_dataset_catalogs/groads.yaml` |
| `global_dataset_catalogs/hms.yaml` | `catalog_sources/global_dataset_catalogs/hms.yaml` |
| `global_dataset_catalogs/huc.yaml` | `catalog_sources/global_dataset_catalogs/huc.yaml` |
| `global_dataset_catalogs/improve.yaml` | `catalog_sources/global_dataset_catalogs/improve.yaml` |
| `global_dataset_catalogs/koppen_geiger.yaml` | `catalog_sources/global_dataset_catalogs/koppen_geiger.yaml` |
| `global_dataset_catalogs/merra2.yaml` | `catalog_sources/global_dataset_catalogs/merra2.yaml` |
| `global_dataset_catalogs/modis.yaml` | `catalog_sources/global_dataset_catalogs/modis.yaml` |
| `global_dataset_catalogs/narr.yaml` | `catalog_sources/global_dataset_catalogs/narr.yaml` |
| `global_dataset_catalogs/nei.yaml` | `catalog_sources/global_dataset_catalogs/nei.yaml` |
| `global_dataset_catalogs/nlcd.yaml` | `catalog_sources/global_dataset_catalogs/nlcd.yaml` |
| `global_dataset_catalogs/olm.yaml` | `catalog_sources/global_dataset_catalogs/olm.yaml` |
| `global_dataset_catalogs/population.yaml` | `catalog_sources/global_dataset_catalogs/population.yaml` |
| `global_dataset_catalogs/prism.yaml` | `catalog_sources/global_dataset_catalogs/prism.yaml` |
| `global_dataset_catalogs/terraclimate.yaml` | `catalog_sources/global_dataset_catalogs/terraclimate.yaml` |
| `global_dataset_catalogs/tri.yaml` | `catalog_sources/global_dataset_catalogs/tri.yaml` |
<!-- END COPY INVENTORY -->

Intentionally excluded:

- `global_catalog.yaml`: the global union must be derived from the family files.
- All `.rds`: regenerated from the validated catalogs, with round-trip checks.
- All `.json` and existing reports: generated publications are not authoring inputs.

For this producer, edit the copied YAML here after scientific review. Do not
hand-edit both these inputs and the older Amadeus copies. The existing Amadeus
authoring lifecycle still reads its original location until a separately reviewed
consumer/lifecycle migration selects these new inputs. No originals or existing
published snapshots are removed during this transition.

To repeat the **initial** copy, from an Amadeus checkout with the schema repository
below it:

```sh
.venv-catalog/bin/python -B amadeus_schema/scripts/import_catalog_sources.py \
  --amadeus-root .
```

The importer requires the destination branch, checks registry membership, verifies
each byte checksum, and refuses differing existing files or a changed migration
receipt. It never switches branches or deletes files. After subsequent authoring
edits, preserve this receipt and use a new reviewed migration record instead of
reimporting old Amadeus YAML over the new source of truth.

## 2. Required implementation and dependencies

| Location | Purpose |
| --- | --- |
| `catalog_sources/global_dataset_catalogs/<family>.yaml` | Reviewed family inputs copied above |
| `catalog_sources/copy_manifest.json` | Complete initial copy provenance |
| `catalog_sources/requirements.txt` | Tested Python 3.12 catalog dependency pins |
| `src/amadeus_schema/schema/` | Actual schema source and imported modules |
| `scripts/build_catalogs.py` | Explicit build entry point; fresh outputs only |
| `scripts/import_catalog_sources.py` | Controlled initial copy and inventory |
| `project.justfile`, recipe `build-catalogs` | Local build convenience command |
| `.github/workflows/build-catalogs.yaml` | Automatic CI generation and artifact upload |
| `catalog_sources/tests/test_build_catalogs.py` | Copy selection, overwrite, failure and CI contract tests |
| Amadeus `dataset_spec_objects/`, validation helpers and retained evidence | Existing scientific toolchain; required, not copied here |

Use the same catalog Python environment as the maintained workflow, rather than
assuming this repository's broader `uv` development environment has equivalent
generator versions. Python dependencies are directly pinned; R versions are
recorded in each report. The verified local environment has R 4.6.0, `yaml`
2.3.12 and `jsonlite` 2.0.0. Hosted CI selects R 4.6.0 and installs the two R
packages; it records their resolved versions rather than claiming a complete
cross-platform dependency lock.

```sh
# From the schema repository, create a separate build environment if needed.
python3.12 -m venv .venv-catalog-build
.venv-catalog-build/bin/python -m pip install -r catalog_sources/requirements.txt
Rscript --vanilla -e 'install.packages(c("yaml", "jsonlite"), repos="https://cloud.r-project.org")'
```

The Amadeus toolchain must include the standalone `catalog_workflow_2.py`, its scientific helpers,
dataset registry, R serializer, retained scientific receipts/resources, and their
dependencies. Two small compatibility changes in Amadeus make source ownership
explicit while preserving the old defaults:

- `dataset_spec_objects/catalog_workflow_2.py` accepts
  `AMADEUS_CATALOG_SOURCE_DIR` and `AMADEUS_CATALOG_SCHEMA_ROOT` through its build
  environment and identifies external inputs in the manifest.
- `validated_catalog_handles/validate_catalogs.py` uses that same configured
  schema root for coherence checks.

`catalog_workflow.py` has been consolidated into `catalog_workflow_2.py` and
removed. The driver executes and probes only `catalog_workflow_2`; its required
file list checks resources and does not execute a second workflow.

The build driver sets those variables only for its subprocesses. Old toolchains
that ignore them fail an explicit probe, rather than silently using their own
YAML or a different nested schema. The driver checks matching dependency pins;
it does not install packages or fetch provider data.

## 3. Build locally

From the **Amadeus root**, using the existing complete toolchain:

```sh
.venv-catalog/bin/python -B amadeus_schema/scripts/build_catalogs.py \
  --authoring-root . \
  --output-dir amadeus_schema/build/catalog-ci
```

Or from the **schema repository**, explicitly supply both the toolchain checkout
and a Python executable with the catalog dependencies:

```sh
just build-catalogs /absolute/path/to/amadeus \
  /absolute/path/to/catalog-python build/catalog-ci
```

The equivalent Python command is:

```sh
/absolute/path/to/catalog-python -B scripts/build_catalogs.py \
  --authoring-root /absolute/path/to/amadeus \
  --output-dir build/catalog-ci
```

The output directory must not exist. Use a fresh directory for another run; no
prior successful or failed build is silently discarded. The default
`build/catalog-ci/` is Git-ignored. Existing tracked `build/catalog/` publications
are never overwritten by these commands. No Git commit/push or `inst/` update
is performed.

Generation runs the maintained strict workflow unchanged in its scientific
checks: schema validity, direct saved-JSON validation with format checks,
catalog/schema version equality, schema SHA-256 receipts, exact global union,
reference/ID closure, privacy, format, YAML/JSON/RDS parity, reviewed intake and
retained-evidence checks. Unsupported metadata is not fabricated. A schema PASS
does not certify live API availability, native-array decoding or R scientific
operations. Separate generated checkmate tests are not silently substituted for
these checks or claimed to pass the entire global catalog.

## 4. Outputs and verification

```text
build/catalog-ci/
  global_dataset_catalogs/
    <family>.yaml / <family>.json / <family>.rds
    global_catalog.yaml / global_catalog.json / global_catalog.rds
  validated_catalog_handles/
    <family>.yaml
    global_catalog.yaml / global_catalog.json
  amadeus_schema.schema.json
  catalog_build_manifest.json
  catalog_validation.json
  metadata_gap_report.json
  build.log
```

The current fresh build produces **26 catalog JSON documents**, 25 RDS objects,
and 49 source/projection model validations. It does not preseed the older optional
GOES handle JSON; the full GOES catalog remains present. The old published tree
can therefore have 27 JSON catalogs without different scientific coverage.

The schema is generated once, saved, checked, and used directly. Both canonical
receipts record its exact SHA-256. `build_time_producer` in the manifest adds the
two checkout commits, clean/dirty status, driver hash and copy-receipt hash.
Input hashes cover the actual consumed files. An uncommitted local toolchain is
explicitly reported as such; its commit does not purport to identify those edits.
External source/schema manifest paths use logical `catalog-inputs/` and
`schema-repository/` prefixes when outside the toolchain checkout.

```sh
python -B -m unittest discover -s catalog_sources/tests -v

python - <<'PY'
import hashlib, json
from pathlib import Path
root = Path('build/catalog-ci')
manifest = json.loads((root / 'catalog_build_manifest.json').read_text())
report = json.loads((root / 'catalog_validation.json').read_text())
schema = root / manifest['schema_artifact']
actual = hashlib.sha256(schema.read_bytes()).hexdigest()
assert actual == manifest['schema_sha256'] == report['schema_sha256']
assert report['status'] == 'PASS'
for path, expected in manifest['generated_sha256'].items():
    assert hashlib.sha256((root / path).read_bytes()).hexdigest() == expected
print(report['strict_json_schema']['documents_checked'], 'JSON catalogs verified')
PY
```

On failure, the process exits nonzero and records `FAIL` in
`catalog_validation.json`; inspect `build.log` for the underlying scientific or
dependency diagnostic. A failed run is not uploaded as a successful artifact.

## 5. Activate automatic builds

1. Review and publish the required Amadeus toolchain changes and scientific
   resources in a complete commit. Several are currently untracked locally;
   the existing Amadeus HEAD alone is **not** a complete reproducible toolchain.
   Do not set a moving `main` ref or substitute a checkout missing evidence.
2. In `amadeus_schema` repository settings, create Actions variable
   `CATALOG_AUTHORING_REF` with that full 40-character Amadeus commit SHA.
   `CATALOG_AUTHORING_REPOSITORY` defaults to `NIEHS/amadeus`; configure it only
   if using another reviewed repository. The supplied workflow assumes a public
   toolchain repository; private sources need an explicitly scoped read credential.
3. Review and publish the schema inputs, driver, tests, dependency file, recipe,
   ignore rule and new workflow on `validated_global_dataset_catalogs`.
   A manual run can override `authoring_ref` with another full commit SHA.
4. YAML/schema/build-helper changes trigger generation in GitHub Actions.
   CI installs dependencies, requires a clean pinned toolchain, executes the
   interface tests, and runs the same local build command. No provider refresh
   is performed. Update the pin through review when the toolchain changes.
5. Download `validated-catalogs-<schema-commit>` from the successful workflow
   run. Retain the run ID/artifact digest with the manifest when distributing it.
   The workflow has `contents: read` and never commits or pushes generated files.

This step deliberately leaves the existing notifier and Amadeus
`catalog-sync.yaml` untouched: they still consume **committed** `build/catalog/`
files, not CI artifacts. Migrating that consumer to an immutable, validated build
artifact is the next deployment step. Do not stop publishing the old bundle or
remove its tracked files until that consumer migration is tested and approved.

The ordinary LinkML `just check`, `gen-all`, and package installation behavior
are unchanged. Catalog production is an explicit CI/local build target, not an
installation hook that downloads dependencies for package users.

See [TEST_REPORT.md](TEST_REPORT.md) for executed local and standalone-build
verification, counts, file changes, and the remaining hosted deployment steps.
