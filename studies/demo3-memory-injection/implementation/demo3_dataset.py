"""Twin-2K-500 wave_split loader, leakage guard, invariant splitter, and donor pairing.

Strictly reads per-participant JSON from Twin-2K-500 `wave_split` parquet chunks
(or an explicit synthetic test fixture) so participant-specific randomized prices
in Pricing items are preserved verbatim and Wave 4 answers can never leak into
Wave 1-3 memory banks.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

SPLIT_VERSION = "twin2k500-split-v1"
SPLIT_BOUNDARIES = (
    ("dev_smoke", 0.0, 0.05),
    ("pilot_pool", 0.05, 0.20),
    ("confirm_holdout", 0.20, 1.01),
)

# Frozen Stage 1 16-item held-out target specification (100% discrete single-select)
UNIVERSAL_TARGETS: tuple[dict[str, Any], ...] = (
    {"slot_id": "heur_omission_vaccine", "domain": "behavioral_heuristics", "qid": "QID291", "row_id": None},
    {"slot_id": "heur_denom_neglect", "domain": "behavioral_heuristics", "qid": "QID196", "row_id": None},
    {"slot_id": "pricing_dairy", "domain": "consumer_pricing", "qid": "QID9_1", "row_id": None},
    {"slot_id": "pricing_chips", "domain": "consumer_pricing", "qid": "QID9_6", "row_id": None},
    {"slot_id": "pricing_cleaning", "domain": "consumer_pricing", "qid": "QID9_14", "row_id": None},
    {"slot_id": "pricing_coffee", "domain": "consumer_pricing", "qid": "QID9_19", "row_id": None},
    {"slot_id": "pricing_batteries", "domain": "consumer_pricing", "qid": "QID9_33", "row_id": None},
    {"slot_id": "pricing_icecream", "domain": "consumer_pricing", "qid": "QID9_39", "row_id": None},
    {"slot_id": "risk_alcohol_benefit", "domain": "risk_and_policy", "qid": "QID288", "row_id": "2"},
    {"slot_id": "risk_pesticide_risk", "domain": "risk_and_policy", "qid": "QID289", "row_id": "4"},
    {"slot_id": "policy_carbon_tax", "domain": "risk_and_policy", "qid": "QID287", "row_id": "1"},
    {"slot_id": "policy_medicare_all", "domain": "risk_and_policy", "qid": "QID287", "row_id": "4"},
)

BETWEEN_SUBJECT_TARGETS: tuple[dict[str, Any], ...] = (
    {"slot_id": "heur_allais", "domain": "behavioral_heuristics", "qids": ("QID192", "QID193")},
    {"slot_id": "heur_abs_rel_savings", "domain": "behavioral_heuristics", "qids": ("QID183", "QID184")},
    {"slot_id": "heur_disease_framing", "domain": "behavioral_heuristics", "qids": ("QID157", "QID158")},
    {"slot_id": "heur_wta_wtp", "domain": "behavioral_heuristics", "qids": ("QID189", "QID190", "QID191")},
)

# Strict field-level whitelist of Wave 1-3 block names allowed into memory construction
ALLOWED_DEMOGRAPHIC_BLOCKS = frozenset({"Demographics"})
ALLOWED_ECON_BLOCKS = frozenset({"Economic preferences"})
ALLOWED_FULL_W13_BLOCKS = frozenset({
    "Economic preferences",
    "Personality",
    "Cognitive tests",
    "Forward Flow",
})


class LeakageError(RuntimeError):
    """Raised whenever any held-out QID, column, or answer leaks into memory inputs."""


def assign_split(pid: str, *, split_version: str = SPLIT_VERSION) -> tuple[str, str]:
    """Deterministic, chunk-invariant participant split assignment via SHA-256."""
    digest = hashlib.sha256(f"{split_version}:{pid}".encode("utf-8")).hexdigest()
    u = int(digest[:12], 16) / float(16 ** 12)
    for name, lo, hi in SPLIT_BOUNDARIES:
        if lo <= u < hi:
            return name, digest
    return "confirm_holdout", digest


def _clean_text(text: str | None) -> str:
    return " ".join((text or "").split())


def _iter_block_questions(blocks_obj: Any) -> list[tuple[str, dict[str, Any]]]:
    if isinstance(blocks_obj, str):
        blocks = json.loads(blocks_obj)
    else:
        blocks = blocks_obj
    if isinstance(blocks, dict):
        blocks = [blocks]
    out: list[tuple[str, dict[str, Any]]] = []
    for blk in blocks or []:
        if not isinstance(blk, dict):
            continue
        bname = (blk.get("BlockName") or "").strip()
        for q in blk.get("Questions") or []:
            if isinstance(q, dict):
                out.append((bname, q))
    return out


def _format_w13_question_record(block_name: str, q: dict[str, Any]) -> dict[str, Any] | None:
    """Render one Wave 1-3 answered question verbatim without lossy summarization."""
    if q.get("is_descriptive") or q.get("QuestionType") == "DB":
        return None
    qid = str(q.get("QuestionID") or "").strip()
    if not qid:
        return None
    qtype = str(q.get("QuestionType") or "")
    sel = str((q.get("Settings") or {}).get("Selector") or "")
    ans = q.get("Answers") or {}
    if not ans:
        return None
    qtxt = _clean_text(q.get("QuestionText"))

    if qtype == "MC":
        if sel in ("SAVR", "SAHR"):
            sel_text = _clean_text(ans.get("SelectedText"))
            if not sel_text:
                pos = ans.get("SelectedByPosition")
                opts = q.get("Options") or []
                if pos is not None and str(pos).strip() != "":
                    idx = int(pos) - 1
                    sel_text = _clean_text(opts[idx]) if 0 <= idx < len(opts) else str(pos)
            if not sel_text:
                return None
            return {
                "record_id": f"{block_name}:{qid}",
                "block_name": block_name,
                "qid": qid,
                "qtype": f"MC:{sel}",
                "text": f"Q: {qtxt} | Answer: {sel_text}",
            }
        else:
            # Multi-select (MAVR / MAHR)
            sel_texts = ans.get("SelectedText") or []
            if isinstance(sel_texts, str):
                sel_texts = [sel_texts]
            if not sel_texts:
                positions = ans.get("SelectedByPosition") or []
                opts = q.get("Options") or []
                sel_texts = [opts[int(p) - 1] for p in positions if 1 <= int(p) <= len(opts)]
            sel_texts = [_clean_text(t) for t in sel_texts if _clean_text(t)]
            if not sel_texts:
                return None
            prefix = qtxt if qtxt else f"{block_name} {qid}"
            return {
                "record_id": f"{block_name}:{qid}",
                "block_name": block_name,
                "qid": qid,
                "qtype": f"MC:{sel}",
                "text": f"Q: {prefix} | Selected: {'; '.join(sel_texts)}",
            }

    if qtype == "Matrix":
        rows = q.get("Rows") or q.get("Statements") or []
        cols = q.get("Columns") or []
        positions = ans.get("SelectedByPosition") or []
        if not positions:
            return None
        items: list[str] = []
        for i, pos in enumerate(positions):
            if pos is None or str(pos).strip() == "":
                continue
            r_lbl = _clean_text(rows[i]) if i < len(rows) else f"Row {i+1}"
            if sel == "Bipolar":
                # Empirically verified on Twin-2K-500: 1 = left option, 2 = right option
                if ":" in r_lbl:
                    left_opt, right_opt = (part.strip() for part in r_lbl.split(":", 1))
                    if str(pos).strip() == "1":
                        items.append(f"chose '{left_opt}' over '{right_opt}'")
                    elif str(pos).strip() == "2":
                        items.append(f"chose '{right_opt}' over '{left_opt}'")
                    else:
                        items.append(f"{r_lbl} -> {pos}")
                else:
                    items.append(f"{r_lbl} -> {pos}")
            else:
                try:
                    c_idx = int(pos) - 1
                    a_lbl = _clean_text(cols[c_idx]) if 0 <= c_idx < len(cols) else str(pos)
                except (ValueError, TypeError):
                    a_lbl = str(pos)
                items.append(f"{r_lbl} => {a_lbl}")
        if not items:
            return None
        stem = qtxt if qtxt else f"{block_name} {qid}"
        return {
            "record_id": f"{block_name}:{qid}",
            "block_name": block_name,
            "qid": qid,
            "qtype": f"Matrix:{sel}",
            "text": f"Q: {stem} | Choices: " + "; ".join(items),
        }

    if qtype == "TE":
        if sel == "FORM":
            texts = ans.get("Text") or []
            entries: list[str] = []
            if isinstance(texts, list):
                for entry in texts:
                    if isinstance(entry, dict):
                        for k, v in entry.items():
                            cv = _clean_text(str(v) if v is not None else "")
                            if cv:
                                entries.append(f"{_clean_text(k)}: {cv}")
                    elif entry is not None and _clean_text(str(entry)):
                        entries.append(_clean_text(str(entry)))
            elif isinstance(texts, str) and _clean_text(texts):
                entries.append(_clean_text(texts))
            if not entries:
                return None
            return {
                "record_id": f"{block_name}:{qid}",
                "block_name": block_name,
                "qid": qid,
                "qtype": "TE:FORM",
                "text": f"Q: {qtxt} | Responses: " + "; ".join(entries),
            }
        raw_t = _clean_text(str(ans.get("Text") or ""))
        if not raw_t:
            return None
        return {
            "record_id": f"{block_name}:{qid}",
            "block_name": block_name,
            "qid": qid,
            "qtype": f"TE:{sel}",
            "text": f"Q: {qtxt} | Response: {raw_t}",
        }

    if qtype == "Slider":
        vals = ans.get("Values") or []
        stmts = q.get("Statements") or []
        parts = []
        for i, v in enumerate(vals):
            if v is None or str(v).strip() == "":
                continue
            lbl = _clean_text(stmts[i]) if i < len(stmts) else f"Item {i+1}"
            parts.append(f"{lbl}: {v}")
        if not parts:
            return None
        return {
            "record_id": f"{block_name}:{qid}",
            "block_name": block_name,
            "qid": qid,
            "qtype": f"Slider:{sel}",
            "text": f"Q: {qtxt} | Values: " + "; ".join(parts),
        }
    return None


def _extract_single_target_item(
    q: dict[str, Any],
    *,
    slot_id: str,
    domain: str,
    row_id: str | None,
) -> dict[str, Any]:
    """Extract target question prompt, discrete options, and 1-based integer answer (stripping Answers from prompt)."""
    qid = str(q["QuestionID"])
    qtype = str(q["QuestionType"])
    qtxt = _clean_text(q.get("QuestionText"))
    ans = q.get("Answers") or {}

    if row_id is None:
        if qtype != "MC":
            raise ValueError(f"Expected MC for non-row target {qid}, got {qtype}")
        options = [_clean_text(o) for o in (q.get("Options") or [])]
        pos = ans.get("SelectedByPosition")
        if pos is None or str(pos).strip() == "":
            raise ValueError(f"Missing answer for target {qid}")
        choice_int = int(pos)
        if not 1 <= choice_int <= len(options):
            raise ValueError(f"Target {qid} choice {choice_int} outside 1..{len(options)}")
        return {
            "item_id": slot_id,
            "question_id": qid,
            "domain": domain,
            "prompt_text": qtxt,
            "options": options,
            "num_options": len(options),
            "answer_int": choice_int,
        }

    # Matrix single-row extraction
    if qtype != "Matrix":
        raise ValueError(f"Expected Matrix for row target {qid}_{row_id}, got {qtype}")
    rows = q.get("Rows") or []
    rows_id = [str(r) for r in (q.get("RowsID") or [str(i + 1) for i in range(len(rows))])]
    if str(row_id) not in rows_id:
        raise ValueError(f"Row ID {row_id} not found in {qid} RowsID={rows_id}")
    r_idx = rows_id.index(str(row_id))
    row_text = _clean_text(rows[r_idx])
    options = [_clean_text(c) for c in (q.get("Columns") or [])]
    positions = ans.get("SelectedByPosition") or []
    if r_idx >= len(positions) or positions[r_idx] is None or str(positions[r_idx]).strip() == "":
        raise ValueError(f"Missing answer for matrix target {qid}_{row_id}")
    choice_int = int(positions[r_idx])
    if not 1 <= choice_int <= len(options):
        raise ValueError(f"Matrix target {qid}_{row_id} choice {choice_int} outside 1..{len(options)}")
    prompt_text = f"{qtxt}\nSpecific item: {row_text}"
    return {
        "item_id": slot_id,
        "question_id": f"{qid}_{row_id}",
        "domain": domain,
        "prompt_text": prompt_text,
        "options": options,
        "num_options": len(options),
        "answer_int": choice_int,
    }


def parse_participant_record(raw_row: dict[str, Any]) -> dict[str, Any]:
    """Parse one Twin-2K-500 wave_split row and enforce strict zero-leakage assertions."""
    pid = str(raw_row["pid"]).strip()
    w13_questions = _iter_block_questions(raw_row["wave1_3_persona_json"])
    w4_questions = _iter_block_questions(raw_row["wave4_Q_wave4_A"])
    rt_questions = _iter_block_questions(raw_row.get("wave4_Q_wave1_3_A") or [])

    # Build QID sets for strict leakage checking
    w4_all_qids = {
        str(q.get("QuestionID"))
        for _, q in w4_questions
        if q.get("QuestionID") and not q.get("is_descriptive") and q.get("QuestionType") != "DB"
    }
    w13_all_qids = {
        str(q.get("QuestionID"))
        for _, q in w13_questions
        if q.get("QuestionID") and not q.get("is_descriptive") and q.get("QuestionType") != "DB"
    }
    overlap = w13_all_qids & w4_all_qids
    if overlap:
        raise LeakageError(
            f"LEAKAGE DETECTED for pid={pid}: Wave 1-3 memory pool shares QIDs with Wave 4 held-out: {sorted(overlap)}"
        )

    demographics: list[dict[str, Any]] = []
    econ_memories: list[dict[str, Any]] = []
    full_w13_memories: list[dict[str, Any]] = []

    for bname, q in w13_questions:
        rec = _format_w13_question_record(bname, q)
        if rec is None:
            continue
        if rec["qid"] in w4_all_qids:
            raise LeakageError(f"LEAKAGE DETECTED for pid={pid}: memory record {rec['qid']} is in Wave 4")
        if bname in ALLOWED_DEMOGRAPHIC_BLOCKS:
            demographics.append(rec)
        elif bname in ALLOWED_ECON_BLOCKS:
            econ_memories.append(rec)
            full_w13_memories.append(rec)
        elif bname in ALLOWED_FULL_W13_BLOCKS:
            full_w13_memories.append(rec)

    w4_by_qid = {str(q.get("QuestionID")): q for _, q in w4_questions if q.get("QuestionID")}
    rt_by_qid = {str(q.get("QuestionID")): q for _, q in rt_questions if q.get("QuestionID")}

    targets: list[dict[str, Any]] = []
    for spec in UNIVERSAL_TARGETS:
        qid = spec["qid"]
        if qid not in w4_by_qid:
            raise ValueError(f"Participant {pid} missing universal Wave 4 QID {qid}")
        t = _extract_single_target_item(
            w4_by_qid[qid], slot_id=spec["slot_id"], domain=spec["domain"], row_id=spec["row_id"]
        )
        rt_ans = None
        if qid in rt_by_qid:
            rt_t = _extract_single_target_item(
                rt_by_qid[qid], slot_id=spec["slot_id"], domain=spec["domain"], row_id=spec["row_id"]
            )
            rt_ans = rt_t["answer_int"]
        t["ground_truth_wave4"] = t.pop("answer_int")
        t["human_retest_wave1_3"] = rt_ans
        targets.append(t)

    for spec in BETWEEN_SUBJECT_TARGETS:
        present = [qid for qid in spec["qids"] if qid in w4_by_qid and (w4_by_qid[qid].get("Answers") or {})]
        if len(present) != 1:
            raise ValueError(
                f"Participant {pid} expected exactly 1 between-subject arm for {spec['slot_id']}, found {present}"
            )
        assigned_qid = present[0]
        t = _extract_single_target_item(
            w4_by_qid[assigned_qid], slot_id=spec["slot_id"], domain=spec["domain"], row_id=None
        )
        rt_ans = None
        if assigned_qid in rt_by_qid and (rt_by_qid[assigned_qid].get("Answers") or {}):
            rt_t = _extract_single_target_item(
                rt_by_qid[assigned_qid], slot_id=spec["slot_id"], domain=spec["domain"], row_id=None
            )
            rt_ans = rt_t["answer_int"]
        t["ground_truth_wave4"] = t.pop("answer_int")
        t["human_retest_wave1_3"] = rt_ans
        targets.append(t)

    # Final double-check: no target question_id appears in any memory list
    target_base_qids = {t["question_id"].split("_")[0] if t["question_id"].startswith(("QID287_", "QID288_", "QID289_")) else t["question_id"] for t in targets}
    for rec in demographics + full_w13_memories:
        if rec["qid"] in target_base_qids:
            raise LeakageError(f"LEAKAGE DETECTED for pid={pid}: target QID {rec['qid']} entered memory records")

    split_name, split_hash = assign_split(pid)
    return {
        "pid": pid,
        "split_name": split_name,
        "split_hash": split_hash,
        "demographics": demographics,
        "econ_memories": econ_memories,
        "full_w13_memories": full_w13_memories,
        "targets": targets,
    }


def load_participants(source_path: str | Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load participants from Twin-2K-500 wave_split parquet dir/file or synthetic JSON fixture."""
    p = Path(source_path)
    if p.is_file() and p.suffix.lower() == ".json":
        payload = json.loads(p.read_text(encoding="utf-8"))
        rows = payload["participants"] if isinstance(payload, dict) else payload
        participants = [parse_participant_record(r) for r in rows]
        meta = {
            "source_kind": "synthetic_fixture_json",
            "is_synthetic_fixture": bool(payload.get("is_synthetic_fixture", True)) if isinstance(payload, dict) else True,
            "files": [str(p)],
            "n_loaded": len(participants),
        }
        return participants, meta

    # Locate wave_split parquet chunk(s)
    if p.is_file() and p.suffix.lower() == ".parquet":
        parquet_files = [p]
    elif (p / "wave_split" / "chunks").is_dir():
        parquet_files = sorted((p / "wave_split" / "chunks").glob("*.parquet"))
    elif p.is_dir():
        parquet_files = sorted(p.glob("*.parquet"))
    else:
        raise FileNotFoundError(f"Dataset path not found: {p}")

    if not parquet_files:
        raise FileNotFoundError(
            f"No wave_split parquet files found under {p}. "
            "Do not use question_catalog.json + CSV alone because Pricing items have per-participant randomized prices."
        )

    import pyarrow.parquet as pq  # Local import keeps stdlib-only fixture tests dependency-free

    participants: list[dict[str, Any]] = []
    file_hashes: list[dict[str, Any]] = []
    for pf in parquet_files:
        table = pq.read_table(
            pf,
            columns=["pid", "wave1_3_persona_json", "wave4_Q_wave1_3_A", "wave4_Q_wave4_A"],
        )
        for row in table.to_pylist():
            participants.append(parse_participant_record(row))
        file_hashes.append({
            "path": str(pf),
            "bytes": pf.stat().st_size,
            "sha256": hashlib.sha256(pf.read_bytes()).hexdigest(),
        })

    # Verify participant-specific pricing text actually varies across participants
    pricing_texts = {
        t["prompt_text"]
        for part in participants
        for t in part["targets"]
        if t["item_id"] == "pricing_dairy"
    }
    if len(participants) >= 10 and len(pricing_texts) < 2:
        raise LeakageError(
            "Pricing item QID9_1 has identical price text across all loaded participants; "
            "verify wave_split parquet integrity."
        )

    meta = {
        "source_kind": "twin2k500_wave_split_parquet",
        "is_synthetic_fixture": False,
        "files": file_hashes,
        "n_loaded": len(participants),
        "unique_pricing_dairy_prompts": len(pricing_texts),
    }
    return participants, meta


def select_cohort(
    participants: list[dict[str, Any]],
    *,
    split_name: str,
    n_participants: int,
) -> list[dict[str, Any]]:
    """Select deterministic ordered cohort from a single disjoint split (never crosses splits)."""
    eligible = [p for p in participants if p["split_name"] == split_name]
    eligible.sort(key=lambda p: (p["split_hash"], p["pid"]))
    if len(eligible) < n_participants:
        raise ValueError(
            f"Split {split_name!r} has only {len(eligible)} loaded participants, "
            f"fewer than requested n_participants={n_participants}."
        )
    return eligible[:n_participants]


def memory_char_length(records: list[dict[str, Any]]) -> int:
    return sum(len(r["text"]) for r in records)


def build_length_matched_derangement(
    cohort: list[dict[str, Any]],
    *,
    memory_key: str,
    seed: int = 20261208,
) -> dict[str, str]:
    """Build deterministic length-matched bijection donor_map[target_pid] = donor_pid != target_pid."""
    n = len(cohort)
    if n < 2:
        raise ValueError("Shuffled-person derangement requires at least 2 participants.")

    ordered = sorted(
        cohort,
        key=lambda p: (
            memory_char_length(p[memory_key]),
            hashlib.sha256(f"{seed}:{memory_key}:{p['pid']}".encode("utf-8")).hexdigest(),
        ),
    )
    donor_map: dict[str, str] = {}
    i = 0
    while i < n:
        remaining = n - i
        if remaining == 3:
            # Final 3-cycle for odd cohort size
            a, b, c = ordered[i]["pid"], ordered[i + 1]["pid"], ordered[i + 2]["pid"]
            donor_map[a] = b
            donor_map[b] = c
            donor_map[c] = a
            i += 3
        else:
            # Adjacent 2-cycle swap (minimizes length discrepancy while guaranteeing exact bijection)
            a, b = ordered[i]["pid"], ordered[i + 1]["pid"]
            donor_map[a] = b
            donor_map[b] = a
            i += 2

    # Hard integrity assertions
    target_set = {p["pid"] for p in cohort}
    donor_set = set(donor_map.values())
    if set(donor_map.keys()) != target_set or donor_set != target_set:
        raise RuntimeError("Donor pairing failed exact bijection check.")
    if any(t_pid == d_pid for t_pid, d_pid in donor_map.items()):
        raise RuntimeError("Donor pairing violated no-self-match derangement invariant.")
    return donor_map


def compute_external_population_counts(
    participants: list[dict[str, Any]],
    *,
    exclude_pids: set[str],
) -> dict[str, dict[int, int]]:
    """Compute out-of-cohort Wave 4 modal reference counts without peeking at evaluated participants."""
    counts: dict[str, dict[int, int]] = {}
    for p in participants:
        if p["pid"] in exclude_pids:
            continue
        for t in p["targets"]:
            item_counts = counts.setdefault(t["item_id"], {})
            ans = int(t["ground_truth_wave4"])
            item_counts[ans] = item_counts.get(ans, 0) + 1
    return counts
