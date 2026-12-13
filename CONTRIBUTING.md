# Contributing

## Requirements

Python 3.9 or later. The tools in `tools/` use only the standard library.

## Checking the catalogue

```bash
python3 tools/generate.py   # rewrite the blueprint files and the manifest
python3 tools/validate.py   # check them
git status                  # nothing changed: the committed files match the generator
```

`validate.py` prints `OK: <n> blueprint(s) validated` or the first problem it finds.
[docs/authoring.md](docs/authoring.md) describes the rules it checks and explains the common messages.

CI runs the same checks and also validates every file in `blueprints/` against the
[blueprint schema](https://github.com/reeve-iot/reeve/blob/v1.0.0/schemas/blueprints.schema.json) of Reeve
1.0.0. To run that check locally (`check-jsonschema` needs Python 3.11 or later):

```bash
pip install -r .github/ci-requirements.txt
check-jsonschema --schemafile https://raw.githubusercontent.com/reeve-iot/reeve/v1.0.0/schemas/blueprints.schema.json blueprints/*.json
```

## Adding or changing a blueprint

Never edit `blueprints/*.json` or `reeve-blueprints.json` by hand. Each blueprint file stores its workflow
graph as an escaped JSON string, and the manifest stores the sha256 of each file's exact bytes. The generator
writes both.

1. Edit the `BLUEPRINTS` list in `tools/generate.py`. A new blueprint is a new entry with its id, name,
   version, description, tags, typed `inputs` and workflow graph. Follow the rules in
   [docs/authoring.md](docs/authoring.md).
2. If the blueprint sets a capability key that `tools/capability_kinds.py` does not list yet, add it to
   `KEY_TERMS` with the type the key holds in Reeve.
3. Bump the blueprint's `version` (see below).
4. Run `python3 tools/generate.py` and `python3 tools/validate.py`.
5. Commit the generator change together with the regenerated files.

## Versions

Each blueprint has its own `version`. Reeve offers an update to everyone who installed a blueprint as soon as
the version in the manifest differs from the installed one, so change it whenever the blueprint's content
changes.

Every Reeve installation reads the same `main` branch, and Reeve shows `minPlatformVersion` in the blueprint's
details without enforcing it. A blueprint here therefore has to work on Reeve 1.0.0. An input selector that an
older Reeve does not know makes that Reeve reject the whole catalogue at its next sync, and an unknown block
makes the install fail. CI checks the files against the Reeve 1.0.0 schema for that reason.

## Pull requests

Open a pull request against `main`. CI must pass before it is merged.

CodeRabbit reviews a pull request once, when it is opened against `main`. Later pushes are not reviewed
automatically: comment `@coderabbitai review` to review the commits since the last review, or
`@coderabbitai full review` to review the whole change again. Renovate's pull requests are skipped. Its settings live
in `.coderabbit.yaml`.

## Releasing

Reeve reads the catalogue from `main`, so merging to `main` publishes the change, and installations pick it up
at their next sync. To mark a version of the whole catalogue, add a `## X.Y.Z - YYYY-MM-DD` section for it to
`CHANGELOG.md`, merge, and push the tag `vX.Y.Z`. The Release workflow (`.github/workflows/release.yml`) runs
the CI checks and then creates the GitHub Release for the tag with that version's `CHANGELOG.md` section as
its notes.
