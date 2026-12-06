# CLAUDE.md

This file guides Claude Code and contributors working in this repository. [README.md](README.md) introduces the
catalogue, [CONTRIBUTING.md](CONTRIBUTING.md) covers the workflow and releases, and
[docs/authoring.md](docs/authoring.md) holds the rules every blueprint follows.

## What this repository is

The official Reeve blueprint catalogue: workflow templates with typed inputs, a manifest, and two Python tools that
generate and validate them. The Reeve platform ([reeve-iot/reeve](https://github.com/reeve-iot/reeve)) reads the
manifest and the blueprint files raw from `main`, and the [resource index](https://github.com/reeve-iot/reeve-index)
lists them, so merging to `main` publishes to every installation at its next sync.

## Build and test

There is nothing to compile and no dependency beyond the Python standard library.

```bash
python3 tools/generate.py
python3 tools/validate.py
git status
```

After the generator, `git status` must show nothing new. CI also validates every blueprint against the published
schema of Reeve 1.0.0; [CONTRIBUTING.md](CONTRIBUTING.md) shows the command.

## Rules to read before changing code

- `tools/generate.py` is the source of truth. Never edit `blueprints/*.json` or `reeve-blueprints.json` by hand: change
  the generator, run it and commit the generated files with it.
- Bump a blueprint's `version` whenever its content changes. A blueprint has to work on the oldest Reeve release the
  catalogue supports, because every installation reads the same `main`.
- Device control is a typed `SetProperty` whose `Target` is a literal object, and a gang of a switch or outlet is a
  `capability` input, never a hardcoded channel index. No script blocks. The details are in
  [docs/authoring.md](docs/authoring.md).
- `reeve-blueprints.json` stays at the repository root and `blueprints/<id>.json` where the manifest says, because the
  platform and the index read them by path.

## Engineering principles

Refuse rare cases instead of building mechanisms for them. The code does not have to survive every misuse: whoever
sets out to break an installation will manage it, and what matters is that the damage is noticed early and named in
plain words. Before adding a fallback, recovery path, retry, second check, compatibility shim or tolerant reader, ask
how often the case really occurs. If it is extremely rare, or only hand-crafted input reaches it, detect it, refuse it
with a clear error that says what the operator can do, and document the refusal. Stopping is a valid outcome; the
system does not have to recover from everything. When the choice is between a cheap detection with a refusal and heavy
machinery or a hopeful rescue, choose the refusal.

Source code carries no comments. Do not add any, including the explanatory comments a generated change tends to
carry: names, types and tests carry the meaning, and the documentation carries what code cannot show. The exceptions
are tool and compiler directives, documentation comments on the public API of published packages, and licence
headers of vendored files.

When review finds a serious defect, fix its cause and every other place that relies on the same assumption, not only
the line that showed it. When a plan disagrees with the code, the code wins.

Never claim a check passed without the output that shows it. If you could not run something, say so.

## Tests

The repository has no unit tests: the generator output compared with the committed files, the validator and the schema
check are the tests. Make a new rule a check in `tools/validate.py`, not a note in the documentation. A check proves
behaviour of the catalogue, never that a file contains a line.

## Documentation

Update the documentation a change affects in the same pull request, and add a `CHANGELOG.md` entry when you mark a
catalogue version. Describe the system as it is now, without history. Use no internal hostnames, private addresses,
home paths or credentials, in docs or anywhere else in a diff. Do not commit plans, task lists, notes or scratch files.

## Pull requests

Open a pull request against `main` when the branch is finished and the checks above pass, and push follow-up commits
rather than force-pushing during review. Leave the Claude Code session link out of pull request descriptions, comments
and reviews, and end a description written by Claude with:

`🤖 Generated with [Claude Code](https://claude.com/claude-code)`
