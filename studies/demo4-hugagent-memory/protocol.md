# Demo 4 Protocol v1 — HugAgent Embedding `top-k + reflection` Fast-Fail Pilot

Status: **DRAFT (Pre-Execution Gate — offline audit & mock verification only; zero paid API calls executed).**

Purpose: **Exploratory fast-fail mechanism pilot** testing whether improved Embedding `top-k` selection (MMR diversity + boundary contrast) and frozen evidence-grounded reflection meaningfully improve individual-level belief dynamics prediction on real human interview traces (`HugAgent`).

Owner and date: EchoMind Researcher / Antigravity, 2026-12-14.

Prior data/results already seen:
- Published aggregate table in Li et al. (EMNLP 2026 Main Oral, `2026.emnlp-main.706`, Table 2).
- Schema, QA-length, leakage, and local Embedding redundancy audit (`all-MiniLM-L6-v2` on CPU across all 1,386 BDU items, zero LLM calls, 2026-12-14). No LLM predictions have been generated and `confirm_holdout` participants remain unexposed.

---

## 1. Research Question and Claim Boundary

### Primary question
On real human **Belief Dynamics Update (`BDU`)** items in `HugAgent` (predicting a specific person's 1–10 stance or 1–5 reason-influence ratings after counterfactual policy evidence, across `healthcare`, `surveillance`, and `zoning`):
1. Does **vector-space diversified + boundary-contrast `top-k` selection** (`D_improved_topk`, `k = 5`) outperform **vanilla cosine `top-k`** (`C_vanilla_topk`, `k = 5`)?
2. Does adding a **frozen, evidence-grounded reflection** citing `[M01]..[Mxx]` memory IDs (`E_topk_reflection`) add genuine person-specific gain over `D_improved_topk` alone and over a **length-matched shuffled-person control** (`E_shuffled_control`)?
3. Can `E_topk_reflection` match or outperform **`B_full_context`** (using all `17–44` Q&As) at lower per-call prompt length?

### What counts against the hypothesis (Fast-Fail Stop Criterion)
- `E_topk_reflection` fails to beat `C_vanilla_topk` OR fails to beat `E_shuffled_control` on participant-clustered BDU tolerance accuracy and 5-point MAE.
- `D_improved_topk` and `E_topk_reflection` both remain materially below `B_full_context` with no reliability or directional advantage.
- High parse failure rate (`> 5%`) or any leakage check violation.

---

## 2. Dataset Audit and Participant-Clustered Split Freeze

- **Source:** `https://github.com/jajamoa/HugAgent` (`Benchmark/data/*.jsonl`, commit `2bbd18e76db4be1de3b5bce3b5e239898a6a2750`, license `CC BY-NC 4.0`).
- **Observed structure (2026-12-14 read-only audit):**
  - `54` unique human participants (`P01..P54`), ALL `54` present in all 3 BDU domains (`healthcare`: 472 items, mean 20.1 QAs / ~2,015 tok; `surveillance`: 364 items, mean 20.5 QAs / ~2,020 tok; `zoning`: 550 items, mean 26.1 QAs / ~2,635 tok; total `1,386` BDU items + `356` BSI items = `1,742` items).
  - **Exact single memory bank per `(participant_id, domain)` in BDU:** `max_unique_ctx_per_pid = 1` across all 3 domains. Every BDU item for the same `(pid, domain)` shares the identical interview transcript (`context_qas`), enabling clean once-per-bank frozen reflection and prefix-cache grouping.
  - **Zero exact question leakage:** `0` hits across all `1,742` items (`task_question` and `source_qa` never appear in `context_qas`).
  - **Local embedding redundancy audit (`all-MiniLM-L6-v2`, `k = 5`):** Vanilla cosine `top-5` shows high intra-set pairwise cosine redundancy (`0.696` healthcare, `0.699` surveillance, `0.650` zoning). MMR (`λ = 0.6`) reduces redundancy by `~0.09–0.11`, and Contrastive-MMR reduces it further to `0.560 / 0.588 / 0.519` while replacing ~45% of Vanilla's selections.

### Deterministic split freeze (`hugagent-split-v1`)
All `54` participants are hashed via `SHA-256("hugagent-split-v1:" + participant_id)` and partitioned into three strictly disjoint participant cohorts (no participant ever spans cohorts):
- **`dev_smoke` (`6` participants):** Engineering smoke tests and offline mock runs only.
- **`pilot` (`18` participants; default fast-fail pilot uses the first `N = 12` participants across all 3 domains):** Exploratory fast-fail evaluation (~300 BDU items across 12 participants × 3 domains, ensuring balanced coverage of baseline opinion items for directional accuracy).
- **`confirm_holdout` (`30` participants):** Strictly locked and unexposed; reserved for confirmatory evaluation ONLY if the fast-fail pilot passes Go.

---

## 3. Experimental Arms (6-Arm Fast-Fail Matrix)

All arms use HugAgent's official `BDU_SYSTEM` prompt and official survey question framing so scores are directly comparable with Li et al. (EMNLP 2026). All retrieved subsets are ordered **ascending by query relevance** (highest-scoring retrieved memory placed closest to the question) to control positional effects (*The Power of Noise*, SIGIR 2024).

| Arm ID | Context Supplied | Scientific Role |
|---|---|---|
| `A_demo_only` | 17 Demographics only (zero interview memory) | Lower bound: tests net value of interview memory over demographics |
| `B_full_context` | Demographics + ALL `17–44` Q&As in original interview order | Official HugAgent paper full-context baseline |
| `C_vanilla_topk` | Demographics + top-`k` (`k = 5`) Q&As by pure cosine similarity (`all-MiniLM-L6-v2`) | Replicates vanilla Embedding RAG baseline |
| `D_improved_topk` | Demographics + `k = 5` Q&As via **MMR (`λ = 0.6`, 4 QAs) + 1 Boundary-Contrast QA** (high distance from user interview centroid weighted with mild query relevance) | Isolates pure vector-space selection gain (`D − C`) |
| `E_topk_reflection` | Demographics + **Frozen Evidence-Grounded Reflection** (generated ONCE per `(pid, domain)` from full `context_qas` ONLY, citing `[M01]..[Mxx]` IDs; zero target questions exposed) + `D_improved_topk` raw QAs | Primary test arm: tests `top-k + reflection` (`E − D`, `E − C`, `E − B`) |
| `E_shuffled_control` | Target's OWN Demographics + **length-matched donor participant's** frozen reflection & `D_improved_topk` QAs from the same domain (strict derangement `donor_pid != target_pid`, exact bijection) | Specificity control (`E − E_shuffled`): rules out generic prompt/format artifacts |

### Frozen reflection hygiene
- Generated strictly ONCE per `(participant_id, domain)` before any test prediction, using ONLY that participant's numbered interview Q&As `[M01]..[Mxx]` and demographics.
- Target survey questions (`task_question`, `reason_text`, `user_answer`) are NEVER passed to the reflection generator.
- Reflection prompt enforces concise, evidence-grounded output (max ~220 words): (1) core causal stance & values citing `[Mxx]`, (2) trade-off sensitivities & what evidence would/would not shift them citing `[Mxx]`, (3) explicit exceptions, ambivalence, or gaps where interview evidence is weak.

---

## 4. Decoding, Provenance, and Safety Gates

- **Fixed decoding:** `temperature = 0.0`, `thinking = "disabled"` (verified supported on `deepseek-flash` and `mimo-v2.6-flash` in `model_client.py`), `max_tokens = 128` for prediction calls and `500` for reflection calls.
- **Prefix caching:** Evaluation calls are ordered by `(arm_id, participant_id, domain)` so identical demographic + reflection/full-context prefixes qualify for provider prompt caching.
- **Strict safety gates:**
  1. Default mode is `--mode mock` (`is_mock = 1`). Live API requires `--mode live --confirm-live --max-usd <cap>` and unset `ECHOMIND_OFFLINE`.
  2. Automatic abort on auth error, unrecoverable HTTP failure, rolling parse-failure rate `> 5%` after 50 calls, or projected spend exceeding `--max-usd`.
  3. Mock and live rows cannot share a SQLite database.
