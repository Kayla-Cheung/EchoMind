# demo3-memory-injection Analysis Plan v1 (Stage 1 Core Pilot)

Status: **DRAFT (Pre-Execution — locked prior to any live pilot API run)**.  
Purpose: Exploratory Stage 1 feasibility pilot. Prior exposure: aggregate catalog/CSV schema audit only; zero live pilot outputs generated; `confirm_holdout` unexposed.  
Study/run IDs: `demo3-memory-injection` (outputs stored locally under `data/local/raw/<run-id>/pilot.sqlite3` and derived summaries under `data/local/processed/<run-id>/`).

---

## 1. Analysis Population and Denominators

- **Planned cells:** `N × 16` `(participant_id, item_id)` observations per arm (`N = 30` proposed → `480` observations/arm; `1,920` calls for Stage 1 Core 4-arm preset; `2,880` for Extended 6-arm preset).
- **Mandatory accounting table (reported before any accuracy comparison):**
  - Planned trials, recorded trials, completed HTTP calls, API error trials, valid parsed trials (`parsed_strict`, `parsed_fenced`), and parse-failure trials (`parse_error`), reported per arm and overall.
- **MOCK separation:** `analyze` inspects `is_mock` across all rows, refuses to analyze mixed mock+live databases, and stamps every mock output with `MOCK_ONLY_NOT_EMPIRICAL_EVIDENCE`.
- **Missing / unparsed handling:**
  - **Primary denominator (intent-to-evaluate):** All planned participant-item cells. Parse failures or API errors score `0.0` on exact-match accuracy and normalized ordinal closeness (never dropped silently or regenerated to inflate scores).
  - **Secondary sensitivity denominator (complete-case paired):** Restricted to `(participant_id, item_id)` pairs successfully parsed in BOTH compared arms, reported alongside the exact excluded count.
- **Duplicate/conflict handling:** Enforced via unique `trial_key` (`run_id | arm_id | participant_id | item_id | seed`) in SQLite.

---

## 2. Estimands and Evaluation Metrics

All model predictions are scored strictly against observed human **Wave 4** answers (`ground_truth_wave4`), on the identical integer option scale `1..K`:

1. **Primary Metric 1 — Per-Person Held-Out Exact-Match Accuracy:**
   - For participant $p$ and arm $a$: $\bar{A}_{p,a} = \frac{1}{M} \sum_{i=1}^{M} \mathbb{I}[\hat{y}_{p,i,a} = y_{p,i}^{(W4)}]$.
   - Cohort estimate: $\bar{A}_a = \frac{1}{N} \sum_{p=1}^{N} \bar{A}_{p,a}$.
2. **Primary Metric 2 — Normalized Ordinal Closeness (`closeness`):**
   - For item $i$ with $K_i$ ordered options (`1..K_i`): $S_{p,i,a} = 1 - \frac{|\hat{y}_{p,i,a} - y_{p,i}^{(W4)}|}{K_i - 1} \in [0, 1]$ (equals exact-match accuracy when $K_i = 2$, and preserves partial credit on 4–10 point Likert/ordinal items without conflating scales).
   - Averaged within participant first ($\bar{S}_{p,a}$), then across participants ($\bar{S}_a$).
3. **Primary Metric 3 — Binary Informedness $J = \text{TPR} + \text{TNR} - 1$ (on the 9 binary held-out items):**
   - Computed per binary item (6 Pricing + `QID196` + `Allais` + `Abs/Rel Savings`) and macro-averaged across items (following Pourtaheri & Zareei, 2026). Gives **zero credit** for predicting the population majority class ($J = 0$ for constant or person-blind prediction; $J = 1$ for perfect prediction).
4. **Secondary & Reference Metrics:**
   - **Raw MAE** on multi-point ordinal items (`QID291`, `Disease`, `WTA/WTP`, `QID288_2`, `QID289_4`, `QID287_1`, `QID287_4`).
   - **Population-only majority baseline:** For each item $i$, predicts the modal Wave 4 response computed **leave-one-participant-out** (or from `confirm_holdout` / out-of-sample population frequencies, never peeking at participant $p$'s own Wave 4 label).
   - **Human two-week test–retest reference:** Evaluates each participant's own `Wave 1–3` answer (`wave4_Q_wave1_3_A`) against their `Wave 4` answer (`wave4_Q_wave4_A`) on the exact same 16 items and metrics. Explicitly reported as an **empirical reliability reference**, NOT a universal ceiling.
   - **Person-level & item-level variation:** Report between-person standard deviation of mean responses / positive-choice rates across arms vs. human Wave 4 SD (checking whether memory injection recovers between-person variance rather than collapsing to modal responses), plus per-item accuracy/closeness breakdown across all 16 items and 3 domains.

---

## 3. Primary Paired Contrasts and Uncertainty

All paired contrasts operate on **participant-level paired differences** $\Delta_p = M_{p,\text{left}} - M_{p,\text{right}}$ (preserving within-participant dependence across all 16 items):

1. **Matched-vs-Shuffled Specificity (Co-Primary):** `C_econ_matched − C_econ_shuffled`
   - Isolates true person-specific behavioral memory signal holding target demographics, prompt length, task, and format constant.
2. **Behavioral Memory vs. Persona-Only (Co-Primary):** `C_econ_matched − B_persona`
   - Tests net predictive gain of adding real personal behavioral history over demographic persona descriptions.
3. **Diagnostic Contrasts (Secondary):**
   - `C_econ_shuffled − B_persona`: Tests whether non-matched human behavioral examples help via generic debiasing/calibration or hurt via mismatched-person interference.
   - `B_persona − A_base`: Measures demographic persona contribution alone.
   - *(If Extended preset is run)* `C_full_matched − C_full_shuffled`, `C_full_matched − C_econ_matched`, and `C_full_matched − B_persona`.
   - **Domain-stratified breakdown:** Separate paired deltas for Domain 1 (Behavioral Heuristics, 6 items), Domain 2 (Pricing, 6 items), and Domain 3 (Risk/Policy Likert, 4 items).

### Uncertainty & clustering estimator
- **Whole-person paired bootstrap** ($B = 5{,}000$ resamples of participants with replacement, fixed seed) for 95% percentile confidence intervals on mean paired deltas (exact match, ordinal closeness, and binary informedness $J$).
- **Distribution across individuals:** Report fraction of participants with $\Delta_p > 0$, $\Delta_p = 0$, $\Delta_p < 0$, median $\Delta_p$, IQR, and exact two-sided sign test / paired Wilcoxon summary (exploratory; no unplanned $p$-value fishing).

---

## 4. Exploratory Pilot Go / Modify / Stop Criteria

Because Stage 1 is a small exploratory pilot (`N = 30`), results guide investment decisions rather than serving as confirmatory proof:

- **PROCEED (consider Stage 2 retrieval/reflection or larger multi-model study):**
  1. Zero leakage or integrity failures, and parse failure rate `≤ 5%` across arms.
  2. Positive matched-vs-shuffled signal (`C_econ_matched − C_econ_shuffled > 0`) AND positive matched-vs-persona signal (`C_econ_matched − B_persona > 0`) on at least two of the three primary metrics (exact accuracy, ordinal closeness, binary informedness $J$), with consistent direction across a majority of non-tied participants (not driven by 1–2 outliers or solely by demographic policy items).
- **MODIFY / DIAGNOSE (targeted follow-up before committing to Stage 2):**
  1. `C_econ_matched` shows positive matched-vs-shuffled signal in Domain 1 (Behavioral Heuristics) but near-zero signal in Domain 2 (Pricing) or Domain 3 (Risk/Policy) → test `C_full_matched` vs. `C_full_shuffled` (memory-scope bottleneck) or test a second model family (`mimo-v2.6-flash` vs. `deepseek-flash`).
  2. `C_econ_shuffled` beats `B_persona` substantially while `C_econ_matched ≈ C_econ_shuffled` → signal is generic calibration/debiasing rather than person-specific memory (important negative/nuanced finding!).
- **STOP / PIVOT:**
  - `C_econ_matched ≤ C_econ_shuffled` and `C_econ_matched ≤ B_persona` across domains despite clean parsing and intact prompt fidelity (or negative interference across domains). Report the null/negative result faithfully in the working memo and revisit direction before investing paper effort.

---

## 5. Reproduction and Leakage Verification Commands

```powershell
# 1. Data schema, completeness, and zero-leakage verification (offline, zero API cost)
python studies/demo3-memory-injection/implementation/demo3_runner.py audit-data --data-dir data/local/external/twin-2k-500

# 2. Cost & schedule dry-run (offline, zero API cost)
python studies/demo3-memory-injection/implementation/demo3_runner.py plan --data-dir data/local/external/twin-2k-500 --split pilot_pool --n-participants 30 --preset stage1_core

# 3. Offline deterministic mock smoke test + full analysis (zero API cost; explicitly tagged MOCK)
python studies/demo3-memory-injection/implementation/demo3_runner.py run --mode mock --data-dir data/local/external/twin-2k-500 --split dev_smoke --n-participants 6 --run-id smoke-mock-v1
python studies/demo3-memory-injection/implementation/demo3_runner.py analyze --run-dir data/local/raw/smoke-mock-v1
```
