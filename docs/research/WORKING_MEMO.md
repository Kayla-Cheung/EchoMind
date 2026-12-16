# EchoMind — Working Research Memo & Decision Log

Living research log maintained alongside `WORKFLOW_SOP.md` and `AGENTS.md`.
This file records active research hypotheses, pre-execution design critiques, open-access literature metadata (PDFs remain local and gitignored under `papers/`), environment readiness, and dated decisions.

> **Epistemic discipline:** Distinguish **observed facts** (verified files, tests, measurements) from **interpretations** and **unverified hypotheses**. Do not treat pilot diagnostics as statistical proof.

---

## 1. Active Research Direction

- **Target format (user-confirmed 2026-11-25, updated 2026-12-09 / 2026-12-14):** Empirically evaluate whether personal behavioral memory selection and reflection improve individual-level prediction of unseen human responses; decide venue and format only after pilot evidence. The matched-person human validation goal remains unproven.
- **Active branch policy (user-confirmed 2026-12-16):** Keep active experimental code on a dedicated feature branch (`experiment/demo4-hugagent-memory`); do **not** switch or merge into `main` until the pilot succeeds.
- **Active pilot — Demo 4 (`studies/demo4-hugagent-memory/`, branch `experiment/demo4-hugagent-memory`, pre-execution / zero live API calls):** Fast-fail feasibility pilot testing whether vector-space `top-k` selection (MMR + boundary contrast) combined with frozen, evidence-grounded reflection improves individual-level **Belief Dynamics Update (`BDU`)** prediction on **HugAgent** (Li et al., EMNLP 2026 Main Oral; `CC BY-NC 4.0`, `54` participants, `1,742` public items; raw JSONL kept strictly local and gitignored under `data/local/external/hugagent/`). Six-arm matrix (`A_demo_only`, `B_full_context`, `C_vanilla_topk`, `D_improved_topk`, `E_topk_reflection`, `E_shuffled_control`) with participant-clustered split (`dev_smoke=6`, `pilot=18`, locked `confirm_holdout=30`). Only offline MOCK smoke runs have been executed (`is_mock = 1`); live execution awaits explicit sign-off on model, sample size, and `--max-usd`.
- **Parked alternative — Demo 3 (`studies/demo3-calm-social/`, branch `origin/echomind_memory_injection_pilot` @ `13acdf2`):** Ambiguous social scenario design on **Calm Thinking** (Eberle et al., 2024; `BBSIQ -> RR`, prospective `CONTROL` arm `N = 152`). Protocol and analysis plan are complete; harness not yet implemented; zero live API calls. Same branch also retains superseded `studies/demo3-memory-injection/` (`84ae8b8`).
- **Dropped as primary benchmark — `Twin-2K-500`:** Dropped on 2026-12-14 after a zero-cost cached simulation and real-human predictability audit (`N = 2,058`, 126 Wave 4 columns; see Section 4). Separate diagnostic script remains archived off-`main` on `origin/experiment/twin2k-replication` (`6b15e11`).
- **SOP placement constraint:** Historical snapshots under `experiments/` are frozen and verified by `configs/snapshot-integrity.json`. New study protocols and implementations live in isolated directories under `studies/` so snapshot integrity and CI checks remain clean.

---

## 2. Demo 3 Pre-Execution Audit (2026-12-01)

### 2.1 Methodological risks to resolve before live API runs

1. **Noise vs. deterministic diversity confound:** If stochastic top-$k$ beats deterministic top-$k$, a reviewer will ask whether randomness helped or deterministic top-$k$ merely returned redundant near-duplicate memories. Add a deterministic diversity control — Maximal Marginal Relevance (**MMR**, Carbonell & Goldstein, SIGIR 1998) — and log intra-set similarity in Condition A.
2. **Single-draw accuracy vs. ensembling vs. test–retest calibration:** Replacing top-ranked memories in a single draw typically raises variance (making H4 plausible) unless top-$k$ suffers from high-similarity distractors. Report both (a) per-seed single-draw accuracy, (b) seed-aggregated (majority/mean) prediction accuracy, and (c) calibration against human test–retest variability where supported (e.g., Twin-2K-500 Wave 4).
3. **Reflection integration architecture & bias risk:** Explicitly lock whether frozen reflections are always prepended as a fixed summary (cleaner test of H3 moderation/stabilization) or placed inside the candidate retrieval pool. Account for evidence that abstract summaries can lose signal compared with literal extractive memory (*OwnWords*, preprint) or distort emotional/social reasoning (*The Personalization Trap*, ACL 2026 Short).
4. **Held-out question selection:** Separate within-scale near-duplicate questions (where deterministic top-$k$ has an easy lexical/semantic match) from cross-domain behavioral transfer questions (e.g., economic games or belief updates), where top-$k$ semantic similarity is noisier and retrieval strategy actually matters.
5. **Small-pilot statistical power ($6 \times 4 = 24$ items):** One flipped prediction shifts accuracy by 4.2 percentage points. Treat the 150-call pilot strictly as an engineering, score-distribution, and qualitative error-mode diagnostic. Use local embeddings or BM25 for retrieval scoring so billable API calls go only to frozen reflection generation and test predictions.

### 2.2 Observed repository readiness (2026-12-01)

- **Matched-human memory dataset:** Local `data/human_benchmarks/` holds psychology rating/experimental datasets (`buttner2025_jpsp`, `cui2025_ncs`, `ren2021_pspb`, SERSAI/SERSI `Main study data.sav`) without a multi-hundred-item per-person memory bank + diverse held-out behavioral suite. Candidate open benchmarks: **Twin-2K-500** (`LLM-Digital-Twin/Twin-2K-500`, CC BY 4.0) and **HugAgent** (EMNLP 2026 Main).
- **Retrieval infrastructure:** No existing embedding/BM25 retrieval module exists in root `*.py` or `acl2027/`; an isolated retriever will be built for Demo 3. Existing multi-provider client patterns (`model_client.py`, `acl2027/client.py`) can be reused.
- **API configuration:** Local `.env` and `acl2027/models.local.json` are not present in the repository root; provider credentials must be verified locally before live calls.

---

## 3. Targeted Literature Inventory (Demo 3 Reading Queue)

All PDF files are stored locally under `papers/` (gitignored; never committed to GitHub). Venues clearly distinguish peer-reviewed publications from preprints.

| Short Name | Citation / Identifier | Venue Status | Local Status (`papers/`) | Relevance to Demo 3 |
|---|---|---|---|---|
| **HugAgent** | *HugAgent: A Human Simulation Benchmark for Individual-Level Reasoning* (`2026.emnlp-main.706`) | Peer-reviewed (EMNLP 2026 Main) | Present (`papers/待选/HUGAGENT 2026.emnlp-main.706.pdf`) | Shows LLMs rely on associative matching and struggle with individualized belief updates. |
| **Personalization Trap** | Fang et al., *The Personalization Trap: How User Memory Alters Emotional Reasoning in LLMs* (`2026.acl-short.43`) | Peer-reviewed (ACL 2026 Short) | Present (`papers/待选/AI/2026.acl-short.43.pdf`) | ACL Short precedent showing user memory can systematically bias LLM reasoning. |
| **SimBench** | *SimBench: Benchmarking the Ability of LLMs to Simulate Human Behaviors* (`arXiv:2510.17516v4`) | Peer-reviewed (ICLR 2026 — verified in PDF header) | Present (`papers/待选/SimBench ICLR 2026 2510.17516v4.pdf`) | Alignment–simulation tradeoff (low-entropy consensus vs. high-entropy individual items); CoT/thinking does not help simulation. |
| **Power of Noise** | Cuconasu et al., *The Power of Noise: Redefining Retrieval for RAG Systems* (`arXiv:2401.14887`) | Peer-reviewed (SIGIR 2024 Main) | Downloaded 2026-12-01 (`papers/待选/AI/Cuconasu_2024_SIGIR_Power_of_Noise_2401.14887.pdf`) | Core IR precedent: top-scoring semantic distractors hurt LLM accuracy; noise can help. |
| **MMR** | Carbonell & Goldstein, *The Use of MMR, Diversity-Based Reranking for Reordering Documents and Producing Summaries* (`DOI:10.1145/290941.291025`, CMU Figshare `10.1184/R1/6610814`) | Peer-reviewed (SIGIR 1998 Main) | Downloaded 2026-12-01 (`papers/待选/AI/Carbonell_Goldstein_1998_SIGIR_MMR.pdf`) | Necessary deterministic diversity baseline to separate diversity from stochastic noise. |
| **Generative Agents** | Park et al., *Generative Agents: Interactive Simulacra of Human Behavior* (`arXiv:2304.03442`) | Peer-reviewed (UIST 2023 Main) | Downloaded 2026-12-01 (`papers/待选/AI/Park_2023_UIST_Generative_Agents_2304.03442.pdf`) | Standard observation + retrieval + reflection agent architecture. |
| **1,000 People / Rich Self-Reports** | Park et al., *AI Simulations Grounded in Rich Self-Reports Increase Accuracy and Reduce Distortion* (formerly *Generative Agent Simulations of 1,000 People*, `arXiv:2411.10109`) | Preprint (arXiv) | Downloaded 2026-12-01 (`papers/待选/AI/Park_2024_arXiv_Generative_Agent_1000_People_2411.10109.pdf`) | Expert-reflection methodology and human test–retest normalization benchmark. |
| **Twin-2K-500** | Toubia et al., *Twin-2K-500: A dataset for building digital twins of over 2,000 people based on their answers to over 500 questions* (`arXiv:2505.17479`) | Preprint / Database Report (*Marketing Science*) | Downloaded 2026-12-01 (`papers/待选/AI/Toubia_2025_Twin_2K_500_2505.17479.pdf`) | Candidate CC BY 4.0 matched-human dataset with multi-wave answers & Wave 4 test–retest. |
| **OwnWords** | Qin et al., *Separating Memory and Workflow Effects in Predicting Individual Answers* (`arXiv:2609.33321`) | Preprint (arXiv) | Downloaded 2026-12-01 (`papers/待选/AI/Qin_2026_arXiv_OwnWords_Memory_Workflow_2609.33321.pdf`) | Tests literal extractive BM25 memory vs. abstract persona/workflow on Twin-2K-500. |

---

## 4. Decision & Progress Log

Append dated entries below. Preserve superseded decisions and note what replaced them.

| Date | Question / change | Evidence and prior results seen | Decision / reason | Owner | Next action |
|---|---|---|---|---|---|
| 2026-11-24 | Reconcile local audit workbench with upstream public sanitization | `docs/sync-2026-11-24.md`; 166 distinct checks passed | Fast-forwarded `main` to `07da738` with `WORKFLOW_SOP.md`, `AGENTS.md`, and CI checks | Researcher / Agent | Follow SOP for all new studies |
| 2026-11-25 | Paper positioning & core claim | Prior open-ended EchoMind pilots lacked matched human ground truth (`RESEARCH_PROGRESS_2026-11-08.md`) | Confirmed pivot to **ACL Short Paper** with an objectively verifiable ground-truth claim | Researcher | Select verifiable individual-prediction paradigm |
| 2026-12-01 | Pre-execution evaluation of Demo 3 (noisy retrieval + reflection) | Repo audit (`data/human_benchmarks/`, no retriever in `*.py`); 6 external open-access PDFs downloaded to gitignored `papers/待选/AI/` | Pause before Demo 3 implementation to digest key methods/ablations (`HugAgent`, `Personalization Trap`, `SimBench`, `Power of Noise`, `OwnWords`) and resolve MMR control, reflection placement, and held-out split; initialize this living working memo synced to GitHub | Researcher / Agent | Review targeted paper digest, lock Demo 3 v1 protocol under `studies/`, then run offline smoke test |
| 2026-12-01 | Completed 6-paper methods/ablation digest (`docs/research/demo3-literature-digest.md`) & timeline check | Direct PDF text extraction of `HugAgent`, `Personalization Trap`, `SimBench` (confirmed ICLR 2026), `Power of Noise`, `OwnWords`, and `Twin-2K-500`; verified ARR Jan 4, 2027 deadline for ACL 2027 vs. ~May 2027 cycle for EMNLP 2027 | Lock 4 Demo 3 upgrades before coding: (1) Twin-2K-500 412-memory → 88-behavioral-holdout + Wave 4 test–retest split, (2) MMR diversity + No-Memory/Cross-Person controls, (3) fixed-prefix frozen reflection + controlled memory ordering, (4) single-draw + seed-aggregated + test–retest metrics. Flag Jan 4 ACL 2027 as very tight (34 days); recommend EMNLP 2027 ARR cycle as realistic primary target | Researcher / Agent | Confirm Demo 3 v1 design & model/API setup, then build `studies/demo3-noisy-retrieval/` and run offline smoke test |
| 2026-12-08 | Narrowed Demo 3 Stage 1 to direct behavioral memory injection (`studies/demo3-memory-injection/` on `echomind_memory_injection_pilot` @ `84ae8b8`) | Shared memory direction & `Twin-2K-500` schema/leakage audit (caught Wave 4 repeat columns embedded in `wave1_3_response.csv` and single-participant randomized pricing in `question_catalog.json`) | Implemented isolated harness, unit tests, and offline MOCK smoke run (zero paid API calls); later superseded | Researcher / Antigravity | Superseded on 2026-12-09 by Calm Thinking pivot |
| 2026-12-09 | Pivoted Demo 3 Stage 1 to Calm Thinking ambiguous social scenarios (`studies/demo3-calm-social/` on `origin/echomind_memory_injection_pilot` @ `13acdf2`) | OSF `fy7e6` / `wynxs` empirical audit (`N = 1,292` complete `preTest`: 5-fold CV `R²` on social threat `+0.005` Demo, `+0.022` +OASIS/DASS, `+0.149` +BBSIQ; `CONTROL` `preTest -> thirdSession` `N = 152`, median 18.4-day gap) | Locked 5-arm prospective design (`A_base`, `B_persona`, `B_traits`, `C_bbsiq_matched`, `C_bbsiq_shuffled`; `N = 40` pilot, `N = 96` holdout); zero paid API calls | Researcher / Antigravity | Parked while Demo 4 runs fast-fail test on HugAgent |
| 2026-12-14 | Audited `Twin-2K-500` cached GPT-4.1-mini simulation & real-human predictability ceiling (`N = 2,058`, 126 Wave 4 cols) | Reproduced headline normalized closeness `0.734` vs. human retest `0.831` (`~88%`), but Population Median alone reached `0.720` (`86.6%`); Heuristics & Biases `r_llm = 0.050` with `21/126` zero-variance constants across all columns; Pricing beaten `6/6` by zero-persona pure-price threshold; `0/86` non-Pricing cols reached real-human Econ `ΔR² ≥ 0.05` over Demographics (zero API calls) | Dropped `Twin-2K-500` as primary benchmark (zero paid API calls spent); earlier diagnostic script remains archived off-`main` on `origin/experiment/twin2k-replication` (`6b15e11`) | Researcher / Antigravity | Re-screen peer-reviewed individual-simulation benchmarks |
| 2026-12-14 | Selected **HugAgent** and built Demo 4 fast-fail pilot (`studies/demo4-hugagent-memory/`, `tests/test_demo4_hugagent.py`) | Read-only audit of public `jajamoa/HugAgent` (`2bbd18e`, `CC BY-NC 4.0`, `1,742` items, `54` humans): `0` exact leakage hits, `1` shared `context_qas` bank per `(pid, domain)` in BDU (`17–44` QAs); local `all-MiniLM-L6-v2` CPU audit showed Vanilla `top-5` redundancy `0.650–0.699` reduced to `0.519–0.588` by Contrastive-MMR | User confirmed testing Embedding `top-k + reflection` quickly on HugAgent first. Implemented isolated 6-arm harness, participant-clustered split (`6/18/30`), official BDU/BSI scoring, MOCK/LIVE SQLite isolation, and live safety gates; verified offline MOCK smoke run (`is_mock = 1`, zero paid API calls) | Researcher / Antigravity | Await explicit sign-off on model, sample size (`N = 6` or `12`), and `--max-usd` before live run |
| 2026-12-16 | Synced Demo 4 to dedicated GitHub branch `experiment/demo4-hugagent-memory` (kept off `main`) | User requested pushing to GitHub without switching/merging to `main` until pilot succeeds, syncing shared memory, and cleaning lossless local redundancy | Published Demo 4 code/docs and this updated memo on `experiment/demo4-hugagent-memory`; removed only verified lossless local redundancy (see shared memory handoff) while leaving `main`, `stash@{0}`, remote branches, and local datasets untouched | Researcher / Antigravity | Confirm Demo 4 live pilot parameters (`mimo-v2.6-flash` / `deepseek-flash`, `N`, `--max-usd`) |

---

## 5. Git & Sync Checklist (Per Update)

Before pushing changes to `origin/main`:

1. Inspect `git status --short` — stage only intended public files (never `papers/`, `.env`, `*.sqlite*`, raw datasets, or unreviewed unrelated drafts).
2. Run offline verification:
   ```powershell
   python scripts/run_checks.py --snapshots
   git diff --check
   ```
3. Push fast-forward only (`git push origin main`; on Windows with a local proxy where `schannel` TLS fails, use `git -c http.sslBackend=openssl push origin main`). Never force-push.
