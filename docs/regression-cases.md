# Save a failed run as a regression case

This opt-in Python workflow uses the existing DPK reasoning repository. It
doesn't run models, require a service, or change the existing CI gate. It replays
the **comparison of recorded runs**, not the agent. Start with a known-good commit
and a failed commit captured with the registered workflow.

Review the entire evidence closure before exporting. A bundle can include raw
trace payloads, workflow assets, metadata, parent history, and associated
signatures. It does **not** automatically redact. Use synthetic data or an
isolated repository built from material you have reviewed and may share.
The export has no live refs and never moves or promotes a baseline.

```sh
dpk repo case save ./case --baseline BASE_COMMIT --failed FAILED_COMMIT --reviewed-export
dpk repo case check ./case
dpk repo case gate ./case --candidate NEW_COMMIT
```

`save` requires a complete, valid comparison with an actual regression and
refuses to overwrite a case. `check` needs only the case directory: it imports
the existing DPK evidence bundle into a temporary repository and reruns the
pinned policy. The resulting evaluation ID must match, including its findings.
`check` exits 0 when the **historical failure reproduces**, not when the
historical candidate passes.

`gate` first verifies that the historical case still reproduces. It then checks
a separately recorded candidate in your existing reasoning repository against
the case's pinned baseline and policy. The repository must contain the pinned
baseline and the candidate. Exit 0 means accepted, 1 means a regression, and 2
means invalid or incomplete evidence, a missing run, or another setup error.

The bundle verifies content integrity; it does not prove who created or
authorized it. A new bundle and manifest could be produced together. Keep the
case under review in version control and don't accept an unreviewed replacement.

## Optional native answer check

Add `--expect-answer-file expected.txt` to `case save` to pin the SHA-256
digest of one exact UTF-8 answer. This is opt-in: old cases still check only
the trace. Whitespace, case, and a trailing newline matter; there is no fuzzy
scoring. Use a reviewed test answer, not private text: a digest is not a
privacy guarantee for short or guessable content.

On each fresh run, have your trusted test harness save a JSON file with the
**full** commit ID of the captured candidate and its actual answer, for example:

```json
{"candidate": "<full candidate commit ID>", "answer": "Refund window: 30 days."}
```

Then run:

```sh
dpk repo case gate ./case --candidate NEW_COMMIT --answer-file actual.json
```

Read `outcome` for the trace verdict, `answer_check.outcome` for the answer,
and `case_outcome` for the combined verdict. With a pinned expectation, both
must pass. Either mismatch exits 1; a missing, malformed, or mismatched
candidate observation exits 2. The comparator doesn't print the answer text.

The observation is supplied by the harness, not inferred from the trace or
attested by DPK. The commit ID check catches accidental cross-run mix-ups;
it does not prove the supplied answer came from that run. The historical
`case check` still reproduces the saved **trace** failure and does not run the
agent or re-score a historical answer. If you emit the answer as a trace
event, changing it can also change the trace verdict; this feature does not
exclude any event or weaken the existing trace policy.
