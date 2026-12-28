# Predicting individual ratings from interviews

**EchoMind · HugAgent pilot v2** · 18 participants · 10 conditions · 4,300 predictions

**Interpreting a person’s beliefs offered no clear advantage over summarizing what they said.**
The model predicted survey ratings more accurately with the participant’s own summary than with someone else’s.

## What did the summary add?

For each of 430 ratings, we held five interview excerpts fixed. How did accuracy change when we used **the participant’s own interpretive summary**?

| Compared with | Change (pp) | 95% CI |
|---|---:|---:|
| Their factual summary **(primary)** | **+2.02** | −1.35 to +5.79 |
| Someone else’s interpretive summary | **+9.90** | +1.94 to +17.34 |
| No summary | **+1.39** | −2.67 to +5.31 |

Changes are in percentage points (pp). A 95% confidence interval (CI) spanning zero leaves the direction uncertain.

## When two people give the same answer

**Exploratory finding.** Adding the full interview to demographics raised individual accuracy by **16.59 pp** (95% CI +7.15 to +26.40). When people gave identical ratings, the model predicted different scores **69.4%** of the time, up from **46.8%**.

![Among 539 pairs with identical ratings, predicted differences rose from 46.8% to 69.4%. Differences larger than one tolerance unit rose from 9.6% to 32.5%.](agreement.svg)

If two people both chose **4** on a five-point scale, predictions of **3 and 5** both count as accurate within one point. They still create a two-point gap. Across all 1,363 pairs, [gap error](analysis.md#when-two-people-give-the-same-answer) showed no clear improvement.

## Two results to test again

- **Summary alone.** The interpretive summary alone reached **66.47%** accuracy, 4.20 pp above the full interview. We selected this comparison after seeing the results. The ten-condition run omitted the factual-summary-only condition. A [later addendum](review.md#why-two-prediction-counts-appear) is tracked separately.
- **Excerpt selection.** Selecting excerpts for both relevance and diversity, compared with relevance alone, yielded **2.1 pp** overall and **0.07 pp** among the 12 participants added after the first six.

Accuracy weights participants equally. Intervals are unadjusted. The 30-person confirmation sample remains unused.

[Step-by-step review](review.md) · [Methods and detailed results](analysis.md) · [35 estimates and intervals (CSV)](contrasts.csv) · [Study history](../../studies/demo4-hugagent-memory/decision-log.md)
