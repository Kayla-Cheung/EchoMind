# demo3-memory-injection Protocol v1 (Stage 1 Core Pilot)

Status: **DRAFT (Pre-Execution Gate — awaiting researcher approval before any paid API calls)**.  
Purpose: **Exploratory feasibility pilot** (not preregistered; small pilot estimates are exploratory and not paper-level evidence).  
Owner and date: EchoMind Researcher / Antigravity implementation, 2026-12-08.  
Prior data/results already seen:
- Prior EchoMind workbench/v0.3/v0.4/v0.5/rr-isolation snapshots (frozen under `experiments/`; unrelated to Twin-2K-500).
- Aggregate schema and item-level summary statistics of `LLM-Digital-Twin/Twin-2K-500` (`question_catalog.json`, `wave1_3_response.csv`, `wave4_response.csv`) were inspected on 2026-12-08 strictly for schema verification, missingness, leakage identification, and item-format audit. No pilot participant predictions have been run, no model tuning has been performed, and `confirm_holdout` participants remain unexposed.
Registration URL and timestamp, if any: none (exploratory pilot).

---

## 1. Question and Claim Boundary

### Primary research question
Does directly injecting a real person's earlier behavioral history (`Wave 1–3` economic decision choices and own-words decision thought listings) improve an LLM's individual-level predictions of that same person's held-out `Wave 4` decisions, compared with:
1. a **demographic persona-only** control (`B_persona`), and
2. a **length-, task-, and format-matched shuffled-person memory** control (`C_econ_shuffled`)?

### Construct and operational definition
- **Target construct:** Matched-individual behavioral prediction fidelity on observed human `Wave 4` choices (two weeks after `Wave 3`).
- **Explicit boundary distinctions:**
  - *Matched-individual fidelity* is distinct from **population-level aggregate fit** (a model can match population means while having near-zero individual-level informedness), **plausible roleplay**, **normative/textbook correctness** (we score agreement with observed human choices, not normatively "rational" choices), and **internal persona consistency**.
  - Stage 1 intentionally uses **direct behavioral memory injection** without retrieval, reflection, or stochastic top-$k$ noise. Complex memory architectures are deferred to Stage 2 and gated strictly on Stage 1 showing a credible individual-level signal.

### What result would count against the hypothesis
Any of the following observed on the Stage 1 pilot (`N = 30` participants × `16` items):
1. `C_econ_matched` fails to outperform `C_econ_shuffled` on participant-clustered held-out exact-match accuracy, normalized ordinal closeness, or binary informedness $J$ (indicating no person-specific behavioral signal beyond generic in-context humanization / prompt-length artifacts).
2. `C_econ_matched` fails to outperform `B_persona` (or lowers accuracy relative to `B_persona`, consistent with a personalization/interference trap).
3. Apparent gains are driven solely by demographic overlap on policy items while behavioral/pricing domains show null or negative matched-vs-shuffled deltas.
4. High parse-failure rate (`> 5%`), prompt-order/budget confounds, or any leakage check failure.

### What this design cannot establish
- Cannot establish a paper-level claim, broad generalization across all LLM families, or human psychological equivalence.
- Cannot isolate whether retrieval, reflection, or noisy top-$k$ improves upon direct injection (those belong strictly to Stage 2 if Stage 1 succeeds).
- Cannot treat Wave 1–3 → Wave 4 human test–retest agreement as an absolute ceiling (human repeat agreement is a noisy empirical reference, not a universal upper bound).

---

## 2. Dataset Audit and Leakage Prevention

### Audited local and candidate datasets
1. **Existing local EchoMind datasets (`data/human_benchmarks/`, `human-analysis/data/raw/rr.csv`):**
   - `buttner2025_jpsp` (ostracism experiments), `ren2021_pspb` (solitude experiments), `cui2025_ncs` (LLM replication meta-dataset of group effect sizes), `SERSAI/SERSI` (adolescent pictorial interpretation bias), and Calm Thinking `rr.csv` (36 Recognition Ratings per session, previously exposed in v0.5). None provide a leak-free, multi-domain personal behavioral history paired with diverse held-out individual decisions and two-week retest.
2. **Selected Stage 1 primary benchmark — `LLM-Digital-Twin/Twin-2K-500` (Hugging Face, CC BY 4.0):**
   - Verified revision: `f883165a3026fde855dfd448e0cd16443ab257b6` (saved locally under gitignored `data/local/external/twin-2k-500/` with SHA-256 `PROVENANCE_MANIFEST.json`).
   - `N = 2,058` US adults, 100% matched across Waves 1–3 and Wave 4 (two-week gap).
   - Natural temporal/task separation: `wave1_3_persona_json` (161 answerable QIDs, 634 columns: Demographics, Personality, Cognitive tests, Forward Flow, Economic preferences) vs. `wave4_Q_wave4_A` (84 answerable QIDs, 126 columns: heuristics & biases + 40 pricing binary choices), plus `wave4_Q_wave1_3_A` (human Wave 1–3 answers to the same Wave 4 items for two-week test–retest reference).

### Identified data leakage & stimulus-integrity vectors (enforced programmatically)
1. **CRITICAL — `wave1_3_response.csv` embeds all 126 Wave 4 columns:** Loading `wave1_3_response.csv` unfiltered leaks every participant's exact Wave 1–3 answer to every Wave 4 target item. **Mitigation:** Load strictly from `wave_split` per-participant JSON (`wave1_3_persona_json` vs. `wave4_Q_wave4_A`), enforce an explicit block/QID whitelist, and run an automated zero-overlap assertion (`memory_qids.isdisjoint(heldout_qids)` and `memory_columns.isdisjoint(heldout_columns)`).
2. **CRITICAL — Participant-specific randomized prices in Pricing items (`QID9_1`–`QID9_40`):** `Twin-2K-500` randomizes grocery prices (0%–200% of regular price) per participant (`Toubia et al., 2025`, Appendix A.8), whereas `question_catalog.json` stores only the first participant's `QuestionText`. Using `question_catalog.json` + `wave4_response.csv` would show models the wrong prices! **Mitigation:** Read each participant's exact target question text and options directly from `wave_split` (`wave4_Q_wave4_A`), stripping the `Answers` field before prompt rendering, and verify in `audit-data` that pricing texts vary across participants.
3. **Within-Wave-4 target coupling:** `QID287` (personal policy support) pairs with `QID290` (estimated public support for the same 10 policies), and `QID288` (benefit ratings) pairs with `QID289` (risk ratings for the same 4 products). **Mitigation:** Evaluate every held-out item in an **independent single-item API call** (no multi-turn carryover), exclude `QID290`, and select non-overlapping products for `QID288_2` (alcohol benefit) vs. `QID289_4` (pesticide risk).
4. **Duplicate QIDs in catalog (`QID268–272`, `QID275–279`):** Reused across Cognitive tests and Personality/Economic preferences with different types. **Mitigation:** Index records by `(block_name, question_id, question_type, column_id)`, never bare `QuestionID`.
5. **Bipolar multiple-price-list encoding (`Columns: ['1', '2']`):** Verified empirically (`QID84_4`: 96.4% choose `1` = left option; `QID84_12`: 97.0% choose `2` = right option; `QID250_1/14` consistent). **Mitigation:** Render every Bipolar choice explicitly as `Selected: <chosen option text> (over <unchosen option text>)`.
6. **Pretraining contamination & normative collapse:** Famous textbook biases (e.g., probability matching, anchoring trivia) suffer from LLM normative collapse. **Mitigation:** Include high-entropy pricing choices, economic risk/decision heuristics, and ordinal ratings; always evaluate against `A_base`, population majority, and `C_econ_shuffled`.

---

## 3. Materials, Units, Split Freeze, and Conditions

### Units and clustering
- **Experimental / randomization / clustering unit:** Participant (`pid`).
- **Observation unit:** `(participant_id, heldout_item_id, arm_id)` — each evaluated in an independent single-item call.
- **Dependence:** The 16 held-out items per participant are nested within participant; all uncertainty intervals and significance checks cluster at the participant level (never item-level pseudoreplication).

### Deterministic participant split freeze (`twin2k500-split-v1`)
All `N = 2,058` eligible participants (100% complete on all 14 Demographics, 176 Economic Preferences choices, and all 16 held-out Wave 4 items) are deterministically hashed via `SHA-256("twin2k500-split-v1:" + pid)` and sorted into three strictly disjoint cohorts:
- **`dev_smoke` (100 participants):** Engineering smoke tests, prompt/parser verification, optional tiny connectivity checks. Excluded from pilot and confirmatory analyses.
- **`pilot_pool` (200 participants; Stage 1 uses the first `N = 30`):** Exploratory Stage 1 pilot (`N = 30` participants × `16` items = `480` participant-item pairs per arm).
- **`confirm_holdout` (1,758 participants):** Strictly locked and unexposed; reserved for future confirmatory evaluation if Stage 1 passes Go/No-Go.

*(Note: When running strictly on local `wave_persona_chunk_001.parquet` (~294 participants), the splitter deterministically selects eligible `dev_smoke` and `pilot` cohorts from the available chunk while tagging `cohort_source` and keeping `confirm_holdout` disjoint; for full 2,058-person cohort sampling, all 7 `wave_split` chunks can be loaded transparently with the same hash function.)*

### Stage 1 condition matrix

| Arm ID | Preset | Supplied Context (from `wave1_3_persona_json` ONLY) | Measured Est. Input Tokens / Call | Scientific Purpose |
|---|---|---|---|---|
| `A_base` | Core | Target held-out question + numbered options only | ~298 | Unconditioned LLM population/normative prior |
| `B_persona` | Core | Target participant's 14 Demographics (`QID11`–`QID24`) + target question | ~675 | Demographic persona-only control |
| `C_econ_matched` | Core | Target participant's 14 Demographics + **target participant's OWN** Wave 1–3 `Economic preferences` (33–34 behavioral tasks: Ultimatum, Mental Accounting, Discounting, Present Bias, Risk/Loss Aversion, Trust Game + thought listings, Dictator Game + thought listing; explicit Bipolar choice text; zero truncation) | ~5,994 | Primary test arm: real personal behavioral memory injection |
| `C_econ_shuffled` | Core | Target participant's 14 Demographics + **length-matched donor participant's** Wave 1–3 `Economic preferences` (strict derangement `donor_pid != target_pid`, exact bijection over cohort; mean abs diff 31.7 chars on 30-person pilot) | ~5,994 | Specificity control: isolates matched-person signal (`C − C_shuf`) from generic in-context humanization / format / length (`C_shuf − B`) |
| `C_full_matched` | Extended (optional) | Target participant's 14 Demographics + ALL 634 non-Wave-4 Wave 1–3 items (`Economic preferences` + `Personality` + `Cognitive tests` + `Forward Flow`; zero truncation) | ~18,385 | Optional scope diagnostic: tests whether broader personal history unlocks gains if `C_econ` is scope-limited |
| `C_full_shuffled` | Extended (optional) | Target participant's 14 Demographics + length-matched donor's full non-Wave-4 Wave 1–3 history (mean abs diff 62.4 chars on 30-person pilot) | ~18,385 | Matched specificity control for `C_full_matched` |

### Shuffled-person donor pairing rule
Within each evaluated participant cohort, sort participants by `(memory_char_length, sha256(seed + ":" + pid))` and pair adjacent participants into length-matched swap blocks (2-cycles `(0<->1, 2<->3, ...)`; if odd count, final 3-cycle `(n-3 -> n-2 -> n-1 -> n-3)`). This guarantees:
1. `donor_pid != target_pid` for every participant (zero self-matches).
2. Exact bijection: every participant's memory appears once in `matched` and once in `shuffled` (identical marginal memory distribution).
3. Minimal prompt-length discrepancy between matched and shuffled arms (audited automatically before execution).
4. Target demographics remain the target participant's own demographics in `C_*_shuffled` so `C_matched − C_shuffled` holds demographics, format, and length strictly constant.

### Held-out target item suite (`M = 16` items per participant, 3 domains)
All 16 items are discrete single-select items with unambiguous integer choice indices `1..K` and 100% completeness across all 2,058 participants:
- **Domain 1 — Behavioral Economics & Decision Heuristics (6 items):**
  1. `QID291` — Omission Bias / Flu Vaccine (4-point ordinal, universal)
  2. `QID196` — Denominator Neglect / Marble Trays (binary, universal)
  3. `allais` — Participant's assigned arm: `QID192` (Form 1) or `QID193` (Form 2) (binary, between-subject)
  4. `abs_rel_savings` — Participant's assigned arm: `QID183` (calculator) or `QID184` (jacket) (binary, between-subject)
  5. `disease_framing` — Participant's assigned arm: `QID157` (gain) or `QID158` (loss) (6-point ordinal, between-subject)
  6. `wta_wtp` — Participant's assigned arm: `QID189`, `QID190`, or `QID191` (10-point ordinal, between-subject)
- **Domain 2 — Consumer Pricing Decisions (6 universal binary items, participant-specific randomized prices from `wave_split`):**
  7. `QID9_1` (Dairy Products), 8. `QID9_6` (Potato Chips), 9. `QID9_14` (Cleaning Supplies), 10. `QID9_19` (Coffee), 11. `QID9_33` (Batteries), 12. `QID9_39` (Ice Cream).
- **Domain 3 — Risk/Benefit Perception & Policy Attitudes (4 universal ordinal Likert items):**
  13. `QID288_2` — Perceived benefit of alcoholic beverages (7-point Likert)
  14. `QID289_4` — Perceived risk of pesticides (7-point Likert)
  15. `QID287_1` — Support/oppose carbon emissions tax (5-point Likert; demographic-strong diagnostic)
  16. `QID287_4` — Support/oppose Medicare for All (5-point Likert; demographic-strong diagnostic)

### Prompt format, decoding, and parsing contract
- **System prompt:** Fixed neutral prediction framing ("Predict the single option this specific survey participant most likely selected... Return ONLY valid JSON `{\"choice\": <integer>}` where `<integer>` is between 1 and K. Do not add commentary or default to textbook/normative answers if the participant's background suggests otherwise.").
- **Memory formatting:** Each injected Wave 1–3 record carries a deterministic `memory_id` (`[M001]`, `[M002]`, ...) in fixed canonical survey order (no retrieval re-ranking in Stage 1).
- **Fixed decoding:** `temperature = 0.0`, `thinking = "disabled"` (verified supported on both `deepseek-flash` and `mimo-v2.6-flash` in `model_client.py`), `max_tokens = 1200` (`evaluator=True` JSON mode where supported).
- **Call ordering for caching & reproducibility:** Group requests by `(arm_id, participant_id)` so identical participant memory prefixes qualify for automatic provider prompt caching without altering prompts, while logging `order_index` and exact `prompt_sha256` per call.
- **Strict parser:** Accepts ONLY valid JSON object containing integer `choice` in `[1, K]` (with fallback extraction of a clean JSON block if wrapped in markdown fences, flagged as `parsed_fenced`). Out-of-range, ambiguous, empty, or non-JSON responses are logged as `parse_error` and NEVER coerced or regenerated.

---

## 4. Sampling, Budget, and Stop Rules

### Proposed Stage 1 pilot sample size
- **Primary recommendation:** `N = 30` participants (`pilot_pool` first 30) × `16` held-out items = **`480` participant-item pairs per arm**.
- **Precision rationale:** With 16 items/person and typical participant-level paired delta `SD ≈ 0.12`, `N = 30` yields participant-clustered `SE ≈ 0.022` (95% CI half-width `±4.3 pp`), providing ~80% power to detect a `≥ 6 pp` individual-level accuracy gain while remaining ultra-cheap. (Compare with `N = 6`: 1 flipped item shifts accuracy by 4.2 pp.)

### Verified provider pricing (checked 2026-12-08) and estimated API cost
Both `DEEPSEEK_API_KEY` and `MIMO_API_KEY` are currently configured in the local environment and validated in `model_client.py`:
- **`deepseek-flash`** (`DeepSeek-V4.1-Flash`, official `api-docs.deepseek.com` pricing): Peak input miss `$0.30/1M`, cache hit `$0.006/1M`, output `$1.20/1M`; Off-peak exactly 50% (`$0.15 / $0.003 / $0.60`).
- **`mimo-v2.6-flash`** (`Xiaomi MiMo`, official `mimo.mi.com` pricing): Real-time input miss `$0.14/1M`, cache hit `$0.0028/1M`, output `$0.28/1M`.

| Configuration (`N = 30 × 16 = 480` items/arm) | Calls | Measured Est. Input Tokens (No Cache) | Worst-Case No-Cache (`deepseek-flash` Peak / Off-Peak) | Est. w/ Prefix Cache (`deepseek-flash` Peak / Off-Peak) | Worst-Case No-Cache / Cached (`mimo-v2.6-flash`) |
|---|---|---|---|---|---|
| **Stage 1 Core (4 arms: `A`, `B`, `C_econ`, `C_econ_shuf`)** | 1,920 | 6.22M | **$1.97 / $0.99 USD** | ~$0.71 / ~$0.35 USD | **$0.90 / ~$0.31 USD** |
| **Stage 1 Extended (6 arms: Core + `C_full`, `C_full_shuf`)** | 2,880 | 23.87M | **$7.32 / $3.66 USD** | ~$1.84 / ~$0.92 USD | **$3.38 / ~$0.82 USD** |

*(Exact per-run token and USD estimates were measured directly on the frozen 30-person `pilot_pool` schedule from `wave_persona_chunk_001.parquet` via `demo3_runner.py plan`.)*

### Stop rules and safety gates
1. **Explicit live gate:** `--mode live --confirm-live --max-usd <cap>` required; default mode is `--mode mock` (`is_mock=1`). `ECHOMIND_OFFLINE=1` unconditionally blocks live HTTP calls.
2. **Auth/HTTP abort:** Immediate stop on authentication error (`401`/`403`) or repeated unrecoverable provider errors.
3. **Parse-failure abort:** Automatically halt live run if rolling parse-failure rate exceeds `5%` after the first 50 calls.
4. **Hard budget cap:** Track cumulative actual token usage (fallback to conservative char estimate if usage missing) and halt cleanly before exceeding `--max-usd`.
5. **Immutable evidence:** Every request, raw response, parse error, model version, system fingerprint, token count, memory IDs, and prompt SHA-256 is written to `data/local/raw/<run-id>/pilot.sqlite3`; mock and live rows cannot share a database.

---

## 5. Execution Gate and Stage 2 Deferral

- **Current gate status:** Offline smoke tests and leakage audits complete; **NO paid API calls executed**.
- **Stage 2 (deferred):** Selective retrieval (`D_topk`, `D_rand`, `D_mmr`), evidence-grounded reflection citing memory IDs (`E`), and controlled stochastic selection (`F`) will NOT be built or executed unless Stage 1 demonstrates credible matched-vs-shuffled and matched-vs-persona signal under this protocol.
- All timestamped deviations must be logged in `studies/demo3-memory-injection/decision-log.md`.
