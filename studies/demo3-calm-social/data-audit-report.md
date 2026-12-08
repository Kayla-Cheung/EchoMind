# Calm Thinking (`BBSIQ -> RR`) Empirical Data & Leakage Audit Report

Date: 2026-12-09  
Status: **OBSERVED AUDIT (Read-only inspection of downloaded OSF tables; zero LLM calls executed; zero participant rows exported).**  
Local raw location (gitignored): `data/local/external/calm-thinking/` (SHA-256 manifest in `data/local/external/calm-thinking/PROVENANCE_MANIFEST.json`).

---

## 1. Provenance, Availability & Licensing Audit

- **Primary source study:** Eberle, J. W., et al. (2024). *Web-Based Interpretation Bias Training to Reduce Anxiety: A Sequential, Multiple-Assignment Randomized Trial*, *Journal of Consulting and Clinical Psychology*, 92(6), 367–384 (`DOI: 10.1037/ccp0000896`).
- **OSF node audit (verified 2026-12-09 via OSF API):**
  - `osf.io/zbd52/` and `osf.io/s8v3h/` (legacy centralized database nodes referenced in `TeachmanLab/MT-Data-CalmThinkingStudy` README) currently return **HTTP 401 Unauthorized**.
  - `osf.io/fy7e6/` (primary RCT public project) is **Public: True** and directly hosts `data/intermediate_clean/*.csv` (`rr.csv`, `bbsiq.csv`, `demographics.csv`, `demographics_race.csv`, `oa.csv`, `dass21_as.csv`, `study.csv`, `participant.csv`, `mental_health_history.csv`) plus `materials/appendices/2024.02.22 MT Calm Appendix Measures v4.2.pdf` and `materials/codebooks/2022.06.10 MT Calm Codebook Measures v3.2.xlsx`.
  - `osf.io/wynxs/` (companion behavioral-engagement study) is **Public: True** under **CC-By Attribution 4.0 International** and hosts bit-for-bit identical copies of `MT Calm Appendix Measures v4.2.pdf` (`SHA-256: 76e6a0736f58d8b3...`, matching `experiments/v05-human-rr/data/rr_v05_source_manifest.json`) and `MT Calm Codebook Measures v3.2.xlsx`.
- **Licensing policy:** Because `fy7e6` reports `License: None`, **no raw participant CSV rows and no verbatim copyrighted/unlicensed story texts are committed to Git**. All raw files stay under gitignored `data/local/external/calm-thinking/`.

---

## 2. Table Inventory, Exclusions & Complete-Case Overlap

| Table (`intermediate_clean/`) | Rows | Unique `participant_id` | Sessions Present |
|---|---:|---:|---|
| `participant.csv` | 1,748 | 1,748 | — (`exclude_analysis == 0`: **1,742**; `== 1`: **6** excluded) |
| `study.csv` | 1,748 | 1,748 | — (`conditioning`: `TRAINING` 441, `CONTROL` 335, `LR_TRAINING` 288, `HR_COACH` 281, `HR_NO_COACH` 263, `NONE` 134 among valid) |
| `demographics.csv` | 1,614 | 1,614 | `preTest`: 1,614 |
| `demographics_race.csv` | 1,756 | 1,615 | — (multi-select race table) |
| `dass21_as.csv` | 7,368 | 1,748 | `Eligibility` (5,620 rows; take latest per `participant_id`), `thirdSession` (703), `fifthSession` (559), `PostFollowUp` (486) |
| `oa.csv` (OASIS) | 5,803 | 1,600 | `preTest` (1,601), `firstSession`–`fifthSession`, `PostFollowUp` (486) |
| `rr.csv` (Recognition Ratings) | 3,259 | 1,524 | `preTest` (1,524), `thirdSession` (693), `fifthSession` (558), `PostFollowUp` (484) |
| `bbsiq.csv` | 3,200 | 1,471 | `preTest` (1,471), `thirdSession` (687), `fifthSession` (559), `PostFollowUp` (483) |

- **Missing-value encoding:** Code `555` = "Prefer not to answer" / skipped across `rr`, `bbsiq`, `oa`, `dass21_as`, and `demographics`; must always be converted to `NaN` prior to analysis or prompt rendering.
- **Merged valid `preTest` cohort (`exclude_analysis == 0`):** `1,465` participants merged across all 6 tables; **`N = 1,292`** are 100% complete on all 36 RR items, all 42 BBSIQ items, all 5 OASIS items, all 7 DASS-21-AS items, and core Demographics (`birth_year`, `gender`, `education`, `employment_stat`, `income`, `marital_stat`).

---

## 3. Empirical Construct Signal Audit (Real Human Data, $N = 1{,}292$)

Before designing LLM prompts, we verified whether real humans' concrete `BBSIQ` interpretations actually carry individual-level signal for `RR` beyond Demographics and abstract clinical anxiety scales (`OASIS`, `DASS-21-AS`).

### 3.1 Person-level correlations & social-vs-physical double dissociation ($N = 1{,}292$)

| Predictor (`preTest`) | `rr_soc_ns` (Social Threat) | `rr_soc_ps` (Social Benign) | `rr_soc_bias` (`ns - ps`) | `rr_phys_ns` (Physical Threat) | `rr_oth_ns` (Other Threat) | `rr_all_ns` | `rr_all_bias` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `oa_total` (OASIS anxiety) | 0.129 | -0.096 | 0.147 | 0.124 | 0.120 | 0.156 | 0.190 |
| `dass_total` (DASS-21 anxiety) | 0.166 | -0.018 | 0.118 | 0.221 | 0.194 | 0.245 | 0.220 |
| **`bb_soc_neg` (4 social BBSIQ)** | **0.402** | **-0.203** | **0.392** | 0.295 | 0.260 | 0.404 | 0.448 |
| `bb_ext_neg` (7 external BBSIQ) | 0.398 | -0.173 | 0.369 | 0.359 | 0.299 | 0.447 | 0.470 |
| **`bb_phys_neg` (7 physical BBSIQ)** | 0.293 | -0.071 | 0.234 | **0.431** | 0.297 | 0.434 | 0.429 |
| `bb_all_neg` (14 BBSIQ threat) | 0.375 | -0.131 | 0.327 | 0.433 | 0.326 | 0.481 | 0.490 |
| `bb_benign` (28 BBSIQ benign) | -0.007 | **+0.255** | -0.174 | 0.043 | 0.117 | 0.059 | -0.130 |

**Key empirical takeaways:**
1. **Concrete scenario history strongly outperforms clinical trait scales:** Abstract anxiety scales (`OASIS`, `DASS-21-AS`) correlate only `r = 0.12–0.17` with ambiguous social threat interpretation (`rr_soc_ns`), whereas concrete `BBSIQ` social-scenario ratings correlate **`r = 0.402`** (`rr_soc_bias`: **`r = 0.392`**).
2. **Clean domain-specific double dissociation:** Social BBSIQ predicts Social RR (`r = 0.402`) much more strongly than Physical RR (`r = 0.295`), while Physical BBSIQ predicts Physical RR (`r = 0.431`) much more strongly than Social RR (`r = 0.293`). Meanwhile, `BBSIQ` benign ratings selectively predict positive social interpretations (`r = +0.255`) with near-zero correlation with negative threat (`r = -0.007`).

### 3.2 5-Fold Cross-Validated Linear Benchmark ($N = 1{,}292$, Ridge $\alpha = 50$)

| Held-Out Human Target | Demographics Only ($R^2$ / MAE) | + Clinical Scales OASIS & DASS ($R^2$ / MAE) | **+ Concrete BBSIQ Memories ($R^2$ / MAE)** | + Both ($R^2$ / MAE) |
|---|---|---|---|---|
| `rr_soc_ns` (Social threat) | `+0.005` / 0.567 | `+0.022` / 0.560 | **`+0.149` / 0.518** | `+0.138` / 0.522 |
| `rr_soc_bias` (Social `ns - ps`) | `-0.023` / 0.890 | `-0.008` / 0.884 | **`+0.142` / 0.797** | `+0.136` / 0.802 |
| `rr_phys_ns` (Physical threat) | `-0.002` / 0.610 | `+0.036` / 0.601 | **`+0.198` / 0.543** | `+0.196` / 0.544 |
| `rr_all_ns` (All threat) | `+0.006` / 0.435 | `+0.052` / 0.427 | **`+0.224` / 0.374** | `+0.220` / 0.376 |
| `rr_all_bias` (All `ns - ps`) | `-0.015` / 0.639 | `+0.033` / 0.620 | **`+0.256` / 0.543** | `+0.252` / 0.541 |

**Critical scientific finding:** On real humans, Demographics alone explain **~0% variance**, adding clinical anxiety trait scales explains only **~0%–3%**, whereas concrete `BBSIQ` scenario memories explain **14%–26% of out-of-sample human variance** (~7×–8× higher than clinical scales). Therefore, if an LLM fails to beat `B_persona` and `B_traits` when given `C_bbsiq_matched`, we will know the bottleneck is **LLM memory utilization**, *not* absence of true human signal!

---

## 4. Prospective `CONTROL` Arm Longitudinal Audit & Leakage Findings

### 4.1 Timing hazard caught at `preTest` — and how the `CONTROL` arm eliminates it
- **Caught hazard:** At `preTest`, 100% of participants completed `BBSIQ` **after** `RR` within the same browser sitting (`median = +3.73 min`, `p10 = 2.40 min`, `p90 = 8.70 min`). Using `preTest BBSIQ -> preTest RR` is therefore concurrent (same-day mood/state shared), not strictly prospective.
- **Clean solution (`CONTROL` arm prospective holdout):** `study.conditioning == "CONTROL"` received neutral psychoeducation (no CBM-I training) and shows **negligible mean drift** from `preTest` to `thirdSession` (median gap **18.4 days**):
  - `Social ns`: `2.838 -> 2.794` (`delta = -0.044`)
  - `Social ps`: `2.511 -> 2.493` (`delta = -0.018`)
  - `Non-noise all ns`: `2.863 -> 2.829` (`delta = -0.034`)
- **Complete prospective sample:** **`N = 152`** `CONTROL` participants have 100% complete `preTest` inputs (`Demographics + OASIS + DASS-21-AS + BBSIQ + preTest RR`) AND 100% complete `thirdSession RR` across all 8 non-noise scenarios.
- **Cross-session prospective signal persists over weeks and months in `CONTROL`:**
  - `preTest -> thirdSession` (`N = 180`, median gap **18.4 days**): Human RR test–retest on social `ns+ps` has `exact = 0.436`, `closeness = 0.749`, `MAE = 0.753`, `r_soc_ns = 0.507`; prospective `preTest BBSIQ -> thirdSession RR` reaches `r(preBBSIQ_soc -> futRR_soc_ns) = 0.292` and `r(preBBSIQ_all -> futRR_all_ns) = 0.307`.
  - `preTest -> fifthSession` (`N = 154`, **35.9 days**): `r(preBBSIQ_all -> futRR_all_ns) = 0.358`.
  - `preTest -> PostFollowUp` (`N = 131`, **103.4 days**): `r(preBBSIQ_soc -> futRR_soc_ns) = 0.284`, `r(preBBSIQ_all -> futRR_all_ns) = 0.321`.
- **Reference baselines on the complete `N = 152` `CONTROL thirdSession` cohort:**
  - `Social target (6 ns+ps)`: Population mode `exact = 0.377, closeness = 0.723` vs. 18-day human retest `exact = 0.431, closeness = 0.747`.
  - `8 non-noise all (32 items)`: Population mode `exact = 0.426, closeness = 0.728` vs. 18-day human retest `exact = 0.496, closeness = 0.777`.

### 4.2 Additional leakage & scope hazards documented
1. **Topical scenario overlap (`BBSIQ #9` vs. `RR noise`):** `BBSIQ #9` (*waking at night to a noise*) closely resembles `RR noise` (*woken at night by a loud noise*). **Mitigation:** Exclude `RR noise` from the primary 8-scenario held-out suite (`wedding`, `meeting_friend`, `lunch`, `job`, `elevator`, `scrape`, `shopping`, `blood_test`) AND exclude `BBSIQ #9` (`jolt_*`) from memory injection for total topical cleanliness (`13` BBSIQ scenarios -> `8` non-overlapping RR scenarios).
2. **Never leak `preTest RR` into inputs:** In prospective `CONTROL` evaluation (`preTest -> thirdSession`), `preTest RR` is strictly reserved as the **human test–retest benchmark** and NEVER supplied to any LLM arm.
3. **Never leak `ns`/`ps`/`nf`/`pf` labels into prompts:** Present each RR scenario's 4 interpretations in source order labeled neutrally `1`–`4` (`r1`–`r4`), mapping back to `ns`/`ps`/`nf`/`pf` strictly post-hoc during scoring.
4. **Clinical population boundary:** Calm Thinking enrolled adults with moderate-to-severe baseline anxiety (`DASS-21-AS` eligibility screen). All claims must explicitly specify *anxious-adult ambiguous scenario interpretation*, never general-population representativeness or clinical diagnosis.
5. **Prior aggregate exposure (`v05-human-rr`):** Aggregate `preTest` `rr.csv` distributions were inspected in `v05-human-rr` (`rr_aggregate_profile_2026-11-24.md`); no individual-level `BBSIQ -> RR` prediction or `CONTROL thirdSession` analysis had been run prior to this audit. All Stage 1 findings remain explicitly labeled **exploratory**.
