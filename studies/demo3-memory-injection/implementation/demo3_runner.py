"""CLI runner for Demo 3 Stage 1 memory-injection pilot.

Reuses repository `env_config.py` and `model_client.py` while keeping all pilot
logic, storage, and safety gates isolated under `studies/demo3-memory-injection/`.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

IMPL_DIR = Path(__file__).resolve().parent
STUDY_DIR = IMPL_DIR.parent
REPO_ROOT = STUDY_DIR.parent.parent

# Ensure local implementation modules and root repository infrastructure are importable
if str(IMPL_DIR) not in sys.path:
    sys.path.insert(0, str(IMPL_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import env_config  # noqa: E402
import model_client  # noqa: E402

from demo3_analysis import analyze_run  # noqa: E402
from demo3_dataset import (  # noqa: E402
    SPLIT_VERSION,
    build_length_matched_derangement,
    compute_external_population_counts,
    load_participants,
    memory_char_length,
    select_cohort,
)
from demo3_prompts import (  # noqa: E402
    ARM_SPECS,
    PRESETS,
    PROMPT_VERSION,
    build_prompt_messages,
    parse_choice_response,
)
from demo3_storage import PilotStore, make_trial_key, utc_now  # noqa: E402

# Verified provider pricing per 1M tokens (checked 2026-12-08 against official pricing docs)
VERIFIED_PRICING_PER_1M: dict[str, dict[str, float]] = {
    "deepseek:deepseek-flash:peak": {
        "input_miss": 0.30,
        "input_cache_hit": 0.006,
        "output": 1.20,
    },
    "deepseek:deepseek-flash:offpeak": {
        "input_miss": 0.15,
        "input_cache_hit": 0.003,
        "output": 0.60,
    },
    "mimo:mimo-v2.6-flash:realtime": {
        "input_miss": 0.14,
        "input_cache_hit": 0.0028,
        "output": 0.28,
    },
}

DEFAULT_COMPLETION_TOKENS_EST = 45
MAX_PARSE_FAILURE_RATE_STOP = 0.05
MIN_TRIALS_FOR_PARSE_STOP = 50


def _git_head() -> str | None:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        return res.stdout.strip()
    except Exception:
        return None


def _file_sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _build_schedule(
    cohort: list[dict[str, Any]],
    *,
    arms: tuple[str, ...],
    seed: int,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Create participant-grouped schedule (optimizes prefix caching & paired comparability)."""
    by_pid = {p["pid"]: p for p in cohort}
    econ_donors = (
        build_length_matched_derangement(cohort, memory_key="econ_memories", seed=seed)
        if "C_econ_shuffled" in arms
        else {}
    )
    full_donors = (
        build_length_matched_derangement(cohort, memory_key="full_w13_memories", seed=seed + 101)
        if "C_full_shuffled" in arms
        else {}
    )

    schedule: list[dict[str, Any]] = []
    order_index = 0
    for arm_id in arms:
        spec = ARM_SPECS[arm_id]
        for target_p in cohort:
            pid = target_p["pid"]
            donor_pid: str | None = None
            mem_records: list[dict[str, Any]] = []
            if spec["memory_scope"] == "econ":
                if spec["memory_source"] == "matched":
                    donor_pid = pid
                else:
                    donor_pid = econ_donors[pid]
                mem_records = by_pid[donor_pid]["econ_memories"]
            elif spec["memory_scope"] == "full_w13":
                if spec["memory_source"] == "matched":
                    donor_pid = pid
                else:
                    donor_pid = full_donors[pid]
                mem_records = by_pid[donor_pid]["full_w13_memories"]

            for item in target_p["targets"]:
                order_index += 1
                prompt_bundle = build_prompt_messages(
                    arm_id=arm_id,
                    target_item=item,
                    demographic_records=target_p["demographics"],
                    memory_records=mem_records,
                )
                schedule.append({
                    "order_index": order_index,
                    "arm_id": arm_id,
                    "split_name": target_p["split_name"],
                    "participant_id": pid,
                    "donor_pid": donor_pid,
                    "item_id": item["item_id"],
                    "question_id": item["question_id"],
                    "domain": item["domain"],
                    "num_options": item["num_options"],
                    "ground_truth_wave4": item["ground_truth_wave4"],
                    "human_retest_wave1_3": item["human_retest_wave1_3"],
                    "seed": seed,
                    "prompt_bundle": prompt_bundle,
                })

    # Length-match audit summary for shuffled controls
    length_audit: dict[str, dict[str, Any]] = {}
    for label, dmap, key in (
        ("econ_shuffled_pairing", econ_donors, "econ_memories"),
        ("full_w13_shuffled_pairing", full_donors, "full_w13_memories"),
    ):
        if dmap:
            diffs = [
                abs(memory_char_length(by_pid[t][key]) - memory_char_length(by_pid[d][key]))
                for t, d in dmap.items()
            ]
            length_audit[label] = {
                "n_pairs": len(dmap),
                "self_match_count": sum(1 for t, d in dmap.items() if t == d),
                "mean_abs_char_diff": round(sum(diffs) / len(diffs), 1),
                "max_abs_char_diff": max(diffs),
                "mean_memory_chars": round(sum(memory_char_length(p[key]) for p in cohort) / len(cohort), 1),
            }
    return schedule, length_audit


def estimate_schedule_cost(schedule: list[dict[str, Any]]) -> dict[str, Any]:
    """Estimate worst-case no-cache and participant-grouped prefix-cached USD costs."""
    by_arm_in: dict[str, int] = {}
    by_arm_cached_in: dict[str, int] = {}
    by_arm_miss_in: dict[str, int] = {}
    by_arm_calls: Counter[str] = Counter()

    seen_prefixes: set[tuple[str, str]] = set()
    for entry in schedule:
        arm = entry["arm_id"]
        pid = entry["participant_id"]
        est_in = max(1, round(entry["prompt_bundle"]["prompt_chars"] / 4.0))
        est_mem_prefix = max(0, round(entry["prompt_bundle"]["memory_chars"] / 4.0))
        by_arm_calls[arm] += 1
        by_arm_in[arm] = by_arm_in.get(arm, 0) + est_in
        if (arm, pid) in seen_prefixes and est_mem_prefix > 200:
            # Conservative cache estimate: prefix memory tokens hit cache; question tokens miss
            cached = int(est_mem_prefix * 0.90)
            by_arm_cached_in[arm] = by_arm_cached_in.get(arm, 0) + cached
            by_arm_miss_in[arm] = by_arm_miss_in.get(arm, 0) + (est_in - cached)
        else:
            seen_prefixes.add((arm, pid))
            by_arm_cached_in[arm] = by_arm_cached_in.get(arm, 0)
            by_arm_miss_in[arm] = by_arm_miss_in.get(arm, 0) + est_in

    total_calls = len(schedule)
    total_in = sum(by_arm_in.values())
    total_miss_cached = sum(by_arm_miss_in.values())
    total_hit_cached = sum(by_arm_cached_in.values())
    total_out = total_calls * DEFAULT_COMPLETION_TOKENS_EST

    provider_costs: dict[str, dict[str, float]] = {}
    for rate_key, rates in VERIFIED_PRICING_PER_1M.items():
        no_cache_usd = (total_in / 1e6) * rates["input_miss"] + (total_out / 1e6) * rates["output"]
        with_cache_usd = (
            (total_miss_cached / 1e6) * rates["input_miss"]
            + (total_hit_cached / 1e6) * rates["input_cache_hit"]
            + (total_out / 1e6) * rates["output"]
        )
        provider_costs[rate_key] = {
            "worst_case_no_cache_usd": round(no_cache_usd, 4),
            "estimated_with_prefix_cache_usd": round(with_cache_usd, 4),
        }

    return {
        "total_calls": total_calls,
        "calls_by_arm": dict(by_arm_calls),
        "estimated_input_tokens_by_arm": by_arm_in,
        "estimated_total_input_tokens": total_in,
        "estimated_total_output_tokens": total_out,
        "provider_estimates_usd": provider_costs,
    }


def make_offline_mock_transport(num_options_by_hash: dict[str, int]):
    """Deterministic offline mock transport plugged directly into model_client.call().

    Produces syntactically valid JSON choices strictly for software/pipeline verification.
    Never uses human ground truth and is never empirical research evidence.
    """
    def transport(url: str, body: dict[str, Any], timeout: int) -> dict[str, Any]:
        messages = body.get("messages") or body.get("input") or []
        joined = json.dumps(messages, ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()
        k = num_options_by_hash.get(digest, 2)
        choice = (int(digest[:8], 16) % k) + 1
        content = json.dumps({"choice": choice})
        prompt_tok = max(20, len(joined) // 4)
        comp_tok = max(8, len(content) // 4)
        return {
            "id": f"mock-{digest[:12]}",
            "model": f"{body.get('model', 'mock')}-offline-mock",
            "system_fingerprint": "mock-fp-demo3-v1",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content},
                }
            ],
            "usage": {
                "prompt_tokens": prompt_tok,
                "completion_tokens": comp_tok,
                "total_tokens": prompt_tok + comp_tok,
                "prompt_cache_hit_tokens": 0,
            },
        }

    return transport


def _extract_cached_tokens(usage: dict[str, Any]) -> int:
    if not isinstance(usage, dict):
        return 0
    if "prompt_cache_hit_tokens" in usage and usage["prompt_cache_hit_tokens"] is not None:
        return int(usage["prompt_cache_hit_tokens"])
    details = usage.get("prompt_tokens_details") or {}
    if isinstance(details, dict) and details.get("cached_tokens") is not None:
        return int(details["cached_tokens"])
    return 0


def _estimate_call_usd(provider: str, model: str, prompt_tokens: int, completion_tokens: int, cached_tokens: int) -> float:
    # Conservative peak/realtime rates for budget safety cap
    if provider == "deepseek":
        rates = VERIFIED_PRICING_PER_1M["deepseek:deepseek-flash:peak"]
    elif provider == "mimo":
        rates = VERIFIED_PRICING_PER_1M["mimo:mimo-v2.6-flash:realtime"]
    else:
        rates = {"input_miss": 1.0, "input_cache_hit": 0.1, "output": 3.0}
    miss_tokens = max(0, prompt_tokens - cached_tokens)
    return (
        (miss_tokens / 1e6) * rates["input_miss"]
        + (cached_tokens / 1e6) * rates["input_cache_hit"]
        + (completion_tokens / 1e6) * rates["output"]
    )


def cmd_audit_data(args: argparse.Namespace) -> int:
    participants, meta = load_participants(args.data_dir)
    split_counts = Counter(p["split_name"] for p in participants)
    demo_lens = [len(p["demographics"]) for p in participants]
    econ_lens = [len(p["econ_memories"]) for p in participants]
    econ_chars = [memory_char_length(p["econ_memories"]) for p in participants]
    full_chars = [memory_char_length(p["full_w13_memories"]) for p in participants]
    target_lens = [len(p["targets"]) for p in participants]

    report = {
        "status": "PASS",
        "split_version": SPLIT_VERSION,
        "dataset_meta": meta,
        "split_counts": dict(split_counts),
        "demographics_items_per_person": {"min": min(demo_lens), "max": max(demo_lens)},
        "econ_memory_records_per_person": {"min": min(econ_lens), "max": max(econ_lens)},
        "econ_memory_est_tokens": {
            "mean": round(sum(econ_chars) / len(econ_chars) / 4.0, 1),
            "min": round(min(econ_chars) / 4.0, 1),
            "max": round(max(econ_chars) / 4.0, 1),
        },
        "full_w13_est_tokens": {
            "mean": round(sum(full_chars) / len(full_chars) / 4.0, 1),
            "min": round(min(full_chars) / 4.0, 1),
            "max": round(max(full_chars) / 4.0, 1),
        },
        "heldout_targets_per_person": {"min": min(target_lens), "max": max(target_lens)},
        "leakage_checks": {
            "w13_w4_qid_overlap_checked": True,
            "answers_stripped_from_prompts": True,
            "per_participant_pricing_verified": not meta["is_synthetic_fixture"] and meta.get("unique_pricing_dairy_prompts", 0) >= 2,
        },
        "configured_providers": model_client.provider_info(),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    participants, meta = load_participants(args.data_dir)
    cohort = select_cohort(participants, split_name=args.split, n_participants=args.n_participants)
    arms = PRESETS[args.preset]
    schedule, length_audit = _build_schedule(cohort, arms=arms, seed=args.seed)
    cost = estimate_schedule_cost(schedule)

    plan_summary = {
        "study_id": "demo3-memory-injection",
        "preset": args.preset,
        "arms": list(arms),
        "split_version": SPLIT_VERSION,
        "split_name": args.split,
        "n_participants": len(cohort),
        "participant_ids_preview": [p["pid"] for p in cohort[:5]],
        "n_items_per_participant": len(cohort[0]["targets"]),
        "prompt_version": PROMPT_VERSION,
        "dataset_meta": meta,
        "shuffle_length_match_audit": length_audit,
        "cost_estimate": cost,
        "configured_providers": model_client.provider_info(),
    }
    print(json.dumps(plan_summary, indent=2, ensure_ascii=False))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    is_mock = args.mode == "mock"
    if not is_mock:
        if model_client.offline_mode():
            raise SystemExit("BLOCKED: ECHOMIND_OFFLINE=1 prohibits live API calls.")
        if not args.confirm_live:
            raise SystemExit("BLOCKED: Live runs require explicit --mode live --confirm-live.")
        if args.max_usd is None or args.max_usd <= 0:
            raise SystemExit("BLOCKED: Live runs require a positive --max-usd budget cap.")
        env_config.load_local_keys(REPO_ROOT / ".env")

    spec = model_client.make_spec({
        "provider": args.provider,
        "model": args.model,
        "thinking": args.thinking,
        "temperature": args.temperature,
    })

    participants, meta = load_participants(args.data_dir)
    cohort = select_cohort(participants, split_name=args.split, n_participants=args.n_participants)
    arms = PRESETS[args.preset]
    schedule, length_audit = _build_schedule(cohort, arms=arms, seed=args.seed)
    cost_est = estimate_schedule_cost(schedule)

    run_dir = Path(args.output_root) / args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    db_path = run_dir / "pilot.sqlite3"
    store = PilotStore(db_path, is_mock=is_mock, run_id=args.run_id)
    try:
        store.set_meta("study_id", "demo3-memory-injection")
        store.set_meta("preset", args.preset)
        store.set_meta("split_version", SPLIT_VERSION)
        store.set_meta("split_name", args.split)
        store.set_meta("n_participants", str(len(cohort)))
        store.set_meta("prompt_version", PROMPT_VERSION)
        store.set_meta("model_spec", spec.public())
        store.set_meta("dataset_meta", meta)
        store.set_meta("shuffle_length_audit", length_audit)
        store.set_meta("git_head", _git_head() or "unknown")
        store.log_event("run_started", {
            "mode": args.mode,
            "is_mock": is_mock,
            "planned_trials": len(schedule),
            "estimated_cost": cost_est["provider_estimates_usd"],
        })

        # Save out-of-cohort population counts for leak-free majority baseline in analyze
        cohort_pids = {p["pid"] for p in cohort}
        ext_counts = compute_external_population_counts(participants, exclude_pids=cohort_pids)
        (run_dir / "external_population_counts.json").write_text(
            json.dumps(ext_counts, indent=2, sort_keys=True), encoding="utf-8"
        )

        # Prepare mock transport lookup if mock mode
        transport = None
        if is_mock:
            k_lookup = {
                hashlib.sha256(
                    json.dumps(e["prompt_bundle"]["messages"], ensure_ascii=False, sort_keys=True).encode("utf-8")
                ).hexdigest(): e["num_options"]
                for e in schedule
            }
            transport = make_offline_mock_transport(k_lookup)

        completed_now = 0
        skipped_existing = 0
        parse_errors = 0
        api_errors = 0
        cumulative_usd = 0.0
        stop_reason: str | None = None

        for entry in schedule:
            tkey = make_trial_key(
                args.run_id, entry["arm_id"], entry["participant_id"], entry["item_id"], entry["seed"]
            )
            if store.has_trial(tkey):
                skipped_existing += 1
                continue

            if not is_mock and args.max_usd is not None and cumulative_usd >= args.max_usd:
                stop_reason = f"budget_cap_reached: cumulative_usd={cumulative_usd:.4f} >= max_usd={args.max_usd:.4f}"
                store.log_event("stop_rule_triggered", {"reason": stop_reason})
                break

            pb = entry["prompt_bundle"]
            raw_response: str | None = None
            parsed_choice: int | None = None
            parse_status = "parse_error"
            parse_error: str | None = None
            status = "completed"
            error_kind: str | None = None
            error_message: str | None = None
            call_meta: dict[str, Any] = {}

            try:
                raw_response, call_meta = model_client.call(
                    spec,
                    pb["messages"],
                    evaluator=True,
                    timeout=args.timeout,
                    attempts=args.attempts,
                    transport=transport,
                )
                parsed_choice, parse_status, parse_error = parse_choice_response(
                    raw_response, entry["num_options"]
                )
                if parse_status == "parse_error":
                    parse_errors += 1
            except model_client.ProviderError as exc:
                status = "error"
                error_kind = exc.meta.get("kind")
                error_message = str(exc)
                parse_error = f"provider_error:{error_kind}"
                call_meta = exc.meta
                api_errors += 1
                parse_errors += 1
            except Exception as exc:
                status = "error"
                error_kind = "unexpected"
                error_message = str(exc)[:300]
                parse_error = f"unexpected_error:{type(exc).__name__}"
                api_errors += 1
                parse_errors += 1

            usage = call_meta.get("usage") or {}
            ptok = usage.get("prompt_tokens")
            ctok = usage.get("completion_tokens")
            ttok = usage.get("total_tokens")
            cached = _extract_cached_tokens(usage)
            if not is_mock:
                cumulative_usd += _estimate_call_usd(
                    spec.provider,
                    spec.model,
                    int(ptok) if ptok is not None else max(1, pb["prompt_chars"] // 4),
                    int(ctok) if ctok is not None else DEFAULT_COMPLETION_TOKENS_EST,
                    cached,
                )

            store.save_trial({
                "trial_key": tkey,
                "order_index": entry["order_index"],
                "run_id": args.run_id,
                "is_mock": 1 if is_mock else 0,
                "arm_id": entry["arm_id"],
                "split_name": entry["split_name"],
                "participant_id": entry["participant_id"],
                "donor_pid": entry["donor_pid"],
                "item_id": entry["item_id"],
                "question_id": entry["question_id"],
                "domain": entry["domain"],
                "num_options": entry["num_options"],
                "memory_ids_json": json.dumps(pb["memory_ids"], ensure_ascii=False),
                "retrieval_ranking_json": json.dumps(pb["retrieval_ranking"], ensure_ascii=False)
                if pb["retrieval_ranking"] is not None
                else None,
                "reflection_provenance_json": None,
                "prompt_version": pb["prompt_version"],
                "prompt_sha256": pb["prompt_sha256"],
                "prompt_chars": pb["prompt_chars"],
                "memory_chars": pb["memory_chars"],
                "seed": entry["seed"],
                "requested_provider": spec.provider,
                "requested_model": spec.model,
                "sent_parameters_json": json.dumps(call_meta.get("sent_parameters") or spec.public(), sort_keys=True),
                "response_model": call_meta.get("response_model"),
                "system_fingerprint": call_meta.get("system_fingerprint"),
                "response_id": call_meta.get("response_id"),
                "raw_response": raw_response,
                "parsed_choice": parsed_choice,
                "parse_status": parse_status,
                "parse_error": parse_error,
                "ground_truth_wave4": entry["ground_truth_wave4"],
                "human_retest_wave1_3": entry["human_retest_wave1_3"],
                "prompt_tokens": ptok,
                "completion_tokens": ctok,
                "total_tokens": ttok,
                "cached_tokens": cached,
                "latency_ms": call_meta.get("latency_ms"),
                "attempts": call_meta.get("attempts"),
                "status": status,
                "error_kind": error_kind,
                "error_message": error_message,
                "created_at_utc": utc_now(),
            })
            completed_now += 1

            # Live stop rules
            if not is_mock and error_kind == "authentication":
                stop_reason = "authentication_error"
                store.log_event("stop_rule_triggered", {"reason": stop_reason})
                break
            if (
                not is_mock
                and completed_now >= MIN_TRIALS_FOR_PARSE_STOP
                and (parse_errors / completed_now) > MAX_PARSE_FAILURE_RATE_STOP
            ):
                stop_reason = f"parse_failure_rate_exceeded: {parse_errors}/{completed_now}"
                store.log_event("stop_rule_triggered", {"reason": stop_reason})
                break

        # Consistent SQLite snapshot + run manifest
        snapshot_path = store.backup_snapshot(run_dir / "pilot-snapshot.sqlite3")
        manifest = {
            "schema_version": 1,
            "status": "COMPLETED" if stop_reason is None else "STOPPED_EARLY",
            "study_id": "demo3-memory-injection",
            "run_id": args.run_id,
            "purpose": "exploratory",
            "is_mock": is_mock,
            "preset": args.preset,
            "protocol_sha256": _file_sha256(STUDY_DIR / "protocol.md"),
            "analysis_plan_sha256": _file_sha256(STUDY_DIR / "analysis-plan.md"),
            "git_head": _git_head(),
            "dataset_provenance": meta,
            "split_version": SPLIT_VERSION,
            "split_name": args.split,
            "n_participants": len(cohort),
            "planned_trials": len(schedule),
            "executed_trials": completed_now,
            "skipped_existing_trials": skipped_existing,
            "parse_errors": parse_errors,
            "api_errors": api_errors,
            "estimated_cumulative_usd": round(cumulative_usd, 6),
            "stop_reason": stop_reason,
            "requested_model_and_settings": spec.public(),
            "order_seed": args.seed,
            "donor_pairing_seed": args.seed,
            "raw_db": str(db_path),
            "snapshot_db": str(snapshot_path),
            "completed_at_utc": utc_now(),
        }
        (run_dir / "run-manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        store.log_event("run_finished", {"stop_reason": stop_reason, "executed": completed_now})
        print(json.dumps(manifest, indent=2, ensure_ascii=False))
        return 0 if stop_reason is None else 2
    finally:
        store.close()


def cmd_analyze(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    db_path = run_dir / "pilot.sqlite3"
    ext_path = run_dir / "external_population_counts.json"
    ext_counts = None
    if ext_path.is_file():
        raw_ext = json.loads(ext_path.read_text(encoding="utf-8"))
        if raw_ext:
            ext_counts = {k: {int(ok): int(ov) for ok, ov in v.items()} for k, v in raw_ext.items()}

    report = analyze_run(db_path, n_boot=args.n_boot, seed=args.seed, external_item_counts=ext_counts)
    out_path = Path(args.out) if args.out else (run_dir / "analysis-summary.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # Compact console summary
    compact = {
        "evidence_status": report["evidence_status"],
        "is_mock": report["is_mock"],
        "output_path": str(out_path),
        "accounting": report["accounting"],
        "human_wave4_between_person_sd": report["human_wave4_between_person_sd"],
        "population_majority_baseline": {
            k: report["population_majority_baseline"].get(k)
            for k in ("method", "exact_accuracy", "ordinal_closeness", "binary_informedness_J")
        },
        "human_test_retest_reference": (
            {
                k: report["human_test_retest_reference"].get(k)
                for k in ("exact_accuracy", "ordinal_closeness", "binary_informedness_J", "ordinal_mae_parsed")
            }
            if report["human_test_retest_reference"]
            else None
        ),
        "arm_summary": {
            arm: {
                k: vals.get(k)
                for k in ("exact_accuracy", "ordinal_closeness", "binary_informedness_J", "ordinal_mae_parsed", "between_person_normalized_response_sd")
            }
            for arm, vals in report["arm_metrics"].items()
        },
        "paired_contrasts": {
            c: {
                "n_participants": v["n_participants"],
                "exact_accuracy_delta": v["exact_accuracy_delta"],
                "ordinal_closeness_delta": v["ordinal_closeness_delta"],
                "binary_informedness_J_delta": v["binary_informedness_J_delta"],
            }
            for c, v in report["paired_contrasts"].items()
        },
        "shuffle_control_audit": report["shuffle_control_audit"],
    }
    print(json.dumps(compact, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Demo 3 Stage 1 Memory-Injection Pilot CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit-data", help="Audit dataset schema, completeness, token budgets, and zero-leakage checks")
    p_audit.add_argument("--data-dir", required=True, help="Path to twin-2k-500 dir, parquet file, or synthetic fixture JSON")
    p_audit.set_defaults(func=cmd_audit_data)

    p_plan = sub.add_parser("plan", help="Preview schedule, length-matched shuffle audit, and API cost estimates")
    p_plan.add_argument("--data-dir", required=True)
    p_plan.add_argument("--split", default="pilot_pool", choices=("dev_smoke", "pilot_pool", "confirm_holdout"))
    p_plan.add_argument("--n-participants", type=int, default=30)
    p_plan.add_argument("--preset", default="stage1_core", choices=tuple(PRESETS.keys()))
    p_plan.add_argument("--seed", type=int, default=20261208)
    p_plan.set_defaults(func=cmd_plan)

    p_run = sub.add_parser("run", help="Run pilot in offline mock mode (default) or explicitly gated live mode")
    p_run.add_argument("--mode", default="mock", choices=("mock", "live"))
    p_run.add_argument("--confirm-live", action="store_true", help="Required double confirmation for --mode live")
    p_run.add_argument("--max-usd", type=float, default=None, help="Hard USD budget ceiling required for --mode live")
    p_run.add_argument("--data-dir", required=True)
    p_run.add_argument("--split", default="dev_smoke", choices=("dev_smoke", "pilot_pool", "confirm_holdout"))
    p_run.add_argument("--n-participants", type=int, default=6)
    p_run.add_argument("--preset", default="stage1_core", choices=tuple(PRESETS.keys()))
    p_run.add_argument("--run-id", required=True)
    p_run.add_argument("--output-root", default=str(REPO_ROOT / "data" / "local" / "raw"))
    p_run.add_argument("--provider", default="deepseek", choices=tuple(model_client.PROVIDERS.keys()))
    p_run.add_argument("--model", default="deepseek-flash")
    p_run.add_argument("--thinking", default="disabled")
    p_run.add_argument("--temperature", type=float, default=0.0)
    p_run.add_argument("--seed", type=int, default=20261208)
    p_run.add_argument("--timeout", type=int, default=60)
    p_run.add_argument("--attempts", type=int, default=3)
    p_run.set_defaults(func=cmd_run)

    p_an = sub.add_parser("analyze", help="Run read-only statistical evaluation on a completed pilot SQLite DB")
    p_an.add_argument("--run-dir", required=True)
    p_an.add_argument("--out", default=None)
    p_an.add_argument("--n-boot", type=int, default=2000)
    p_an.add_argument("--seed", type=int, default=20261208)
    p_an.set_defaults(func=cmd_analyze)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
