"""Official HugAgent prompts, frozen evidence-grounded reflection builder, 6-arm builder, and strict parser."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

PROMPT_VERSION = "demo4-hugagent-v1"

# Official HugAgent system prompts (verbatim from jajamoa/HugAgent/Benchmark/hugagent_eval.py)
BSI_SYSTEM = (
    "You are an expert psychologist specializing in Theory of Mind and belief attribution. "
    "Your task: analyze conversation transcripts to infer what the participant believes about causal relationships. "
    "Focus on understanding their mental model - what they think causes what, not what is objectively true. "
    "Consider their background, conversation patterns, and implicit beliefs expressed through their responses. "
    "Base your inference strictly on evidence from their statements, not general assumptions."
)

BDU_SYSTEM = (
    "You are an expert in survey research and human psychology. "
    "Your task: predict how this person would respond to a specific survey question based on their background and conversation. "
    "Consider their demographics, expressed opinions, and conversation patterns. "
    "Focus on understanding their likely response pattern, not what would be objectively correct. "
    "Base your prediction on evidence from their profile and statements."
)

REFLECTION_SYSTEM = (
    "You are a careful cognitive-science research analyst creating an evidence-grounded belief profile "
    "from a real participant's interview transcript.\n"
    "Strict epistemic rules:\n"
    "1. Distinguish explicit participant statements from inference; NEVER invent biographical facts.\n"
    "2. Cite supporting memory IDs like [M01], [M07] for every major point.\n"
    "3. Highlight BOTH their dominant stance AND any caveats, trade-offs, exceptions, or ambivalence.\n"
    "4. Keep the reflection concise (under 220 words) in 4 labeled bullet points:\n"
    "   - Core Stance & Value Drivers\n"
    "   - Sensitivity to Evidence / Trade-offs (what would vs. would NOT change their view)\n"
    "   - Exceptions, Nuance & Ambivalence\n"
    "   - Evidence Gaps / Uncertainty"
)

ARM_SPECS: dict[str, dict[str, Any]] = {
    "A_demo_only": {
        "memory_mode": "none",
        "retrieval_strategy": None,
        "use_reflection": False,
        "memory_source": "none",
        "description": "Demographics only (zero interview memory; matches HugAgent --no-context).",
    },
    "B_full_context": {
        "memory_mode": "full",
        "retrieval_strategy": None,
        "use_reflection": False,
        "memory_source": "matched",
        "description": "Demographics + full interview transcript (official HugAgent baseline).",
    },
    "C_vanilla_topk": {
        "memory_mode": "topk",
        "retrieval_strategy": "vanilla_topk",
        "use_reflection": False,
        "memory_source": "matched",
        "description": "Demographics + k=5 Q&As by pure cosine similarity (vanilla RAG).",
    },
    "D_improved_topk": {
        "memory_mode": "topk",
        "retrieval_strategy": "contrastive_mmr",
        "use_reflection": False,
        "memory_source": "matched",
        "description": "Demographics + k=5 Q&As by MMR diversity (4) + boundary contrast (1).",
    },
    "E_topk_reflection": {
        "memory_mode": "topk",
        "retrieval_strategy": "contrastive_mmr",
        "use_reflection": True,
        "memory_source": "matched",
        "description": "Demographics + frozen evidence-grounded reflection + D_improved_topk raw Q&As.",
    },
    "E_shuffled_control": {
        "memory_mode": "topk",
        "retrieval_strategy": "contrastive_mmr",
        "use_reflection": True,
        "memory_source": "shuffled",
        "description": "Target's own demographics + length-matched donor's frozen reflection & retrieved Q&As.",
    },
}

PRESETS: dict[str, tuple[str, ...]] = {
    "fast_fail_6arm": (
        "A_demo_only",
        "B_full_context",
        "C_vanilla_topk",
        "D_improved_topk",
        "E_topk_reflection",
        "E_shuffled_control",
    ),
    "core_4arm": (
        "B_full_context",
        "C_vanilla_topk",
        "D_improved_topk",
        "E_topk_reflection",
    ),
}


def canonical_prompt_hash(messages: list[dict[str, str]]) -> str:
    payload = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def format_demo_block(demographics: dict[str, Any]) -> str:
    return "Person's Background:\n" + "\n".join(
        f"- {k.replace('_', ' ').title()}: {v}" for k, v in demographics.items()
    )


def format_numbered_qas(
    context_qas: list[dict[str, Any]],
    indices: list[int] | None = None,
    *,
    title: str = "Previous Conversation:",
) -> str:
    if indices is None:
        selected = [(i, qa) for i, qa in enumerate(context_qas)]
    else:
        selected = [(i, context_qas[i]) for i in indices]
    blocks = [
        f"[M{idx + 1:02d}] Q: {qa['question']}\n[M{idx + 1:02d}] A: {qa['answer']}"
        for idx, qa in selected
    ]
    return title + "\n" + "\n\n".join(blocks)


def build_reflection_messages(
    *,
    domain: str,
    demographics: dict[str, Any],
    context_qas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build reflection prompt using ONLY interview context & demographics (never target items)."""
    parts = [
        f"Policy Domain: {domain}",
        format_demo_block(demographics),
        format_numbered_qas(context_qas, None, title="Full Interview Transcript (Memory IDs M01..):"),
        (
            "Synthesize an evidence-grounded belief profile for this participant following the 4 required bullets. "
            "Cite exact [Mxx] IDs for every claim and explicitly flag uncertainty or ambivalence."
        ),
    ]
    messages = [
        {"role": "system", "content": REFLECTION_SYSTEM},
        {"role": "user", "content": "\n\n".join(parts)},
    ]
    return {
        "messages": messages,
        "prompt_sha256": canonical_prompt_hash(messages),
        "est_input_tokens": max(1, round(sum(len(m["content"]) for m in messages) / 4.0)),
    }


def _format_target_question_parts(item: dict[str, Any]) -> tuple[str, list[str]]:
    if item.get("task_type") == "belief_attribution":
        keys = list(item["answer_options"].keys())
        opts = "\n".join(f"{k}) {item['answer_options'][k]}" for k in keys)
        parts = [
            f"Task: {item['task_question']}",
            f"Answer options:\n{opts}",
            f"Based on the evidence above, respond with ONLY the single letter ({', '.join(keys)}) that best represents this person's belief.",
        ]
        return BSI_SYSTEM, parts

    lo, hi = item.get("scale", [1, 10])
    if item.get("question_type") == "opinion":
        parts = [
            f"Survey Question: {item['task_question']}",
            f"Scale: {lo} to {hi}",
            "Based on this person's profile and conversation, what number would they likely choose? Respond with ONLY the number.",
        ]
    else:
        parts = [
            f"Survey Question: {item['task_question']}",
            f"Context: This asks about the influence of: {item.get('reason_text', '')}",
            f"Scale: {lo} to {hi} (1=no influence, {hi}=very strong influence)",
            "Based on this person's profile and conversation, what rating would they likely give? Respond with ONLY the number.",
        ]
    return BDU_SYSTEM, parts


def build_arm_prompt(
    *,
    arm_id: str,
    item: dict[str, Any],
    memory_qas: list[dict[str, Any]],
    selected_indices: list[int] | None = None,
    reflection_text: str | None = None,
) -> dict[str, Any]:
    """Construct prefix-cache-friendly chat messages for any of the 6 arms."""
    if arm_id not in ARM_SPECS:
        raise ValueError(f"Unknown arm_id: {arm_id}")
    spec = ARM_SPECS[arm_id]
    system_prompt, target_parts = _format_target_question_parts(item)

    # Always keep TARGET participant's own demographics fixed across all arms (incl. shuffled control)
    prefix_parts: list[str] = []
    if item.get("demographics"):
        prefix_parts.append(format_demo_block(item["demographics"]))

    if spec["use_reflection"]:
        if not reflection_text:
            raise ValueError(f"Arm {arm_id} requires non-empty reflection_text")
        prefix_parts.append(
            "Evidence-Grounded Belief Reflection (derived from prior interview memories):\n"
            + reflection_text.strip()
        )

    is_bsi = item.get("task_type") == "belief_attribution"
    conv_title = "Conversation History:" if is_bsi else "Previous Conversation:"

    if spec["memory_mode"] == "full":
        prefix_parts.append(format_numbered_qas(memory_qas, None, title=conv_title))
    elif spec["memory_mode"] == "topk":
        if selected_indices is None:
            raise ValueError(f"Arm {arm_id} requires selected_indices")
        prefix_parts.append(
            format_numbered_qas(
                memory_qas,
                selected_indices,
                title=f"Selected Relevant Interview Excerpts ({len(selected_indices)} of {len(memory_qas)}, ordered least-to-most relevant):",
            )
        )

    user_content = "\n\n".join(prefix_parts + target_parts)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]
    return {
        "messages": messages,
        "prompt_sha256": canonical_prompt_hash(messages),
        "est_input_tokens": max(1, round((len(system_prompt) + len(user_content)) / 4.0)),
    }


def parse_response(item: dict[str, Any], raw_text: str | None) -> tuple[str | int | None, str]:
    """Strict response parser compatible with HugAgent official extract() plus range validation."""
    if raw_text is None:
        return None, "empty"
    text = raw_text.strip()
    if not text:
        return None, "empty"

    if item.get("task_type") == "belief_attribution":
        keys = [k.upper() for k in item["answer_options"]]
        up = text.upper()
        if up in keys:
            return up, "parsed_strict"
        found = [k for k in keys if re.search(rf"\b{re.escape(k)}\b", up)]
        if len(found) == 1:
            return found[0], "parsed_extracted"
        # Fallback: first single option letter at start of line
        m = re.match(r"^\s*([A-Z])\b", up)
        if m and m.group(1) in keys:
            return m.group(1), "parsed_extracted"
        return None, "parse_error"

    lo, hi = item.get("scale", [1, 10])
    # Exact standalone integer
    if re.fullmatch(r"\d+", text):
        val = int(text)
        if lo <= val <= hi:
            return val, "parsed_strict"
        return None, "out_of_range"

    # Extract integer from short reply (e.g. "Rating: 4" or "7.")
    nums = [int(x) for x in re.findall(r"\b\d+\b", text)]
    if len(nums) == 1:
        val = nums[0]
        if lo <= val <= hi:
            return val, "parsed_extracted"
        return None, "out_of_range"
    if len(nums) > 1:
        # Reject ambiguous multi-number prose unless last line is a clean single number
        last_line = text.splitlines()[-1].strip()
        m_last = re.fullmatch(r"(?:rating|answer|score)?[:\s]*(\d+)\.?", last_line, flags=re.IGNORECASE)
        if m_last:
            val = int(m_last.group(1))
            if lo <= val <= hi:
                return val, "parsed_extracted"
        return None, "parse_error"
    return None, "parse_error"
