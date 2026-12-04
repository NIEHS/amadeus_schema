# Generate validated dataset and global catalogs

Both builds read 24 reviewed family YAML definitions and assemble a deduplicated
global catalog. The routine JSON build runs entirely in this repository. The
full publication build also uses an Amadeus toolchain checkout for RDS round-trip
validation and retained scientific-evidence checks.

| Checkout | What it supplies |
| --- | --- |
| `amadeus_schema` | Reviewed family YAML, LinkML schema, validators, build driver, and GitHub Actions workflow |
| `amadeus` | `dataset_spec_objects/catalog_workflow_2.py`, the dataset registry, R serializer, scientific helpers, and retained evidence |

Run the local commands from the **`amadeus_schema` directory**. Use the path to
your own checkout.

```bash
cd /absolute/path/to/amadeus_schema
```

## 1. Copied inputs and ownership

Edit the reviewed family YAML in this repository after scientific review. Each
build derives the global catalog from these files. When adding or removing a
family, update the reviewed inventory in
[`build_catalogs.py`](../scripts/build_catalogs.py) with the source change.

[`copy_manifest.json`](copy_manifest.json) records the original source/destination
paths, sizes, SHA-256 hashes, and source commit. In this historical receipt,
`source_bytes_match_commit: false` means the copied working-tree bytes differed
from that commit. Each new build hashes its current inputs independently.

Paths below are relative to the respective Amadeus and schema repository roots:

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

For migration history, see the
[original copy utility](https://github.com/NIEHS/amadeus_schema/blob/5c9d04a685a1216ee3ef26d075be85c802f753f5/scripts/import_catalog_sources.py)
and [copy receipt](copy_manifest.json).

## 2. Build catalog JSON locally

Reuse a Python 3.12 environment with the catalog dependency pins, or create a
dedicated environment in the schema checkout.

```bash
python3.12 -m venv .venv-catalog-build
py="./.venv-catalog-build/bin/python"
"$py" -m pip install -r catalog_sources/requirements.txt
```

```bash
"$py" -B scripts/build_catalogs.py --json-only --output-dir build/catalog-ci
```

The JSON build needs Python and the packages above. It writes all 24 family
JSON files and the global union under `global_dataset_catalogs/`. A second
copy of the global JSON remains at `validated_catalog_handles/global_catalog.json`.
The exact saved schema, `catalog_build_manifest.json`, and
`catalog_validation.json` are at the output root. The validation report includes
the schema repository commit, input hashes, and checks performed.

## 3. Run full publication validation locally

Use a complete Amadeus checkout containing
`dataset_spec_objects/catalog_workflow_2.py`, its scientific helpers, registry,
R serializer, and retained evidence. The driver compares the schema and Amadeus
catalog requirements and checks installed Python package versions. Make sure
`Rscript` is on your `PATH` and install the serializer packages if needed.

```bash
Rscript --vanilla -e \
  'install.packages(c("yaml", "jsonlite"), repos="https://cloud.r-project.org")'
```

The full build generates and round-trips RDS objects. Its receipts record the
resolved R and package versions.

### Generate all publication artifacts

`build-catalogs` is a **just recipe**, so invoke it with `just`:

```bash
just build-catalogs /absolute/path/to/amadeus \
  /absolute/path/to/catalog-python build/catalog-ci
```

| Argument | Meaning |
| --- | --- |
| `/absolute/path/to/amadeus` | Amadeus checkout root containing `dataset_spec_objects/`, `validated_catalog_handles/`, and the required evidence. |
| `/absolute/path/to/catalog-python` | Full path to a **Python executable** with the catalog dependencies, such as `/Users/tedlage/Desktop/amadeus/.venv-catalog/bin/python`. |
| `build/catalog-ci` | Fresh output directory. Relative paths resolve from your current directory. Absolute paths also work. |

For your current checkout:

```bash
just build-catalogs /Users/tedlage/Desktop/amadeus \
  /Users/tedlage/Desktop/amadeus/.venv-catalog/bin/python build/catalog-ci
```

The equivalent Python command runs the same full build.

```bash
../.venv-catalog/bin/python -B scripts/build_catalogs.py \
  --authoring-root .. \
  --output-dir build/catalog-ci
```

If you created the environment in section 2, use
`./.venv-catalog-build/bin/python`. The full driver builds every registered
dataset and the global union. Each invocation needs a fresh output directory.

### Choose a fresh output directory

The driver rejects an existing output directory. Choose a fresh path for each
run so you can keep earlier builds for comparison.

```bash
../.venv-catalog/bin/python -B scripts/build_catalogs.py \
  --authoring-root .. \
  --output-dir build/catalog-ci-run02
```

The Git ignore rule covers the default `build/catalog-ci/` path. Keep alternate
generated directories such as `build/catalog-ci-run02/` out of commits.

## 4. Outputs and verification

For the default output path, the full build writes the following files.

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

After the full build, find the validated AQS JSON at
`build/catalog-ci/global_dataset_catalogs/aqs.json`. Most files under
`validated_catalog_handles/` are reduced discovery summaries. Its
`global_catalog.json` contains another copy of the full union.

The current build checks **26 saved JSON catalogs**, **25 RDS objects**, and
**49 source or projection models**. It parses saved JSON and validates it
against the exact saved schema, checks formats, version equality, and schema
hashes, then verifies the global union, IDs, references, privacy, format
semantics, YAML/JSON/RDS parity, and retained scientific evidence. These
checks cover the catalog files and retained evidence. See
[TEST_REPORT.md](TEST_REPORT.md) for prior verification.

### Verify the validation receipt and saved schema

Run this from the schema directory. If you used another output path, update
`root` to point to that build.

```python
import hashlib
import json
from pathlib import Path

root = Path("build/catalog-ci")
manifest = json.loads((root / "catalog_build_manifest.json").read_text())
report = json.loads((root / "catalog_validation.json").read_text())
schema_hash = hashlib.sha256((root / manifest["schema_artifact"]).read_bytes()).hexdigest()

assert report["status"] == "PASS"
assert schema_hash == manifest["schema_sha256"] == report["schema_sha256"]
```

Both builds record input and output hashes. The full build records both
repository revisions and produces `metadata_gap_report.json`, which includes
CRS checks against retained provider evidence. If validation fails, inspect
`catalog_validation.json` and the full build's `build.log` when available.

## 5. Run in GitHub Actions

The [routine JSON workflow](../.github/workflows/build-catalogs.yaml) runs on
relevant pushes to `validated_global_dataset_catalogs` and relevant pull
requests. It checks out the schema repository, installs the Python dependencies,
runs the interface tests, and invokes the JSON driver. It needs no authoring
repository variables.

```yaml
- name: Generate and strictly validate catalog JSON
  run: >-
    python -B schema-source/scripts/build_catalogs.py --json-only
    --output-dir schema-source/build/catalog-ci
```

Find `validated-catalogs-<schema-commit>` under **Actions → selected run →
Artifacts**. For failures, open the failed step's console log and download the
validation report when available.

The [full publication workflow](../.github/workflows/build-catalogs-full.yaml)
is manually dispatched. Once it is available on the default branch, select the
schema revision to validate and supply `authoring_ref` or configure
`CATALOG_AUTHORING_REF` with a full 40-character SHA of a published Amadeus
commit containing the complete tools and retained evidence. The authoring
repository defaults to `NIEHS/amadeus`. Use `CATALOG_AUTHORING_REPOSITORY` only
when the toolchain is hosted elsewhere. Private repositories require checkout
access for the runner.

The publication workflow installs R, requires a clean toolchain checkout, and
runs the full driver with its reviewed intake, scientific evidence, and RDS
checks. Its successful artifact is `validated-catalogs-full-<schema-commit>`.

Both workflows use read-only repository permissions. The existing Amadeus
catalog-sync workflow publishes from the committed `build/catalog/` directory.

## 6. Troubleshooting

| Failure | What to check |
| --- | --- |
| Output already exists | Choose a fresh output directory. |
| Missing toolchain or evidence | Supply a complete Amadeus checkout with the reviewed evidence. For CI, confirm those files exist at the pinned commit. |
| Dependency mismatch | Use the Python 3.12 catalog dependencies. For the full build, check that the two repositories' requirements files agree. |
| Missing or invalid publication CI commit pin | Supply the full, published Amadeus commit SHA with `authoring_ref` or `CATALOG_AUTHORING_REF`. |
| Schema, parity, or scientific check fails | Check the failure receipt and build log for the named file or assertion. Correct the reviewed inputs and rerun in a fresh directory. |

## 7. Render the PowerPoint tutorial

From the schema repository, run the following with Quarto installed and
`presentation_assets/` beside `catalog_build_tutorial.qmd`.

```bash
quarto render catalog_sources/catalog_build_tutorial.qmd --to pptx
```

Rendering writes `catalog_build_tutorial.pptx` and displays the examples
without executing them.
