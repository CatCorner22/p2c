# Policy packs

**This engine never decides legality.** A single global `LEGAL_VIOLATION` classifier would be
unsafe and wrong, because rights and recording rules depend on jurisdiction, actor, custody
status, employment relationship, and the organization's own procedure.

Instead, the engine accepts a configuration and reports mismatches against it.

## Configuration surface

```
jurisdiction + employer/agency + interview type + custody status + subject status
  + age/vulnerability + interpreter status + governing policy and version
  + whether the interviewer is counsel or counsel's agent
```

## Output form

The only sentence the engine will produce is:

> Potential mismatch with configured policy; legal/process review required.

It will never produce:

> This interview was illegal. / This violated Miranda. / This statement is inadmissible.

Each `PolicyMismatch` carries the requirement id, the requirement text, what was observed in
the record, and the timestamp and quote supporting the observation. A reviewer with legal
training decides what it means.

## Shipped packs

| Pack | Context |
|---|---|
| `us_tn_employment` | Private-employer internal investigation in Tennessee, non-custodial |
| `us_federal_custodial` | US federal custodial interview (illustrative, demonstrates configurability) |

## Notes carried by the Tennessee employment pack

These are recorded as context for a human reviewer, not as determinations:

* Tennessee is a one-party consent jurisdiction for recording a conversation to which the
  recorder is a party. Recording a conversation you are **not** party to carries separate and
  more serious exposure. Verify with counsel.
* Miranda concerns custodial interrogation by government actors and generally does not reach
  a private employer interview.
* Weingarten representation rights generally attach in unionized settings; a non-union
  practice presents a different analysis. The investigatory-versus-disciplinary distinction
  still usefully classifies the interview.
* Where counsel or counsel's agent conducts the interview, an Upjohn-style warning — counsel
  represents the organization, not the employee, and the organization owns and may waive the
  privilege — is commonly expected at the outset.
* Privileged interview audio stored in an unmanaged consumer cloud account raises
  confidentiality and waiver questions that no vendor certification resolves. The pack
  records this as a manual attestation, not an automated check.

## Writing your own pack

A requirement is one of these shapes:

```yaml
- id: MYPACK-001
  text: "Human-readable requirement."
  severity: critical|high|medium|low
  # exactly one expectation:
  expect_process_flag: RECORDING_DISCLOSED       # flag must appear
  within_first_ms: 300000                        # optional window
  forbid_coercion_observation: [EXPLICIT_THREAT] # these must not appear
  forbid_interviewer_act: [EVIDENCE_PLOY_UNVERIFIED]
  expect_open_account_before_accusatorial: true
  expect_no_recording_gaps: true
  max_duration_ms: 7200000
  manual_attestation: true                       # reviewer must attest; never auto-passed
  applies_when: { interviewer_is_counsel_or_agent: true }
```

Rules for authoring:

1. Requirements must be checkable from the record. If it needs outside knowledge, use
   `manual_attestation: true`.
2. Severity drives report ordering only. It does not imply legal consequence.
3. Cite the organizational policy and version in the pack `notes`, so the report can state
   what standard was applied.
4. Have counsel review any pack before operational use. The shipped packs are examples.
