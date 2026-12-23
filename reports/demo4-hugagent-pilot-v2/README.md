# Can interview summaries improve predictions of individual responses?

**EchoMind · Demo 4 · HugAgent Belief Dynamics Update · Pilot v2 · 23 December 2026**

[Aggregate results (CSV)](contrasts.csv) · [Gap error figure (SVG)](gap-error.svg) · [Study history](../../studies/demo4-hugagent-memory/decision-log.md)

We asked whether a model predicts a person's survey responses more accurately when
an interview summary interprets that person's beliefs or simply records what they said.

**The primary comparison was inconclusive.** With the same five interview excerpts,
the interpretive summary improved estimated accuracy by **2.02 percentage points**
(95% CI −1.35 to +5.79). A small loss and a potentially useful gain both remain
plausible. The data do not establish equivalence.

An exploratory comparison raised a second question. Giving the model the full
interview improved individual accuracy, yet the model more often predicted different
ratings for two people who gave the same answer.

## What we measured

The pilot used **18 participants** from HugAgent across healthcare, surveillance
and zoning. Each condition predicted the same 430 participant–item responses.
We grouped responses by domain and item to compare people on the same question.
The 74 item keys yielded 1,363 pairs. People contributed to multiple items and pairs.

| Conditions | Planned | Reused | New model predictions | Valid | API or parsing errors |
|---|---:|---:|---:|---:|---:|
| A, B, C, D0, each | 430 | 150 | 280 | 430 | 0 |
| E0, F, G, H, I, J, each | 430 | 0 | 430 | 430 | 0 |
| **Total** | **4,300** | **600** | **3,700** | **4,300** | **0** |

The model alias was `deepseek-flash`. We fixed 108 interview summaries before
prediction, one interpretive and one factual per participant and domain. Both
conditions used the same word budget and neutral headings. A blinded review of
how well the texts separate interpretation from factual reporting is pending.

| Arm | Interview information provided alongside demographics |
|---|---|
| A | None |
| B | Full available interview |
| C | Five excerpts ranked by cosine similarity to the query |
| D0 | Five excerpts selected by maximal marginal relevance (MMR), balancing relevance and diversity |
| E0 | D0 excerpts plus the participant's interpretive summary |
| F | D0 excerpts plus the participant's factual summary |
| G | Interpretive summary alone |
| H | Five randomly selected excerpts |
| I | D0 excerpts plus another participant's interpretive summary from the same domain |
| J | Both excerpts and interpretive summary from the same donor used in I |

## Primary comparison

**E0 − F** changes the summary instructions while holding retrieval fixed.
All differences below use the first condition minus the second. Brackets show
unadjusted 95% confidence intervals. Higher accuracy and lower errors are better.

| Outcome | E0 − F |
|---|---:|
| Accuracy, percentage points (pp) | +2.02 [−1.35, +5.79] |
| Mean absolute error, tolerance units | −0.032 [−0.122, +0.052] |
| Gap error, equal weight per pair | +0.003 [−0.096, +0.089] |
| Gap error, balanced across participants | −0.002 [−0.112, +0.098] |

Accuracy gives credit for a prediction within one tolerance unit of the observed
answer. That unit is one point on a 1–5 scale and two points on a 1–10 scale.
We averaged accuracy and normalized absolute error within each person, then gave
each person equal weight.

Gap error measures how well a prediction preserves the **direction and size** of
the difference between two people's ratings. We subtract the observed signed gap
from the predicted signed gap and take the absolute value, in tolerance units.
For example, if two people both selected 4 on a five-point scale and the model
predicted 3 and 5, both predictions count as accurate. The predicted gap is still
two units too large.

## Secondary comparisons

| Question | Contrast | Accuracy difference, pp |
|---|---|---:|
| Does adding an interpretive summary help given five excerpts? | E0 − D0 | +1.39 [−2.67, +5.31] |
| Does MMR improve on similarity ranking? | D0 − C | +2.1 [−1.92, +6.34] |
| Does matching the summary to the person matter? | E0 − I | +9.90 [+1.94, +17.34] |
| Does matching both sources to the person matter? | E0 − J | +21.35 [+9.79, +32.33] |

The largest differences arose when the model received someone else's information.
The intervals condition on one fixed donor assignment. These comparisons cannot
determine how much weight the model gives each source. The MMR advantage was
close to zero in the 12 participants added after the first six (+0.07 pp,
95% CI −3.66 to +3.93).

## When two people give the same answer

**Exploratory comparison of the full interview with demographics alone (B − A).**
Individual accuracy rose by **16.59 pp** [+7.15, +26.40] and mean absolute error
fell by 0.350 units. Overall pairwise gap error changed little on average, with
considerable uncertainty.

![Gap error increased by 0.040 overall and by 0.581 on tied ratings. It decreased by 0.314 on unequal ratings, with an interval spanning zero.](gap-error.svg)

Among the **539 pairs with identical observed ratings** (39.55% of pairs), the model
predicted different scores for 46.8% with demographics alone and 69.4% with the
full interview. The share with a predicted gap larger than one tolerance unit
rose from 9.6% to 32.5%. A tie describes one observed answer. It tells us little
about whether the two people share the same underlying beliefs.

The two groups pull the overall estimate in opposite directions. Weighting the
changes by their pair counts gives approximately
`(539 × 0.581 − 824 × 0.314) / 1,363 = +0.040`.
The contrast between these changes, computed before rounding, was **+0.894**
[+0.451, +1.306]. The improvement on unequal ratings alone remains uncertain.

### What does a reference model tell us?

A **zero-gap** rule predicts no difference for any pair. It is exact on every tie
and misses every real difference. Its mean gap error was 1.370, compared with
1.524 for the full interview (B) and 1.409 for the interpretive summary alone (G).
The G − zero-gap difference was +0.039 [−0.281, +0.323]. This rule evaluates gaps only.

A second check keeps the predicted scores for each question and randomly reassigns
them among respondents. We define **assignment gain** as the expected gap error
under this shuffle minus the observed gap error. Larger gains indicate a better
match between scores and respondents given the available scores. Using the exact
uniform shuffle expectation, the change in gain for B − A was
+0.1975 [−0.0390, +0.3988] on ties and +0.5425 [+0.1216, +0.9351] on unequal ratings.
A wider spread of predictions can increase error on ties even when assigning
scores to the right people helps relative to shuffling.

## Did the summary alone help?

We examined G after seeing the ten conditions. These estimates are **exploratory**
and may overstate performance because we selected G using the same data.

| Contrast | Accuracy difference, pp | Pair-weighted gap error difference |
|---|---:|---:|
| G − B, summary alone vs full interview | +4.20 [+0.54, +7.97] | −0.115 [−0.242, −0.011] |
| G − E0, removing the five excerpts | +2.66 [−1.69, +6.44] | −0.057 [−0.132, +0.021] |

The comparison with E0 leaves the effect of removing excerpts uncertain.
Without a factual-summary-only condition, we cannot separate the effect of
compressing the interview from the effect of interpreting it.

## How to read the results

- **Uncertainty.** We used 5,000 paired bootstrap samples of whole participants
  and recomputed pair statistics within each sample. The effective participant
  count is 18. Intervals have no correction for multiple comparisons or selection.
  The separate 30-person confirmation sample remains unused.
- **Weighting.** Giving people equal weight yields 66.47% accuracy for G and
  62.42% for D0, a 4.05 pp difference. Giving the three domains equal weight
  yields 67.25% and 62.19%, a 5.06 pp difference. Pairwise results give each pair
  equal weight unless marked participant-balanced.
- **CSV.** Each row in [contrasts.csv](contrasts.csv) gives one selected contrast
  with its units, weighting, subset and interval. `tied_minus_unequal` compares the
  changes for the two groups. `abs_predicted_gap` measures the magnitude of the
  predicted difference. The `pilot` analysis used bootstrap seed 20261214.
  The `exact_reassignment` check used seed 20261223 and reports four decimal
  places. The G − B gap error appears in both analyses with separate bootstrap
  intervals for the same observed contrast.
- **Audit limits.** Two offline checks covered the aggregate results, trial reuse
  and item structure. All 74 keys passed structural checks. The exact wording and
  polarity of each item remain unverified. Launch records document the requested
  decoding settings, but the provider's exact model revision and all per-call
  settings could not be verified retrospectively.
- **Release scope.** This release contains aggregate results only. The
  [earlier six-condition protocol](../../studies/demo4-hugagent-memory/protocol.md)
  and its implementation predate v2. The public files do not reproduce the full
  ten-condition run. Participant records, interview material and individual
  predictions remain outside this release.

## Benchmark and attribution

Li et al. (2026), [HugAgent: A Human Simulation Benchmark for Individual-Level Reasoning](https://aclanthology.org/2026.emnlp-main.706/).
We used the [HugAgent data release](https://github.com/jajamoa/HugAgent/tree/2bbd18e76db4be1de3b5bce3b5e239898a6a2750)
under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
The [dataset card](https://huggingface.co/datasets/social-atoms/hugagent)
describes the benchmark. The comparisons and pairwise analyses above are
EchoMind pilot results.
