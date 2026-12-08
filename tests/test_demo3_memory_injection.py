"""Unit and offline integration tests for studies/demo3-memory-injection.

Uses strictly invented synthetic fixtures and deterministic offline mock transports.
Zero paid API calls and zero real human participant data are used in this test suite.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
STUDY_IMPL = REPO_ROOT / "studies" / "demo3-memory-injection" / "implementation"
if str(STUDY_IMPL) not in sys.path:
    sys.path.insert(0, str(STUDY_IMPL))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import demo3_analysis  # noqa: E402
import demo3_dataset  # noqa: E402
import demo3_prompts  # noqa: E402
import demo3_runner  # noqa: E402
import demo3_storage  # noqa: E402


def make_synthetic_participant(pid: str, idx: int, *, leak_qid: str | None = None) -> dict:
    """Create one 100% invented participant row matching Twin-2K-500 wave_split JSON schema."""
    demo_q = {
        "QuestionID": "QID11",
        "QuestionText": "Synthetic region?",
        "QuestionType": "MC",
        "Options": ["North", "South", "East", "West"],
        "Settings": {"Selector": "SAVR"},
        "Answers": {"SelectedByPosition": (idx % 4) + 1, "SelectedText": ["North", "South", "East", "West"][idx % 4]},
    }
    age_q = {
        "QuestionID": "QID13",
        "QuestionText": "Synthetic age bracket?",
        "QuestionType": "MC",
        "Options": ["18-29", "30-49", "50-64", "65+"],
        "Settings": {"Selector": "SAVR"},
        "Answers": {"SelectedByPosition": ((idx + 1) % 4) + 1, "SelectedText": ["18-29", "30-49", "50-64", "65+"][(idx + 1) % 4]},
    }
    # Vary econ memory text length slightly across synthetic participants to test length-matched derangement
    extra_pad = " note" * ((idx % 5) * 6)
    econ_questions = [
        {
            "QuestionID": "QID224",
            "QuestionText": "Synthetic split $5 game.",
            "QuestionType": "MC",
            "Options": ["Keep $5", "Keep $4", "Keep $3", "Keep $2.50"],
            "Settings": {"Selector": "SAVR"},
            "Answers": {"SelectedByPosition": (idx % 4) + 1, "SelectedText": ["Keep $5", "Keep $4", "Keep $3", "Keep $2.50"][idx % 4]},
        },
        {
            "QuestionID": "QID84",
            "QuestionText": "Synthetic intertemporal choice list.",
            "QuestionType": "Matrix",
            "Rows": ["$6 in 6w:$3 in 5w", "$6 in 6w:$5 in 5w", "$6 in 6w:$7 in 5w"],
            "RowsID": ["1", "2", "3"],
            "Columns": ["1", "2"],
            "Settings": {"Selector": "Bipolar"},
            "Answers": {"SelectedByPosition": [1, 1 if idx % 2 == 0 else 2, 2]},
        },
        {
            "QuestionID": "QID271",
            "QuestionText": "Synthetic decision thought listing.",
            "QuestionType": "TE",
            "Rows": ["Thought 1"],
            "RowsID": ["1"],
            "Settings": {"Selector": "FORM"},
            "Answers": {"Text": [{"Thought 1": f"Synthetic participant rationale {idx}.{extra_pad}"}]},
        },
    ]
    if leak_qid is not None:
        econ_questions.append({
            "QuestionID": leak_qid,
            "QuestionText": "DELIBERATE LEAK TEST ITEM",
            "QuestionType": "MC",
            "Options": ["Opt 1", "Opt 2"],
            "Settings": {"Selector": "SAVR"},
            "Answers": {"SelectedByPosition": 1, "SelectedText": "Opt 1"},
        })

    personality_q = {
        "QuestionID": "QID25",
        "QuestionText": "Synthetic trait rating.",
        "QuestionType": "Matrix",
        "Rows": ["I enjoy routines", "I like novelty"],
        "RowsID": ["1", "2"],
        "Columns": ["Disagree", "Neutral", "Agree"],
        "Settings": {"Selector": "Likert"},
        "Answers": {"SelectedByPosition": [(idx % 3) + 1, ((idx + 1) % 3) + 1]},
    }

    w13_blocks = [
        {"BlockName": "Demographics", "Questions": [demo_q, age_q]},
        {"BlockName": "Economic preferences ", "Questions": econ_questions},
        {"BlockName": "Personality", "Questions": [personality_q]},
    ]

    def _make_w4_blocks(shift: int) -> list[dict]:
        b = (idx + shift) % 2 + 1
        price_val = 2.0 + (idx % 6) * 0.75
        w4_qs = [
            {
                "QuestionID": "QID291",
                "QuestionText": "Synthetic flu vaccine scenario.",
                "QuestionType": "MC",
                "Options": ["Def No", "Prob No", "Prob Yes", "Def Yes"],
                "Settings": {"Selector": "SAVR"},
                "Answers": {"SelectedByPosition": ((idx + shift) % 4) + 1},
            },
            {
                "QuestionID": "QID196",
                "QuestionText": "Synthetic marble trays.",
                "QuestionType": "MC",
                "Options": ["Small tray", "Large tray"],
                "Settings": {"Selector": "SAVR"},
                "Answers": {"SelectedByPosition": b},
            },
            {
                "QuestionID": "QID192" if idx % 2 == 0 else "QID193",
                "QuestionText": "Synthetic Allais lottery.",
                "QuestionType": "MC",
                "Options": ["Option A", "Option B"],
                "Settings": {"Selector": "SAVR"},
                "Answers": {"SelectedByPosition": b},
            },
            {
                "QuestionID": "QID183" if idx % 2 == 0 else "QID184",
                "QuestionText": "Synthetic savings trip.",
                "QuestionType": "MC",
                "Options": ["Yes", "No"],
                "Settings": {"Selector": "SAVR"},
                "Answers": {"SelectedByPosition": b},
            },
            {
                "QuestionID": "QID157" if idx % 2 == 0 else "QID158",
                "QuestionText": "Synthetic framing choice.",
                "QuestionType": "MC",
                "Options": ["Strong A", "Favor A", "Slight A", "Slight B", "Favor B", "Strong B"],
                "Settings": {"Selector": "SAHR"},
                "Answers": {"SelectedByPosition": ((idx + shift) % 6) + 1},
            },
            {
                "QuestionID": ["QID189", "QID190", "QID191"][idx % 3],
                "QuestionText": "Synthetic WTA/WTP choice.",
                "QuestionType": "MC",
                "Options": [f"${10 * (i + 1)}" for i in range(10)],
                "Settings": {"Selector": "SAVR"},
                "Answers": {"SelectedByPosition": ((idx + shift) % 10) + 1},
            },
            {
                "QuestionID": "QID288",
                "QuestionText": "Synthetic benefit rating.",
                "QuestionType": "Matrix",
                "Rows": ["item1", "alcohol", "item3", "item4"],
                "RowsID": ["1", "2", "3", "4"],
                "Columns": [str(i) for i in range(1, 8)],
                "Settings": {"Selector": "Likert"},
                "Answers": {"SelectedByPosition": [1, ((idx + shift) % 7) + 1, 3, 4]},
            },
            {
                "QuestionID": "QID289",
                "QuestionText": "Synthetic risk rating.",
                "QuestionType": "Matrix",
                "Rows": ["item1", "item2", "item3", "pesticides"],
                "RowsID": ["1", "2", "3", "4"],
                "Columns": [str(i) for i in range(1, 8)],
                "Settings": {"Selector": "Likert"},
                "Answers": {"SelectedByPosition": [1, 2, 3, ((idx + shift + 2) % 7) + 1]},
            },
            {
                "QuestionID": "QID287",
                "QuestionText": "Synthetic policy support.",
                "QuestionType": "Matrix",
                "Rows": ["Carbon tax", "Clean energy", "Electricity", "Medicare for All"],
                "RowsID": ["1", "2", "3", "4"],
                "Columns": ["Strongly oppose", "Somewhat oppose", "Neither", "Somewhat support", "Strongly support"],
                "Settings": {"Selector": "Likert"},
                "Answers": {"SelectedByPosition": [((idx + shift) % 5) + 1, 3, 3, ((idx + shift + 1) % 5) + 1]},
            },
        ]
        for p_idx, pqid in enumerate(("QID9_1", "QID9_6", "QID9_14", "QID9_19", "QID9_33", "QID9_39")):
            w4_qs.append({
                "QuestionID": pqid,
                "QuestionText": f"Synthetic grocery item {pqid} priced at ${price_val + p_idx:.2f}. Buy?",
                "QuestionType": "MC",
                "Options": ["Yes, buy", "No, skip"],
                "Settings": {"Selector": "SAVR"},
                "Answers": {"SelectedByPosition": ((idx + p_idx + shift) % 2) + 1},
            })
        return [{"BlockName": "Synthetic Wave 4", "Questions": w4_qs}]

    return {
        "pid": pid,
        "wave1_3_persona_json": json.dumps(w13_blocks),
        "wave4_Q_wave1_3_A": json.dumps(_make_w4_blocks(shift=0)),
        "wave4_Q_wave4_A": json.dumps(_make_w4_blocks(shift=0 if idx % 3 != 0 else 1)),
    }


def find_pids_in_split(split_name: str, count: int) -> list[str]:
    found: list[str] = []
    n = 1
    while len(found) < count:
        sp, _ = demo3_dataset.assign_split(f"SYN_{n}")
        if sp == split_name:
            found.append(f"SYN_{n}")
        n += 1
    return found


class Demo3LeakageAndDataTests(unittest.TestCase):
    def test_leakage_assertion_rejects_overlapping_wave4_qid_in_memory(self):
        leaked_row = make_synthetic_participant("SYN_LEAK", 0, leak_qid="QID291")
        with self.assertRaises(demo3_dataset.LeakageError):
            demo3_dataset.parse_participant_record(leaked_row)

    def test_bipolar_rendering_explicitly_decodes_left_and_right_options(self):
        row = make_synthetic_participant("SYN_BIP", 0)
        parsed = demo3_dataset.parse_participant_record(row)
        bipolar_recs = [r for r in parsed["econ_memories"] if r["qid"] == "QID84"]
        self.assertEqual(len(bipolar_recs), 1)
        txt = bipolar_recs[0]["text"]
        self.assertIn("chose '$6 in 6w' over '$3 in 5w'", txt)
        self.assertIn("chose '$7 in 5w' over '$6 in 6w'", txt)

    def test_split_assignment_is_deterministic_and_disjoint(self):
        seen: dict[str, set[str]] = {"dev_smoke": set(), "pilot_pool": set(), "confirm_holdout": set()}
        for i in range(1, 300):
            s1, h1 = demo3_dataset.assign_split(str(i))
            s2, h2 = demo3_dataset.assign_split(str(i))
            self.assertEqual((s1, h1), (s2, h2))
            seen[s1].add(str(i))
        self.assertTrue(seen["dev_smoke"].isdisjoint(seen["pilot_pool"]))
        self.assertTrue(seen["dev_smoke"].isdisjoint(seen["confirm_holdout"]))
        self.assertTrue(seen["pilot_pool"].isdisjoint(seen["confirm_holdout"]))
        self.assertGreater(len(seen["dev_smoke"]), 0)
        self.assertGreater(len(seen["pilot_pool"]), 0)

    def test_length_matched_derangement_even_and_odd_cohorts(self):
        for n in (4, 5, 6):
            pids = find_pids_in_split("dev_smoke", n)
            cohort = [demo3_dataset.parse_participant_record(make_synthetic_participant(pid, i)) for i, pid in enumerate(pids)]
            dmap = demo3_dataset.build_length_matched_derangement(cohort, memory_key="econ_memories", seed=42)
            self.assertEqual(set(dmap.keys()), set(pids))
            self.assertEqual(set(dmap.values()), set(pids))
            for t_pid, d_pid in dmap.items():
                self.assertNotEqual(t_pid, d_pid)

    def test_shuffled_arm_preserves_target_demographics_and_swaps_only_memory(self):
        pids = find_pids_in_split("dev_smoke", 4)
        cohort = [demo3_dataset.parse_participant_record(make_synthetic_participant(pid, i)) for i, pid in enumerate(pids)]
        sched, _ = demo3_runner._build_schedule(cohort, arms=("B_persona", "C_econ_matched", "C_econ_shuffled"), seed=7)
        by_key = {(s["arm_id"], s["participant_id"], s["item_id"]): s for s in sched}
        pid = pids[0]
        item = cohort[0]["targets"][0]["item_id"]
        b_msg = by_key[("B_persona", pid, item)]["prompt_bundle"]["messages"][1]["content"]
        c_msg = by_key[("C_econ_matched", pid, item)]["prompt_bundle"]["messages"][1]["content"]
        s_entry = by_key[("C_econ_shuffled", pid, item)]
        s_msg = s_entry["prompt_bundle"]["messages"][1]["content"]
        self.assertNotEqual(s_entry["donor_pid"], pid)
        # Same demographic header/content as B_persona
        demo_prefix_b = b_msg.split("\n\n---\n\n")[0]
        demo_prefix_c = c_msg.split("\n\n---\n\n")[0]
        demo_prefix_s = s_msg.split("\n\n---\n\n")[0]
        self.assertEqual(demo_prefix_b, demo_prefix_c)
        self.assertEqual(demo_prefix_b, demo_prefix_s)
        # Memory payload differs between matched and shuffled
        self.assertNotEqual(c_msg, s_msg)


class Demo3ParserAndSafetyTests(unittest.TestCase):
    def test_strict_parser_rules(self):
        self.assertEqual(demo3_prompts.parse_choice_response('{"choice": 2}', 4), (2, "parsed_strict", None))
        self.assertEqual(demo3_prompts.parse_choice_response('<think>reasoning</think>\n{"choice": 3}', 4), (3, "parsed_strict", None))
        self.assertEqual(demo3_prompts.parse_choice_response('```json\n{"choice": 1}\n```', 2), (1, "parsed_fenced", None))
        self.assertEqual(demo3_prompts.parse_choice_response('{"choice": "2"}', 2), (2, "parsed_fenced", None))

        for bad in (
            '{"choice": 0}',
            '{"choice": 5}',
            '{"choice": true}',
            '{"choice": 2.5}',
            "I think option 2 is best.",
            '{"choice": 1} {"choice": 2}',
            "",
        ):
            val, status, err = demo3_prompts.parse_choice_response(bad, 4)
            self.assertIsNone(val, msg=f"Should reject {bad!r}")
            self.assertEqual(status, "parse_error", msg=f"Should reject {bad!r}")
            self.assertIsNotNone(err)

    def test_live_safety_gates_block_unconfirmed_and_offline_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "syn.json"
            pids = find_pids_in_split("dev_smoke", 2)
            fixture.write_text(json.dumps({
                "is_synthetic_fixture": True,
                "participants": [make_synthetic_participant(p, i) for i, p in enumerate(pids)],
            }), encoding="utf-8")

            # Missing --confirm-live
            with self.assertRaises(SystemExit):
                demo3_runner.main([
                    "run", "--mode", "live", "--max-usd", "1.0",
                    "--data-dir", str(fixture), "--split", "dev_smoke",
                    "--n-participants", "2", "--run-id", "blocked-live",
                    "--output-root", tmp,
                ])

            # ECHOMIND_OFFLINE=1 blocks even with --confirm-live
            prev = os.environ.get("ECHOMIND_OFFLINE")
            os.environ["ECHOMIND_OFFLINE"] = "1"
            try:
                with self.assertRaises(SystemExit):
                    demo3_runner.main([
                        "run", "--mode", "live", "--confirm-live", "--max-usd", "1.0",
                        "--data-dir", str(fixture), "--split", "dev_smoke",
                        "--n-participants", "2", "--run-id", "blocked-offline",
                        "--output-root", tmp,
                    ])
            finally:
                if prev is None:
                    os.environ.pop("ECHOMIND_OFFLINE", None)
                else:
                    os.environ["ECHOMIND_OFFLINE"] = prev

    def test_storage_refuses_mixing_mock_and_live(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "pilot.sqlite3"
            s1 = demo3_storage.PilotStore(db, is_mock=True, run_id="r1")
            s1.close()
            with self.assertRaises(RuntimeError):
                demo3_storage.PilotStore(db, is_mock=False, run_id="r1")


class Demo3AnalysisAndEndToEndTests(unittest.TestCase):
    def test_metrics_informedness_closeness_and_sign_test(self):
        self.assertAlmostEqual(demo3_analysis.ordinal_closeness(2, 4, 5), 0.5)
        self.assertAlmostEqual(demo3_analysis.ordinal_closeness(None, 2, 5), 0.0)
        self.assertAlmostEqual(demo3_analysis.two_sided_sign_test_p(6, 0), 2.0 / 64.0)

        # Constant majority predictor MUST get J = 0.0 on balanced binary item
        rows = [
            {"item_id": "i1", "num_options": 2, "ground_truth_wave4": 1, "pred": 1},
            {"item_id": "i1", "num_options": 2, "ground_truth_wave4": 1, "pred": 1},
            {"item_id": "i1", "num_options": 2, "ground_truth_wave4": 2, "pred": 1},
            {"item_id": "i1", "num_options": 2, "ground_truth_wave4": 2, "pred": 1},
        ]
        self.assertAlmostEqual(demo3_analysis.compute_binary_informedness(rows, "pred")["macro_J"], 0.0)

        # Perfect predictor gets J = 1.0
        for r in rows:
            r["pred"] = r["ground_truth_wave4"]
        self.assertAlmostEqual(demo3_analysis.compute_binary_informedness(rows, "pred")["macro_J"], 1.0)

    def test_end_to_end_mock_smoke_resume_and_readonly_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "syn.json"
            pids = find_pids_in_split("dev_smoke", 4)
            fixture.write_text(json.dumps({
                "is_synthetic_fixture": True,
                "participants": [make_synthetic_participant(p, i) for i, p in enumerate(pids)],
            }), encoding="utf-8")

            # 1. Run mock smoke test
            rc = demo3_runner.main([
                "run", "--mode", "mock", "--data-dir", str(fixture),
                "--split", "dev_smoke", "--n-participants", "4",
                "--preset", "stage1_core", "--run-id", "ut-smoke-1",
                "--output-root", tmp,
            ])
            self.assertEqual(rc, 0)

            run_dir = Path(tmp) / "ut-smoke-1"
            manifest = json.loads((run_dir / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(manifest["is_mock"])
            self.assertEqual(manifest["planned_trials"], 4 * 16 * 4)
            self.assertEqual(manifest["executed_trials"], 4 * 16 * 4)
            self.assertEqual(manifest["parse_errors"], 0)
            self.assertTrue((run_dir / "pilot-snapshot.sqlite3").is_file())

            # 2. Resume should skip all existing trials cleanly
            rc2 = demo3_runner.main([
                "run", "--mode", "mock", "--data-dir", str(fixture),
                "--split", "dev_smoke", "--n-participants", "4",
                "--preset", "stage1_core", "--run-id", "ut-smoke-1",
                "--output-root", tmp,
            ])
            self.assertEqual(rc2, 0)
            manifest2 = json.loads((run_dir / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest2["executed_trials"], 0)
            self.assertEqual(manifest2["skipped_existing_trials"], 4 * 16 * 4)

            # 3. Read-only analysis marks MOCK clearly and computes all core contrasts
            rc3 = demo3_runner.main(["analyze", "--run-dir", str(run_dir), "--n-boot", "200"])
            self.assertEqual(rc3, 0)
            summary = json.loads((run_dir / "analysis-summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["evidence_status"], "MOCK_ONLY_NOT_EMPIRICAL_EVIDENCE")
            self.assertTrue(summary["is_mock"])
            self.assertIn("C_econ_matched_vs_C_econ_shuffled", summary["paired_contrasts"])
            self.assertIn("C_econ_matched_vs_B_persona", summary["paired_contrasts"])
            shuf_audit = summary["shuffle_control_audit"]["C_econ_matched_vs_C_econ_shuffled"]
            self.assertEqual(shuf_audit["self_match_violations"], 0)
            self.assertEqual(shuf_audit["unique_donors"], 4)


if __name__ == "__main__":
    unittest.main()
