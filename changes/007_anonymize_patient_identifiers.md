# Proposal: 007 Anonymize additional patient identifiers while preserving RT interoperability

- Status: ✅ APPROVED
- Author: Hermes Agent
- Date: 2026-12-22

## 1. Background and objective

Synthetic datasets reproduced unchanged alternate IDs and names, including a
PatientID inside OtherPatientIDsSequence, in both full and partial modes.
Changing the primary ID and name alone does not remove these copies. The DICOM
keyword for (0010,1001) is OtherPatientNames, not OtherPatientName.

Remove these identifiers without breaking a linked CT, RTSTRUCT, RTPLAN and
RTDOSE set. Successful local parsing is not evidence of import or export in a
TPS, dicomxphits or SunCHECK.

## 2. Scope and changes

Proposed implementation: `rt_dicom_toolkit/anonymizer/profiles.py`,
`rt_dicom_toolkit/anonymizer/core.py`, `rt_dicom_toolkit/validator/rules.py`,
`rt_dicom_toolkit/validator/core.py` and synthetic regression tests under `tests/`.
Apply the following policy at every dataset depth in both modes, including
multi-valued elements and every sequence item. Do not create absent attributes.

| Tag | Keyword | Proposed handling when present |
| --- | --- | --- |
| (0010,1000) | OtherPatientIDs | Remove |
| (0010,1001) | OtherPatientNames | Remove |
| (0010,1002) | OtherPatientIDsSequence | Remove including all items |
| (0010,1005) | PatientBirthName | Remove |
| (0010,1060) | PatientMotherBirthName | Remove |
| (0010,2155) | PatientTelecomInformation | Remove |
| (0010,4000) | PatientComments | Remove |
| (0010,0021) | IssuerOfPatientID | Remove |

Human-approved amendment: use PS3.15 Annex E Basic Profile action X for
these eight attributes. PS3.3 C.7.1 makes the alternate-ID sequence optional
but requires a non-empty ID in each retained item. This supersedes clearing
and retaining the sequence; it is not a claim of full profile conformance.

Keep existing top-level PatientID and PatientName behavior. For nested copies
identifying the same patient, reuse the already anonymized primary ID and use
ANONYMOUS for names. Do not map another subject to the primary patient.
Before implementation, check attribute types, conditional requirements, VR,
VM and issuer qualifiers against applicable DICOM PS3.3 modules and PS3.15
Annex E. Preserve required presence and non-empty values where mandated.
If clearing is invalid, an alternate identifier must remain distinct, or the
subject or issuer context is ambiguous, stop for human review of a specific
replacement rule. Do not silently retain identifiers or invent mappings.

No changes to UID generation or reference mapping (see
[change 003](003_uid_consistency.md)), primary ID mapping, date or private-tag
policy, file meta handling, transfer syntax, ROI naming, plan labels, device
settings, treatment parameters or template synchronization. Broader free-text,
pixel and historical log remediation are outside this change.

## 3. Requirements and scenarios

- **Successful anonymization:** Given a linked synthetic set containing duplicate
  and distinct alternate identifiers, process both modes and read back every
  output. No original targeted identifier or name may survive at any depth.
  Missing and already empty optional fields must not cause errors. Preserve
  unrelated sequence contents except for existing approved transformations.
- **Detection:** Given a seeded residual value in a later item or nested dataset,
  the validator must flag its tag and item path, even if another value changed.
  Check the allowed output state rather than accepting any difference. Never
  include newly targeted source values or serialized items in change summaries,
  logs, validation results, reports or errors. Use synthetic sentinel checks.
- **Failure:** An unreadable item, failed replacement, unresolved mandatory
  value or inconsistent reference must not be reported as successful. Block
  acceptance and return unresolved policy or baseline defects to human review.
- **Round trip:** Resolve RTDOSE to RTPLAN, RTPLAN to RTSTRUCT and RTSTRUCT to
  every referenced CT slice after remapping. Verify study, series, frame of
  reference and SOP relationships, SOP classes, file meta consistency and
  unchanged transfer syntax for conformant inputs. Compare to the source:
  - CT: pixel values, rescale slope/intercept, orientation, position and spacing.
  - RTSTRUCT: ROI numbers and links, contour coordinates and image references;
    no new ROI naming changes relative to the existing profile.
  - RTPLAN: beam and control point order, MLC positions, angles, fraction
    groups, metersets and referenced structure set.
  - RTDOSE: pixel values, dose units, scaling, grid geometry, frame offsets
    and referenced plan.

## 4. Impact and risks

Empty mandatory fields, collapsed alternate identities and broken references
can cause rejection or incorrect association even when files parse. Existing
logs may contain original values. Unchanged free text, private data and burned-in
text may still identify patients. This change does not establish complete
de-identification, clinical suitability, patient QA or vendor certification.

## 5. Validation plan

- [x] Review the attribute policy and resolve conditional cases before coding.
- [x] Reproduce failures with synthetic data before fixing; cover both modes,
  absent, empty, multiple and nested values, residual detection and redaction.
- [x] Exercise the linked four-object set in different input orders, save and
  reload, and verify all invariants above. Compare against baseline behavior;
  an existing failure is not a pass or permission to expand scope.
- [x] Run focused and public checks from the repository root:

```text
python -m pytest -q -p no:cacheprovider tests/test_anonymizer.py tests/test_uid_consistency.py
python -m pytest -q -p no:cacheprovider tests/test_patient_identifiers.py
python -m compileall rt_dicom_toolkit
python -m pytest -q -p no:cacheprovider tests
python tools/offline_smoke_test.py
git diff --check
git diff --stat
git status --short
```

Local evidence (Windows 11, Python 3.12, pydicom 3.0.2): four initial regression
failures; four round-trip failures traced to raw SQ bytes during private-tag
traversal. After decoding sequence items, all eight focused cases passed. The
synthetic tests use consistent UID handling and Explicit VR Little Endian, not
complete vendor IODs. Precommit review identified missing or empty nested
copies and unexpected replacement names. Five additional regression tests
failed before correction and passed afterwards (13 focused tests total).
Full suite: 32 passed, two unavailable fixture tests
skipped, 105 deprecation warnings. Compilation, smoke and whitespace checks
passed. Existing primary patient mapping and logs remain sensitive.

External acceptance is separate and mandatory for compatibility claims. For
both modes, use a human-approved synthetic set and a known-good control. For
each specified product/version, import the linked set, confirm associations,
export, independently reload and verify the invariants above. Record version,
workflow, warnings, errors and outcome without identifiers. Require successful
import and export without errors or unexplained changes. An unavailable or
unsupported direction remains unverified, not passed.

| Target | Import | Export and read-back |
| --- | --- | --- |
| TPS (product/version to be specified) | Not tested | Not tested |
| dicomxphits (revision to be specified) | Not tested | Not tested |
| SunCHECK (version to be specified) | Not tested | Not tested |

Do not claim compatibility beyond tested configurations or mark overall
interoperability accepted while any required check is outstanding.

## 6. Approval boundary

Implementation must not begin until a human changes the status to
`✅ APPROVED`. Approval does not override protected-data or permission rules.
Access to another repository, external execution and testing on operational
systems each require separate explicit authorization. No patient data is
required or authorized by this proposal.
