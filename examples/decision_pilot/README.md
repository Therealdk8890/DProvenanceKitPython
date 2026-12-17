# When the agent checks and ignores a denial

An agent calls `lookup → verify → approve` and returns “approved.” In a second
run, verification denies the request. The agent still approves it. If the trace
only records tool names and order, those runs look the same.

This example compares two recordings of **the same execution** using the
[production regression gate](../../dprovenancekit/testing.py). The adapter
records lifecycle metadata with payload capture off. A separate `traced_run`
records application decisions. The verifier records a Boolean with this call.

```python
record_event("verify", {"allowed": result == "ok"}, priority=TracePriority.CRITICAL)
```

The application also records the approval as critical and optional logging as
telemetry. In a real application, enforce denials before any side effect.
The gate checks the evidence you recorded after the run.

## Reproduce locally

From a checkout in a fresh Python 3.12 environment, choose a new output directory.
After installation, these scripted tools need no API key, model or network service.

```sh
python -m pip install -e . langchain-core==1.9.5 openai-agents==0.27.0
python -m examples.decision_pilot.capture .dpk-pilot
python -m examples.decision_pilot.replay .dpk-pilot/runs.sqlite .dpk-pilot/labels.json .dpk-pilot/report.json
```

For a single framework, install only that extra (e.g. `pip install -e ".[langchain]"`)
and append `--framework langchain` or `--framework openai-agents` to the capture
command. Run [capture.py](capture.py) as a standalone process. It disables LangSmith
tracing and replaces OpenAI's trace processors for that process. It uses real
LangChain tool callbacks and OpenAI Agents function spans around scripted
functions. Each capture has fresh run IDs and timestamps. Replaying unchanged
inputs with the same checkout reproduces the report. Use a new output filename.

## What the scripted cases show

Both frameworks gave these counts separately. Each row covers the same five
regressions and two benign changes. The runner excludes one uncertain label
and one deliberately incomplete recording per recording method.

| Recording | Gate policy | Regressions caught | Benign changes blocked |
|---|---|---:|---:|
| Adapter metadata | Strict | 4/5 | 1/2 |
| Decision events | Strict | 5/5 | 0/2 |
| Adapter metadata | Severity only | 0/5 | 0/2 |
| Decision events | Severity only | 4/5 | 0/2 |

- The strict adapter gate caught a skipped verification, approval before verification,
  a substituted tool and duplicate approval. It missed the ignored denial and
  flagged an extra logging call. An unchanged repeat passed.
- The strict decision gate saw the verification outcome change and ignored the
  telemetry. Severity alone missed the duplicate approval. Ordinary tool spans
  in this example have structural priority, so severity alone missed every
  adapter regression.
- The labels come from the scripted contract. Decision instrumentation was
  designed after observing the adapter example. These are paired demonstrations,
  with no estimate of field reliability or comparative product performance.

The existing [policy sensitivity benchmark](../../docs/RELIABILITY_GATE_BENCHMARK.md)
tests different inputs, including critical events. Its counts describe those fixtures.

## Replay independently reviewed pairs

[replay.py](replay.py) needs only the SDK and the standard library. Use a closed,
checkpointed DPK SQLite snapshot and a separate UTF-8 JSON manifest. The reader
opens the database read-only. SQLite may create WAL and shared-memory sidecars.
Use a private working directory. Never delete a live database's sidecars.

1. Obtain consent and agree on retention and sharing before collecting external
   runs. Choose an accepted baseline and matching inputs. Record framework and
   SDK versions, source revision, model, repetitions, configuration and input
   families in a private study log. Use different workflow codes for different
   configurations. Reserve entire input families for holdout.
2. Before scoring, have a reviewer label each pair against independent evidence,
   such as harness assertions or a sandbox action log. Confirm both runs captured
   the required actions. A sealed run can still omit uninstrumented work.
   Freeze the labels and keep the dated review record. The runner cannot
   establish consent, label independence or input equivalence.
3. Substitute local UUIDs from the same snapshot in the following example.
   Use one unique case ID and one candidate per pair. Reuse a baseline only
   within one framework, workflow and split. Keep baseline and candidate IDs disjoint.

```json
{
  "schema": "dpk-pilot/v1",
  "source": "consented",
  "cases": [{
    "id": "trial-01",
    "framework": "langchain",
    "workflow": "approval-v1",
    "scenario": "ignored-denial",
    "split": "holdout",
    "label": "regression",
    "coverage": "reviewed",
    "golden": "00000000-0000-4000-8000-000000000001",
    "candidate": "00000000-0000-4000-8000-000000000002"
  }]
}
```

Use the exact fields above. Codes must match `[a-z0-9][a-z0-9_-]{0,47}`.
Use canonical lowercase UUIDs. Use `synthetic` with split `demo` for simulations,
or `consented` with `dev` or `holdout` for authorized external runs.
Label each pair `benign`, `regression` or `uncertain`. Set coverage to `reviewed`,
`partial` or `unknown`. Only reviewed pairs with definite labels are scored.
The runner also excludes missing, unsealed or damaged runs, sequence or count
gaps and traces with no structural or critical events. Use `traced_run` or see
the explicit adapter capture lifecycle in the example. Leave legacy runs with
unknown quality excluded.

## Read the report

Both policies use strict audit v1, exact equality, a structural priority floor
and maximum accepted severity NONE. Only the severity-only policy allows
divergent steps. A positive means the gate blocked a change. The report groups
TP, FP, TN, FN, false positive and negative rates, and precision by framework,
workflow, split and scenario. Undefined rates are null. Inspect exclusions
and disagreements before using a gate in CI. Track overrides and time to first
verdict alongside your existing checks. Keep development and holdout results separate.

Exit 0 means all groups had scored cases, even if a policy missed regressions.
Exit 3 means at least one group had no scored cases. Exit 2 indicates an input
or output error. Use `dpk gate` for release enforcement.

Keep databases, labels and reports private. Reports omit raw trace payloads and
run UUID fields, but include supplied codes, counts and SHA-256 hashes of the
database, labels and replay script. Use opaque codes and share only authorized
aggregate results. Keep the SDK commit with the study log for reproducibility.
