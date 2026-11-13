# Gate-A external review inputs v1

Date checked: 2026-11-13. Protocol: `gate-a-review-inputs-v1`.

This package prepares two unanswered Gate-A briefs:

1. the data-role, ODPC-registration and DPIA assessment; and
2. the assessment of the exact owner-recruitment method.

It is not legal advice. The machine-readable template is
`templates/gate_a_review_inputs_v1.json`. The current template is valid but not
ready for external review: the data-role brief has 14 blockers and the
recruitment brief has 14 blockers.

## Official-source basis

The source registry separates provenance from interpretation. Every entry is
labelled `official_public_source` and
`retrieved_not_professionally_interpreted`; none is labelled verified legal
advice.

- Kenya's Data Protection Act and ODPC material distinguish who determines
  purpose/means from a party processing on another's behalf. The actual AEAN
  relationship must be classified from the real facts, not the component name.
  [Kenya Data Protection Act](https://new.kenyalaw.org/akn/ke/act/2019/24/eng@2019-11-15/source),
  [ODPC registration guidance](https://www.odpc.go.ke/wp-content/uploads/2024/02/ODPC-Guidance-Note-on-Registration-of-Data-Controllers-and-Data-Processors.pdf)
- ODPC publishes registration thresholds and non-exempt processing categories,
  but turnover and employee counts alone do not let AEAN determine the result.
  [ODPC registration FAQ](https://www.odpc.go.ke/faqs/)
- ODPC's DPIA and research guidance supply screening questions; the template
  does not decide whether a DPIA or a particular research safeguard is legally
  required. [ODPC DPIA guidance](https://www.odpc.go.ke/wp-content/uploads/2024/02/ODPC-Guidance-Note-on-Data-Protection-Impact-Assessment-1.pdf),
  [ODPC research guidance](https://www.odpc.go.ke/wp-content/uploads/2025/11/ODPC-%E2%80%93-GUIDANCE-NOTES-Processing-for-Research-Purpose.pdf)
- Kenya's General Regulations contain provisions on personal data used for
  direct marketing, identity and opt-out routes. A qualified reviewer must
  decide whether the selected research invitation falls within them and which
  channel rules apply. [Data Protection (General) Regulations](https://new.kenyalaw.org/akn/ke/act/ln/2021/263/eng@2022-12-31/source),
  [Communications Authority regulations index](https://www.ca.go.ke/node/289)

## Data-role brief

Before professional review, the operator must state the real decision maker,
data subjects, personal-data categories, operations, environment, storage,
processors, transfers, employee count, turnover, safeguards and incident route.
The reviewer must answer all twelve declared questions, including:

- controller, processor or joint role;
- lawful basis for each purpose;
- registration required, exempt or otherwise—and why;
- DPIA and research-guidance applicability;
- processor/transfer obligations; and
- conditions required before any non-public collection.

AEAN cannot fill `role_determination`, `registration_determination` or
`dpia_determination` itself.

## Recruitment-method brief

The operator must choose one real channel and record contact provenance, prior
relationship/consent, whether personal data is used, manual/automated status,
recipient count, identity text, free opt-out route, suppression record, hours
and any recording. Automated calling, AI voice calls, bulk email, purchased
lists and scraped lists are outside this Gate-A scope and fail validation.

The reviewer must decide direct-marketing applicability, consent, source,
identity, opt-out/suppression, channel, timing and recording requirements and
the conditions before the first invitation. A `not_applicable` conclusion
cannot be inserted into this unreviewed template.

## Use

```powershell
$env:PYTHONPATH='.'
python -m scripts.gate_a_review_inputs check --input <completed-brief.json>
```

`check` exits nonzero until both briefs contain complete operator facts. A zero-
blocker result means ready to send to an applicable qualified reviewer—not
reviewed, legally cleared or recruitment-authorized. The returned review must
then be stored, independently verified and committed through the kernel before
`commercial-readiness-v1` can evaluate either control.
