"""Read-only statistical analysis for Demo 3 Stage 1 memory-injection pilot.

Computes participant-clustered metrics, whole-person paired bootstrap 95% CIs,
binary informedness J = TPR + TNR - 1, normalized ordinal closeness, raw MAE,
population majority baseline (leave-one-participant-out), human two-week
test-retest reference, between-person SD, and strict denominator accounting.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import statistics
from typing import Any

from demo3_storage import read_run_readonly


def ordinal_closeness(pred: int | None, truth: int, num_options: int) -> float:
    if pred is None or num_options < 2:
        return 0.0
    return max(0.0, 1.0 - abs(pred - truth) / float(num_options - 1))


def exact_match(pred: int | None, truth: int) -> float:
    return 1.0 if (pred is not None and pred == truth) else 0.0


def two_sided_sign_test_p(n_pos: int, n_neg: int) -> float | None:
    n = n_pos + n_neg
    if n == 0:
        return None
    k = min(n_pos, n_neg)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / float(2 ** n)
    return min(1.0, 2.0 * tail)


def _mean(vals: list[float]) -> float | None:
    return sum(vals) / len(vals) if vals else None


def _sd(vals: list[float]) -> float | None:
    return statistics.stdev(vals) if len(vals) >= 2 else None


def compute_binary_informedness(rows: list[dict[str, Any]], pred_key: str) -> dict[str, Any]:
    """Macro-averaged Youden's J = TPR + TNR - 1 across binary items (num_options == 2)."""
    by_item: dict[str, list[tuple[int | None, int]]] = defaultdict(list)
    for r in rows:
        if int(r["num_options"]) == 2:
            by_item[r["item_id"]].append((r.get(pred_key), int(r["ground_truth_wave4"])))

    per_item: dict[str, float | None] = {}
    valid_js: list[float] = []
    for item_id, pairs in sorted(by_item.items()):
        # Positive class is option 1 (e.g., "Yes, I would purchase" / first option)
        pos_total = sum(1 for _, y in pairs if y == 1)
        neg_total = sum(1 for _, y in pairs if y == 2)
        if pos_total == 0 or neg_total == 0:
            per_item[item_id] = None
            continue
        tp = sum(1 for p, y in pairs if p == 1 and y == 1)
        tn = sum(1 for p, y in pairs if p == 2 and y == 2)
        # Parse errors (p is None) count as neither TP nor TN (strict denominator)
        j = (tp / pos_total) + (tn / neg_total) - 1.0
        per_item[item_id] = round(j, 6)
        valid_js.append(j)
    return {
        "macro_J": round(sum(valid_js) / len(valid_js), 6) if valid_js else None,
        "n_binary_items_evaluable": len(valid_js),
        "n_binary_items_total": len(by_item),
        "per_item_J": per_item,
    }


def compute_leave_one_out_majority_predictions(
    canonical_rows: list[dict[str, Any]],
    external_item_counts: dict[str, dict[int, int]] | None = None,
) -> dict[tuple[str, str], int]:
    """Predict modal Wave 4 choice for each (participant_id, item_id) without self-peeking."""
    item_counts: dict[str, Counter[int]] = defaultdict(Counter)
    if external_item_counts:
        for item_id, cdict in external_item_counts.items():
            for opt, cnt in cdict.items():
                item_counts[item_id][int(opt)] += int(cnt)
    else:
        for r in canonical_rows:
            item_counts[r["item_id"]][int(r["ground_truth_wave4"])] += 1

    preds: dict[tuple[str, str], int] = {}
    for r in canonical_rows:
        pid = r["participant_id"]
        item_id = r["item_id"]
        truth = int(r["ground_truth_wave4"])
        counts = Counter(item_counts[item_id])
        if not external_item_counts:
            counts[truth] = max(0, counts[truth] - 1)
        # Deterministic tie-break: highest count, then smallest option index
        best_opt = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        preds[(pid, item_id)] = int(best_opt)
    return preds


def _summarize_predictor_rows(
    rows: list[dict[str, Any]],
    pred_key: str,
    *,
    strict_denominator: bool = True,
) -> dict[str, Any]:
    filtered = rows if strict_denominator else [r for r in rows if r.get(pred_key) is not None]
    by_pid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in filtered:
        by_pid[r["participant_id"]].append(r)

    per_person_exact: dict[str, float] = {}
    per_person_close: dict[str, float] = {}
    per_person_norm_pred: dict[str, float] = {}
    ordinal_abs_errors: list[float] = []

    for pid, p_rows in sorted(by_pid.items()):
        ex_vals = [exact_match(r.get(pred_key), int(r["ground_truth_wave4"])) for r in p_rows]
        cl_vals = [
            ordinal_closeness(r.get(pred_key), int(r["ground_truth_wave4"]), int(r["num_options"]))
            for r in p_rows
        ]
        per_person_exact[pid] = sum(ex_vals) / len(ex_vals)
        per_person_close[pid] = sum(cl_vals) / len(cl_vals)
        norm_preds = [
            (float(r[pred_key]) - 1.0) / float(int(r["num_options"]) - 1)
            for r in p_rows
            if r.get(pred_key) is not None and int(r["num_options"]) >= 2
        ]
        if norm_preds:
            per_person_norm_pred[pid] = sum(norm_preds) / len(norm_preds)
        for r in p_rows:
            if int(r["num_options"]) > 2 and r.get(pred_key) is not None:
                ordinal_abs_errors.append(abs(float(r[pred_key]) - float(r["ground_truth_wave4"])))

    by_domain: dict[str, dict[str, float | None]] = {}
    domains = sorted({r["domain"] for r in filtered})
    for dom in domains:
        d_rows = [r for r in filtered if r["domain"] == dom]
        d_by_pid: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in d_rows:
            d_by_pid[r["participant_id"]].append(r)
        d_ex = [
            sum(exact_match(r.get(pred_key), int(r["ground_truth_wave4"])) for r in pr) / len(pr)
            for pr in d_by_pid.values()
        ]
        d_cl = [
            sum(ordinal_closeness(r.get(pred_key), int(r["ground_truth_wave4"]), int(r["num_options"])) for r in pr) / len(pr)
            for pr in d_by_pid.values()
        ]
        by_domain[dom] = {
            "n_participants": len(d_by_pid),
            "n_observations": len(d_rows),
            "exact_accuracy": round(_mean(d_ex), 6) if d_ex else None,
            "ordinal_closeness": round(_mean(d_cl), 6) if d_cl else None,
        }

    bin_j = compute_binary_informedness(filtered, pred_key)
    ex_list = list(per_person_exact.values())
    cl_list = list(per_person_close.values())
    norm_list = list(per_person_norm_pred.values())
    return {
        "n_participants": len(by_pid),
        "n_observations": len(filtered),
        "exact_accuracy": round(_mean(ex_list), 6) if ex_list else None,
        "exact_accuracy_person_sd": round(_sd(ex_list), 6) if len(ex_list) >= 2 else None,
        "ordinal_closeness": round(_mean(cl_list), 6) if cl_list else None,
        "ordinal_closeness_person_sd": round(_sd(cl_list), 6) if len(cl_list) >= 2 else None,
        "binary_informedness_J": bin_j["macro_J"],
        "binary_informedness_detail": bin_j,
        "ordinal_mae_parsed": round(_mean(ordinal_abs_errors), 6) if ordinal_abs_errors else None,
        "between_person_normalized_response_sd": round(_sd(norm_list), 6) if len(norm_list) >= 2 else None,
        "by_domain": by_domain,
        "_per_person_exact": per_person_exact,
        "_per_person_close": per_person_close,
    }


def _paired_bootstrap_contrast(
    left_rows: list[dict[str, Any]],
    right_rows: list[dict[str, Any]],
    *,
    n_boot: int = 5000,
    seed: int = 20261208,
    domain_filter: str | None = None,
) -> dict[str, Any]:
    """Participant-clustered paired contrast (left - right) with whole-person bootstrap 95% CIs."""
    l_map = {(r["participant_id"], r["item_id"]): r for r in left_rows if domain_filter is None or r["domain"] == domain_filter}
    r_map = {(r["participant_id"], r["item_id"]): r for r in right_rows if domain_filter is None or r["domain"] == domain_filter}
    shared_keys = sorted(set(l_map) & set(r_map))
    by_pid: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for k in shared_keys:
        by_pid[k[0]].append((l_map[k], r_map[k]))
    pids = sorted(by_pid.keys())
    if not pids:
        return {"n_participants": 0, "n_paired_items": 0}

    deltas_exact: list[float] = []
    deltas_close: list[float] = []
    complete_deltas_exact: list[float] = []
    complete_n_items = 0
    for pid in pids:
        pairs = by_pid[pid]
        l_ex = sum(exact_match(a["parsed_choice"], int(a["ground_truth_wave4"])) for a, _ in pairs) / len(pairs)
        r_ex = sum(exact_match(b["parsed_choice"], int(b["ground_truth_wave4"])) for _, b in pairs) / len(pairs)
        l_cl = sum(ordinal_closeness(a["parsed_choice"], int(a["ground_truth_wave4"]), int(a["num_options"])) for a, _ in pairs) / len(pairs)
        r_cl = sum(ordinal_closeness(b["parsed_choice"], int(b["ground_truth_wave4"]), int(b["num_options"])) for _, b in pairs) / len(pairs)
        deltas_exact.append(l_ex - r_ex)
        deltas_close.append(l_cl - r_cl)

        parsed_pairs = [(a, b) for a, b in pairs if a["parsed_choice"] is not None and b["parsed_choice"] is not None]
        if parsed_pairs:
            complete_n_items += len(parsed_pairs)
            cl_ex = sum(exact_match(a["parsed_choice"], int(a["ground_truth_wave4"])) for a, _ in parsed_pairs) / len(parsed_pairs)
            cr_ex = sum(exact_match(b["parsed_choice"], int(b["ground_truth_wave4"])) for _, b in parsed_pairs) / len(parsed_pairs)
            complete_deltas_exact.append(cl_ex - cr_ex)

    rng = random.Random(seed)
    n = len(pids)
    boot_ex: list[float] = []
    boot_cl: list[float] = []
    boot_j: list[float] = []

    # Pre-group binary rows by pid for fast clustered J bootstrap
    l_bin_by_pid = {pid: [a for a, _ in by_pid[pid] if int(a["num_options"]) == 2] for pid in pids}
    r_bin_by_pid = {pid: [b for _, b in by_pid[pid] if int(b["num_options"]) == 2] for pid in pids}
    has_binary = any(l_bin_by_pid.values())

    obs_j_delta = None
    if has_binary:
        jl = compute_binary_informedness([x for pid in pids for x in l_bin_by_pid[pid]], "parsed_choice")["macro_J"]
        jr = compute_binary_informedness([x for pid in pids for x in r_bin_by_pid[pid]], "parsed_choice")["macro_J"]
        if jl is not None and jr is not None:
            obs_j_delta = jl - jr

    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        boot_ex.append(sum(deltas_exact[i] for i in idxs) / n)
        boot_cl.append(sum(deltas_close[i] for i in idxs) / n)
        if has_binary and obs_j_delta is not None:
            sampled_l = [row for i in idxs for row in l_bin_by_pid[pids[i]]]
            sampled_r = [row for i in idxs for row in r_bin_by_pid[pids[i]]]
            jl_b = compute_binary_informedness(sampled_l, "parsed_choice")["macro_J"]
            jr_b = compute_binary_informedness(sampled_r, "parsed_choice")["macro_J"]
            if jl_b is not None and jr_b is not None:
                boot_j.append(jl_b - jr_b)

    boot_ex.sort()
    boot_cl.sort()
    boot_j.sort()
    lo_idx = int(0.025 * len(boot_ex))
    hi_idx = min(len(boot_ex) - 1, int(0.975 * len(boot_ex)))

    n_pos = sum(1 for d in deltas_exact if d > 1e-12)
    n_neg = sum(1 for d in deltas_exact if d < -1e-12)
    n_tie = n - n_pos - n_neg

    result = {
        "n_participants": n,
        "n_paired_items": len(shared_keys),
        "exact_accuracy_delta": {
            "mean": round(sum(deltas_exact) / n, 6),
            "median": round(statistics.median(deltas_exact), 6),
            "sd": round(_sd(deltas_exact), 6) if n >= 2 else None,
            "ci95_low": round(boot_ex[lo_idx], 6),
            "ci95_high": round(boot_ex[hi_idx], 6),
            "n_improved": n_pos,
            "n_tied": n_tie,
            "n_worsened": n_neg,
            "sign_test_p_two_sided": round(two_sided_sign_test_p(n_pos, n_neg), 6) if (n_pos + n_neg) > 0 else None,
            "complete_case_sensitivity_mean": round(_mean(complete_deltas_exact), 6) if complete_deltas_exact else None,
            "complete_case_paired_items": complete_n_items,
        },
        "ordinal_closeness_delta": {
            "mean": round(sum(deltas_close) / n, 6),
            "median": round(statistics.median(deltas_close), 6),
            "ci95_low": round(boot_cl[lo_idx], 6),
            "ci95_high": round(boot_cl[hi_idx], 6),
        },
        "binary_informedness_J_delta": {
            "mean": round(obs_j_delta, 6) if obs_j_delta is not None else None,
            "ci95_low": round(boot_j[int(0.025 * len(boot_j))], 6) if boot_j else None,
            "ci95_high": round(boot_j[min(len(boot_j) - 1, int(0.975 * len(boot_j)))], 6) if boot_j else None,
        },
    }
    return result


def analyze_run(
    db_path: str | Path,
    *,
    n_boot: int = 5000,
    seed: int = 20261208,
    external_item_counts: dict[str, dict[int, int]] | None = None,
) -> dict[str, Any]:
    """Run complete read-only evaluation on one Demo 3 Stage 1 SQLite database."""
    meta, trials, events = read_run_readonly(db_path)
    if not trials:
        raise ValueError(f"No trials found in {db_path}")

    mock_flags = {int(t["is_mock"]) for t in trials}
    if len(mock_flags) != 1:
        raise RuntimeError(f"Mixed MOCK and LIVE trials detected in {db_path}: {mock_flags}")
    is_mock = next(iter(mock_flags)) == 1

    by_arm: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in trials:
        by_arm[t["arm_id"]].append(t)
    arm_order = sorted(by_arm.keys())

    # 1. Mandatory denominator and accounting table
    accounting: dict[str, dict[str, Any]] = {}
    for arm in arm_order:
        rows = by_arm[arm]
        n_total = len(rows)
        n_completed = sum(1 for r in rows if r["status"] == "completed")
        n_errors = sum(1 for r in rows if r["status"] != "completed")
        n_strict = sum(1 for r in rows if r["parse_status"] == "parsed_strict")
        n_fenced = sum(1 for r in rows if r["parse_status"] == "parsed_fenced")
        n_parse_err = sum(1 for r in rows if r["parse_status"] == "parse_error")
        accounting[arm] = {
            "recorded_trials": n_total,
            "completed_calls": n_completed,
            "api_error_trials": n_errors,
            "parsed_strict": n_strict,
            "parsed_fenced": n_fenced,
            "parse_error_trials": n_parse_err,
            "parse_failure_rate": round(n_parse_err / n_total, 6) if n_total else 0.0,
            "prompt_tokens_sum": sum(int(r["prompt_tokens"] or 0) for r in rows),
            "completion_tokens_sum": sum(int(r["completion_tokens"] or 0) for r in rows),
            "cached_tokens_sum": sum(int(r["cached_tokens"] or 0) for r in rows),
            "mean_prompt_chars": round(sum(int(r["prompt_chars"]) for r in rows) / n_total, 1),
            "mean_memory_chars": round(sum(int(r["memory_chars"]) for r in rows) / n_total, 1),
        }

    # 2. Per-arm primary & sensitivity summaries
    arm_metrics: dict[str, Any] = {}
    for arm in arm_order:
        strict_sum = _summarize_predictor_rows(by_arm[arm], "parsed_choice", strict_denominator=True)
        parsed_only_sum = _summarize_predictor_rows(by_arm[arm], "parsed_choice", strict_denominator=False)
        strict_clean = {k: v for k, v in strict_sum.items() if not k.startswith("_")}
        strict_clean["parsed_only_sensitivity"] = {
            "n_observations": parsed_only_sum["n_observations"],
            "exact_accuracy": parsed_only_sum["exact_accuracy"],
            "ordinal_closeness": parsed_only_sum["ordinal_closeness"],
            "binary_informedness_J": parsed_only_sum["binary_informedness_J"],
        }
        arm_metrics[arm] = strict_clean

    # 3. Canonical participant-item set for population baseline & human retest reference
    canonical_rows = by_arm[arm_order[0]]
    pop_preds = compute_leave_one_out_majority_predictions(
        canonical_rows, external_item_counts=external_item_counts
    )
    ref_rows = []
    human_truth_norm_by_pid: dict[str, list[float]] = defaultdict(list)
    for r in canonical_rows:
        rec = dict(r)
        rec["pop_majority_pred"] = pop_preds[(r["participant_id"], r["item_id"])]
        ref_rows.append(rec)
        if int(r["num_options"]) >= 2:
            human_truth_norm_by_pid[r["participant_id"]].append(
                (float(r["ground_truth_wave4"]) - 1.0) / float(int(r["num_options"]) - 1)
            )

    pop_summary = {
        k: v
        for k, v in _summarize_predictor_rows(ref_rows, "pop_majority_pred", strict_denominator=True).items()
        if not k.startswith("_")
    }
    pop_summary["method"] = "external_population_mode" if external_item_counts else "leave_one_participant_out_mode"

    retest_available = [r for r in ref_rows if r.get("human_retest_wave1_3") is not None]
    if retest_available:
        retest_summary = {
            k: v
            for k, v in _summarize_predictor_rows(retest_available, "human_retest_wave1_3", strict_denominator=True).items()
            if not k.startswith("_")
        }
        retest_summary["interpretation_note"] = (
            "Human Wave 1-3 -> Wave 4 repeat agreement is an empirical reliability reference, "
            "not a universal upper ceiling."
        )
    else:
        retest_summary = None

    human_person_means = [sum(v) / len(v) for v in human_truth_norm_by_pid.values() if v]
    human_between_person_sd = round(_sd(human_person_means), 6) if len(human_person_means) >= 2 else None

    # 4. Pre-specified paired contrasts
    candidate_contrasts = [
        ("C_econ_matched_vs_C_econ_shuffled", "C_econ_matched", "C_econ_shuffled"),
        ("C_econ_matched_vs_B_persona", "C_econ_matched", "B_persona"),
        ("C_econ_shuffled_vs_B_persona", "C_econ_shuffled", "B_persona"),
        ("B_persona_vs_A_base", "B_persona", "A_base"),
        ("C_full_matched_vs_C_full_shuffled", "C_full_matched", "C_full_shuffled"),
        ("C_full_matched_vs_B_persona", "C_full_matched", "B_persona"),
        ("C_full_matched_vs_C_econ_matched", "C_full_matched", "C_econ_matched"),
    ]
    contrasts: dict[str, Any] = {}
    domains = sorted({t["domain"] for t in trials})
    for idx, (label, left, right) in enumerate(candidate_contrasts):
        if left in by_arm and right in by_arm:
            entry = _paired_bootstrap_contrast(
                by_arm[left], by_arm[right], n_boot=n_boot, seed=seed + idx * 17
            )
            entry["by_domain"] = {
                dom: _paired_bootstrap_contrast(
                    by_arm[left],
                    by_arm[right],
                    n_boot=min(n_boot, 2000),
                    seed=seed + idx * 17 + d_i + 1,
                    domain_filter=dom,
                )
                for d_i, dom in enumerate(domains)
            }
            contrasts[label] = entry

    # 5. Item-level accuracy breakdown across arms
    item_breakdown: dict[str, dict[str, Any]] = {}
    all_items = sorted({t["item_id"] for t in canonical_rows})
    for item_id in all_items:
        item_entry: dict[str, Any] = {}
        sample_row = next(r for r in canonical_rows if r["item_id"] == item_id)
        item_entry["domain"] = sample_row["domain"]
        item_entry["num_options"] = int(sample_row["num_options"])
        for arm in arm_order:
            i_rows = [r for r in by_arm[arm] if r["item_id"] == item_id]
            item_entry[arm] = {
                "n": len(i_rows),
                "exact_accuracy": round(
                    sum(exact_match(r["parsed_choice"], int(r["ground_truth_wave4"])) for r in i_rows) / len(i_rows), 4
                ) if i_rows else None,
                "ordinal_closeness": round(
                    sum(ordinal_closeness(r["parsed_choice"], int(r["ground_truth_wave4"]), int(r["num_options"])) for r in i_rows) / len(i_rows), 4
                ) if i_rows else None,
            }
        item_breakdown[item_id] = item_entry

    # 6. Shuffled-person integrity audit directly from recorded trials
    shuffle_audit: dict[str, Any] = {}
    for matched_arm, shuf_arm in (("C_econ_matched", "C_econ_shuffled"), ("C_full_matched", "C_full_shuffled")):
        if matched_arm in by_arm and shuf_arm in by_arm:
            m_pids = {r["participant_id"]: r["memory_chars"] for r in by_arm[matched_arm]}
            s_rows_by_pid = {r["participant_id"]: (r["donor_pid"], r["memory_chars"]) for r in by_arm[shuf_arm]}
            self_matches = [pid for pid, (dpid, _) in s_rows_by_pid.items() if dpid == pid]
            char_diffs = [abs(m_pids[pid] - s_rows_by_pid[pid][1]) for pid in m_pids if pid in s_rows_by_pid]
            shuffle_audit[f"{matched_arm}_vs_{shuf_arm}"] = {
                "self_match_violations": len(self_matches),
                "unique_donors": len({dpid for dpid, _ in s_rows_by_pid.values()}),
                "n_targets": len(s_rows_by_pid),
                "mean_abs_memory_char_diff": round(sum(char_diffs) / len(char_diffs), 1) if char_diffs else None,
                "max_abs_memory_char_diff": max(char_diffs) if char_diffs else None,
            }

    return {
        "evidence_status": (
            "MOCK_ONLY_NOT_EMPIRICAL_EVIDENCE"
            if is_mock
            else "LIVE_OBSERVED_EXPLORATORY_PILOT"
        ),
        "is_mock": is_mock,
        "run_meta": meta,
        "accounting": accounting,
        "human_wave4_between_person_sd": human_between_person_sd,
        "population_majority_baseline": pop_summary,
        "human_test_retest_reference": retest_summary,
        "arm_metrics": arm_metrics,
        "paired_contrasts": contrasts,
        "shuffle_control_audit": shuffle_audit,
        "item_breakdown": item_breakdown,
        "audit_event_count": len(events),
    }
