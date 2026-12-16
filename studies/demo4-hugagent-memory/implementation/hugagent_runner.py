"""CLI runner for Demo 4 HugAgent Embedding top-k + reflection fast-fail pilot.

Subcommands:
  audit-data  Read-only schema, leakage, baseline, and retrieval-redundancy audit (zero API cost)
  plan        Exact participant split, donor length-match audit, token & USD cost plan (zero API cost)
  run         Execute mock (default) or live run with explicit double-confirmation & hard USD cap
  analyze     Read-only official HugAgent scoring + participant-clustered bootstrap analysis
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

IMPL_DIR = Path(__file__).resolve().parent
REPO_ROOT = IMPL_DIR.parents[2]
for p in (str(IMPL_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import env_config  # noqa: E402
import model_client  # noqa: E402
from hugagent_analysis import analyze_run, export_hugagent_responses  # noqa: E402
from hugagent_data import (  # noqa: E402
    DOMAINS,
    SPLIT_VERSION,
    audit_leakage_and_integrity,
    build_domain_donor_maps,
    extract_domain_memory_banks,
    load_hugagent_items,
    select_split_participants,
)
from hugagent_prompts import (  # noqa: E402
    ARM_SPECS,
    PRESETS,
    PROMPT_VERSION,
    build_arm_prompt,
    build_reflection_messages,
    parse_response,
)
from hugagent_retrieval import (  # noqa: E402
    LocalEmbedder,
    RetrievalResult,
    format_qa_for_embedding,
    format_query_for_embedding,
    retrieve_memories,
)
from hugagent_storage import HugAgentStore, utc_now  # noqa: E402

# Verified provider pricing per 1M tokens: (input_miss, input_cache_hit, output)
PRICING_PER_1M: dict[str, tuple[float, float, float]] = {
    "deepseek:deepseek-flash:peak": (0.30, 0.006, 1.20),
    "deepseek:deepseek-flash:offpeak": (0.15, 0.003, 0.60),
    "mimo:mimo-v2.6-flash:realtime": (0.14, 0.0028, 0.28),
}

EST_REFLECTION_OUT_TOKENS = 280
EST_PRED_OUT_TOKENS = 12


def _parse_tasks(task_arg: str) -> tuple[str, ...]:
    if task_arg == "both":
        return ("belief_dynamics_update", "belief_state_inference")
    return (task_arg,)


def _parse_domains(domain_arg: str) -> tuple[str, ...]:
    if domain_arg == "all":
        return DOMAINS
    return tuple(d.strip() for d in domain_arg.split(",") if d.strip())


def _usage_cost_usd(provider: str, model: str, usage: dict[str, Any], est_in: int, est_out: int) -> float:
    """Compute conservative USD cost using worst-case peak rate for the provider."""
    key = (
        "mimo:mimo-v2.6-flash:realtime"
        if provider == "mimo"
        else "deepseek:deepseek-flash:peak"
    )
    p_miss, p_hit, p_out = PRICING_PER_1M[key]
    prompt_tok = int(usage.get("prompt_tokens") or est_in)
    cached_tok = int(
        usage.get("prompt_cache_hit_tokens")
        or (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
        or 0
    )
    miss_tok = max(0, prompt_tok - cached_tok)
    comp_tok = int(usage.get("completion_tokens") or est_out)
    return (miss_tok * p_miss + cached_tok * p_hit + comp_tok * p_out) / 1e6


def _mock_reflection_text(participant_id: str, domain: str, context_qas: list[dict[str, Any]]) -> str:
    n = len(context_qas)
    m1 = "M01"
    m_mid = f"M{max(1, n // 2):02d}"
    m_last = f"M{max(1, n):02d}"
    return (
        f"- Core Stance & Value Drivers: [MOCK_REFLECTION pid={participant_id} domain={domain}] "
        f"Participant expresses domain priorities anchored in [{m1}] and [{m_mid}].\n"
        f"- Sensitivity to Evidence / Trade-offs: Responds conditionally to practical costs cited in [{m_mid}].\n"
        f"- Exceptions, Nuance & Ambivalence: Notes caveats in [{m_last}].\n"
        f"- Evidence Gaps / Uncertainty: Mock placeholder reflection; not empirical evidence."
    )


def _mock_prediction_text(arm_id: str, item: dict[str, Any], prompt_sha256: str) -> str:
    digest = int(hashlib.sha256(f"mock:{arm_id}:{item['item_id']}:{prompt_sha256}".encode()).hexdigest()[:8], 16)
    if item.get("task_type") == "belief_attribution":
        keys = sorted(item["answer_options"].keys())
        return keys[digest % len(keys)]
    lo, hi = item.get("scale", [1, 10])
    return str(lo + (digest % (hi - lo + 1)))


def precompute_retrievals(
    items: list[dict[str, Any]],
    banks: dict[tuple[str, str], dict[str, Any]],
    *,
    embedder: LocalEmbedder,
    k: int = 5,
    mmr_lambda: float = 0.6,
    boundary_weight: float = 0.7,
) -> dict[tuple[str, str, str], RetrievalResult]:
    """Compute local embedding retrievals for (strategy, target_item_id, memory_owner_pid).

    Also supports donor retrieval cleanly (donor's own memory bank queried by target item).
    """
    # Group queries by (memory_owner_pid, domain) so each bank is encoded once
    bank_docs: dict[tuple[str, str], list[str]] = {
        key: [format_qa_for_embedding(qa) for qa in b["context_qas"]] for key, b in banks.items()
    }
    encoded_banks: dict[tuple[str, str], list[list[float]]] = {}
    encoded_queries: dict[str, list[float]] = {}

    if embedder.backend == "sbert":
        # Fast global encoding across banks and queries
        for key, docs in bank_docs.items():
            d_vecs, _ = embedder.encode_bank_and_queries(docs, [])
            encoded_banks[key] = d_vecs
        q_ids = [it["item_id"] for it in items]
        q_texts = [format_query_for_embedding(it) for it in items]
        _, q_vecs = embedder.encode_bank_and_queries(["placeholder"], q_texts)
        encoded_queries = dict(zip(q_ids, q_vecs))

    def get_vecs(bank_key: tuple[str, str], item: dict[str, Any]) -> tuple[list[list[float]], list[float]]:
        if embedder.backend == "sbert":
            return encoded_banks[bank_key], encoded_queries[item["item_id"]]
        docs = bank_docs[bank_key]
        d_vecs, q_vecs = embedder.encode_bank_and_queries(docs, [format_query_for_embedding(item)])
        return d_vecs, q_vecs[0]

    cache: dict[tuple[str, str, str], RetrievalResult] = {}
    return cache, get_vecs  # type: ignore[return-value]


def _build_schedule(
    *,
    data_dir: Path,
    split_name: str,
    n_participants: int | None,
    tasks: tuple[str, ...],
    domains: tuple[str, ...],
    preset: str,
    k: int,
    mmr_lambda: float,
    embedder_backend: str,
    embedder_model: str,
) -> dict[str, Any]:
    all_items, data_meta = load_hugagent_items(data_dir, tasks=tasks, domains=domains)
    chosen_pids, split_map = select_split_participants(
        all_items, split_name=split_name, n_participants=n_participants
    )
    chosen_set = set(chosen_pids)
    cohort_items = [it for it in all_items if it["participant_id"] in chosen_set]
    banks = extract_domain_memory_banks(cohort_items)
    donor_maps, donor_audits = build_domain_donor_maps(cohort_items)
    arms = PRESETS[preset]

    # Pre-encode & retrieve locally (zero API cost)
    embedder = LocalEmbedder(backend=embedder_backend, model_name=embedder_model, device="cpu")
    bank_docs = {key: [format_qa_for_embedding(qa) for qa in b["context_qas"]] for key, b in banks.items()}
    encoded_banks: dict[tuple[str, str], list[list[float]]] = {}
    encoded_queries: dict[str, list[float]] = {}
    if embedder.backend == "sbert":
        for key, docs in bank_docs.items():
            d_vecs, _ = embedder.encode_bank_and_queries(docs, [])
            encoded_banks[key] = d_vecs
        q_texts = [format_query_for_embedding(it) for it in cohort_items]
        _, q_vecs = embedder.encode_bank_and_queries(["placeholder"], q_texts)
        encoded_queries = {it["item_id"]: qv for it, qv in zip(cohort_items, q_vecs)}

    def retrieve_for(strategy: str, item: dict[str, Any], owner_pid: str) -> RetrievalResult:
        bank_key = (owner_pid, item["topic"])
        if embedder.backend == "sbert":
            d_vecs = encoded_banks[bank_key]
            q_vec = encoded_queries[item["item_id"]]
        else:
            d_vecs, q_vecs = embedder.encode_bank_and_queries(
                bank_docs[bank_key], [format_query_for_embedding(item)]
            )
            q_vec = q_vecs[0]
        return retrieve_memories(
            q_vec,
            d_vecs,
            strategy=strategy,
            k=k,
            mmr_lambda=mmr_lambda,
            embedder_name=embedder.model_name,
        )

    # Order trials by (arm_id, participant_id, domain, item_id) for optimal prefix caching
    arm_order = {a: idx for idx, a in enumerate(arms)}
    ordered_items = sorted(
        cohort_items,
        key=lambda it: (it["participant_id"], it["topic"], it["item_id"]),
    )

    scheduled_trials: list[dict[str, Any]] = []
    input_tokens_by_arm: dict[str, int] = defaultdict(int)
    cached_miss_by_arm: dict[str, int] = defaultdict(int)
    cached_hit_by_arm: dict[str, int] = defaultdict(int)
    calls_by_arm: dict[str, int] = defaultdict(int)

    # Track prefix tokens per (arm_id, pid, domain) for accurate cache-hit estimation
    seen_prefix_groups: set[tuple[str, str, str]] = set()
    placeholder_ref = "x" * 950  # conservative ~240-token reflection placeholder for planning

    for arm_id in arms:
        spec = ARM_SPECS[arm_id]
        for it in ordered_items:
            pid = it["participant_id"]
            dom = it["topic"]
            donor_pid = donor_maps[dom][pid] if spec["memory_source"] == "shuffled" else pid
            bank = banks[(donor_pid, dom)]
            ret: RetrievalResult | None = None
            if spec["memory_mode"] == "topk":
                ret = retrieve_for(spec["retrieval_strategy"], it, donor_pid)
            built_preview = build_arm_prompt(
                arm_id=arm_id,
                item=it,
                memory_qas=bank["context_qas"],
                selected_indices=ret.selected_indices if ret else None,
                reflection_text=placeholder_ref if spec["use_reflection"] else None,
            )
            est_tok = built_preview["est_input_tokens"]
            calls_by_arm[arm_id] += 1
            input_tokens_by_arm[arm_id] += est_tok

            # Estimate cacheable prefix tokens (demographics + full_context or reflection)
            # In B_full_context, almost the entire prompt (~93%) is shared across all items of (pid, dom).
            # In E_topk_reflection / E_shuffled, demographics + reflection (~420 tok) are shared; QAs vary per query.
            # In A_demo_only, demographics (~150 tok) are shared.
            grp = (arm_id, pid, dom)
            if arm_id == "B_full_context":
                prefix_est = max(0, est_tok - 120)
            elif spec["use_reflection"]:
                prefix_est = min(est_tok, 430)
            else:
                prefix_est = min(est_tok, 180)
            if grp not in seen_prefix_groups:
                seen_prefix_groups.add(grp)
                cached_miss_by_arm[arm_id] += est_tok
            else:
                cached_miss_by_arm[arm_id] += max(0, est_tok - prefix_est)
                cached_hit_by_arm[arm_id] += prefix_est

            scheduled_trials.append(
                {
                    "arm_id": arm_id,
                    "arm_rank": arm_order[arm_id],
                    "item": it,
                    "participant_id": pid,
                    "donor_participant_id": donor_pid if spec["memory_source"] == "shuffled" else None,
                    "memory_owner_pid": donor_pid,
                    "domain": dom,
                    "retrieval": ret,
                    "est_input_tokens_preview": est_tok,
                }
            )

    # Reflection calls (needed only if any arm uses reflection)
    needs_reflection = any(ARM_SPECS[a]["use_reflection"] for a in arms)
    reflection_jobs: list[dict[str, Any]] = []
    ref_in_tokens = 0
    ref_out_tokens = 0
    if needs_reflection:
        for (pid, dom), bank in sorted(banks.items()):
            rb = build_reflection_messages(
                domain=dom,
                demographics=bank["demographics"],
                context_qas=bank["context_qas"],
            )
            ref_in_tokens += rb["est_input_tokens"]
            ref_out_tokens += EST_REFLECTION_OUT_TOKENS
            reflection_jobs.append(
                {
                    "participant_id": pid,
                    "domain": dom,
                    "bank": bank,
                    "built": rb,
                }
            )

    total_pred_calls = len(scheduled_trials)
    total_ref_calls = len(reflection_jobs)
    total_in_nocache = sum(input_tokens_by_arm.values()) + ref_in_tokens
    total_in_miss = sum(cached_miss_by_arm.values()) + ref_in_tokens
    total_in_hit = sum(cached_hit_by_arm.values())
    total_out = total_pred_calls * EST_PRED_OUT_TOKENS + ref_out_tokens

    provider_estimates = {}
    for pname, (p_miss, p_hit, p_out) in PRICING_PER_1M.items():
        no_cache = (total_in_nocache * p_miss + total_out * p_out) / 1e6
        with_cache = (total_in_miss * p_miss + total_in_hit * p_hit + total_out * p_out) / 1e6
        provider_estimates[pname] = {
            "worst_case_no_cache_usd": round(no_cache, 4),
            "estimated_with_prefix_cache_usd": round(with_cache, 4),
        }

    return {
        "data_meta": data_meta,
        "split_name": split_name,
        "chosen_pids": chosen_pids,
        "split_counts": {sp: sum(v == sp for v in split_map.values()) for sp in ("dev_smoke", "pilot", "confirm_holdout")},
        "preset": preset,
        "arms": list(arms),
        "k": k,
        "mmr_lambda": mmr_lambda,
        "embedder": embedder.model_name,
        "banks": banks,
        "donor_audits": donor_audits,
        "reflection_jobs": reflection_jobs,
        "scheduled_trials": scheduled_trials,
        "cost_summary": {
            "n_participants": len(chosen_pids),
            "n_items_per_arm": len(cohort_items),
            "reflection_calls": total_ref_calls,
            "prediction_calls": total_pred_calls,
            "total_calls": total_ref_calls + total_pred_calls,
            "calls_by_arm": dict(calls_by_arm),
            "est_input_tokens_by_arm": dict(input_tokens_by_arm),
            "est_reflection_input_tokens": ref_in_tokens,
            "est_total_input_tokens_no_cache": total_in_nocache,
            "est_total_output_tokens": total_out,
            "provider_estimates_usd": provider_estimates,
        },
    }


def cmd_audit_data(args: argparse.Namespace) -> int:
    items, meta = load_hugagent_items(
        Path(args.data_dir),
        tasks=_parse_tasks(args.task),
        domains=_parse_domains(args.domains),
    )
    audit = audit_leakage_and_integrity(items)
    _, split_map = select_split_participants(items, split_name="all")
    audit["split_version"] = SPLIT_VERSION
    audit["split_participant_counts"] = {
        sp: sum(v == sp for v in split_map.values()) for sp in ("dev_smoke", "pilot", "confirm_holdout")
    }

    # Optional quick local embedding redundancy check on BDU
    bdu_items = [it for it in items if it.get("task_type") != "belief_attribution"]
    if bdu_items:
        banks = extract_domain_memory_banks(bdu_items)
        emb = LocalEmbedder(backend=args.embedder, model_name=args.embedder_model, device="cpu")
        red = {"vanilla_topk": [], "contrastive_mmr": []}
        rel = {"vanilla_topk": [], "contrastive_mmr": []}
        overlaps = []
        sample_bdu = bdu_items[: args.max_audit_items] if args.max_audit_items else bdu_items
        for it in sample_bdu:
            docs = [format_qa_for_embedding(qa) for qa in banks[(it["participant_id"], it["topic"])]["context_qas"]]
            d_vecs, q_vecs = emb.encode_bank_and_queries(docs, [format_query_for_embedding(it)])
            rv = retrieve_memories(q_vecs[0], d_vecs, strategy="vanilla_topk", k=args.k, embedder_name=emb.model_name)
            rc = retrieve_memories(
                q_vecs[0], d_vecs, strategy="contrastive_mmr", k=args.k, mmr_lambda=args.mmr_lambda, embedder_name=emb.model_name
            )
            red["vanilla_topk"].append(rv.intra_set_redundancy)
            red["contrastive_mmr"].append(rc.intra_set_redundancy)
            rel["vanilla_topk"].append(rv.mean_query_relevance)
            rel["contrastive_mmr"].append(rc.mean_query_relevance)
            overlaps.append(len(set(rv.selected_indices) & set(rc.selected_indices)) / max(1, rv.k))
        audit["retrieval_audit"] = {
            "embedder": emb.model_name,
            "n_items_audited": len(sample_bdu),
            "k": args.k,
            "vanilla_mean_rel": round(statistics.mean(rel["vanilla_topk"]), 4),
            "vanilla_mean_redundancy": round(statistics.mean(red["vanilla_topk"]), 4),
            "contrastive_mmr_mean_rel": round(statistics.mean(rel["contrastive_mmr"]), 4),
            "contrastive_mmr_mean_redundancy": round(statistics.mean(red["contrastive_mmr"]), 4),
            "mean_overlap_with_vanilla": round(statistics.mean(overlaps), 3),
        }

    print(json.dumps({"meta": meta, "audit": audit}, indent=2, ensure_ascii=False))
    return 0 if audit["audit_passed"] else 1


def cmd_plan(args: argparse.Namespace) -> int:
    env_config.load_local_keys(REPO_ROOT / ".env")
    sched = _build_schedule(
        data_dir=Path(args.data_dir),
        split_name=args.split,
        n_participants=args.n_participants,
        tasks=_parse_tasks(args.task),
        domains=_parse_domains(args.domains),
        preset=args.preset,
        k=args.k,
        mmr_lambda=args.mmr_lambda,
        embedder_backend=args.embedder,
        embedder_model=args.embedder_model,
    )
    out = {
        "study_id": "demo4-hugagent-memory",
        "prompt_version": PROMPT_VERSION,
        "split_version": SPLIT_VERSION,
        "split_name": sched["split_name"],
        "split_cohort_sizes": sched["split_counts"],
        "selected_participants": sched["chosen_pids"],
        "preset": sched["preset"],
        "arms": sched["arms"],
        "k": sched["k"],
        "mmr_lambda": sched["mmr_lambda"],
        "embedder": sched["embedder"],
        "donor_length_match_audit": sched["donor_audits"],
        "cost_summary": sched["cost_summary"],
        "configured_providers": model_client.provider_info(),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    env_config.load_local_keys(REPO_ROOT / ".env")
    is_live = args.mode == "live"
    if is_live:
        if not args.confirm_live:
            raise SystemExit("REFUSED: live mode requires explicit --confirm-live flag.")
        if args.max_usd is None or args.max_usd <= 0:
            raise SystemExit("REFUSED: live mode requires explicit positive --max-usd <cap>.")
        if model_client.offline_mode():
            raise SystemExit("REFUSED: ECHOMIND_OFFLINE=1 blocks live HTTP calls.")

    spec = None
    provider_id = "mock"
    model_id = "mock-deterministic-v1"
    if is_live:
        spec = model_client.make_spec(
            {
                "provider": args.provider,
                "model": args.model,
                "temperature": args.temperature,
                "thinking": args.thinking,
            }
        )
        provider_id = spec.provider
        model_id = spec.model

    sched = _build_schedule(
        data_dir=Path(args.data_dir),
        split_name=args.split,
        n_participants=args.n_participants,
        tasks=_parse_tasks(args.task),
        domains=_parse_domains(args.domains),
        preset=args.preset,
        k=args.k,
        mmr_lambda=args.mmr_lambda,
        embedder_backend=args.embedder,
        embedder_model=args.embedder_model,
    )

    run_dir = Path(args.out_root) / args.run_id
    db_path = run_dir / "pilot.sqlite3"
    is_mock = 0 if is_live else 1

    cumulative_cost = 0.0
    parse_errors_rolling = 0
    pred_completed = 0

    with HugAgentStore(db_path) as store:
        store.assert_mode_isolated(is_mock)
        store.set_meta(
            "config",
            {
                "run_id": args.run_id,
                "mode": args.mode,
                "is_mock": is_mock,
                "study_id": "demo4-hugagent-memory",
                "prompt_version": PROMPT_VERSION,
                "split_version": SPLIT_VERSION,
                "split_name": args.split,
                "selected_participants": sched["chosen_pids"],
                "preset": args.preset,
                "arms": sched["arms"],
                "k": args.k,
                "mmr_lambda": args.mmr_lambda,
                "embedder": sched["embedder"],
                "provider": provider_id,
                "model": model_id,
                "seed": args.seed,
                "max_usd": args.max_usd,
                "started_at_utc": utc_now(),
            },
        )
        store.set_meta("data_provenance", sched["data_meta"])
        store.set_meta("donor_audits", sched["donor_audits"])

        # Phase 1: Generate / load frozen reflections ONCE per (participant_id, domain)
        reflections_text: dict[tuple[str, str], tuple[str, str]] = {}
        for rjob in sched["reflection_jobs"]:
            pid = rjob["participant_id"]
            dom = rjob["domain"]
            bank = rjob["bank"]
            built = rjob["built"]
            rkey = f"{args.run_id}|ref|{pid}|{dom}|{bank['context_sha256'][:12]}"
            existing = store.get_reflection(rkey)
            if existing and existing.get("reflection_text") and not existing.get("error_text"):
                reflections_text[(pid, dom)] = (rkey, existing["reflection_text"])
                cumulative_cost += float(existing.get("est_cost_usd") or 0.0)
                continue

            if is_live and args.max_usd is not None and cumulative_cost >= args.max_usd:
                raise SystemExit(f"BUDGET_CAP_REACHED before reflection {rkey}: ${cumulative_cost:.4f} >= ${args.max_usd:.4f}")

            error_text = None
            ref_text = None
            usage: dict[str, Any] = {}
            model_served = model_id
            cost = 0.0

            if is_live:
                assert spec is not None
                try:
                    ref_text, meta = model_client.call(
                        spec, built["messages"], evaluator=False, timeout=args.timeout, attempts=3
                    )
                    usage = meta.get("usage") or {}
                    model_served = meta.get("response_model") or model_id
                    cost = _usage_cost_usd(provider_id, model_id, usage, built["est_input_tokens"], EST_REFLECTION_OUT_TOKENS)
                    cumulative_cost += cost
                except model_client.ProviderError as exc:
                    error_text = f"{exc.meta.get('kind', 'provider')}: {exc}"
                    store.save_reflection(
                        {
                            "reflection_key": rkey,
                            "run_id": args.run_id,
                            "is_mock": is_mock,
                            "participant_id": pid,
                            "domain": dom,
                            "context_sha256": bank["context_sha256"],
                            "provider": provider_id,
                            "model_requested": model_id,
                            "model_served": None,
                            "prompt_sha256": built["prompt_sha256"],
                            "reflection_text": None,
                            "reflection_sha256": None,
                            "usage_json": json.dumps(usage),
                            "error_text": error_text,
                            "est_cost_usd": 0.0,
                            "created_at_utc": utc_now(),
                        }
                    )
                    if exc.meta.get("kind") == "authentication":
                        raise SystemExit(f"AUTH_ABORT on reflection {rkey}: {error_text}")
                    raise SystemExit(f"PROVIDER_ABORT on reflection {rkey}: {error_text}")
            else:
                ref_text = _mock_reflection_text(pid, dom, bank["context_qas"])

            ref_sha = hashlib.sha256((ref_text or "").encode("utf-8")).hexdigest()
            store.save_reflection(
                {
                    "reflection_key": rkey,
                    "run_id": args.run_id,
                    "is_mock": is_mock,
                    "participant_id": pid,
                    "domain": dom,
                    "context_sha256": bank["context_sha256"],
                    "provider": provider_id,
                    "model_requested": model_id,
                    "model_served": model_served,
                    "prompt_sha256": built["prompt_sha256"],
                    "reflection_text": ref_text,
                    "reflection_sha256": ref_sha,
                    "usage_json": json.dumps(usage),
                    "error_text": error_text,
                    "est_cost_usd": cost,
                    "created_at_utc": utc_now(),
                }
            )
            reflections_text[(pid, dom)] = (rkey, ref_text or "")

        # Phase 2: Execute prediction trials in prefix-cache-friendly order
        done_keys = store.existing_trial_keys()
        for order_idx, tjob in enumerate(sched["scheduled_trials"]):
            arm_id = tjob["arm_id"]
            it = tjob["item"]
            pid = tjob["participant_id"]
            dom = tjob["domain"]
            owner_pid = tjob["memory_owner_pid"]
            tkey = f"{args.run_id}|{arm_id}|{it['item_id']}|seed={args.seed}"
            if tkey in done_keys:
                continue

            if is_live and args.max_usd is not None and cumulative_cost >= args.max_usd:
                print(f"BUDGET_CAP_REACHED cleanly at trial {order_idx}: ${cumulative_cost:.4f} >= ${args.max_usd:.4f}")
                break

            spec_arm = ARM_SPECS[arm_id]
            bank = sched["banks"][(owner_pid, dom)]
            ret: RetrievalResult | None = tjob["retrieval"]
            rkey_used = None
            rtext_used = None
            if spec_arm["use_reflection"]:
                rkey_used, rtext_used = reflections_text[(owner_pid, dom)]

            built = build_arm_prompt(
                arm_id=arm_id,
                item=it,
                memory_qas=bank["context_qas"],
                selected_indices=ret.selected_indices if ret else None,
                reflection_text=rtext_used,
            )

            raw_resp = None
            usage = {}
            model_served = model_id
            error_text = None
            cost = 0.0

            if is_live:
                assert spec is not None
                try:
                    raw_resp, meta = model_client.call(
                        spec, built["messages"], evaluator=False, timeout=args.timeout, attempts=3
                    )
                    usage = meta.get("usage") or {}
                    model_served = meta.get("response_model") or model_id
                    cost = _usage_cost_usd(provider_id, model_id, usage, built["est_input_tokens"], EST_PRED_OUT_TOKENS)
                    cumulative_cost += cost
                except model_client.ProviderError as exc:
                    error_text = f"{exc.meta.get('kind', 'provider')}: {exc}"
                    if exc.meta.get("kind") == "authentication":
                        raise SystemExit(f"AUTH_ABORT on trial {tkey}: {error_text}")
            else:
                raw_resp = _mock_prediction_text(arm_id, it, built["prompt_sha256"])

            parsed_val, parse_status = (
                (None, "api_error") if error_text else parse_response(it, raw_resp)
            )
            pred_completed += 1
            if parse_status not in ("parsed_strict", "parsed_extracted"):
                parse_errors_rolling += 1

            lo, hi = it.get("scale", [None, None]) if it.get("task_type") != "belief_attribution" else (None, None)
            truth = it["answer"] if it.get("task_type") == "belief_attribution" else it["user_answer"]

            store.save_trial(
                {
                    "trial_key": tkey,
                    "run_id": args.run_id,
                    "is_mock": is_mock,
                    "arm_id": arm_id,
                    "task_name": it.get("_task_name", "belief_dynamics_update"),
                    "task_type": it["task_type"],
                    "domain": dom,
                    "participant_id": pid,
                    "donor_participant_id": tjob["donor_participant_id"],
                    "item_id": it["item_id"],
                    "question_id": it.get("question_id"),
                    "question_type": it.get("question_type"),
                    "scale_lo": lo,
                    "scale_hi": hi,
                    "ground_truth_json": json.dumps(truth),
                    "provider": provider_id,
                    "model_requested": model_id,
                    "model_served": model_served,
                    "seed": args.seed,
                    "order_index": order_idx,
                    "prompt_sha256": built["prompt_sha256"],
                    "est_input_tokens": built["est_input_tokens"],
                    "retrieval_json": json.dumps(ret.provenance()) if ret else None,
                    "reflection_key": rkey_used,
                    "raw_response": raw_resp,
                    "parsed_value_json": json.dumps(parsed_val),
                    "parse_status": parse_status,
                    "usage_json": json.dumps(usage),
                    "error_text": error_text,
                    "est_cost_usd": cost,
                    "created_at_utc": utc_now(),
                }
            )

            if is_live and pred_completed >= 50 and (parse_errors_rolling / pred_completed) > 0.05:
                print(
                    f"PARSE_FAILURE_ABORT: {parse_errors_rolling}/{pred_completed} "
                    f"({100.0 * parse_errors_rolling / pred_completed:.1f}%) > 5%"
                )
                break

        store.set_meta("finished_at_utc", utc_now())
        store.set_meta("cumulative_est_cost_usd", round(cumulative_cost, 5))

    summary = analyze_run(run_dir, n_boot=args.n_boot)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    report = analyze_run(Path(args.run_dir), n_boot=args.n_boot)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.export_arm and args.export_jsonl:
        n_exp = export_hugagent_responses(Path(args.run_dir), args.export_arm, Path(args.export_jsonl))
        report["exported_jsonl"] = {"arm_id": args.export_arm, "path": args.export_jsonl, "n_lines": n_exp}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)

    def add_common_data(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--data-dir", default="data/local/external/hugagent")
        sp.add_argument("--task", default="belief_dynamics_update", choices=["belief_dynamics_update", "belief_state_inference", "both"])
        sp.add_argument("--domains", default="all", help="'all' or comma-separated subset of healthcare,surveillance,zoning")
        sp.add_argument("--k", type=int, default=5)
        sp.add_argument("--mmr-lambda", type=float, default=0.6)
        sp.add_argument("--embedder", default="sbert", choices=["sbert", "tfidf"])
        sp.add_argument("--embedder-model", default="sentence-transformers/all-MiniLM-L6-v2")

    p_aud = sub.add_parser("audit-data", help="Audit HugAgent schema, leakage, splits, and local retrieval redundancy")
    add_common_data(p_aud)
    p_aud.add_argument("--max-audit-items", type=int, default=0, help="0 = all BDU items")
    p_aud.set_defaults(fn=cmd_audit_data)

    p_plan = sub.add_parser("plan", help="Preview split, donor audit, token counts, and USD cost estimates")
    add_common_data(p_plan)
    p_plan.add_argument("--split", default="pilot", choices=["dev_smoke", "pilot", "confirm_holdout", "all"])
    p_plan.add_argument("--n-participants", type=int, default=12)
    p_plan.add_argument("--preset", default="fast_fail_6arm", choices=sorted(PRESETS.keys()))
    p_plan.set_defaults(fn=cmd_plan)

    p_run = sub.add_parser("run", help="Run mock (default) or live pilot with hard safety gates")
    add_common_data(p_run)
    p_run.add_argument("--mode", default="mock", choices=["mock", "live"])
    p_run.add_argument("--confirm-live", action="store_true")
    p_run.add_argument("--max-usd", type=float, default=None)
    p_run.add_argument("--provider", default="mimo", choices=["deepseek", "mimo", "openai", "gemini", "minimax"])
    p_run.add_argument("--model", default=None)
    p_run.add_argument("--temperature", type=float, default=0.0)
    p_run.add_argument("--thinking", default="disabled")
    p_run.add_argument("--timeout", type=int, default=60)
    p_run.add_argument("--split", default="dev_smoke", choices=["dev_smoke", "pilot", "confirm_holdout", "all"])
    p_run.add_argument("--n-participants", type=int, default=4)
    p_run.add_argument("--preset", default="fast_fail_6arm", choices=sorted(PRESETS.keys()))
    p_run.add_argument("--seed", type=int, default=0)
    p_run.add_argument("--run-id", required=True)
    p_run.add_argument("--out-root", default="data/local/raw")
    p_run.add_argument("--n-boot", type=int, default=2000)
    p_run.set_defaults(fn=cmd_run)

    p_an = sub.add_parser("analyze", help="Read-only analysis of an existing Demo 4 SQLite database")
    p_an.add_argument("--run-dir", required=True)
    p_an.add_argument("--n-boot", type=int, default=5000)
    p_an.add_argument("--out", default=None)
    p_an.add_argument("--export-arm", default=None)
    p_an.add_argument("--export-jsonl", default=None)
    p_an.set_defaults(fn=cmd_analyze)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
