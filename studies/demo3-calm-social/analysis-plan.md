# demo3-calm-social Analysis Plan v1 (Stage 1 Ambiguous Social Pilot)

Status: **DRAFT (Pre-Execution — locked prior to implementation or any live API run).**  
Purpose: Exploratory Stage 1 feasibility analysis on prospective Calm Thinking `CONTROL` cohort (`preTest -> thirdSession`, 18.4-day gap).  
Primary raw evidence location (local, gitignored): `data/local/raw/<run-id>/pilot.sqlite3` (opened read-only via `mode=ro`).

---

## 1. Analysis Population & Mandatory Denominators

- **Planned cells per arm:** `40` participants × `8` non-noise RR scenarios = `320` scenario calls = `1,280` ordinal `1–4` ratings (`480` on the 3 primary social scenarios; `800` on the 5 secondary non-social scenarios).
- **Mandatory accounting table (reported before any effect sizes):** Planned calls, recorded calls, API errors, `parsed_strict`, `parsed_fenced`, `parse_error` rate, and prompt/cached/completion tokens per arm.
- **MOCK separation:** Analysis refuses mixed `is_mock` databases and labels mock runs `MOCK_ONLY_NOT_EMPIRICAL_EVIDENCE`.
- **Missing / parse-failure handling:**
  - **Primary (intent-to-evaluate):** Parse errors score `0.0` on exact match and normalized ordinal closeness (and worst-case error `3.0` on 1–4 MAE).
  - **Secondary sensitivity (complete-case paired):** Restricted to `(participant_id, scenario_id)` pairs cleanly parsed in both compared arms, reporting exact excluded counts.

---

## 2. Metrics, Baselines & Construct-Specific Diagnostics

All predictions are scored against each participant's observed **`thirdSession RR`** ratings ($y_{p,s,k}^{(S3)} \in \{1, 2, 3, 4\}$).

### Primary outcomes (evaluated first on the 3 Social scenarios' threat/benign targets `ns`+`ps` [6 items/person], and jointly on all 8 non-noise scenarios' `ns`+`ps` [16 items/person] and all 32 items)
1. **Per-person normalized ordinal closeness (`closeness`):**
   $$S_{p,a} = \frac{1}{M}\sum_{j=1}^{M}\left(1 - \frac{|\hat{y}_{p,j,a} - y_{p,j}^{(S3)}|}{3}\right) \in [0, 1]$$
   and raw **MAE** $|\hat{y} - y|$.
2. **Per-person exact-match accuracy (`exact`):** Mean share of ratings matching $y_{p,j}^{(S3)}$ exactly (`1..4`).
3. **Individual-level bias & threat calibration across participants ($N = 40$):**
   - Person-level Pearson $r$ and Spearman $\rho$ between predicted and actual:
     - `rr_soc_ns` (mean social threat rating across `wedding_ns`, `meeting_friend_ns`, `lunch_ns`),
     - `rr_soc_bias` (`rr_soc_ns - rr_soc_ps`),
     - `rr_all_ns` and `rr_all_bias` across all 8 non-noise scenarios.
   - Directly benchmarked against (a) the **18-day human test–retest correlation** (`preTest RR -> thirdSession RR`, observed $r = 0.507$ on full `CONTROL` `rr_soc_ns`) and (b) the **out-of-cohort linear Ridge reference** fitted strictly on the non-`CONTROL` `preTest` pool (`N = 1,140` separate participants), leaving `confirm_holdout` 100% untouched!

### Crucial construct-validity diagnostics (unique strength of Calm Thinking)
4. **Filler Orthogonality Guard (`ns`/`ps` vs. `nf`/`pf`):**
   - In real humans, `rr_soc_ns` is orthogonal to negative fillers `nf` ($r = 0.048$).
   - We test whether `C_bbsiq_matched` improves `ns`/`ps` **without** inflating `nf` MAE or creating spurious correlation between predicted `ns` and `nf` (catching naive "just rate all negative sentences higher" shortcuts!).
5. **Between-person variance recovery:**
   - Compare predicted SD of `rr_soc_ns` and `rr_soc_bias` across the 40 participants against real human `thirdSession` SD (checking whether `B_persona` / `B_traits` compress between-person variation and whether `C_bbsiq_matched` restores it).
6. **Domain-stratified breakdown:** Separate metrics for Social (`wedding`, `meeting_friend`, `lunch`), Physical Health (`scrape`, `shopping`, `blood_test`), and Other Threat (`elevator`, `job`).
7. **References on the exact same 40 participants:**
   - **Out-of-cohort population majority / mean baseline** (computed strictly from the non-`CONTROL` `preTest` pool [`N = 1,140` separate participants] — zero peeking at evaluated participants and zero touching of `confirm_holdout`).
   - **18-day human test–retest reference** (`preTest RR -> thirdSession RR`, explicitly framed as an empirical reliability reference, not a universal ceiling).

---

## 3. Co-Primary Paired Contrasts & Participant-Clustered Inference

All contrasts operate on participant-level paired differences $\Delta_p$ with **whole-person paired bootstrap 95% CIs ($B = 5{,}000$, fixed seed)**, median $\Delta_p$, `n_improved / n_tied / n_worsened`, and exact two-sided sign test:

1. **Co-Primary 1 — Matched vs. Shuffled Specificity:** `C_bbsiq_matched − C_bbsiq_shuffled`
   - Isolates true person-specific ambiguous-scenario memory signal holding target Demographics, prompt length, and format constant.
2. **Co-Primary 2 — Concrete Memories vs. Abstract Clinical Scales:** `C_bbsiq_matched − B_traits`
   - Directly tests whether LLMs capitalize on the 7× larger human signal in concrete scenario history (`BBSIQ`) compared with abstract clinical anxiety scores (`OASIS` + `DASS-21-AS`).
3. **Co-Primary 3 — Concrete Memories vs. Demographic Persona:** `C_bbsiq_matched − B_persona`
4. **Diagnostic Contrasts:**
   - `C_bbsiq_shuffled − B_persona` (generic anxious-respondent calibration vs. mismatched-person interference)
   - `B_traits − B_persona` (clinical scale stereotyping vs. calibration)
   - `B_persona − A_base` (demographic effect)

---

## 4. Exploratory Go / Modify / Stop Decision Criteria

- **PROCEED (build Stage 1b domain double-dissociation test & consider Stage 2 selective retrieval/reflection or paper scale-up):**
  1. Zero leakage/integrity failures and parse failure rate `≤ 5%`.
  2. Positive `C_bbsiq_matched − C_bbsiq_shuffled` AND positive `C_bbsiq_matched − B_persona` on primary social & 8-scenario ordinal closeness / MAE and person-level correlation $r$, replicated in direction across a majority of non-tied participants (and across both `deepseek-flash` and `mimo-v2.6-flash` if dual-model run is authorized), without degrading filler (`nf`/`pf`) orthogonality.
- **MODIFY / DIAGNOSE (high-value paper angle even if direct injection is imperfect!):**
  1. **Utilization gap:** Real humans show strong `BBSIQ -> RR` signal ($R^2 = 0.149\text{–}0.256$, prospective $r \approx 0.30$), yet the LLM shows `C_bbsiq_matched ≈ B_traits` or `C_bbsiq_matched ≈ C_bbsiq_shuffled` → reveals a concrete, verifiable **LLM behavioral-memory under-utilization / stereotyping failure** on ambiguous social scenarios (check error traces, domain-only `C_bbsiq_social_only`, and whether structured contrast/reflection helps in Stage 2).
  2. **Filler spillover:** `C_bbsiq_matched` improves `ns` but worsens `nf` (over-generalized negativity spillover — directly connected to *The Personalization Trap*!).
- **STOP / PIVOT:** Null/negative across models and domains with no interpretable failure mechanism worth investigating further.
