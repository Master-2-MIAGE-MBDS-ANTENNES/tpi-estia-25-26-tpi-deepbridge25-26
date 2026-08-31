# Paper Verification and Release Checklist

## Document Role

This checklist defines intermediate gates, regression, and human approval for a
paper package. It never equates machine checks with medical approval.

## Five Gates

### Gate 1: Input and Intent

- Topic, organization, language, page limit, and format are locked.
- Every active intent has a source, execution location, output, and verification.
- Primary reference, auxiliary references, and exclusions are explicit.

### Gate 2: Evidence and Logic

- Every material Claim has an evidence reference.
- Historical, current, and pending evidence classes are distinct.
- Candidate geometry, formal measurements, and medical conclusions do not cross
  their status boundaries.
- Every number can be traced to data, logs, or controlled output.

### Gate 3: Citation and Figure

- Each citation exists and supports the associated Claim.
- Each figure/table records source, generation version, caption, and scope.
- Figure values agree with text and source data.

### Gate 4: Structure and PDF

- Section order covers the assignment and relationships are clear.
- LaTeX compilation succeeds and the page limit is respected.
- There are no undefined abbreviations or dangling cross-references.
- The package excludes DICOM, weights, and unredacted case data.

### Gate 5: Release and Human Review

- The current Checklist is 100% complete and hard intents pass.
- Current-run evidence, hashes, and output lifecycle are closed.
- Machine Gate status is `pending_human_review` until explicit approval.
- Only approved output may enter formal release.

## Failure Signatures

- A material Claim has no source.
- A figure or citation cannot be traced.
- Human-review fields are empty after machine QA.
- New and old outputs are mixed without disposition evidence.
- A returned version changes wording without rerunning from the earliest invalid
  stage.

## Minimal Regression Scenarios

1. Deleting a training output downgrades its metrics from current to documented.
2. Filling `stenosis_percent` from a candidate field fails the medical gate.
3. An unregistered paper route stops at topology/registration.
4. An archived subject reference fails the replication gate.
5. A citation that does not support the Claim fails citation verification.

## AI Quick Summary

Require 100% hard-check completion, current evidence, and explicit human review;
compilation alone is not release.
