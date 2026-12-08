# EchoMind — Working Research Memo & Decision Log

Living research log maintained alongside `WORKFLOW_SOP.md` and `AGENTS.md`.
This file records active research hypotheses, pre-execution design critiques, open-access literature metadata (PDFs remain local and gitignored under `papers/`), environment readiness, and dated decisions.

> **Epistemic discipline:** Distinguish **observed facts** (verified files, tests, measurements) from **interpretations** and **unverified hypotheses**. Do not treat pilot diagnostics as statistical proof.

---

## 1. Active Research Direction

- **Target format (user-confirmed 2026-11-25, updated 2026-12-09):** Empirically evaluate whether personal behavioral memory injection on **ambiguous social scenarios** deserves expansion into a paper (venue/format to be decided after pilot evidence).
- **Active direction (user-confirmed 2026-12-08, benchmark pivoted 2026-12-09):** Prioritize **memory injection** as EchoMind's primary intervention, pivoted from the `Twin-2K-500` economic/pricing bank (`studies/demo3-memory-injection/`, preserved as superseded) to **Calm Thinking ambiguous social & everyday scenarios** (`studies/demo3-calm-social/`). This is a decision to run a fast feasibility pilot, **not** evidence of effectiveness or novelty.
  - **Stage 1 (Active — Design Complete, Pre-Implementation / Pre-API Gate):** Using real human longitudinal data from Calm Thinking (Eberle et al., 2024, OSF `fy7e6` / `wynxs`; un-trained `CONTROL` cohort `preTest -> thirdSession`, 18.4-day prospective gap, `N = 152` complete; `N = 40` pilot, `N = 96` locked `confirm_holdout`), test whether directly injecting a person's concrete prior interpretations of 13 non-overlapping ambiguous everyday/social scenarios (`preTest BBSIQ`, ~1,500 tokens, 0% truncation) improves individual-level prediction of their held-out interpretations across 8 separate ambiguous scenarios (`thirdSession RR`: 3 primary social scenarios `wedding`, `meeting_friend`, `lunch` + 5 secondary non-social controls, excluding `noise`) compared with `A_base`, `B_persona` (Demographics), `B_traits` (Demographics + abstract clinical scales OASIS & DASS-21-AS), and `C_bbsiq_shuffled` (length-matched donor derangement preserving target Demographics).
  - **Empirical rationale from 2026-12-09 human audit ($N = 1{,}292$ complete `preTest`):** On real humans, Demographics explain ~0% variance (`R² = +0.005` on social threat), abstract clinical scales OASIS+DASS explain only `R² = +0.022`, while concrete `BBSIQ` memories explain **`R² = +0.149`** on social threat (`+0.256` on all-domain bias) with a clean social-vs-physical double dissociation (`r = 0.402` vs. `0.295`), persisting prospectively over 18.4 days in `CONTROL` (`r = 0.292–0.307`).
  - **Stage 2 (Deferred & Gated):** Domain-only ablations (`C_bbsiq_social_only` vs. `C_bbsiq_physical_only`), selective retrieval, evidence-cited reflection, and stochastic top-$k$ remain deferred until Stage 1 signal is observed.
- **SOP placement constraint:** Historical snapshots under `experiments/` are frozen and verified by `configs/snapshot-integrity.json`. New studies live cleanly under `studies/` with raw data/stimuli strictly gitignored under `data/local/external/`.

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
| 2026-12-08 | Narrowed Demo 3 Stage 1 to direct behavioral memory injection feasibility pilot (`studies/demo3-memory-injection/`) | Shared Personal Memory decision (`f9799ade...`) + handoff records (`7208030f...`, `428b9a90...`, `14694972...`, `911dbc16...`); local `Twin-2K-500` CC BY 4.0 download (`f883165a3026fde855dfd448e0cd16443ab257b6`) & schema/leakage audit | Defer complex retrieval/reflection/noise to Stage 2. Caught two critical `Twin-2K-500` hazards: (1) `wave1_3_response.csv` includes all 126 Wave 4 repeat columns (direct leakage if unfiltered); (2) `question_catalog.json` stores only participant #1's randomized prices for all 40 Pricing items (`QID9_1`–`QID9_40`; 219 unique dairy prompts verified in chunk 001). Implemented isolated Stage 1 harness (`studies/demo3-memory-injection/`), unit tests (`tests/test_demo3_memory_injection.py`), and offline mock smoke test on `dev_smoke` (`N = 6`, zero paid calls). Configured providers verified: `DEEPSEEK_API_KEY` (`deepseek-flash`) and `MIMO_API_KEY` (`mimo-v2.6-flash`). Estimated Stage 1 Core (`N = 30 × 16`, 4 arms, 1,920 calls): `$0.90–$1.97` worst-case no-cache (`$0.31–$0.71` cached). | Researcher / Antigravity | Superseded on 2026-12-09 by pivot to ambiguous social scenarios (`studies/demo3-calm-social/`) |
| 2026-12-09 | Pivoted Demo 3 Stage 1 to **Calm Thinking ambiguous social scenarios** (`studies/demo3-calm-social/`) after empirical OSF audit | User chose to drop Twin-2K-500 economic/pricing bank and audit Calm Thinking (`BBSIQ -> RR`) first; downloaded OSF `fy7e6` intermediate_clean CSVs + `wynxs` CC-BY-4.0 Appendix v4.2 & Codebook v3.2 to gitignored `data/local/external/calm-thinking/`. Verified `N = 1,292` complete `preTest` (5-fold CV $R^2$ on social threat: Demo `+0.005`, +OASIS/DASS `+0.022`, **+BBSIQ `+0.149`**; all-domain bias **`+0.256`**; social-vs-physical double dissociation `r = 0.402` vs `0.295`), caught 3.7-min same-session timing at `preTest` and `BBSIQ #9 <-> RR noise` overlap, and verified `N = 152` complete un-trained `CONTROL` arm `preTest -> thirdSession` (median 18.4-day gap, drift `-0.044`, prospective `r = 0.292–0.307`) | Locked Stage 1 design under `studies/demo3-calm-social/` (`data-audit-report.md`, `protocol.md`, `analysis-plan.md`, `decision-log.md`): 5 arms (`A_base`, `B_persona`, `B_traits`, `C_bbsiq_matched`, `C_bbsiq_shuffled`) on prospective `CONTROL` (`N = 40` pilot × 8 non-noise RR scenarios = 1,600 calls; est. `$0.23–$0.55` worst-case no-cache / `$0.10–$0.25` cached per model; `N = 96` locked `confirm_holdout`). **Zero API calls executed.** | Researcher / Antigravity | Await researcher sign-off on `studies/demo3-calm-social/` design before building harness, offline smoke tests, and live execution |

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
