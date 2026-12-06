# DProvenanceKit Python 0.11.0 release checklist

Status: **published on PyPI on 2026-11-25; independent installed-wheel qualification not established by this record.**

Publication evidence checked 2026-12-05:

- [PyPI 0.11.0](https://pypi.org/project/dprovenancekit/0.11.0/) lists both artifacts with Trusted Publishing provenance.
- Python tag `v0.11.0` resolves to `1b573bf684876cdf1416226d654d55d9dda91b1d`, matching the PyPI publisher identity.
- [Publishing workflow](https://github.com/Therealdk8890/DProvenanceKitPython/actions/runs/45554722337/attempts/1) is linked from PyPI provenance.
- Wheel SHA-256: `06e51796050a228c584a16e82ad38a3ccab5e6cb8d54b2c384e61b096e888ea1`.
- Source distribution SHA-256: `b9cc3449e8f5f7dfad5e1bfeb4f72df86c12c56269decf1f19268f7e58d4855f`.
- Swift tag `0.11.0` resolves to `e29670e16ec60eb9fdb5e9aa016bcbd92379f5f6`; Swift README reports the release. Separate GitHub Release page access and fresh install results were not verified here.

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
The Swift repository reports release 0.11.0 and the corresponding tag resolves; the two publication paths remain separately qualified. Matching numbers never imply feature parity: trace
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
`dpk init --from-otel --help` works, and the `dpk init` quickstart walkthrough (record,
gate PASS, change the documented line to `is_active = True`, gate exits 1) behaves as
documented.

## Publication and follow-up gates

- [x] Python `v0.11.0` tag resolves and PyPI artifacts have publication provenance.
- [ ] Independently verify the release workflow/check history and GitHub Release records.
- [ ] Install exactly `dprovenancekit==0.11.0` in a fresh environment and repeat the wheel checks above; retain output and artifact digest.
- [ ] Confirm downstream pins (including the regression-gate Action) against their own release contracts.
- [ ] Confirm Swift release validation independently before claiming coordinated qualification.

Never reuse or move release tags. Unchecked items are not treated as failures or passes without evidence.
