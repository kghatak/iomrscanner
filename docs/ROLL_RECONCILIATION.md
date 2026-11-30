# QR / page roll reconciliation

## Decision and flow

QR decoding is reliable on the supplied PDF, but decoding validates the schema,
not the correctness of the printed student's identity. Independently compare
the printed roll using OCR; do not silently prefer either source on a conflict.

`RollNumberExtractionStage` compares the **raw OCR roll before expected-prefix
correction** with the validated QR prefix and number. Comparison ignores case
and whitespace but preserves digits, including leading zeros.

- Matching results proceed automatically.
- Different results open a GUI-thread confirmation dialog showing both full
  rolls, QR components, raw OCR text, and the expected prefix for reference.
- Check **Use QR code Exam Roll Number** or **Use Page Extracted Exam Roll
  Number**. Selecting one unchecks the other; both may be unchecked.
- With neither checked, enter both **Exam Roll** (prefix) and **Exam Number**
  (exactly four digits, matching the existing roll-number contract).
- Missing OCR with valid QR also requires confirmation; the page checkbox is
  disabled. QR or manual entry can proceed.
- Cancel stops the sheet. Headless runs with a conflict fail rather than choose
  automatically; supply `_roll_number_reconciliation_helper` in context to
  implement a custom decision policy.
- Missing/invalid QR or empty QR components preserve the existing OCR/manual
  extraction workflow.

## Context contract

The confirmed result updates `roll_number`, `roll_number_prefix`, and
`roll_number_suffix`. Lookup and upload read this canonical roll. An explicit
choice is never silently replaced by the dropdown's expected prefix.

`roll_number_source` is `matched`, `qr`, `ocr`, or `manual`.
`roll_number_reconciled` and `roll_number_match` describe the decision.
`ocr_roll_number` and `qr_observed_roll_number` preserve the independent inputs.
Original `qr_*` fields and raw QR payload remain unchanged: rewriting them would
falsely describe a user correction as information decoded from the QR.

Only the roll is reconciled here, not student/exam codes or answer data. QR
identity metadata remains an observation, not an override of the backend result.

## Thread safety and validation

The processing worker emits a Qt signal. The main thread creates the dialog
and returns the selection through a per-request response/event. Cancelling
processing unblocks the waiting worker without selecting a source. No network
calls are made in the popup.

Regression tests cover matching, both source choices, manual input, cancellation,
missing OCR/QR, prefix preservation, checkbox exclusivity, and mocked lookup/
upload handoff in [tests/test_roll_reconciliation.py](../tests/test_roll_reconciliation.py).