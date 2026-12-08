"""Prompt formatting, memory ID provenance, and strict response parsing for Demo 3 Stage 1."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

PROMPT_VERSION = "demo3-stage1-v1"

SYSTEM_PROMPT = (
    "You are participating in a research benchmark evaluating individual-level human choice prediction.\n"
    "Given whatever background information about a specific survey respondent is provided below (if any), "
    "predict the single option number that this respondent actually chose on the target survey question.\n"
    "Do not default to textbook, normative, or socially desirable answers if the respondent's background "
    "suggests they chose differently.\n"
    "Respond with ONLY a valid JSON object of the form {\"choice\": <integer>}, where <integer> is the "
    "1-based option number from the numbered list. Output no extra text, markdown, or keys."
)

ARM_SPECS: dict[str, dict[str, Any]] = {
    "A_base": {
        "preset": "stage1_core",
        "include_demographics": False,
        "memory_scope": None,
        "memory_source": "none",
        "description": "Unconditioned base LLM (target question only).",
    },
    "B_persona": {
        "preset": "stage1_core",
        "include_demographics": True,
        "memory_scope": None,
        "memory_source": "none",
        "description": "Demographic persona-only control (14 Wave 1-3 demographic fields).",
    },
    "C_econ_matched": {
        "preset": "stage1_core",
        "include_demographics": True,
        "memory_scope": "econ",
        "memory_source": "matched",
        "description": "Target demographics + target person's own Wave 1-3 behavioral economic history.",
    },
    "C_econ_shuffled": {
        "preset": "stage1_core",
        "include_demographics": True,
        "memory_scope": "econ",
        "memory_source": "shuffled",
        "description": "Target demographics + length-matched donor's Wave 1-3 behavioral economic history.",
    },
    "C_full_matched": {
        "preset": "stage1_extended",
        "include_demographics": True,
        "memory_scope": "full_w13",
        "memory_source": "matched",
        "description": "Target demographics + target person's complete non-Wave-4 Wave 1-3 history.",
    },
    "C_full_shuffled": {
        "preset": "stage1_extended",
        "include_demographics": True,
        "memory_scope": "full_w13",
        "memory_source": "shuffled",
        "description": "Target demographics + length-matched donor's complete non-Wave-4 Wave 1-3 history.",
    },
}

PRESETS: dict[str, tuple[str, ...]] = {
    "stage1_core": ("A_base", "B_persona", "C_econ_matched", "C_econ_shuffled"),
    "stage1_extended": (
        "A_base",
        "B_persona",
        "C_econ_matched",
        "C_econ_shuffled",
        "C_full_matched",
        "C_full_shuffled",
    ),
}


def canonical_prompt_hash(messages: list[dict[str, str]]) -> str:
    payload = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def render_memory_block(records: list[dict[str, Any]], *, prefix: str) -> tuple[str, list[str]]:
    """Render structured survey memory records with deterministic provenance IDs."""
    lines: list[str] = []
    ids: list[str] = []
    for idx, rec in enumerate(records, 1):
        mem_id = f"{prefix}{idx:03d}:{rec['record_id']}"
        ids.append(mem_id)
        lines.append(f"[{mem_id}] {rec['text']}")
    return "\n".join(lines), ids


def build_prompt_messages(
    *,
    arm_id: str,
    target_item: dict[str, Any],
    demographic_records: list[dict[str, Any]],
    memory_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Construct chat messages with prefix-cache-friendly system+background ordering.

    Note: Putting the participant's fixed demographics + memory history into a stable
    prefix before the per-item target question maximizes automatic prompt-cache hits
    when trials are grouped by (arm_id, participant_id), while keeping the prompt
    identical across matched vs. shuffled arms except for the memory payload itself.
    """
    if arm_id not in ARM_SPECS:
        raise ValueError(f"Unknown arm_id: {arm_id}")
    spec = ARM_SPECS[arm_id]

    prefix_sections: list[str] = []
    demo_ids: list[str] = []
    mem_ids: list[str] = []
    memory_text = ""

    if spec["include_demographics"]:
        demo_text, demo_ids = render_memory_block(demographic_records, prefix="D")
        prefix_sections.append("Respondent demographic profile (Wave 1):\n" + demo_text)

    if spec["memory_scope"] is not None:
        memory_text, mem_ids = render_memory_block(memory_records, prefix="M")
        section_title = (
            "Respondent behavioral decision history (Waves 1-3, economic choices and decision notes):"
            if spec["memory_scope"] == "econ"
            else "Respondent prior survey and behavioral history (Waves 1-3):"
        )
        prefix_sections.append(section_title + "\n" + memory_text)

    options = target_item["options"]
    numbered_options = "\n".join(f"{i}. {opt}" for i, opt in enumerate(options, 1))
    target_block = (
        f"Target held-out question (Wave 4, item {target_item['item_id']}):\n"
        f"{target_item['prompt_text']}\n\n"
        f"Options (choose exactly one integer from 1 to {len(options)}):\n"
        f"{numbered_options}\n\n"
        f'Return ONLY JSON: {{"choice": <integer between 1 and {len(options)}>}}'
    )

    if prefix_sections:
        user_content = "\n\n---\n\n".join(prefix_sections) + "\n\n---\n\n" + target_block
    else:
        user_content = target_block

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    all_injected_ids = demo_ids + mem_ids
    return {
        "messages": messages,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": canonical_prompt_hash(messages),
        "prompt_chars": len(SYSTEM_PROMPT) + len(user_content),
        "memory_chars": len(memory_text),
        "memory_ids": all_injected_ids,
        "retrieval_ranking": (
            {"mode": "direct_canonical_order", "count": len(mem_ids)}
            if spec["memory_scope"] is not None
            else None
        ),
        "reflection_provenance": None,
    }


def _validate_choice_obj(obj: Any, num_options: int) -> tuple[int | None, str | None]:
    if not isinstance(obj, dict):
        return None, "JSON root is not an object"
    if "choice" not in obj:
        return None, "Missing 'choice' key"
    raw_val = obj["choice"]
    if isinstance(raw_val, bool):
        return None, "Boolean value is not a valid integer choice"
    if isinstance(raw_val, int):
        val = raw_val
    elif isinstance(raw_val, str) and re.fullmatch(r"\s*\d+\s*", raw_val):
        val = int(raw_val.strip())
    else:
        return None, f"Choice value {raw_val!r} is not an integer"
    if not 1 <= val <= num_options:
        return None, f"Choice {val} out of valid range [1, {num_options}]"
    return val, None


def parse_choice_response(raw_text: str, num_options: int) -> tuple[int | None, str, str | None]:
    """Strictly parse JSON choice output without heuristic guessing or coercion.

    Returns (choice_or_none, parse_status, error_message_or_none) where parse_status
    is one of 'parsed_strict', 'parsed_fenced', or 'parse_error'.
    """
    if not isinstance(raw_text, str):
        return None, "parse_error", "Response is not a string"
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE).strip()
    if not cleaned:
        return None, "parse_error", "Empty response after stripping think tags"

    # 1. Strict JSON object parse
    try:
        obj = json.loads(cleaned)
    except json.JSONDecodeError:
        obj = None
    if obj is not None:
        val, err = _validate_choice_obj(obj, num_options)
        if err is None and isinstance(obj.get("choice"), int):
            return val, "parsed_strict", None
        if err is None:
            return val, "parsed_fenced", None
        return None, "parse_error", err

    # 2. Fenced JSON block fallback (still requires valid JSON object with 'choice')
    fenced_matches = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if len(fenced_matches) == 1:
        try:
            obj = json.loads(fenced_matches[0])
        except json.JSONDecodeError as exc:
            return None, "parse_error", f"Malformed fenced JSON: {exc}"
        val, err = _validate_choice_obj(obj, num_options)
        if err is None:
            return val, "parsed_fenced", None
        return None, "parse_error", err

    # 3. Single embedded JSON object fallback (reject if multiple objects exist)
    brace_matches = re.findall(r"\{[^{}]*\}", cleaned)
    if len(brace_matches) == 1:
        try:
            obj = json.loads(brace_matches[0])
        except json.JSONDecodeError as exc:
            return None, "parse_error", f"Malformed embedded JSON: {exc}"
        val, err = _validate_choice_obj(obj, num_options)
        if err is None:
            return val, "parsed_fenced", None
        return None, "parse_error", err

    return None, "parse_error", "No valid JSON choice object found"
