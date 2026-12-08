# demo3-calm-social Protocol v1 (Stage 1 Ambiguous Social Memory-Injection Pilot)

Status: **DRAFT_DESIGN_COMPLETE (Pre-Execution — awaiting researcher authorization; zero live API calls executed).**  
Purpose: **Exploratory Stage 1 feasibility pilot** testing direct personal behavioral memory injection on real human ambiguous social & everyday scenarios.  
Owner and date: EchoMind Researcher / Antigravity design & audit, 2026-12-09.  
Prior data/results already seen:
- Aggregate `preTest` `rr.csv` distribution summary from `v05-human-rr` (2026-11-24).
- Aggregate construct-validity and control-arm completeness audit in [data-audit-report.md](data-audit-report.md) (2026-12-09). No LLM predictions have been generated, no prompts have been tuned on participants, and `confirm_holdout` remains strictly unexposed.
Registration URL and timestamp, if any: none (exploratory feasibility pilot).

---

## 1. Question and Claim Boundary

### Primary research question
On **ambiguous social and everyday scenarios** (`Calm Thinking` Recognition Ratings, `RR`), does directly injecting a real person's **concrete prior interpretations of OTHER ambiguous scenarios (`preTest BBSIQ`)** improve LLM predictions of that same person's **future held-out interpretations (`thirdSession RR`, ~18 days later in the un-trained `CONTROL` arm)** compared with:
1. unconditioned base LLM (`A_base`),
2. demographic persona-only (`B_persona`),
3. demographics + **abstract clinical anxiety trait scales** (`B_traits`: `OASIS` + `DASS-21-AS`), and
4. a **length-, task-, and format-matched shuffled-person memory control** (`C_bbsiq_shuffled`)?

### Construct and operational definition
- **Target construct:** Matched-individual prediction of observed human `1–4` ordinal similarity ratings (`1 = Very different`, `2 = Different`, `3 = Similar`, `4 = Very similar`) on ambiguous social and everyday stories, plus derived individual threat bias (`ns - ps`).
- **Explicit claim boundaries:**
  - `RR` ratings measure **semantic/situational interpretation similarity**, NOT clinical diagnosis, emotion intensity, or open-ended real-world behavior.
  - Calm Thinking participants are **anxious adults** (moderate-to-severe baseline anxiety inclusion criterion), not a representative general population sample.
  - Stage 1 uses **direct, lossless injection** (~1,500 tokens total, 0% truncation). Selective retrieval, evidence-cited reflection, and stochastic top-$k$ are explicitly deferred to Stage 2 pending Stage 1 signal.

### What result would count against the hypothesis
1. `C_bbsiq_matched` fails to outperform `C_bbsiq_shuffled` on participant-clustered ordinal closeness, MAE, and person-level correlation $r$ (no matched-person specificity beyond generic "anxious respondent" framing).
2. `C_bbsiq_matched` fails to outperform `B_traits` (indicating that although real humans' concrete `BBSIQ` memories carry 7× more signal than clinical scales [$R^2 = 0.149$ vs. $0.022$], the LLM cannot extract that behavioral signal better than coarse anxiety labels).
3. `C_bbsiq_matched` improves negative threat ratings (`ns`) only by indiscriminately inflating negative filler ratings (`nf`) — failing the filler-orthogonality guard.

---

## 2. Materials, Units, Split Freeze, and Controls

### Units and dependence
- **Experimental / clustering unit:** Participant (`participant_id`).
- **Observation unit:** `(participant_id, rr_scenario, arm_id)` — 1 stateless API call per scenario returning the 4 sentence ratings (`1..4`) for that story (matching the human UX where one story's 4 interpretations appear together, while keeping different stories strictly isolated across calls).
- **Dependence:** The 8 scenarios (32 ratings) per participant are nested within participant; all confidence intervals and paired tests cluster at the participant level.

### Cohort & deterministic split freeze (`calm-social-ctrl-split-v1`)
- **Primary prospective cohort:** All **`N = 152`** valid (`exclude_analysis == 0`) `CONTROL` (psychoeducation, no CBM-I training) participants who are 100% complete on all `preTest` inputs (`Demographics`, `OASIS`, `DASS-21-AS`, `BBSIQ`, `preTest RR`) AND all 8 non-noise `thirdSession RR` scenarios (median time gap **18.4 days**, negligible drift `delta_soc_ns = -0.044`).
- Deterministic salted SHA-256 partition of the 152 complete `CONTROL` participants:
  - **`dev_smoke` (`N = 16`):** Offline smoke tests, parser verification, optional tiny connectivity check. Excluded from pilot and confirmatory analyses.
  - **`pilot` (`N = 40`):** Stage 1 exploratory pilot (`40` participants × `8` scenarios = `320` scenario calls = `1,280` ratings per arm).
  - **`confirm_holdout` (`N = 96`):** Strictly locked and unexposed; reserved for confirmatory scaling if Stage 1 passes Go/No-Go.
- **Secondary scale-up pool (untouched in Stage 1):** The remaining **`N = 1,140`** complete non-`CONTROL` `preTest` participants (`preTest BBSIQ -> preTest RR`) are preserved untouched for potential cross-task paper-scale replication, transparently flagging the 3.7-minute same-session timing difference.

### Leakage prevention rules (programmatically enforced)
1. **Strict temporal isolation:** Every injected input comes from `Eligibility` (`DASS-21-AS`) or `preTest` (`Demographics`, `OASIS`, `BBSIQ`). Target labels come strictly from `thirdSession RR` (~18 days later).
2. **`preTest RR` strictly excluded from all LLM inputs:** Reserved solely for computing the 18-day human test–retest reference.
3. **Topical overlap removal:** Both `RR noise` (target) and `BBSIQ #9 jolt_*` (memory) are excluded so **zero** memory scenarios share a night-noise theme with any target scenario (`13` BBSIQ scenarios -> `8` RR scenarios).
4. **Missing code `555` & `exclude_analysis == 1` excluded** prior to split freeze.
5. **Condition-blind prompts:** Never reveal `ns`/`ps`/`nf`/`pf` labels, clinical group names, or "shuffled" labels to the LLM.

---

## 3. Stage 1 Condition Matrix (5 Core Arms)

| Arm ID | Context Supplied (Strictly `Eligibility` / `preTest`) | Est. Input Tokens / Call | Scientific Role |
|---|---|---:|---|
| **`A_base`** | Target `RR` story + 4 numbered interpretations only | ~280 | Unconditioned LLM prior baseline |
| **`B_persona`** | Target `preTest` Demographics (9 fields: birth year/age, gender, race, ethnicity, country, education, marital status, employment, income) | ~420 | Demographic persona-only control (human 5-fold CV $R^2 \approx 0.005$) |
| **`B_traits`** | Target `preTest` Demographics + **Abstract Clinical/Symptom Scales** (`preTest` OASIS 5 items + `Eligibility` DASS-21-AS 7 items) | ~800 | Abstract psychometric description control (human 5-fold CV $R^2 \approx 0.022$) |
| **`C_bbsiq_matched`** | Target `preTest` Demographics + **target person's OWN `preTest` BBSIQ responses** across 13 non-overlapping ambiguous everyday/social & physical scenarios (39 concrete ratings, `0`–`4` likelihood scale, 0% truncation) | ~1,500 | Primary test arm: concrete personal ambiguous-scenario behavioral memory (human 5-fold CV $R^2 \approx 0.149\text{–}0.256$) |
| **`C_bbsiq_shuffled`** | Target `preTest` **OWN** Demographics + **length-matched donor participant's** `preTest` BBSIQ responses (13 scenarios, exact derangement bijection `donor_pid != target_pid`, identical prompt template & format) | ~1,500 | Critical specificity control: isolates matched-person signal (`C_matched - C_shuffled`) from generic anxious-respondent / format calibration (`C_shuffled - B_persona`) |

### Optional Stage 1b Mechanism Diagnostics (Deferred until Stage 1 core signal is observed)
If Stage 1 shows credible `C_bbsiq_matched > C_bbsiq_shuffled` and `C_bbsiq_matched > B_traits`:
- **`C_bbsiq_social_only`** (4 pure social BBSIQ scenarios: dinner visitors, shop assistant, DIY friend criticism, party stranger) vs. **`C_bbsiq_physical_only`** (7 physical BBSIQ scenarios) — directly tests whether LLMs reproduce the **human social-vs-physical double dissociation** ($r = 0.402$ vs. $0.295$)!
- **`C_traits_plus_bbsiq`** (`B_traits` + `C_bbsiq_matched`) — tests whether abstract clinical scales add anything or cause stereotyping interference when combined with concrete scenario memories.

### Shuffled-person donor pairing rule
Sort the 40 pilot participants by `(bbsiq_memory_char_len, sha256(seed + ":" + pid))` and swap adjacent pairs `(0<->1, 2<->3, ...)`. Guarantees `0` self-matches, exact bijection (identical marginal memory distribution across matched and shuffled arms), near-zero prompt-length difference, and identical target Demographics across `B_persona`, `C_bbsiq_matched`, and `C_bbsiq_shuffled`.

---

## 4. Target Scenarios, Prompt Format & Parsing Contract

### Held-out target suite (`8` non-noise RR scenarios × 4 interpretations = `32` ordinal 1–4 ratings/person)
- **Primary Target Domain — 3 Ambiguous Social Scenarios (`12` ratings: `6` `ns`/`ps` + `6` `nf`/`pf`):**
  1. `wedding` (audience laughs during your wedding speech)
  2. `meeting_friend` (friend is late at bar)
  3. `lunch` (friend looks at you after you drop lettuce)
- **Secondary Cross-Domain Control — 5 Non-Social Ambiguous Scenarios (`20` ratings: `10` `ns`/`ps` + `10` `nf`/`pf`):**
  - Physical health: `scrape`, `shopping`, `blood_test`
  - Other threat: `elevator`, `job`
- **Excluded for topical cleanliness:** `noise` (overlaps with `BBSIQ #9`).

### Prompting, decoding & strict parsing
- **Independent per-scenario calls:** Each call supplies the participant's arm-specific prefix (fixed across all 8 stories for automatic prefix caching) followed by **one** RR story (from local `calm_rr_v42.json` / Appendix v4.2) and its 4 candidate interpretations in source order numbered `1`–`4` (without `ns`/`ps`/`nf`/`pf` labels).
- **Fixed decoding:** `temperature = 0.0`, `thinking = "disabled"`, JSON-only output `{"1": <1-4>, "2": <1-4>, "3": <1-4>, "4": <1-4>}`.
- **Strict parser:** Accepts ONLY a valid JSON object containing keys `"1"`, `"2"`, `"3"`, `"4"` with integer values in `{1, 2, 3, 4}` (rejecting booleans, floats, missing keys, or out-of-range integers). Failed parses are logged raw and scored as parse errors without guessing or regenerating.
- **Provenance logging:** Isolated SQLite database (`data/local/raw/<run-id>/pilot.sqlite3`) logging `participant_id`, `donor_pid`, `arm_id`, `scenario_id`, `memory_ids_json`, `prompt_sha256`, `model`, `response_model`, `system_fingerprint`, `raw_response`, `parsed_ratings_json`, `parse_status`, `ground_truth_s3`, `human_retest_pre`, token/cached usage, latency, and `is_mock` flag (strictly refusing mixed mock+live databases).

---

## 5. Sample Size, Precision & Verified API Cost Estimate

- **Sample size:** `N = 40` prospective `CONTROL` participants × `8` scenarios = **`320` calls/arm** (`1,280` ratings/arm; **`1,600` total calls** across all 5 arms). With `N = 40` clustered participants, standard error of paired person-level closeness/MAE deltas is ~1.5–2.0 pp (well-powered for a fast exploratory signal check while leaving `N = 96` untouched in `confirm_holdout`).
- **Estimated token volume (all 5 arms, 1,600 calls):**
  - Worst-case no-cache input tokens: `(280 + 420 + 800 + 1,500 + 1,500) × 320` = **`1.44M` input tokens** (`~0.10M` output tokens at ~60 tokens/call).
  - With participant-grouped prefix caching (calls 2–8 hit cache on the ~1,200-token `BBSIQ` prefix): ~60%–75% of `C` input tokens hit cache.
- **Estimated API cost (verified 2026-12-08 official provider rates; keys currently configured for `deepseek-flash` and `mimo-v2.6-flash`):**

| Model (`N = 40 × 8`, 5 arms = 1,600 calls) | Worst-Case No-Cache USD | Est. w/ Prefix Cache USD | Suggested `--max-usd` Cap |
|---|---:|---:|---:|
| **`deepseek-flash` (Peak)** (`$0.30 / $0.006 / $1.20` per 1M) | **\$0.55** | **~\$0.25** | \$1.50 |
| **`deepseek-flash` (Off-Peak)** (`$0.15 / $0.003 / $0.60` per 1M) | **\$0.28** | **~\$0.13** | \$1.00 |
| **`mimo-v2.6-flash` (Real-Time)** (`$0.14 / $0.0028 / $0.28` per 1M) | **\$0.23** | **~\$0.10** | \$1.00 |

- **Dual-model feasibility:** Running **both** `deepseek-flash` and `mimo-v2.6-flash` across all 5 arms costs **under \$0.80 total** worst-case no-cache (and ~\$0.35 cached), immediately eliminating single-model risk!

### Stop rules & execution gates
1. Live execution requires `--mode live --confirm-live --max-usd <cap>` and unset `ECHOMIND_OFFLINE`.
2. Immediate abort on `401`/`403` auth errors, cumulative spend `>= --max-usd`, or rolling parse-failure rate `> 5%` after 50 calls.
3. No paid runs until the researcher explicitly approves this protocol and requests implementation + execution.
