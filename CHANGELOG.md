# Changelog

All notable changes to `dprovenancekit` are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). While the library is `0.x`, the
public API may still change between minor versions.

## [Unreleased]

### Added
- [Decision trace pilot](examples/decision_pilot/) with paired LangChain and
  OpenAI Agents examples and read-only replay of labeled SQLite run pairs
  under strict and severity-only regression policies.

### Fixed
- Attestation documents with a non-text value or an unpaired Unicode surrogate in a text
  field now fail to decode with a `ValueError` that names the field. Several of these
  decoded and then crashed `verify()` with `AttributeError`, `TypeError` or
  `UnicodeEncodeError`. The `DPK-BINARY-V1` format is unchanged.
- `dpk attest sign` reports a malformed trace as a usage error (exit 2) instead of a
  traceback.

## [0.11.0] - 2026-11-25

Published to PyPI with Trusted Publishing provenance; see [publication record](docs/RELEASE_0.11.0.md). A minor
bump because this release adds public API (`dprovenancekit.exporters`), CLI options and
optional extras; existing APIs, trace formats and gate behaviour are unchanged.

### Added
- `dprovenancekit.exporters`: attach gate verdicts to the observability stack teams
  already use. `GateVerdict` (from a `RegressionReport` or `dpk gate --json`) maps to
  `dpk.gate.*` attributes plus a standard `gen_ai.evaluation.result` event;
  `attach_verdict` / `record_verdict_span` for OpenTelemetry; stdlib-only
  `verdict_to_otlp_json`; and adapters for LangSmith feedback, Langfuse scores, Arize
  Phoenix span annotations and Datadog LLM Observability evaluations. New optional
  extras `[otel]`, `[langsmith]`, `[langfuse]`, `[phoenix]`, `[datadog]`; the core stays
  dependency-free.
- `dpk gate --otlp-out FILE` writes the verdict as an OTLP/HTTP JSON span for any OTel
  backend; `dpk gate --json` now also reports `golden_run_id`, `candidate_run_id` and
  `profile`.
- `dpk init --from-otel FILE... / --from-langsmith FILE...` bootstraps a golden baseline
  from existing traces with no code change; `dpk ingest --format langsmith` imports later
  LangSmith runs (`dprovenancekit.langsmith_import`). All init inputs are ingested as one
  batch (traces split across files stay whole); LangSmith traces with unfinished runs are
  skipped with a warning; `dpk gate --otlp-out` refuses to overwrite an input database and
  writes atomically. `dpk ingest` also reads all its files as one batch. Re-running
  `dpk init` refuses (exit 2, nothing written) when the database holds a different copy
  of an input trace, instead of pinning a stale partial import; `dpk ingest` warns.
- OTLP ingest groups spans by derived run id, so hex and base64 (protobuf `json_format`)
  spellings of one trace id form one trace; span ids are canonicalized to lowercase hex.
- Conformance: `otel_verdict_attributes.json` vector, the
  [OTel GenAI mapping](conformance/OTEL_GENAI_MAPPING_v1.md), and a draft (unsubmitted)
  evidence-attribute proposal under `conformance/proposals/`.

### Fixed
- The `DPK_QUICKSTART.md` written by `dpk init` told users to remove the
  `verify_account_status(account)` call to see the gate fail. Deleting that line leaves
  `is_active` undefined, so the agent crashed with `NameError` before the gate ran. It
  now says to change the line to `is_active = True`; a test follows the generated
  instructions literally and requires `dpk gate` to exit 1.

### Documentation
- README and the observability-exporter guide mark trace bootstrap, verdict exporters and
  `dpk gate --otlp-out` as new in 0.11.0 and absent from the published 0.10.0 package.

## [0.10.0] - 2026-11-15

Published on GitHub and PyPI as part of the coordinated Python/Swift 0.10.0 release.
The previously prepared 0.9.3 workbench candidate was not published; its changes are
included here with the later additions.

### Added
- Opt-in local reasoning repository v1: canonical SHA-256 objects, workflow/run commits,
  branch/tag/baseline refs with transactional conditional updates and reflog.
- Integrity-aware strict comparisons, workflow change reports, full-closure portable
  bundles, detached P-256 signatures, and shared Python/Swift conformance fixtures.
- `dpk repo` CLI, offline history demo, and read-only paged `dpk ui --repo` workbench.
- Required Windows, macOS and Linux repository/capture validation jobs.
- Self-hosted multi-database trace workbench with source-aware run browsing,
  cross-database diffs, read-only SQLite access, per-source health reporting and
  isolated source failures; local Docker Compose deployment and installed-wheel checks.
- Experimental Structural Alignment v1 reference engine with integer basis-point
  scoring, deterministic assignment, independent F1/hierarchy/order gates and shared
  Python/Swift golden and negative vectors. It is opt-in and does not replace the
  existing regression-gate engine.
- Experimental deterministic configuration fingerprints and signed Ed25519 manifests
  verified against caller-supplied trusted-key policy; signature operations use the
  optional `[crypto]` extra.
- External P-256 attestation signing-provider protocol. Applications supply provider
  adapters; this does not ship an HSM/TPM integration or hardware-attestation verifier.
- Synthetic regression-policy sensitivity benchmark and shared malformed-attestation
  conformance coverage.

### Fixed
- Generic SQLite/UI decoding retains stored critical identity, priority and schema
  rather than inferring them from payload keys or silently hiding decode failures.
- Per-run capture lifecycle/loss accounting, bounded edge buffering, workflow
  prebinding and rejection of writes after finalization.
- Alignment snapshots reject inconsistent provenance metadata.
- Completed captures can be sealed through strict read-only SQLite snapshots without
  running schema initialization or the writer lifecycle.
- Repository branch commits require an expected parent for compare-and-swap updates;
  CLI trust decisions require independently supplied signer trust and fail closed.

### Compatibility and scope
- Existing trace commands, frozen Trace Specification v1, profile hashes and
  DPK-BINARY-V1 attestation encoding remain available and unchanged.
- Repository CLI callers must supply the documented expected parent and trust policy;
  see [local reasoning history](docs/REASONING_REPOSITORY.md).
- Matching SDK versions identify a coordinated release, not identical features. Swift
  verifies portable objects/bundles; Python owns local history operations and viewers.
- Captured steps and signed artifacts establish recorded evidence and integrity, not
  truth, complete observation, hardware custody or authorization to execute.
- Critical-step order-intent policy remains a design proposal, not delivered behavior.
- See the [0.10.0 release checklist](docs/RELEASE_0.10.0.md) for publication gates.

## [0.9.2] — 2026-11-06

### Fixed
- Correct package metadata and the source-checkout `__version__` fallback to `0.9.2`.
- Add a release gate that rejects GitHub release tags that do not match both version declarations.

## [0.7.1] — 2026-09-18

### Added
- `docs/PRODUCT_LAYERS.md` — OSS vs commercial matrix and license firewall.
- `dpk init` scaffold + CRITICAL-step removal headline in gate summary.
- e2e fixtures renamed to `verify_account_status` for the DX hook.

## [0.7.0] — 2026-09-18


### Added

- **End-to-end decision-path demo.** `examples/e2e_decision_path/` (also `scripts/e2e_demo.py`) walks Instrument → Record → Baseline → Gate → Attest → Verify using the public `dpk` CLI. Deliberately drops a CRITICAL step so the gate fails HIGH, then signs/verifies the baseline with `dpk attest` (`[crypto]`). Covered by `tests/test_e2e_decision_path_demo.py`.

- **DPK-BINARY-V1 software attestation (MVP).** Optional extra `dprovenancekit[crypto]`
  (`cryptography`) adds ECDSA P-256 DER sign/verify that matches Swift
  `TraceAttestation` byte-for-byte. API: `dprovenancekit.attestation` /
  `dpk attest sign|verify`. Ships the Swift golden vector
  `attestation-v1.json` under `conformance/vectors/` and `tests/fixtures/`.
  Proof packs and Secure Enclave remain Swift-only (see
  `conformance/CROSS_LANGUAGE_GAPS.md`).

- **A zero-configuration local regression workflow.** The new `dpk` executable is a short alias
  for `dprovenancekit`; `dpk record` atomically pins the newest known-good run to
  `.dprovenance/baseline.sqlite`, `dpk compare` prints the latest candidate diff without failing
  on drift, and `dpk gate` applies the same comparison with a CI-safe exit code. Calling
  `traced_run(context_id="...")` without an explicit store now owns and deterministically closes
  a SQLite store at `DPROV_DB` or `.dprovenance/traces.sqlite`, while the existing explicit-store
  and run-id/context CLI interfaces remain compatible.
- **An `all` convenience extra.** `pip install dprovenancekit[all]` installs every framework
  adapter (LangChain, OpenAI Agents, LlamaIndex, CrewAI, Google GenAI, FastAPI, Jupyter, MCP) in
  one step. It requires Python ≥ 3.10 (three of those adapters declare that floor) and is heavy
  (CrewAI pulls chromadb/onnxruntime); on 3.9, or for a lean install, pick the specific extras.

### Security

- **The standalone HTML visualizer now escapes trace data.** `render_trace_html`
  (`visualizer.py`) interpolated payloads, engine names, type ids, and the title into HTML and
  into an inlined `<script>` JSON block with no escaping — the same stored-XSS class 0.6.1 fixed
  in the served viewer and PR/MR renderers, but this module was missed. Server-rendered values are
  now HTML-escaped, the embedded JSON is escaped so a `</script>` in trace data cannot break out,
  and the client-side inspector escapes values before assigning `innerHTML`.
- **The GitHub Action regression gate can no longer be bypassed by a crafted trace.**
  `action/run_gate.py` wrote the multi-line `summary` (which embeds attacker-influenceable step
  `type_identifier`s) to `$GITHUB_OUTPUT` with a fixed heredoc delimiter, so a candidate step name
  containing that delimiter line plus a forged `passed=true` could close the heredoc early and
  override the real verdict — silently passing a real regression. Each value now uses a random
  per-write delimiter verified absent from the content. The `$GITHUB_STEP_SUMMARY` code fence is
  likewise sized to exceed any backtick run it encloses, so a step name cannot inject markdown.
- **The LlamaIndex adapter redacts secrets from captured payloads.** With payload capture on
  (the default) it stringified every non-structural value, including `EventPayload.SERIALIZED` —
  the serialized LLM config, which has shipped an `api_key` in some llama-index versions — into a
  trace store this toolkit encourages committing as a golden baseline. Secret-keyed values, nested
  ones included, are now replaced with a redaction placeholder while non-secret structure (model
  name, token counts) is preserved.
- **The local trace viewer validates the `Host` header on loopback binds.** The API returned
  trace prompts/outputs with no `Host`/`Origin` check, so a malicious page could reach it via DNS
  rebinding (rebinding its hostname to `127.0.0.1`). A loopback-bound viewer now rejects requests
  whose `Host` isn't loopback; an explicit non-loopback `--host` bind leaves filtering off.

### Fixed

- **A failed store open no longer leaks its SQLite connection.** `SQLiteConnection` opened the
  underlying `sqlite3` connection before applying its setup PRAGMAs, and `SQLiteTraceStore`
  opened the connection before creating its schema — so pointing either at a file that is not a
  usable database raised the expected `DatabaseError` but left the already-open connection (and
  its file descriptor) to the garbage collector. Both constructors now close the connection
  before re-raising, so error paths (a typo'd `--db`, a corrupted golden baseline) clean up
  after themselves.
- **`RegressionRisk` no longer misses materially-changed or skipped critical steps.** The risk
  verdict was derived only from `removed`/`reordered` alignment states, but a critical step that
  was changed or skipped binds to a same-type event (type match alone clears the matcher
  threshold), is classified `ambiguous`, and so escaped the verdict entirely — a tampered or
  skipped critical decision reported `RegressionLevel.NONE` on the flagship `strict_audit_v1`
  profile, the exact regressions the engine exists to catch (SEMANTICS Def 5 / Invariant A/E).
  The verdict is now derived from the equivalence outcome: a critical step that is removed, bound
  below the profile's `semantic_threshold`, or reordered relative to another **critical** step
  fires HIGH. Reorder is computed over critical pairs only, so a benign structural/diagnostic step
  moving past a stationary critical no longer fires a false HIGH. Alignment states and every
  calibrated corpus case are unchanged; this only corrects the risk level. Behavior change: runs
  that previously (incorrectly) reported `NONE` may now report `HIGH` (e.g. a `RegressionGate`
  with `allow_divergent_steps=True` now fails on a flipped critical decision unless
  `max_regression_level` is raised).
- **Nested boolean queries return correct results on the SQLite backend.** The query compiler
  joined compound `AND`/`OR`/`missing_step` members with bare `INTERSECT`/`UNION`/`EXCEPT`; SQLite
  gives those operators equal, left-to-right precedence, so a nested member was silently re-grouped
  and diverged from the in-memory evaluator (e.g. `has(a) OR missing(b)` returned the wrong runs).
  Each compiled member is now isolated in a sub-select.
- **The write buffer no longer over-sheds a run's events after a capacity burst.** The per-run depth
  counter was written back from a value captured before global-capacity eviction, so evicting a row
  from the enqueuing run left the counter permanently inflated, spuriously tripping the soft per-run
  cap. The counter now tracks actual occupancy.
- **Early-terminating a `@traced` generator records a normal end, not a CRITICAL error.** Breaking
  out of a traced generator (or async generator) raised `GeneratorExit`, which was recorded as a
  spurious CRITICAL `.error`, diverging partially-consumed streams from fully-consumed ones and
  tripping error-keyed anomaly rules. It now records `.end`.
- **The google-genai wrapper nests calls under the enclosing span.** It set only the current span,
  leaving the parent pointing at the enclosing span's parent (the grandparent), so nested
  `generate_content` calls attached to the wrong node. It now sets the parent span too.
- **The alignment engine detects reordering under every profile, keyed on sequence.** Reorder
  detection was suppressed in `LINEAR` mode, so the strictest audit profile (`strict_audit_v1`)
  never flagged critical-step reordering that the debug profile caught; and it compared list
  position rather than the authoritative `sequence`, flagging logically identical but unsorted
  runs as a spurious HIGH regression. `align()` now sorts by sequence and reorder detection is
  mode-independent.
- **Trace replay surfaces span-cycle events as orphans instead of dropping them.** A parent cycle
  (`A↔B`) or self-parent left its spans neither rooted nor orphaned, so their events vanished from
  the reconstructed tree while the manifest still counted them. Unreachable spans are now reported
  as orphaned events.
- **The trace-graph cycle validator catches cycles on partial graphs and survives deep chains.** It
  seeded the search only from `graph.nodes`, missing cycles among nodes that appear solely in edges
  (as `lineage()`/`impact()` can produce), and recursed per hop so a long valid causal chain raised
  `RecursionError`. The search now seeds from all edge endpoints and is iterative.
- **`UnregisteredToolRule` no longer fails open on a string registry.** When the registry field was
  a bare string rather than a list, `tool_name not in registry` degraded to substring matching, so
  an unregistered tool whose name was a substring of the registry string was treated as allowed. A
  string registry is now compared as a single exact entry (fail closed).
- **The in-memory live-subscription consumer survives a raising subscriber.** A subscriber callback
  raising once killed the shared daemon consumer thread, silently stopping *all* live delivery while
  `record` kept enqueuing into an unbounded queue. The consumer now logs and continues.
- **Framework adapters and the SQLite writer log previously-silent failures.** The CrewAI listener
  swallowed every translation error with no trace (a version whose events lack the assumed
  correlation fields produced empty traces with no clue why); `SQLiteTraceStore.flush` swallowed a
  failed runs-table write that leaves events durable but unreadable. Both now log while preserving
  the non-fatal behavior.
- **The trace viewer serializes payloads via `to_dict()`.** `_json_serializable` checked `__dict__`
  first, which dataclasses always have, so the `to_dict()` branch was dead and the viewer showed
  internal field names instead of each payload's canonical, export-consistent shape.

## [0.6.1] - 2026-07-15

### Security

- **Local trace viewer binds to `127.0.0.1` by default.** `dprovenancekit ui` previously bound
  all interfaces while printing a `localhost` URL, exposing recorded prompts and outputs to the
  local network. It now defaults to loopback with an explicit `--host` flag to opt out.
- **Trace data is HTML-escaped in the viewer.** The trace viewer rendered payloads, context ids,
  engine names, and error strings without escaping, allowing stored XSS from LLM/tool-controlled
  trace data. All rendered values are now escaped.
- **CI-comment renderers escape trace-derived text.** The GitHub Action PR comment and GitLab MR
  note escaped neither the column separator nor newlines in trace-derived step names, letting a
  hostile trace inject markdown (e.g. a forged "gate passed" banner). Step names and reasoning are
  now sanitized.
- **GitHub Action passes caller inputs via `env:`** instead of interpolating them into inline
  shell, removing a script-injection vector.
- **The GitLab CI template no longer tracks `main`.** The remote `include:` and the `mr_note.py`
  fetch are pinned to a release tag via a new `DPROV_REF` variable, so an upstream push can't change
  what runs in a consumer's pipeline.

### Fixed

- **The local trace viewer renders real run and event dates.** SQLite run metadata is stored in
  microseconds while detailed events use seconds; the viewer now normalizes both (plus ordinary
  JavaScript milliseconds) instead of displaying `Invalid Date` or a raw epoch.
- **The end-to-end demo writes artifacts where the user ran it.** It no longer writes ignored
  databases and reports beside the checkout script, and its printed follow-up commands shell-quote
  paths safely.
- **CLI exits `2` on an unknown subcommand** (previously printed usage and exited `0`, which could
  let a typo silently pass a CI gate). Added top-level `--help` and `--version`.
- **OTLP ingestion keeps GenAI spans nested under a non-GenAI root span.** Traces from an
  auto-instrumented service (an HTTP/gRPC root wrapping GenAI work) previously ingested zero runs.
- **`SQLiteTraceStore.query_runs` flushes pending writes first,** so runs recorded immediately
  before a query are visible (read-your-writes), removing a source of flaky gate failures.
- **The `sync` CLI command and nonexistent-database paths** now report a clean error and exit `2`
  instead of raising a traceback or silently creating an empty database file.
- **The write buffer's retry queue is now bounded.** Under a persistently failing writer (e.g. a
  locked database) it previously grew without limit while reporting zero depth; it is now capped at
  the configured capacity, sheds the oldest retried rows (counted as drops), and its backlog is
  reflected in the buffer's depth signal.
- **`SQLiteTraceStore.get_events` chunks its query,** so fetching a graph with more than ~999 nodes
  no longer raises "too many SQL variables" on the older SQLite versions some LTS distros ship.

### Added

- **`dprovenancekit demo` ships in the installed wheel.** A zero-configuration tour records a
  healthy and regressed agent run, queries and diffs them, applies the gate and anomaly rules, then
  writes a self-contained SQLite database, JSON ruleset, and shareable HTML report with copy-paste
  commands for the CLI and local viewer.
- **`dprovenancekit gate --profile {strict_audit_v1,developer_debug_v1}`** exposes the alignment
  profile, making reorder detection reachable from the CLI (the span-aware profile fails on
  reordered critical steps; the default remains linear).
- **`LoopingRule` supports per-tool detection** via `engine=` (scope the count to one tool) and
  `per_engine=True` (flag any single tool exceeding the threshold), instead of only a global
  tool-call budget. The bundled `agent.default` ruleset uses per-tool counting.
- **`--max-level low|medium`** now warns that they currently behave like `none` (the engine emits
  only `none`/`high` today) rather than silently no-op'ing.
- **The `anomalies` command reports each finding's severity and message** in both text and JSON.
- **Continuous integration adds `ruff` and `mypy` gates**, publishes only after the test suite
  passes, and surfaces skipped tests in the logs.
- **Releases ship with GitHub artifact attestations (SLSA build provenance).** The publish
  workflow attests `dist/*`, so downloaded artifacts can be checked with
  `gh attestation verify` — alongside the PEP 740 attestations that PyPI trusted publishing
  already uploads. Documented in `RELEASING.md`.

### Changed

- **The local viewer run picker is keyboard- and assistive-technology friendly.** Runs are native
  buttons with visible focus and pressed state, and comparison selectors have programmatic labels.
- **The public API (`__all__`) was curated from 178 symbols to 87.** Internal machinery (query
  compiler/planner, write buffer, sqlite connection/writer, alignment-engine internals, benchmark
  report types, verification invariants, Swift-port view/perturbation helpers) is no longer in the
  curated surface. This is **non-breaking**: every one of those symbols is still importable via
  `from dprovenancekit import X`; only `from dprovenancekit import *` and tooling's notion of the
  public surface change.
- **`UnusedToolResultRule` is parallel-safe:** it no longer false-positives when a framework emits
  multiple tool results before the next model call (parallel/fan-out tool use).
- **The `google_genai` and `llama_index` adapters were hardened** to the standard of the other
  adapters: defensive attribute extraction, correct span lineage under async/parallel execution,
  bounded payload capture, `CRITICAL`-priority error events, and model/component-derived engine
  names. Note: runs recorded by the new adapters use different engine names than the old ones, so
  diffs across the upgrade will show an engine change.

## [0.6.0]

Baseline for this changelog. See the Git history and
[GitHub releases](https://github.com/Therealdk8890/DProvenanceKitPython/releases) for earlier
changes.

[Unreleased]: https://github.com/Therealdk8890/DProvenanceKitPython/compare/v0.10.0...HEAD
[0.10.0]: https://github.com/Therealdk8890/DProvenanceKitPython/compare/v0.9.2...v0.10.0
[0.9.2]: https://github.com/Therealdk8890/DProvenanceKitPython/compare/v0.9.1...v0.9.2
[0.7.1]: https://github.com/Therealdk8890/DProvenanceKitPython/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/Therealdk8890/DProvenanceKitPython/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/Therealdk8890/DProvenanceKitPython/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/Therealdk8890/DProvenanceKitPython/releases/tag/v0.6.0
