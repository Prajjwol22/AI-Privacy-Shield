# External evaluation protocol — proposed, not yet executed

## Dataset and scope

Candidate public dataset: https://huggingface.co/datasets/ai4privacy/pii-masking-200k
The dataset card describes source text and explicit character spans in privacy_mask.
Review license and terms before obtaining or redistributing data. The corpus is not included.
It contains synthetic text; external authorship does not make it representative of real traffic
or necessarily independent from spaCy's pretraining. Use a pinned dataset revision and local
offline evaluation. No dataset text should be uploaded to an AI service.

A separate reviewer should convert licensed examples to the documented JSONL format, independently
verify annotation spans, and specify which supported categories are included. If a row contains
unsupported labels, do not silently treat them as negatives: either annotate them consistently
under a documented allowed mapping or exclude the row and count the exclusion. Include genuine
negative examples, and report sampling and exclusion details. Annotate all in-scope entities.
If names are split into component labels, predefine whether adjacent components are merged.
Do not change these rules after viewing results.

## Freeze before running

1. Select a fixed dataset revision and documented deterministic sample without inspecting predictions.
2. Keep a tuning set and a distinct final holdout; a holdout is no longer blind once errors inform fixes.
3. Retain the dataset file locally in external-data/; record SHA-256 and source revision.
4. Agree on release criteria with reviewers before scoring. Proposed initial screening criteria:
   at least 1,000 examples, 100 positive spans per supported high-risk category where feasible,
   hard negatives and adversarial variants; report category support, exact-span precision/recall,
   character precision/recall, exact case rate and confidence intervals. Target at least 99%
   high-risk character recall with zero observed critical full-secret misses, but never interpret
   finite zero misses as a guarantee. Contextual PII requires separate targets and human review.
   An absent or undersampled category is unvalidated, not passing.
5. Evaluate each mode without tuning; choose the default based on measured accuracy, leakage and
   device latency, not model size or the mode name.
6. Record Python/model versions, machine, benchmark SHA-256, distribution, failures and elapsed time.
   If tuning follows, reserve a new independent final holdout.

The CLI reports aggregate exact-span and character coverage metrics only. It does not implement
confidence intervals, automated statistical release gates or dataset-specific licensing/mapping.
See TEST_REPORT.md for the command with required source and hash. No external scores have been fabricated.
