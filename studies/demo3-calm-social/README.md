# Demo 3 — Ambiguous Social Scenario Memory-Injection Pilot (`studies/demo3-calm-social/`)

Isolated Stage 1 feasibility pilot design using real human longitudinal data from **Calm Thinking** (Eberle et al., 2024, *Journal of Consulting and Clinical Psychology*, 92(6), 367–384; OSF `fy7e6` / `wynxs`) to test whether injecting a real person's **concrete prior interpretations of ambiguous everyday/social scenarios (`BBSIQ`)** improves individual-level prediction of their held-out interpretations on **separate ambiguous social and everyday scenarios (`Recognition Ratings`, `RR`)**, compared with:
1. an unconditioned base LLM (`A_base`),
2. demographic persona-only (`B_persona`),
3. demographics + **abstract clinical/symptom trait scales** (`B_traits`: OASIS + DASS-21-AS), and
4. a **length-, task-, and format-matched shuffled-person memory control** (`C_bbsiq_shuffled`).

## Documents

- [data-audit-report.md](data-audit-report.md) — Empirical audit of Calm Thinking OSF tables, participant overlap, 5-fold CV construct signal, social-vs-physical double dissociation, un-trained `CONTROL` arm 18-day prospective retest, and leakage/licensing boundaries.
- [protocol.md](protocol.md) — Stage 1 experimental protocol v1 (prospective `CONTROL` cohort `preTest -> thirdSession`, 5-arm condition matrix, 8 non-noise RR target scenarios, prompt contract, verified API cost estimates, and stop rules).
- [analysis-plan.md](analysis-plan.md) — Pre-execution statistical analysis plan v1 (participant-clustered bootstrap CIs, ordinal closeness, MAE, person-level correlation, filler orthogonality guard, variance recovery, and Go/Modify/Stop gates).
- [decision-log.md](decision-log.md) — Dated record of the 2026-12-09 pivot from `Twin-2K-500` (`studies/demo3-memory-injection/`) to `Calm Thinking` ambiguous social scenarios.

## Status & Privacy Boundary

- **Status:** **DESIGN_READY_AWAITING_APPROVAL — ZERO LIVE API CALLS EXECUTED.**
- **Public-repo boundary:** Raw participant CSVs (`data/local/external/calm-thinking/intermediate_clean/*.csv`), Measures Appendix v4.2 PDF, Codebook v3.2, and verbatim stimulus texts remain strictly local and gitignored (OSF data node `fy7e6` lists no explicit redistribution license). Only aggregate audit statistics, protocols, variable names, and public code belong in Git.
