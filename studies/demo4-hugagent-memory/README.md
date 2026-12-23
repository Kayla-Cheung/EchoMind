# Demo 4 — HugAgent memory pilot

## Pilot v2 results

[Read the ten-condition report](../../reports/demo4-hugagent-pilot-v2/) · [View aggregate estimates and intervals](../../reports/demo4-hugagent-pilot-v2/contrasts.csv)

The v2 pilot covered 18 participants and 4,300 valid predictions. The primary
comparison held five retrieved excerpts fixed and varied the summary instructions.
The 30-person confirmation sample remains unused.

## Original six-condition design (v1)

The protocol, implementation and commands below document the earlier feasibility
study. Reproducing the ten-condition results requires the separate v2 pipeline.

Isolated, fast-fail Stage 1 feasibility pilot testing whether **vector-space `top-k` selection (MMR + boundary contrast) combined with frozen, evidence-grounded reflection** improves individual-level belief dynamics prediction on **HugAgent** (Li et al., EMNLP 2026 Main Oral; `jajamoa/HugAgent`), where the original paper showed that both vanilla `top-5 RAG` (`51.90%`) and original `Generative Agents` (`58.22%`) underperformed `Full Context` (`58.96%`; human test–retest ceiling `85.66%`).

## Documents

- [protocol.md](protocol.md) — Experimental protocol v1 (participant-clustered split, 6-arm matrix, frozen reflection rules, retrieval algorithms, cost estimates, and Go/Stop rules).
- [analysis-plan.md](analysis-plan.md) — Pre-execution analysis plan (official HugAgent metrics, intent-to-evaluate denominators, whole-person clustered bootstrap CIs, and Go/Modify/Stop gates).
- [decision-log.md](decision-log.md) — Dated record of benchmark selection and design decisions.

## Design Discipline & Privacy Boundary

- Historical snapshots under `experiments/` and `configs/snapshot-integrity.json` are untouched.
- HugAgent human data (`CC BY-NC 4.0`, commit `2bbd18e76db4be1de3b5bce3b5e239898a6a2750`) stays strictly local and gitignored under `data/local/external/hugagent/` with SHA-256 `PROVENANCE_MANIFEST.json`.
- Raw run databases and traces stay strictly local under gitignored `data/local/raw/<run-id>/pilot.sqlite3`.
- **Zero paid API calls by default:** `run` defaults to `--mode mock` (`is_mock = 1`). Live calls require explicit `--mode live --confirm-live --max-usd <cap>` and unset `ECHOMIND_OFFLINE`.

## Quick Commands (Zero API Cost)

```powershell
# 1. Audit downloaded HugAgent schema, leakage, baseline coverage, and retrieval redundancy
python studies/demo4-hugagent-memory/implementation/hugagent_runner.py audit-data --data-dir data/local/external/hugagent --embedder sbert

# 2. Preview exact schedule, donor length matching, token counts, and USD cost estimates
python studies/demo4-hugagent-memory/implementation/hugagent_runner.py plan --data-dir data/local/external/hugagent --split pilot --n-participants 12 --task belief_dynamics_update

# 3. Run offline deterministic mock smoke test (explicitly tagged MOCK; not empirical evidence)
python studies/demo4-hugagent-memory/implementation/hugagent_runner.py run --mode mock --data-dir data/local/external/hugagent --split dev_smoke --n-participants 4 --task belief_dynamics_update --embedder tfidf --run-id demo4-mock-smoke-v1

# 4. Run read-only analysis on the smoke run
python studies/demo4-hugagent-memory/implementation/hugagent_runner.py analyze --run-dir data/local/raw/demo4-mock-smoke-v1
```
