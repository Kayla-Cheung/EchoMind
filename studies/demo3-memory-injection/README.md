# Demo 3 — Memory Injection Pilot (`studies/demo3-memory-injection/`)

Isolated, reproducible Stage 1 feasibility pilot testing whether directly injecting real personal behavioral memories improves held-out individual-level prediction compared with demographic persona-only and length-matched shuffled-person memory controls.

- **Protocol:** [protocol.md](protocol.md)
- **Analysis plan:** [analysis-plan.md](analysis-plan.md)
- **Decision log:** [decision-log.md](decision-log.md)
- **Run manifest template:** [run-manifest.template.json](run-manifest.template.json)

## Design discipline

- Historical snapshots under `experiments/` are untouched.
- External human data (`data/local/external/twin-2k-500/`) and raw run outputs (`data/local/raw/<run-id>/`) remain strictly local and gitignored.
- Complex memory architectures (selective retrieval, reflection, noisy top-$k$) are **intentionally deferred** to Stage 2 and gated on Stage 1 showing a credible matched-vs-shuffled and matched-vs-persona signal.
- Live API calls are disabled by default and require explicit `--mode live --confirm-live --max-usd <cap>` plus unset `ECHOMIND_OFFLINE`.

## Quick commands (zero API cost)

```powershell
# 1. Inspect Twin-2K-500 wave_split schema, completeness, and zero-leakage checks
python studies/demo3-memory-injection/implementation/demo3_runner.py audit-data --data-dir data/local/external/twin-2k-500

# 2. Preview Stage 1 schedule, length matching, prompt hashes, and estimated API costs
python studies/demo3-memory-injection/implementation/demo3_runner.py plan --data-dir data/local/external/twin-2k-500 --split pilot_pool --n-participants 30 --preset stage1_core

# 3. Run offline deterministic mock smoke test (explicitly tagged MOCK; not empirical evidence)
python studies/demo3-memory-injection/implementation/demo3_runner.py run --mode mock --data-dir data/local/external/twin-2k-500 --split dev_smoke --n-participants 6 --run-id smoke-mock-v1

# 4. Run read-only analysis on the smoke run
python studies/demo3-memory-injection/implementation/demo3_runner.py analyze --run-dir data/local/raw/smoke-mock-v1
```
