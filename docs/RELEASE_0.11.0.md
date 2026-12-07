# DProvenanceKit Python 0.11.0 release checklist

Status: **published on PyPI on 2026-11-25; independent installed-wheel qualification not established by this record.**

Publication evidence verified on 2026-12-05 UTC and refreshed on 2026-12-06 UTC:

- [PyPI 0.11.0](https://pypi.org/project/dprovenancekit/0.11.0/) lists both artifacts with Trusted Publishing provenance.
- The [Python GitHub Release](https://github.com/Therealdk8890/DProvenanceKitPython/releases/tag/v0.11.0) was published on 2026-11-25. Tag `v0.11.0` resolves to `1b573bf684876cdf1416226d654d55d9dda91b1d`, the source commit recorded in PyPI's file attestations.
- [Publish to PyPI, attempt 1](https://github.com/Therealdk8890/DProvenanceKitPython/actions/runs/45554722337/attempts/1) succeeded on that commit and is linked from PyPI provenance.
- Wheel SHA-256: `06e51796050a228c584a16e82ad38a3ccab5e6cb8d54b2c384e61b096e888ea1`.
- Source distribution SHA-256: `b9cc3449e8f5f7dfad5e1bfeb4f72df86c12c56269decf1f19268f7e58d4855f`.
- The [Swift GitHub Release](https://github.com/Therealdk8890/DProvenanceKit/releases/tag/0.11.0) was published on 2026-11-22. Its tag `0.11.0` resolves to `e29670e16ec60eb9fdb5e9aa016bcbd92379f5f6`; this checks publication, not a fresh install.
- The uploaded PyPI 0.11.0 long description still says that 0.11.0 is unpublished and directs readers to install from `main`. That historical description contradicts the release files; this documentation change does not update it.

Artifact provenance establishes publishing identity, not code safety or runtime correctness.

## Why 0.11.0 and not 0.10.1

The changes since `v0.10.0` add public API (`dprovenancekit.exporters`), new CLI options
(`dpk init --from-otel` / `--from-langsmith`, `dpk ingest --format langsmith`,
`dpk gate --otlp-out`) and new optional extras (`[otel]`, `[langsmith]`, `[langfuse]`,
`[phoenix]`, `[datadog]`). The [changelog](../CHANGELOG.md) follows Keep a Changelog and
aims to follow Semantic Versioning, where added functionality is a minor bump. A patch
number would advertise a fixes-only release. Existing APIs, Trace Specification v1,
DPK-BINARY-V1 and gate defaults are unchanged.

## Release scope

| Area | Change |
|---|---|
| Trace bootstrap | `dpk init --from-otel FILE...` / `--from-langsmith FILE...` pin a golden baseline from existing traces; `dpk ingest --format langsmith` |
| Verdict export | `dprovenancekit.exporters`: OTel span/event, stdlib OTLP JSON, LangSmith feedback, Langfuse scores, Phoenix annotations, Datadog evaluations |
| CLI | `dpk gate --otlp-out FILE`; `dpk gate --json` adds `golden_run_id`, `candidate_run_id`, `profile` |
| Quickstart fix | `dpk init`'s `DPK_QUICKSTART.md` failure walkthrough no longer causes `NameError` |
| Conformance | `otel_verdict_attributes.json` vector and the OTel GenAI mapping document |

The experimental event-chain prototype under `experimental/` is repository-only and is not
part of the `dprovenancekit` wheel.

## Cross-language note

[The release policy](RELEASE_POLICY.md) gives Python and Swift one shared product version.
The [Swift 0.11.0 GitHub Release](https://github.com/Therealdk8890/DProvenanceKit/releases/tag/0.11.0) is published. Its installed behavior and
Python's remain subject to separate validation. Matching numbers never imply feature parity: trace
bootstrap and the Python exporters are Python-only (see
[cross-language gaps](../conformance/CROSS_LANGUAGE_GAPS.md)).

## Python validation

Run against the exact commit intended for publication in an isolated environment:

```bash
python -m pip install -e ".[dev]" build twine ruff mypy
python scripts/check_release_version.py v0.11.0
python scripts/check_version_surface.py
python -m pytest -rs
ruff check dprovenancekit/
mypy dprovenancekit/
python -m build
python -m twine check dist/dprovenancekit-0.11.0*
```

Install the wheel into a fresh virtual environment outside the source checkout and verify:
metadata reports exactly 0.11.0, core dependencies remain empty,
`import dprovenancekit.exporters` succeeds without optional extras,
`dpk init --help` lists `--from-otel FILE [FILE ...]`, and the `dpk init` quickstart walkthrough (record,
gate PASS, change the documented line to `is_active = True`, gate exits 1) behaves as
documented.

## Publication and follow-up gates

- [x] Python `v0.11.0` tag resolves and PyPI artifacts have publication provenance.
- [x] Verify both GitHub Release records and tag targets, and the successful Python publishing workflow, against GitHub and PyPI. This is publication evidence, not independent qualification.
- [x] The 2026-12-07 AI-assisted maintainer check installed the PyPI wheel with the digest above in a fresh Debian 13 x86_64 / CPython 3.12.14 environment outside the checkout. Version 0.11.0, zero core dependencies, exporter import, dependency check, and init help passed. The generated quickstart recorded a baseline, accepted an unchanged run (exit 0), and rejected removal of the documented verification call (exit 1). A separate `dpk init DIRECTORY --from-otel FILE` imported one synthetic trace and recorded its baseline (exit 0). The former checklist command `dpk init --from-otel --help` exits 2 because that option requires a file.
- The publisher source revision above passed both version scripts, Ruff, mypy, build and Twine checks. Its separate dev-environment pytest run recorded 886 passes and nine optional-integration skips. These source checks and the installed-wheel checks used different environments. Independent human review remains open.
- [x] Check the regression-gate Action's default SDK pin: the versioned [`v1.2.2` release](https://github.com/Therealdk8890/dprovenancekit-action/releases/tag/v1.2.2) and `main` use `0.11.0`; the shared `v1` tag still uses `0.10.0`. No tag move is implied.
- [ ] Confirm Swift release validation independently before claiming coordinated qualification.

Never reuse or move release tags. Unchecked items are not treated as failures or passes without evidence.
