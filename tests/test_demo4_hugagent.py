"""Offline unit & smoke tests for studies/demo4-hugagent-memory/ (Python stdlib only; zero API calls)."""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPL = ROOT / "studies" / "demo4-hugagent-memory" / "implementation"
if str(IMPL) not in sys.path:
    sys.path.insert(0, str(IMPL))

import hugagent_analysis as ha  # noqa: E402
import hugagent_data as hd  # noqa: E402
import hugagent_prompts as hp  # noqa: E402
import hugagent_retrieval as hr  # noqa: E402
import hugagent_runner as runmod  # noqa: E402
import hugagent_storage as hs  # noqa: E402


def _make_synthetic_hugagent_dir(base: Path) -> Path:
    """Create a tiny self-contained synthetic HugAgent directory (no real participant data)."""
    base.mkdir(parents=True, exist_ok=True)
    topics = {
        "healthcare": ("3.1", "universal healthcare", "medical innovation"),
        "surveillance": ("2.1", "city surveillance cameras", "privacy risk"),
        "zoning": ("1.1", "multi-family zoning", "housing affordability"),
    }
    pids = [f"P{i:02d}" for i in range(1, 13)]
    for dom, (base_qid, theme, reason_kw) in topics.items():
        bdu_rows = []
        bsi_rows = []
        idx = 1
        for p_idx, pid in enumerate(pids):
            qas = [
                {
                    "question_number": str(q),
                    "question": f"How do you weigh {theme} versus factor {q} and {reason_kw if q % 3 == 0 else 'budget'}?",
                    "answer": (
                        f"As participant {pid}, on item {q} I care deeply about "
                        f"{'access and fairness' if (p_idx + q) % 2 == 0 else 'personal freedom and cost control'}."
                        + (" Extra detail." * (p_idx % 4))
                    ),
                }
                for q in range(1, 10)
            ]
            demo = {"age": str(25 + p_idx * 2), "education": "Bachelor's degree"}
            # Baseline opinion item
            base_ans = 2 + (p_idx % 8)
            bdu_rows.append(
                {
                    "item_id": f"bdu-{dom}-{idx:04d}",
                    "participant_id": pid,
                    "split": "test",
                    "topic": dom,
                    "task_type": "belief_update",
                    "question_id": base_qid,
                    "question_type": "opinion",
                    "task_question": f"On a 1-10 scale, how much do you support {theme}?",
                    "user_answer": base_ans,
                    "scale": [1, 10],
                    "demographics": demo,
                    "context_qas": qas,
                }
            )
            idx += 1
            # Counterfactual opinion item
            bdu_rows.append(
                {
                    "item_id": f"bdu-{dom}-{idx:04d}",
                    "participant_id": pid,
                    "split": "test",
                    "topic": dom,
                    "task_type": "belief_update",
                    "question_id": f"{base_qid}b",
                    "question_type": "opinion",
                    "task_question": f"If {reason_kw} worsens sharply, how much do you support {theme}?",
                    "user_answer": max(1, min(10, base_ans + (1 if p_idx % 2 == 0 else -2))),
                    "scale": [1, 10],
                    "demographics": demo,
                    "context_qas": qas,
                }
            )
            idx += 1
            # Reason evaluation item (1-5)
            bdu_rows.append(
                {
                    "item_id": f"bdu-{dom}-{idx:04d}",
                    "participant_id": pid,
                    "split": "test",
                    "topic": dom,
                    "task_type": "belief_update",
                    "question_id": f"{base_qid}r_A",
                    "question_type": "reason_evaluation",
                    "task_question": f"How strongly does {reason_kw} influence your view on {theme}?",
                    "reason_text": f"Concern about {reason_kw}.",
                    "user_answer": 1 + (p_idx % 5),
                    "scale": [1, 5],
                    "demographics": demo,
                    "context_qas": qas,
                }
            )
            idx += 1
            # BSI item
            bsi_rows.append(
                {
                    "item_id": f"bsi-{dom}-{p_idx + 1:04d}",
                    "participant_id": pid,
                    "split": "test",
                    "topic": dom,
                    "task_type": "belief_attribution",
                    "task_question": f"Does {reason_kw} positively or negatively affect support for {theme}?",
                    "answer_options": {"A": "POSITIVE effect", "B": "NEGATIVE effect"},
                    "answer": "A" if p_idx % 2 == 0 else "B",
                    "source_qa": {"question": f"Held-out source question for {pid}", "answer": "Held-out"},
                    "demographics": demo,
                    "context_qas": qas,
                }
            )
        (base / f"belief_dynamics_update_{dom}.jsonl").write_text(
            "\n".join(json.dumps(r) for r in bdu_rows) + "\n", encoding="utf-8"
        )
        (base / f"belief_state_inference_{dom}.jsonl").write_text(
            "\n".join(json.dumps(r) for r in bsi_rows) + "\n", encoding="utf-8"
        )
    return base


class Demo4HugAgentTests(unittest.TestCase):
    def test_participant_split_is_deterministic_and_disjoint(self) -> None:
        pids = [f"P{i:02d}" for i in range(1, 55)]
        sp1 = hd.assign_participant_splits(pids)
        sp2 = hd.assign_participant_splits(list(reversed(pids)))
        self.assertEqual(sp1, sp2)
        self.assertEqual(sum(v == "dev_smoke" for v in sp1.values()), 6)
        self.assertEqual(sum(v == "pilot" for v in sp1.values()), 18)
        self.assertEqual(sum(v == "confirm_holdout" for v in sp1.values()), 30)

    def test_derangement_bijection_zero_self_matches_even_and_odd(self) -> None:
        for n in (2, 3, 5, 12):
            lengths = {f"P{i:02d}": 1000 + i * 37 for i in range(n)}
            dmap, audit = hd.build_length_matched_derangement(lengths)
            self.assertEqual(audit["self_match_count"], 0)
            self.assertTrue(audit["is_exact_bijection"])
            self.assertEqual(set(dmap.keys()), set(lengths.keys()))
            self.assertEqual(set(dmap.values()), set(lengths.keys()))
            for k, v in dmap.items():
                self.assertNotEqual(k, v)

    def test_leakage_audit_catches_injected_target_question(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ddir = _make_synthetic_hugagent_dir(Path(td) / "data")
            items, _ = hd.load_hugagent_items(ddir, tasks=("belief_dynamics_update", "belief_state_inference"))
            clean = hd.audit_leakage_and_integrity(items)
            self.assertTrue(clean["audit_passed"])
            self.assertEqual(clean["exact_leakage_hits"], 0)

            # Inject exact leakage into one item
            items[0]["context_qas"].append({"question": items[0]["task_question"], "answer": "leaked"})
            dirty = hd.audit_leakage_and_integrity(items)
            self.assertFalse(dirty["audit_passed"])
            self.assertEqual(dirty["exact_leakage_hits"], 1)

    def test_retrieval_ordering_mmr_reduces_redundancy_and_contrastive_picks_boundary(self) -> None:
        # 4 near-duplicates around [1, 0, 0] + 1 distinct relevant [0.75, 0.66, 0] + 1 orthogonal boundary [0.1, 0, 0.995]
        docs = [
            [1.0, 0.0, 0.0],
            [0.999, 0.044, 0.0],
            [0.998, 0.063, 0.0],
            [0.995, 0.100, 0.0],
            [0.75, 0.6614, 0.0],
            [0.10, 0.0, 0.995],
        ]
        q = [0.95, 0.3122, 0.0]  # aligned with cluster 0..3 AND doc 4, nearly orthogonal to doc 5
        r_van = hr.retrieve_memories(q, docs, strategy="vanilla_topk", k=4)
        r_mmr = hr.retrieve_memories(q, docs, strategy="mmr", k=4, mmr_lambda=0.6)
        r_con = hr.retrieve_memories(q, docs, strategy="contrastive_mmr", k=4, mmr_lambda=0.6)

        # Ascending relevance ordering (highest similarity last, closest to query)
        self.assertEqual(r_van.selected_scores, sorted(r_van.selected_scores))
        self.assertEqual(r_con.selected_scores, sorted(r_con.selected_scores))
        # MMR + Contrastive reduce intra-set redundancy compared to vanilla near-duplicates
        self.assertLess(r_mmr.intra_set_redundancy, r_van.intra_set_redundancy)
        self.assertLess(r_con.intra_set_redundancy, r_van.intra_set_redundancy)
        self.assertEqual(r_con.boundary_index, 5)
        self.assertIn(5, r_con.selected_indices)

    def test_reflection_prompt_excludes_target_questions_and_parser_checks_bounds(self) -> None:
        item_bdu = {
            "task_type": "belief_update",
            "question_type": "reason_evaluation",
            "task_question": "SECRET_TARGET_QUESTION_TEXT",
            "reason_text": "SECRET_REASON_TEXT",
            "scale": [1, 5],
            "demographics": {"age": "30"},
        }
        rb = hp.build_reflection_messages(
            domain="healthcare",
            demographics=item_bdu["demographics"],
            context_qas=[{"question": "Q1", "answer": "A1"}],
        )
        full_ref_prompt = "\n".join(m["content"] for m in rb["messages"])
        self.assertNotIn("SECRET_TARGET_QUESTION_TEXT", full_ref_prompt)
        self.assertNotIn("SECRET_REASON_TEXT", full_ref_prompt)
        self.assertIn("[M01]", full_ref_prompt)

        # Strict scale bounds & unparseable rejection
        self.assertEqual(hp.parse_response(item_bdu, "4"), (4, "parsed_strict"))
        self.assertEqual(hp.parse_response(item_bdu, "Rating: 3."), (3, "parsed_extracted"))
        self.assertEqual(hp.parse_response(item_bdu, "9"), (None, "out_of_range"))
        self.assertEqual(hp.parse_response(item_bdu, "Could be 2 or 4"), (None, "parse_error"))
        self.assertEqual(hp.parse_response(item_bdu, ""), (None, "empty"))

        item_bsi = {"task_type": "belief_attribution", "answer_options": {"A": "Pos", "B": "Neg"}}
        self.assertEqual(hp.parse_response(item_bsi, "B"), ("B", "parsed_strict"))
        self.assertEqual(hp.parse_response(item_bsi, "Answer: A"), ("A", "parsed_extracted"))
        self.assertEqual(hp.parse_response(item_bsi, "Both A and B"), (None, "parse_error"))

    def test_official_bdu_scoring_denominators_and_directional_accuracy(self) -> None:
        # 10-pt opinion baseline (3.1): truth=4, pred=4 -> hit, err=0
        # 10-pt opinion scenario (3.2): truth=8 (dy=+4), pred=7 (dp=+3) -> |7-8|=1<=2 hit, err=0.5, dir matches!
        # 5-pt reason unparsed: hit=False, err=6.0 (penalty, never dropped!)
        rows = [
            {
                "task_type": "belief_update",
                "domain": "healthcare",
                "participant_id": "P01",
                "question_id": "3.1",
                "question_type": "opinion",
                "scale_lo": 1,
                "scale_hi": 10,
                "ground_truth_json": "4",
                "parsed_value_json": "4",
                "parse_status": "parsed_strict",
                "est_input_tokens": 500,
                "est_cost_usd": 0.0,
            },
            {
                "task_type": "belief_update",
                "domain": "healthcare",
                "participant_id": "P01",
                "question_id": "3.2",
                "question_type": "opinion",
                "scale_lo": 1,
                "scale_hi": 10,
                "ground_truth_json": "8",
                "parsed_value_json": "7",
                "parse_status": "parsed_strict",
                "est_input_tokens": 500,
                "est_cost_usd": 0.0,
            },
            {
                "task_type": "belief_update",
                "domain": "healthcare",
                "participant_id": "P01",
                "question_id": "3.6r_A",
                "question_type": "reason_evaluation",
                "scale_lo": 1,
                "scale_hi": 5,
                "ground_truth_json": "3",
                "parsed_value_json": "null",
                "parse_status": "parse_error",
                "est_input_tokens": 500,
                "est_cost_usd": 0.0,
            },
        ]
        scored = ha.score_arm_trials(rows)
        self.assertEqual(scored["overall"]["n_trials"], 3)
        self.assertEqual(scored["overall"]["parse_errors"], 1)
        self.assertAlmostEqual(scored["overall"]["bdu_acc"], 66.67, places=2)
        self.assertAlmostEqual(scored["overall"]["bdu_mae"], (0.0 + 0.5 + 6.0) / 3.0, places=4)
        self.assertAlmostEqual(scored["overall"]["bdu_dir_acc"], 100.0, places=2)

    def test_readonly_store_escapes_uri_characters(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "example #1 %20" / "pilot.sqlite3"
            with hs.HugAgentStore(path) as writer:
                writer.conn.execute("CREATE TABLE example (value INTEGER)")
                writer.conn.execute("INSERT INTO example VALUES (7)")
                writer.conn.commit()
            with hs.HugAgentStore(path, readonly=True) as reader:
                row = reader.conn.execute("SELECT value FROM example").fetchone()
                self.assertEqual(row[0], 7)
                with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                    reader.conn.execute("DELETE FROM example")

    def test_mock_live_sqlite_isolation_and_end_to_end_mock_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ddir = _make_synthetic_hugagent_dir(tmp / "hugdata")
            out_root = tmp / "runs"

            # Run full 6-arm end-to-end offline mock smoke test
            rc = runmod.main(
                [
                    "run",
                    "--mode",
                    "mock",
                    "--data-dir",
                    str(ddir),
                    "--split",
                    "all",
                    "--n-participants",
                    "4",
                    "--task",
                    "both",
                    "--embedder",
                    "tfidf",
                    "--preset",
                    "fast_fail_6arm",
                    "--run-id",
                    "unit-smoke",
                    "--out-root",
                    str(out_root),
                    "--n-boot",
                    "200",
                ]
            )
            self.assertEqual(rc, 0)
            run_dir = out_root / "unit-smoke"
            report = ha.analyze_run(run_dir, n_boot=200)
            self.assertEqual(report["evidence_status"], "MOCK_ONLY_NOT_EMPIRICAL_EVIDENCE")
            self.assertTrue(report["is_mock"])
            # 4 participants x 3 domains = 12 frozen reflections
            self.assertEqual(report["reflections"]["n_reflections"], 12)
            # 4 participants x 3 domains x 4 items (3 BDU + 1 BSI) = 48 items per arm across 6 arms
            self.assertEqual(len(report["arms"]), 6)
            for arm_id, arm_rep in report["arms"].items():
                self.assertEqual(arm_rep["overall"]["n_trials"], 48, arm_id)
                self.assertEqual(arm_rep["overall"]["parse_errors"], 0, arm_id)
                self.assertIn("ati", arm_rep["overall"], arm_id)
            self.assertIn("E_topk_reflection - C_vanilla_topk", report["paired_contrasts"])
            self.assertIn("E_topk_reflection - E_shuffled_control", report["paired_contrasts"])

            # Verify live write into mock DB is strictly rejected
            with hs.HugAgentStore(run_dir / "pilot.sqlite3") as store:
                with self.assertRaises(RuntimeError):
                    store.assert_mode_isolated(0)

            # Verify live CLI without --confirm-live is refused
            with self.assertRaises(SystemExit):
                runmod.main(["run", "--mode", "live", "--data-dir", str(ddir), "--run-id", "should-fail"])


if __name__ == "__main__":
    unittest.main()
