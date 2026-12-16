# Demo 4 Analysis Plan v1 — HugAgent `top-k + reflection` Pilot

Status: **DRAFT (Pre-Execution — locked prior to any live API calls).**

## 1. Accounting and Denominators

Every analysis report prints a mandatory accounting table per arm BEFORE metric comparisons:
- Planned items, completed HTTP calls, API errors, valid parsed responses (within valid scale `[lo, hi]`), out-of-range / unparseable responses (`parse_error`), and frozen reflection generation count/cost.
- **Primary denominator (intent-to-evaluate):** All planned items. Unparsed or API-error items receive `hit = 0` and penalty `error = 2 × MAE_MAX = 6.0` (matching official `hugagent_eval.py`, never silently dropped).
- **MOCK guard:** Refuses mixed mock + live SQLite databases and stamps mock reports `MOCK_ONLY_NOT_EMPIRICAL_EVIDENCE`.

## 2. Metrics (100% Aligned with Official HugAgent `hugagent_eval.py`)

For each domain (`healthcare`, `surveillance`, `zoning`) and macro-averaged across domains:
1. **BDU Tolerance Accuracy (`bdu_acc`, % ↑):** `|pred − truth| ≤ 2` on 1–10 `opinion` items; `|pred − truth| ≤ 1` on 1–5 `reason_evaluation` items.
2. **BDU 5-Point Normalized MAE (`bdu_mae`, ↓):** `|pred − truth| / 2` on 1–10 items; `|pred − truth|` on 1–5 items.
3. **BDU Directional Accuracy (`bdu_dir_acc`, % ↑):** For each participant with a baseline opinion item (`3.1` healthcare, `2.1` surveillance, `1.1` zoning), evaluates whether predicted shift `dp` matches true shift `dy` (`λ = 0.3` change-detection + `0.7` sign accuracy).
4. **BSI Accuracy (`bsi_acc`, % ↑) & ATI (0–100):** Supported whenever BSI items are included.
5. **Prompt Token Cost & Efficiency:** Mean input tokens per call, total estimated/actual USD, and retrieval intra-set redundancy (`mean pairwise cosine`).

## 3. Primary Paired Contrasts & Participant-Clustered Uncertainty

All inferential CIs use **whole-person paired bootstrap** (`B = 5,000` resamples over `participant_id`, fixed seed) on participant-averaged metrics (`bdu_acc` and `bdu_mae`):
1. `E_topk_reflection − C_vanilla_topk` — Overall gain of improved `top-k + reflection` over vanilla Embedding RAG.
2. `D_improved_topk − C_vanilla_topk` — Isolated gain of vector-space MMR + boundary-contrast selection.
3. `E_topk_reflection − D_improved_topk` — Isolated gain (or harm!) of adding frozen evidence-grounded reflection.
4. `E_topk_reflection − E_shuffled_control` — Person-specificity check (must be clearly positive).
5. `E_topk_reflection − B_full_context` — Head-to-head test against full interview context.
6. `B_full_context − A_demo_only` — Sanity check that interview memory carries real signal on the chosen model.

## 4. Fast-Fail Go / Modify / Stop Decision Rules

- **GO (optimize & scale to `confirm_holdout` + full BSI/BDU ATI):**
  - Zero leakage, parse error `≤ 5%`, `E_topk_reflection > C_vanilla_topk`, `E_topk_reflection > E_shuffled_control`, AND `E_topk_reflection ≥ B_full_context` (or within `1 pt` at `< 50%` of Full Context tokens with lower MAE or higher directional accuracy), with majority of non-tied participants improving.
- **MODIFY / INSPECT:**
  - `D_improved_topk > C_vanilla_topk` while `E_topk_reflection < D_improved_topk` → vector-space selection works, reflection hurts (drop or revise reflection before scaling!).
  - `E_topk_reflection > C_vanilla_topk` but still trails `B_full_context` materially → test whether increasing `k` (`k = 8`) or shifting to a genuinely long-horizon benchmark (`OmniBehavior`) unlocks the retrieval advantage.
- **STOP / PIVOT:**
  - `E_topk_reflection ≤ C_vanilla_topk` AND `D_improved_topk ≤ C_vanilla_topk` (or `E_topk_reflection ≤ E_shuffled_control`) → record negative finding cleanly and pivot direction immediately.
