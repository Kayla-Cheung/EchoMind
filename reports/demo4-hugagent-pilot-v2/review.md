# Reviewing the EchoMind interview pilot

**28 December 2026 · Exploratory review**

Start with one question. If a prediction is close to a person's rating, does it also preserve who agreed with whom?

## 1. Trace the evidence

| Step | What to open | What to check |
| --- | --- | --- |
| Design | [Original protocol](../../studies/demo4-hugagent-memory/protocol.md) and [decision log](../../studies/demo4-hugagent-memory/decision-log.md) | The six-condition design is historical. Use the v2 report for the ten conditions actually compared. |
| Inputs | [Condition map and accounting](analysis.md#what-we-measured) | Interview material supplies context. Survey ratings are targets. E0 and F share five retrieved excerpts and differ in summary instructions. |
| Primary contrast | [E0 vs F](analysis.md#primary-comparison) | Read the sign, unit, weighting and interval together. The accuracy interval crosses zero. This leaves both improvement and deterioration plausible. |
| Exploratory checks | [Ties and unequal answers](analysis.md#when-two-people-give-the-same-answer) and [reference rules](analysis.md#what-does-a-reference-model-tell-us) | Examine how often the model invents disagreement, misses disagreement or assigns the right ratings to the wrong people. |
| Arithmetic | [Published contrasts](contrasts.csv) and [offline checks](../../tests/test_demo4_review.py) | Check the examples and reconcile the rounded estimates below. Participant-level analysis requires restricted inputs. |

### Why two prediction counts appear

The [23 December report](README.md) covers 18 participants and 430 participant–question responses per condition. The ten conditions give **4,300 predictions**, including 600 reused and 3,700 newly generated in that run. A later factual-summary-only condition (`F_only`) adds 430 predictions on the same responses. That makes **4,730 records across both batches**, still 18 participants. The aggregate CSV retains its original ten-condition scope. The addendum's estimates are outside this release.

The offline review reused saved predictions. It generated no additional model responses. Treat comparisons across batches as exploratory because the exact serving configuration could differ.

## 2. Check what the scores reward

**Fictional examples.** Two people choose A = 2 and B = 4 on a five-point scale. The signed gap is B minus A. Individual mean absolute error (MAE) averages the two absolute prediction errors. Raw gap error is the absolute distance between the two signed gaps.

| Fictional scenario | Predicted A, B | Observed gap | Predicted gap | MAE | Raw gap error |
| --- | --- | ---: | ---: | ---: | ---: |
| Same rating | 3, 3 | +2 | 0 | 1 | 2 |
| Shifted | 1, 3 | +2 | +2 | 1 | 0 |
| Reversed | 4, 2 | +2 | −2 | 2 | 4 |
| Exact match | 2, 4 | +2 | +2 | 0 | 0 |

Compare the first two rows. Their MAE is identical, yet only Shifted preserves the gap. Now compare Shifted with Exact match. Both have zero gap error, but Shifted gets both individual ratings wrong. These examples use raw points. The pilot scales errors by each item's tolerance.

## 3. Reconcile the existing report

The December 23 analysis already included a zero-gap reference, a breakdown by observed agreement and a within-question shuffle. The following checks use its published values.

- **Why can overall gap error hide disagreement?** For full interview minus demographics (B − A), the change was +0.581 for 539 ties and −0.314 for 824 unequal pairs. Weighting the two changes by pair count gives about +0.040. A small pooled change can hide two large changes in opposite directions.
- **What does the zero-gap reference establish?** A rule predicting no difference gets every tie right. On unequal pairs it misses the entire gap. The summary-only contrast against that rule was +0.039 overall with an unadjusted interval of −0.281 to +0.323. The point estimate alone cannot establish a reliable ranking.
- **Does it matter who gets which prediction?** Assignment gain subtracts actual gap error from expected gap error after shuffling predictions within the same question. For summary alone minus full interview (G − B), the change in shuffled error was −0.0307 and the change in gain was +0.0837. Subtracting gives −0.1144, within rounding of the reported −0.1145. Use the three `exact_reassignment` rows together.

From the repository root, run the focused checks with Python 3.11.

```sh
python -m unittest discover -s tests -p "test_demo4_review.py" -v
```

These checks use fictional inputs and the public CSV. They cannot validate private inputs, recreate confidence intervals or establish a new empirical result.

## 4. Review the follow-up before deciding what to claim

| Question | Review action | What could change the conclusion? |
| --- | --- | --- |
| Does a simple group estimate suffice? | Compare the midpoint and the median of other respondents' answers. Document how singletons and rounding are handled. | The median has access to other test answers. Its information advantage limits the comparison to a diagnostic use. |
| Is one question driving the estimate? | Recompute each contrast after dropping one question at a time. Inspect sign changes and the share of pairs contributed by each question. | A question with many respondents contributes disproportionately many pairs. |
| Which uncertainty matters? | Compare resampling whole people with a sensitivity analysis that also accounts for shared questions. State which population each interval targets. | The 1,363 pairs reuse people and questions. A narrow interval under one assumption may widen under another. |
| How many comparisons were examined? | Preserve E0 − F as the original primary contrast. Document families of additional comparisons and report adjusted and unadjusted results separately. | Selecting a favorable comparison after seeing its result can overstate the evidence. |
| Did the two instructions produce different summaries? | Have independent blinded readers score the paired summaries before revealing the labels. | Weak separation would limit what the comparison says about interpretation. |

### Before a confirmation run

- [ ] Independently reproduce the audit from the same frozen pilot inputs and reconcile any discrepancies.
- [ ] Record which exploratory claims survive the baseline and sensitivity checks.
- [ ] Decide whether a same-batch comparison is needed. Document the proposed model, budget and stopping rules separately.
- [ ] Review the proposed outcomes, minimum meaningful effects, power and multiplicity plan. Record any changes from the original design before accessing held-out observations.

The follow-up protocol remains a draft. This review makes no change to the study design and authorizes no new model calls or access to the confirmation sample.
