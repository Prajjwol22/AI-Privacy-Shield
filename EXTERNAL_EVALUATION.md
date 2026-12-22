# External evaluation

## Presidio Research synthetic benchmark

This evaluation uses [Presidio Research synth_dataset_v2.json](https://github.com/data-privacy-stack/presidio-research/blob/2431f15b73607b0018f1dd13b1c03c6432e830d4/data/synth_dataset_v2.json), an externally authored synthetic dataset. The data and any derived examples stay outside the repository. See the [upstream license](https://github.com/data-privacy-stack/presidio-research/blob/2431f15b73607b0018f1dd13b1c03c6432e830d4/LICENSE). No provider or inference API is needed. Obtain the fixed input once in the verification environment, then score it locally.

```bash
mkdir -p external-data
curl --fail --show-error --silent -o external-data/synth.json https://raw.githubusercontent.com/data-privacy-stack/presidio-research/2431f15b73607b0018f1dd13b1c03c6432e830d4/data/synth_dataset_v2.json
python -m privacyshield.presidio_eval external-data/synth.json
```

The offline reader rejects any digest other than SHA-256 `ec08a771ba8135314cafb60752b2295212222ba3a4cd75d73811839c699e0012`. The detector was frozen at commit `0a884ef8429a3b77847d4da8a108847819fa1e5c` before scoring. The workflow processes only this public file and prints aggregates. No tuning on its predictions is included in RC2.

From 1,500 records, keep the first occurrence of identical text (108 duplicates) and reject conflicting duplicate annotations. Omit 385 unique records containing any out-of-scope label. This leaves 1,007 cases, including 21 negatives and 1,945 annotations. Preserve every source span without merging, translating or filtering by detector output.

| Presidio label | Shield category | Spans |
| --- | --- | ---: |
| PERSON | PERSON | 674 |
| STREET_ADDRESS | ADDRESS | 523 |
| GPE | LOCATION | 301 |
| ORGANIZATION | ORG | 175 |
| CREDIT_CARD | CARD | 136 |
| PHONE_NUMBER | PHONE | 70 |
| EMAIL_ADDRESS | EMAIL | 36 |
| US_SSN | SSN | 16 |
| IP_ADDRESS | IP_ADDRESS | 14 |

Exact matches require both offsets and category. Character coverage ignores category. An exact miss may be partial coverage, a different label or a complete miss. All predictions count, including extra categories. The dataset includes unlabeled address fields and international formats beyond the supported rules. Template repetition, dataset exclusions and possible training overlap limit generalization. No passwords, API tokens, private keys or birth dates are annotated in this cohort. They have no external validation here. Regression tests cover selected formats only.

## Proposed additional validation

The following protocol describes future validation on a different dataset. It has not been executed.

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
