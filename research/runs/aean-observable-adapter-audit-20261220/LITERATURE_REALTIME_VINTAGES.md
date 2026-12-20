# Literature note — real-time economic data vintages — 2026-12-20

## Primary paper inspected

Dean Croushore and Tom Stark, “A real-time data set for macroeconomists,” *Journal of Econometrics* 105 (2001), 111–130. DOI: 10.1016/S0304-4076(01)00072-0. Publisher PII: S0304-4076(01)00072-0. Full text inspected in the available PDF at https://bfi.uchicago.edu/wp-content/uploads/1.pdf . Peer-reviewed journal article. Publication year 2001; no arXiv version identified in the inspected source.

## Claims directly supported by the paper

The authors construct quarterly historical vintages representing data available at particular dates, explain the effort needed to reconstruct release timing, and demonstrate that revised vintages can materially change historical economic measurements and forecasts. Their examples include changes associated with benchmark revisions and methodology/definition changes. They explicitly warn that evaluating forecasts with final revised data can misrepresent the information available to historical decision-makers.

## Limitations and reproducibility

This is a foundational data-construction and empirical illustration, not a neural architecture paper. It does not provide an AEAN state encoder, causal identification guarantee, universal revision model, or current dataset licence. The inspected PDF carries Elsevier copyright and “all rights reserved”; reading/citing it does not authorize redistribution of the article or data. Dataset access, terms and reuse rights must be checked independently before any download or modeling. Reproduction would require original vintage snapshots, source release calendars, documentation of definition/methodology breaks, exact vintage selection and forecast evaluation protocol.

## AEAN hypothesis and falsifier

Hypothesis: a point-in-time observable-state adapter must treat each historical vintage as a distinct admissible information set; a single latest-vintage panel cannot faithfully replay earlier decisions. This supports explicit known_at and supersession metadata, not merely observed_at.

Falsifier for the adapter: if replaying a historical decision using the frozen as-of cutoff allows any revision first available later to change its input tensor, model state, uncertainty or decoded action, reject the adapter. A second failure is non-deterministic replay under identical vintage/schema/cutoff identifiers.

## Literature-to-design link

This finding reinforces the existing OBSERVABLE_STATE_CONTRACT_V1 requirements for known_at, revision/vintage policy, decision cutoff and revision replay. It does not justify training or selecting any backbone. No dataset was downloaded and no empirical experiment was run.
