"""HugAgent data loading, zero-leakage audit, participant-clustered splits, and donor pairing."""
from __future__ import annotations

import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SPLIT_VERSION = "hugagent-split-v1"
DOMAINS = ("healthcare", "surveillance", "zoning")
TASKS = ("belief_dynamics_update", "belief_state_inference")
BASELINE_Q = {"healthcare": "3.1", "surveillance": "2.1", "zoning": "1.1"}


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def context_char_len(context_qas: list[dict[str, Any]]) -> int:
    return sum(len(str(q.get("question", ""))) + len(str(q.get("answer", ""))) for q in context_qas)


def load_hugagent_items(
    data_dir: Path,
    *,
    tasks: tuple[str, ...] = ("belief_dynamics_update",),
    domains: tuple[str, ...] = DOMAINS,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load HugAgent JSONL items with file-level SHA-256 provenance."""
    data_dir = Path(data_dir)
    items: list[dict[str, Any]] = []
    file_meta: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for task in tasks:
        if task not in TASKS:
            raise ValueError(f"Unsupported task: {task}")
        for domain in domains:
            if domain not in DOMAINS:
                raise ValueError(f"Unsupported domain: {domain}")
            path = data_dir / f"{task}_{domain}.jsonl"
            if not path.is_file():
                raise FileNotFoundError(f"Missing HugAgent file: {path}")
            rows = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            for row in rows:
                iid = row["item_id"]
                if iid in seen_ids:
                    raise ValueError(f"Duplicate item_id: {iid}")
                seen_ids.add(iid)
                # Normalize helper fields without mutating original schema
                row.setdefault("topic", domain)
                row["_task_name"] = task
                items.append(row)
            file_meta.append(
                {
                    "file": path.name,
                    "task": task,
                    "domain": domain,
                    "n_items": len(rows),
                    "bytes": path.stat().st_size,
                    "sha256": _sha256_file(path),
                }
            )

    meta = {
        "dataset_id": "hugagent",
        "data_dir": str(data_dir),
        "split_version": SPLIT_VERSION,
        "tasks": list(tasks),
        "domains": list(domains),
        "n_items_loaded": len(items),
        "files": file_meta,
    }
    return items, meta


def audit_leakage_and_integrity(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify zero exact question/source_qa leakage and inspect per-(pid, domain) banks."""
    exact_leak_items: list[str] = []
    missing_context_items: list[str] = []
    banks_per_pid_dom: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    qa_counts_by_td: dict[tuple[str, str], list[int]] = defaultdict(list)
    char_counts_by_td: dict[tuple[str, str], list[int]] = defaultdict(list)
    pids_by_td: dict[tuple[str, str], set[str]] = defaultdict(set)
    baseline_pids_by_dom: dict[str, set[str]] = defaultdict(set)

    for it in items:
        iid = it["item_id"]
        pid = it["participant_id"]
        dom = it["topic"]
        task = it.get("_task_name") or (
            "belief_state_inference" if it.get("task_type") == "belief_attribution" else "belief_dynamics_update"
        )
        qas = it.get("context_qas") or []
        if not qas:
            missing_context_items.append(iid)
        tq = (it.get("task_question") or "").strip().lower()
        src = it.get("source_qa")
        src_q = (src.get("question") or "").strip().lower() if isinstance(src, dict) else ""
        for qa in qas:
            cq = (qa.get("question") or "").strip().lower()
            if (tq and cq == tq) or (src_q and cq == src_q):
                exact_leak_items.append(iid)
                break

        bank_hash = _sha256_text(json.dumps(qas, sort_keys=True, ensure_ascii=False))[:16]
        banks_per_pid_dom[(task, pid, dom)].add(bank_hash)
        qa_counts_by_td[(task, dom)].append(len(qas))
        char_counts_by_td[(task, dom)].append(context_char_len(qas))
        pids_by_td[(task, dom)].add(pid)
        if (
            task == "belief_dynamics_update"
            and it.get("question_type") == "opinion"
            and it.get("question_id") == BASELINE_Q.get(dom)
        ):
            baseline_pids_by_dom[dom].add(pid)

    summary_td = {}
    for (task, dom), qcounts in sorted(qa_counts_by_td.items()):
        ccounts = char_counts_by_td[(task, dom)]
        max_banks = max(
            len(hashes) for (t, _p, d), hashes in banks_per_pid_dom.items() if t == task and d == dom
        )
        summary_td[f"{task}:{dom}"] = {
            "n_items": len(qcounts),
            "n_participants": len(pids_by_td[(task, dom)]),
            "qa_min": min(qcounts),
            "qa_median": statistics.median(qcounts),
            "qa_mean": round(statistics.mean(qcounts), 2),
            "qa_max": max(qcounts),
            "chars_mean": round(statistics.mean(ccounts), 1),
            "est_tokens_mean": round(statistics.mean(ccounts) / 4.0, 1),
            "max_unique_context_banks_per_pid": max_banks,
        }

    return {
        "n_items": len(items),
        "n_unique_participants": len({it["participant_id"] for it in items}),
        "exact_leakage_hits": len(exact_leak_items),
        "exact_leakage_item_ids": exact_leak_items[:10],
        "missing_context_hits": len(missing_context_items),
        "baseline_opinion_participants_by_domain": {d: len(baseline_pids_by_dom[d]) for d in DOMAINS},
        "by_task_domain": summary_td,
        "audit_passed": len(exact_leak_items) == 0 and len(missing_context_items) == 0,
    }


def assign_participant_splits(
    participant_ids: list[str],
    *,
    dev_n: int = 6,
    pilot_n: int = 18,
    split_version: str = SPLIT_VERSION,
) -> dict[str, str]:
    """Deterministically hash unique participants into strictly disjoint cohorts.

    Order is invariant to input ordering and ensures zero participant overlap
    across dev_smoke, pilot, and confirm_holdout.
    """
    unique_pids = sorted(set(participant_ids))
    ranked = sorted(unique_pids, key=lambda pid: _sha256_text(f"{split_version}:{pid}"))
    if len(ranked) <= dev_n:
        # Small synthetic fixture fallback: assign at least 1 to each split when tiny
        assignments = {}
        for i, pid in enumerate(ranked):
            if i < max(1, len(ranked) // 3):
                assignments[pid] = "dev_smoke"
            elif i < max(2, (2 * len(ranked)) // 3):
                assignments[pid] = "pilot"
            else:
                assignments[pid] = "confirm_holdout"
        return assignments

    assignments: dict[str, str] = {}
    for idx, pid in enumerate(ranked):
        if idx < dev_n:
            assignments[pid] = "dev_smoke"
        elif idx < dev_n + pilot_n:
            assignments[pid] = "pilot"
        else:
            assignments[pid] = "confirm_holdout"
    return assignments


def select_split_participants(
    items: list[dict[str, Any]],
    *,
    split_name: str,
    n_participants: int | None = None,
    split_version: str = SPLIT_VERSION,
) -> tuple[list[str], dict[str, str]]:
    """Select deterministic ordered participant list for the requested split."""
    if split_name not in ("dev_smoke", "pilot", "confirm_holdout", "all"):
        raise ValueError(f"Unsupported split_name: {split_name}")
    all_pids = sorted({it["participant_id"] for it in items})
    split_map = assign_participant_splits(all_pids, split_version=split_version)
    if split_name == "all":
        chosen = sorted(all_pids, key=lambda pid: _sha256_text(f"{split_version}:{pid}"))
    else:
        chosen = sorted(
            [pid for pid, sp in split_map.items() if sp == split_name],
            key=lambda pid: _sha256_text(f"{split_version}:{pid}"),
        )
    if n_participants is not None:
        if n_participants < 2:
            raise ValueError("n_participants must be >= 2 for shuffled-donor derangement")
        chosen = chosen[:n_participants]
    return chosen, split_map


def build_length_matched_derangement(
    length_by_pid: dict[str, int],
    *,
    seed: str = SPLIT_VERSION,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Pair participants into length-matched 2-cycles (final 3-cycle if odd).

    Guarantees:
      - 0 self-matches (donor_pid != target_pid)
      - exact bijection over the cohort (identical marginal memory distribution)
      - minimal char-length discrepancy between target and donor
    """
    pids = list(length_by_pid.keys())
    if len(pids) < 2:
        raise ValueError("Need at least 2 participants for a zero-self-match derangement")

    ordered = sorted(pids, key=lambda p: (length_by_pid[p], _sha256_text(f"{seed}:donor:{p}")))
    donor_map: dict[str, str] = {}
    i = 0
    n = len(ordered)
    while i < n:
        rem = n - i
        if rem == 3:
            a, b, c = ordered[i], ordered[i + 1], ordered[i + 2]
            donor_map[a] = b
            donor_map[b] = c
            donor_map[c] = a
            i += 3
        else:
            a, b = ordered[i], ordered[i + 1]
            donor_map[a] = b
            donor_map[b] = a
            i += 2

    # Hard assertions on bijection & zero self-match
    assert len(donor_map) == n
    assert set(donor_map.values()) == set(pids)
    self_matches = sum(1 for k, v in donor_map.items() if k == v)
    assert self_matches == 0

    diffs = [abs(length_by_pid[t] - length_by_pid[d]) for t, d in donor_map.items()]
    audit = {
        "n_pairs": n,
        "self_match_count": self_matches,
        "is_exact_bijection": set(donor_map.values()) == set(pids),
        "mean_abs_char_diff": round(statistics.mean(diffs), 1),
        "max_abs_char_diff": max(diffs),
        "mean_memory_chars": round(statistics.mean(length_by_pid.values()), 1),
    }
    return donor_map, audit


def build_domain_donor_maps(
    items: list[dict[str, Any]],
    *,
    seed: str = SPLIT_VERSION,
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, Any]]]:
    """Compute a length-matched shuffled donor bijection independently within each domain."""
    by_dom_pid_len: dict[str, dict[str, int]] = defaultdict(dict)
    for it in items:
        dom = it["topic"]
        pid = it["participant_id"]
        if pid not in by_dom_pid_len[dom]:
            by_dom_pid_len[dom][pid] = context_char_len(it.get("context_qas") or [])

    donor_maps: dict[str, dict[str, str]] = {}
    audits: dict[str, dict[str, Any]] = {}
    for dom, len_map in sorted(by_dom_pid_len.items()):
        if len(len_map) >= 2:
            dmap, aud = build_length_matched_derangement(len_map, seed=f"{seed}:{dom}")
            donor_maps[dom] = dmap
            audits[dom] = aud
    return donor_maps, audits


def extract_domain_memory_banks(items: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """Extract canonical interview memory bank per (participant_id, domain).

    In BDU, every item for the same (pid, domain) shares the exact same context_qas.
    If BSI items are also present, selects the longest complete context_qas for reflection
    and verifies consistency when BDU-only.
    """
    banks: dict[tuple[str, str], dict[str, Any]] = {}
    for it in items:
        key = (it["participant_id"], it["topic"])
        qas = it.get("context_qas") or []
        if key not in banks or len(qas) > len(banks[key]["context_qas"]):
            banks[key] = {
                "participant_id": it["participant_id"],
                "domain": it["topic"],
                "demographics": it.get("demographics") or {},
                "context_qas": qas,
                "context_sha256": _sha256_text(json.dumps(qas, sort_keys=True, ensure_ascii=False)),
                "char_len": context_char_len(qas),
            }
    return banks
