"""Read-only official HugAgent scoring + participant-clustered bootstrap analysis for Demo 4."""
from __future__ import annotations

import json
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from hugagent_data import BASELINE_Q, DOMAINS
from hugagent_storage import HugAgentStore

# Official HugAgent Appendix R.1 constants (verbatim from jajamoa/HugAgent/Benchmark/hugagent_eval.py)
LAMBDA = 0.3
MAE_MAX = 3.0
RANDOM_ANCHOR = {"bsi_acc": 51.89, "bdu_acc": 43.12, "bdu_mae": 1.88, "bdu_dir_acc": 46.74}
HUMAN_ANCHOR = {"bsi_acc": 84.84, "bdu_acc": 85.66, "bdu_mae": 0.68, "bdu_dir_acc": 88.92}


def _ati_unscaled(m: dict[str, float]) -> float:
    s_mae = max(0.0, min(1.0, 1.0 - m["bdu_mae"] / MAE_MAX))
    return 0.5 * (m["bsi_acc"] / 100.0) + 0.5 * (
        0.5 * (0.5 * s_mae + 0.5 * (m["bdu_acc"] / 100.0)) + 0.5 * (m["bdu_dir_acc"] / 100.0)
    )


def score_bdu_trial(row: dict[str, Any]) -> tuple[bool, float]:
    """Official HugAgent BDU per-item scoring (tolerance hit, 5-point normalized error)."""
    lo = int(row["scale_lo"] or 1)
    hi = int(row["scale_hi"] or 10)
    tol = 1 if (hi - lo) <= 5 else 2
    truth = json.loads(row["ground_truth_json"])
    pred = json.loads(row["parsed_value_json"])
    if pred is None or row["parse_status"] not in ("parsed_strict", "parsed_extracted"):
        return False, MAE_MAX * 2.0
    err = abs(int(pred) - int(truth))
    hit = err <= tol
    norm_err = (err / 2.0) if (hi - lo) > 5 else float(err)
    return hit, norm_err


def score_bsi_trial(row: dict[str, Any]) -> bool:
    truth = str(json.loads(row["ground_truth_json"]))
    pred = json.loads(row["parsed_value_json"])
    if pred is None or row["parse_status"] not in ("parsed_strict", "parsed_extracted"):
        return False
    allowed = [a.strip().upper() for a in truth.split("/")]
    return str(pred).strip().upper() in allowed


def score_arm_trials(arm_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute official HugAgent per-domain and macro-averaged metrics + accounting."""
    by_dom: dict[str, dict[str, list[dict[str, Any]]]] = {d: {"bsi": [], "bdu": []} for d in DOMAINS}
    for row in arm_rows:
        bucket = "bsi" if row["task_type"] == "belief_attribution" else "bdu"
        by_dom[row["domain"]][bucket].append(row)

    per_domain: dict[str, Any] = {}
    for dom in DOMAINS:
        bsi = by_dom[dom]["bsi"]
        bdu = by_dom[dom]["bdu"]
        if not bsi and not bdu:
            continue
        m: dict[str, Any] = {"n_bsi": len(bsi), "n_bdu": len(bdu)}
        if bsi:
            hits = [score_bsi_trial(r) for r in bsi]
            m["bsi_acc"] = round(100.0 * sum(hits) / len(hits), 2)
            m["bsi_unparsed"] = sum(
                r["parse_status"] not in ("parsed_strict", "parsed_extracted") for r in bsi
            )
        if bdu:
            hits_b: list[bool] = []
            errs_b: list[float] = []
            for r in bdu:
                h, e = score_bdu_trial(r)
                hits_b.append(h)
                errs_b.append(e)
            m["bdu_acc"] = round(100.0 * sum(hits_b) / len(hits_b), 2)
            m["bdu_mae"] = round(sum(errs_b) / len(errs_b), 4)
            m["bdu_unparsed"] = sum(
                r["parse_status"] not in ("parsed_strict", "parsed_extracted") for r in bdu
            )

            # Directional accuracy paired with same participant's baseline opinion item
            base_by_pid = {
                r["participant_id"]: r
                for r in bdu
                if r.get("question_type") == "opinion" and r.get("question_id") == BASELINE_Q[dom]
            }
            det: list[bool] = []
            dirs: list[bool] = []
            for r in bdu:
                if r.get("question_type") != "opinion" or r.get("question_id") == BASELINE_Q[dom]:
                    continue
                b = base_by_pid.get(r["participant_id"])
                if b is None:
                    continue
                p_cur = json.loads(r["parsed_value_json"])
                p_base = json.loads(b["parsed_value_json"])
                if p_cur is None or p_base is None:
                    continue
                y_cur = int(json.loads(r["ground_truth_json"]))
                y_base = int(json.loads(b["ground_truth_json"]))
                dy = y_cur - y_base
                dp = int(p_cur) - int(p_base)
                det.append((dy == 0) == (dp == 0))
                if dy != 0 and dp != 0:
                    dirs.append((dy > 0) == (dp > 0))
            m["bdu_dir_pairs"] = len(det)
            if det:
                dir_score = 100.0 * (
                    LAMBDA * (sum(det) / len(det))
                    + (1.0 - LAMBDA) * (sum(dirs) / len(dirs) if dirs else 0.0)
                )
                m["bdu_dir_acc"] = round(dir_score, 2)
        per_domain[dom] = m

    overall: dict[str, Any] = {
        "n_trials": len(arm_rows),
        "n_participants": len({r["participant_id"] for r in arm_rows}),
        "parsed_strict": sum(r["parse_status"] == "parsed_strict" for r in arm_rows),
        "parsed_extracted": sum(r["parse_status"] == "parsed_extracted" for r in arm_rows),
        "parse_errors": sum(
            r["parse_status"] not in ("parsed_strict", "parsed_extracted") and not r.get("error_text")
            for r in arm_rows
        ),
        "api_errors": sum(bool(r.get("error_text")) for r in arm_rows),
        "mean_est_input_tokens": round(
            statistics.mean(r["est_input_tokens"] for r in arm_rows), 1
        ) if arm_rows else 0.0,
        "total_est_cost_usd": round(sum(float(r.get("est_cost_usd") or 0.0) for r in arm_rows), 5),
    }

    # Retrieval diagnostics if present
    ret_rels, ret_reds = [], []
    for r in arm_rows:
        if r.get("retrieval_json"):
            rj = json.loads(r["retrieval_json"])
            if "mean_query_relevance" in rj:
                ret_rels.append(float(rj["mean_query_relevance"]))
            if "intra_set_redundancy" in rj:
                ret_reds.append(float(rj["intra_set_redundancy"]))
    if ret_rels:
        overall["mean_retrieval_relevance"] = round(statistics.mean(ret_rels), 4)
        overall["mean_retrieval_redundancy"] = round(statistics.mean(ret_reds), 4)

    for metric in ("bsi_acc", "bdu_acc", "bdu_mae", "bdu_dir_acc"):
        vals = [per_domain[d][metric] for d in per_domain if metric in per_domain[d]]
        if vals:
            overall[metric] = round(sum(vals) / len(vals), 4 if metric == "bdu_mae" else 2)

    if all(k in overall for k in ("bsi_acc", "bdu_acc", "bdu_mae", "bdu_dir_acc")):
        u = _ati_unscaled(overall)
        overall["ati"] = round(
            100.0 * (u - _ati_unscaled(RANDOM_ANCHOR)) / (_ati_unscaled(HUMAN_ANCHOR) - _ati_unscaled(RANDOM_ANCHOR)),
            2,
        )

    return {"overall": overall, "per_domain": per_domain}


def participant_clustered_contrast(
    left_rows: list[dict[str, Any]],
    right_rows: list[dict[str, Any]],
    *,
    n_boot: int = 5000,
    seed: int = 20261214,
) -> dict[str, Any]:
    """Whole-person paired bootstrap on BDU participant-level accuracy & MAE deltas."""
    left_by_pid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    right_by_pid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in left_rows:
        if r["task_type"] != "belief_attribution":
            left_by_pid[r["participant_id"]].append(r)
    for r in right_rows:
        if r["task_type"] != "belief_attribution":
            right_by_pid[r["participant_id"]].append(r)

    common_pids = sorted(set(left_by_pid) & set(right_by_pid))
    if not common_pids:
        return {"n_participants": 0}

    acc_deltas: list[float] = []
    mae_deltas: list[float] = []
    for pid in common_pids:
        l_scores = [score_bdu_trial(r) for r in left_by_pid[pid]]
        r_scores = [score_bdu_trial(r) for r in right_by_pid[pid]]
        l_acc = 100.0 * sum(h for h, _ in l_scores) / len(l_scores)
        r_acc = 100.0 * sum(h for h, _ in r_scores) / len(r_scores)
        l_mae = sum(e for _, e in l_scores) / len(l_scores)
        r_mae = sum(e for _, e in r_scores) / len(r_scores)
        acc_deltas.append(l_acc - r_acc)
        mae_deltas.append(l_mae - r_mae)

    def boot_ci(vals: list[float]) -> dict[str, Any]:
        rng = random.Random(seed)
        n = len(vals)
        mean_val = sum(vals) / n
        if n == 1:
            return {
                "mean": round(mean_val, 3),
                "ci95": [round(mean_val, 3), round(mean_val, 3)],
                "n_pos": int(mean_val > 0),
                "n_zero": int(mean_val == 0),
                "n_neg": int(mean_val < 0),
            }
        boots = sorted(
            sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot)
        )
        lo = boots[int(0.025 * n_boot)]
        hi = boots[int(0.975 * n_boot)]
        return {
            "mean": round(mean_val, 3),
            "ci95": [round(lo, 3), round(hi, 3)],
            "n_pos": sum(v > 0 for v in vals),
            "n_zero": sum(v == 0 for v in vals),
            "n_neg": sum(v < 0 for v in vals),
        }

    return {
        "n_participants": len(common_pids),
        "bdu_acc_delta_pp": boot_ci(acc_deltas),   # positive = left better
        "bdu_mae_delta": boot_ci(mae_deltas),      # negative = left better (lower error)
    }


def analyze_run(
    run_dir: Path,
    *,
    n_boot: int = 5000,
    seed: int = 20261214,
) -> dict[str, Any]:
    """Read-only analysis of a completed or partial Demo 4 SQLite database."""
    db_path = Path(run_dir) / "pilot.sqlite3"
    if not db_path.is_file():
        raise FileNotFoundError(f"Missing SQLite database: {db_path}")

    with HugAgentStore(db_path, readonly=True) as store:
        meta = store.get_all_meta()
        trials = store.load_all_trials()
        reflections = store.load_all_reflections()

    modes = {int(r["is_mock"]) for r in trials} | {int(r["is_mock"]) for r in reflections}
    if len(modes) > 1:
        raise RuntimeError(f"Refusing to analyze mixed mock + live database: {db_path}")
    is_mock = (1 in modes) if modes else True

    by_arm: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in trials:
        by_arm[r["arm_id"]].append(r)

    arm_reports = {arm: score_arm_trials(rows) for arm, rows in sorted(by_arm.items())}

    contrast_pairs = [
        ("E_topk_reflection", "C_vanilla_topk"),
        ("D_improved_topk", "C_vanilla_topk"),
        ("E_topk_reflection", "D_improved_topk"),
        ("E_topk_reflection", "E_shuffled_control"),
        ("E_topk_reflection", "B_full_context"),
        ("C_vanilla_topk", "B_full_context"),
        ("B_full_context", "A_demo_only"),
    ]
    contrasts = {}
    for left, right in contrast_pairs:
        if left in by_arm and right in by_arm:
            contrasts[f"{left} - {right}"] = participant_clustered_contrast(
                by_arm[left], by_arm[right], n_boot=n_boot, seed=seed
            )

    reflection_summary = {
        "n_reflections": len(reflections),
        "n_errors": sum(bool(r.get("error_text")) for r in reflections),
        "total_est_cost_usd": round(sum(float(r.get("est_cost_usd") or 0.0) for r in reflections), 5),
    }

    return {
        "evidence_status": "MOCK_ONLY_NOT_EMPIRICAL_EVIDENCE" if is_mock else "LIVE_EMPIRICAL_OBSERVATION",
        "is_mock": is_mock,
        "run_dir": str(run_dir),
        "run_meta": meta,
        "reflections": reflection_summary,
        "arms": arm_reports,
        "paired_contrasts": contrasts,
    }


def export_hugagent_responses(run_dir: Path, arm_id: str, out_path: Path) -> int:
    """Export one arm's raw responses in official hugagent_eval.py --score JSONL format."""
    db_path = Path(run_dir) / "pilot.sqlite3"
    with HugAgentStore(db_path, readonly=True) as store:
        trials = [r for r in store.load_all_trials() if r["arm_id"] == arm_id]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(
            {
                "item_id": r["item_id"],
                "response": r["raw_response"],
                "parsed": json.loads(r["parsed_value_json"]),
            },
            ensure_ascii=False,
        )
        for r in trials
    ]
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(lines)
