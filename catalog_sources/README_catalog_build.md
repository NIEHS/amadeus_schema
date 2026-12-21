# Build and validate catalogs

Run the commands from the `amadeus_schema` root. Both build modes read the
[reviewed family YAML](global_dataset_catalogs/) and assemble the global catalog.
Update the family inventory in [the build driver](../scripts/build_catalogs.py)
when adding or removing a family. The [copy manifest](copy_manifest.json)
records the initial migration.

## Set up Python and Just

```bash
python3.12 -m venv .venv-catalog-build
source .venv-catalog-build/bin/activate
python -m pip install rust-just==1.59.0 -r catalog_sources/requirements.txt
```

Use a fresh output directory for each build. The driver rejects an existing
path, so choose a new one when rerunning a command.

## Routine JSON build

This mode needs only the schema checkout. It generates the family and global
JSON and validates them against the saved schema and reviewed YAML.

```bash
just build-catalogs -routine python build/catalog-ci
```

## Full build

Use a clean Amadeus checkout at a recorded commit containing
`dataset_spec_objects/catalog_workflow_2.py`, the R serializer, and the retained
scientific evidence. Its catalog dependency pins must match this checkout.
Install R with `Rscript` on your `PATH`.

```bash
Rscript --vanilla -e 'install.packages(c("yaml", "jsonlite"), repos = "https://cloud.r-project.org")'
just build-catalogs -full /path/to/amadeus-toolchain python build/catalog-ci-full \
  --require-clean-toolchain
```

The full build also generates and round-trips RDS files and checks retained
scientific evidence. Use the same authoring commit when reproducing a build.

## Verify the results

Read `catalog_validation.json` and `catalog_build_manifest.json` in the output
directory. A successful run reports `PASS` and records matching SHA-256 hashes
for the saved `amadeus_schema.schema.json`. The full build also writes
`metadata_gap_report.json` and `build.log`. On failure, inspect the receipt and,
for a full build, the log if available.

Run the build interface tests with:

```bash
python -B -m unittest discover -s catalog_sources/tests -v
```

## GitHub Actions and published catalogs

- The [routine workflow](../.github/workflows/build-catalogs.yaml) builds and
  tests the schema checkout. It uploads `validated-catalogs-<schema-commit>`.
- The [full workflow](../.github/workflows/build-catalogs-full.yaml) runs
  manually. Supply a published 40-character Amadeus commit as `authoring_ref`
  or set `CATALOG_AUTHORING_REF`. The toolchain must be reachable from
  `CATALOG_AUTHORING_REPOSITORY`, which defaults to `NIEHS/amadeus`. The workflow
  uploads `validated-catalogs-full-<schema-commit>` on success.

Both workflows build into `build/catalog-ci/` on the runner. The committed
[publication snapshot](../build/catalog/) has its own schema and receipts.
Use the files and receipts from the same build when verifying parity or hashes.
