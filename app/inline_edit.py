"""Ultra-low-token, zero-hallucination inline edit engine for Ctrl+L quick edits.

Handles formatting, rich-text styling, grammar, spelling, and concise phrasing
on a SINGLE selected snippet / bullet / paragraph (~120-250 total tokens).
Includes strict HTML whitelist sanitization and deterministic fact/number checks.
"""
import re
from typing import Any, Dict, List, Set

from .wiser_runtime import async_generate_json, load_prompt


_ALLOWED_TAGS = {"strong", "b", "em", "i", "u", "ul", "ol", "li", "p", "br"}
_TAG_RE = re.compile(r"<(/?)([a-zA-Z0-9]+)(?:\s[^>]*)?>")
_METRIC_RE = re.compile(r"(?<!\w)(?:[$₹]?\d+(?:\.\d+)?%?|\d+[kKmMbB]\+?)(?!\w)")
_URL_RE = re.compile(r"https?://[^\s<>\")]+", re.I)

# Lightweight in-process sliding window cap for Oracle Cloud Free Tier
# (20/day free, 200/day pro; separate from ATS/JD audit credits).
INLINE_EDIT_DAILY_LIMITS = {
    "free": 20,
    "day_pass": 80,
    "pro_monthly": 200,
    "pilot": 300,
}


def sanitize_inline_html(text: str, mode: str) -> str:
    """Allows only safe semantic formatting tags in rich_text; strips all tags in plain_text."""
    raw = str(text or "").strip()
    if mode != "rich_text":
        plain = re.sub(r"<[^>]+>", " ", raw)
        return re.sub(r"\s+", " ", plain).strip()

    def _filter_tag(match: re.Match) -> str:
        slash, tag = match.group(1), match.group(2).lower()
        if tag in _ALLOWED_TAGS:
            canonical = "strong" if tag == "b" else ("em" if tag == "i" else tag)
            return f"<{slash}{canonical}>"
        return ""

    cleaned = _TAG_RE.sub(_filter_tag, raw)
    return cleaned.strip()


def check_inline_hallucinations(source_text: str, instruction: str, edited_text: str) -> Dict[str, Any]:
    """
    Deterministic zero-hallucination guard: flags any newly introduced numbers,
    percentages, currencies, or URLs absent from both source text and user instruction.
    """
    src_plain = re.sub(r"<[^>]+>", " ", str(source_text or ""))
    ins_plain = str(instruction or "")
    edt_plain = re.sub(r"<[^>]+>", " ", str(edited_text or ""))

    allowed_numbers: Set[str] = set(_METRIC_RE.findall(src_plain)) | set(_METRIC_RE.findall(ins_plain))
    new_numbers = [
        m for m in _METRIC_RE.findall(edt_plain)
        if m not in allowed_numbers and not (len(m) == 1 and m.isdigit())
    ]

    allowed_urls: Set[str] = {u.lower().rstrip(".,;") for u in _URL_RE.findall(src_plain + " " + ins_plain)}
    new_urls = [
        u for u in _URL_RE.findall(edt_plain)
        if u.lower().rstrip(".,;") not in allowed_urls
    ]

    flagged: List[str] = list(dict.fromkeys(new_numbers + new_urls))
    return {
        "hallucination_warning": bool(flagged),
        "flagged_additions": flagged[:6],
    }


async def async_run_inline_edit(
    text: str,
    instruction: str,
    mode: str = "plain_text",
    section_title: str = "",
) -> Dict[str, Any]:
    src = str(text or "").strip()
    ins = str(instruction or "").strip()
    if not src:
        raise ValueError("Select or focus some text to edit.")
    if not ins:
        raise ValueError("Enter a short instruction for Wiser AI.")

    # Hard token-efficiency caps
    src = src[:2500]
    ins = ins[:300]
    eff_mode = "rich_text" if mode == "rich_text" else "plain_text"

    system_prompt = load_prompt("inline_edit.prompt")
    user_prompt = (
        f"mode={eff_mode}\n"
        f"section={section_title[:60] or 'Resume'}\n"
        f"instruction={ins}\n"
        f"text:\n{src}"
    )

    result = await async_generate_json(
        user_prompt,
        temperature=0.0,
        timeout=15.0,
        task="small_edit",
        system_prompt=system_prompt,
        required_keys=["edited"],
    )

    usage = result.pop("_usage", {}) if isinstance(result, dict) else {}
    edited = sanitize_inline_html(result.get("edited", ""), eff_mode)
    note = str(result.get("note") or "Updated per instruction").strip()[:120]

    if not edited:
        raise ValueError("Wiser AI could not produce an edit for that instruction.")

    guard = check_inline_hallucinations(src, ins, edited)
    return {
        "original": src,
        "edited": edited,
        "note": note,
        "mode": eff_mode,
        "hallucination_warning": guard["hallucination_warning"],
        "flagged_additions": guard["flagged_additions"],
        "_usage": usage,
    }


# ─── Whole-Object Inline Edit for Rigid Structured Entries ────────────────────
ALLOWED_OBJECT_FIELDS: Dict[str, List[str]] = {
    "experience": ["title", "company", "location", "start_date", "end_date", "current", "summary", "tech_stack", "points", "links"],
    "projects": ["project_title", "role", "tech_stack", "summary", "points", "links"],
    "education": ["institution", "degree", "location", "start_date", "end_date", "gpa", "points"],
    "skills": ["category", "skills"],
    "certifications": ["name", "issuer", "date", "url"],
}

_LIST_STRING_FIELDS = {"points", "skills", "tech_stack"}
_BOOL_FIELDS = {"current"}


def _flatten_item_text(obj: Dict[str, Any]) -> str:
    parts: List[str] = []
    for k, v in (obj or {}).items():
        if k == "id":
            continue
        if isinstance(v, str) and v.strip():
            parts.append(v.strip())
        elif isinstance(v, list):
            for el in v:
                if isinstance(el, str) and el.strip():
                    parts.append(el.strip())
                elif isinstance(el, dict):
                    parts.extend(str(x) for x in el.values() if x)
    return " ".join(parts)


def sanitize_edited_object(original_item: Dict[str, Any], candidate_item: Dict[str, Any], section_type: str) -> Dict[str, Any]:
    """Enforces strict per-section field whitelist and preserves item id."""
    sec_key = (section_type or "experience").strip().lower()
    allowed = ALLOWED_OBJECT_FIELDS.get(sec_key)
    if not allowed:
        allowed = [k for k in original_item.keys() if k != "id"]

    cleaned: Dict[str, Any] = {}
    if "id" in original_item:
        cleaned["id"] = original_item["id"]

    for field in allowed:
        if field not in candidate_item:
            if field in original_item:
                cleaned[field] = original_item[field]
            continue
        val = candidate_item[field]
        if field in _BOOL_FIELDS:
            cleaned[field] = bool(val)
        elif field in _LIST_STRING_FIELDS:
            if isinstance(val, list):
                cleaned[field] = [
                    re.sub(r"^\s*[-•*]\s*", "", sanitize_inline_html(str(x), "plain_text")).strip()
                    for x in val
                    if str(x or "").strip()
                ]
            elif field in original_item:
                cleaned[field] = original_item[field]
        elif field == "links":
            if isinstance(val, list):
                cleaned["links"] = [
                    {"label": str(l.get("label") or "Link").strip(), "url": str(l.get("url") or "").strip()}
                    for l in val
                    if isinstance(l, dict) and l.get("url")
                ]
            elif "links" in original_item:
                cleaned["links"] = original_item["links"]
        elif val is None:
            cleaned[field] = None
        else:
            cleaned[field] = sanitize_inline_html(str(val), "plain_text")

    return cleaned


def compute_object_diffs(original_item: Dict[str, Any], edited_item: Dict[str, Any], section_type: str) -> Dict[str, Any]:
    """Computes structured per-field & per-bullet diffs for selective PR-style review."""
    sec_key = (section_type or "experience").strip().lower()
    allowed = ALLOWED_OBJECT_FIELDS.get(sec_key) or [k for k in original_item.keys() if k != "id"]

    field_diffs: List[Dict[str, Any]] = []
    bullet_diffs: List[Dict[str, Any]] = []

    for field in allowed:
        orig_val = original_item.get(field)
        new_val = edited_item.get(field)

        if field == "points":
            o_pts = [str(p).strip() for p in (orig_val or []) if str(p or "").strip()]
            n_pts = [str(p).strip() for p in (new_val or []) if str(p or "").strip()]
            if o_pts == n_pts:
                continue
            max_len = max(len(o_pts), len(n_pts))
            if len(o_pts) == len(n_pts):
                for idx in range(max_len):
                    if o_pts[idx] != n_pts[idx]:
                        bullet_diffs.append({
                            "id": f"pt-{idx}",
                            "kind": "replace",
                            "index": idx,
                            "before": o_pts[idx],
                            "after": n_pts[idx],
                        })
            else:
                # Structural change (e.g. merged/split/reordered points)
                bullet_diffs.append({
                    "id": "pt-group",
                    "kind": "group",
                    "before_list": o_pts,
                    "after_list": n_pts,
                })
        elif field in ("skills", "tech_stack"):
            o_list = [str(x).strip() for x in (orig_val or []) if str(x or "").strip()]
            n_list = [str(x).strip() for x in (new_val or []) if str(x or "").strip()]
            if o_list != n_list:
                field_diffs.append({
                    "field": field,
                    "kind": "tags",
                    "before": o_list,
                    "after": n_list,
                })
        elif field == "links":
            if (orig_val or []) != (new_val or []):
                field_diffs.append({
                    "field": field,
                    "kind": "links",
                    "before": orig_val or [],
                    "after": new_val or [],
                })
        else:
            o_str = "" if orig_val is None else str(orig_val)
            n_str = "" if new_val is None else str(new_val)
            if o_str != n_str:
                field_diffs.append({
                    "field": field,
                    "kind": "scalar",
                    "before": o_str,
                    "after": n_str,
                })

    return {"field_diffs": field_diffs, "bullet_diffs": bullet_diffs}


async def async_run_inline_object_edit(
    item: Dict[str, Any],
    section_type: str,
    instruction: str,
    section_title: str = "",
) -> Dict[str, Any]:
    import json as _json
    from .resume_diagnostics import extract_protected_facts

    if not isinstance(item, dict):
        raise ValueError("A valid structured entry object is required.")
    ins = str(instruction or "").strip()[:350]
    if not ins:
        raise ValueError("Enter a short instruction for Wiser AI.")

    sec_key = (section_type or "experience").strip().lower()
    allowed = ALLOWED_OBJECT_FIELDS.get(sec_key) or [k for k in item.keys() if k != "id"]
    compact_item = {k: item[k] for k in ["id", *allowed] if k in item}
    serialized = _json.dumps(compact_item, ensure_ascii=False)[:4500]

    system_prompt = load_prompt("inline_edit_object.prompt")
    user_prompt = (
        f"section_type={sec_key}\n"
        f"section_title={section_title[:60] or sec_key}\n"
        f"allowed_keys={allowed}\n"
        f"instruction={ins}\n"
        f"item_json:\n{serialized}"
    )

    result = await async_generate_json(
        user_prompt,
        temperature=0.0,
        timeout=20.0,
        task="small_edit",
        system_prompt=system_prompt,
        required_keys=["edited_item"],
    )

    usage = result.pop("_usage", {}) if isinstance(result, dict) else {}
    raw_edited = result.get("edited_item")
    if not isinstance(raw_edited, dict):
        raise ValueError("Wiser AI did not return a valid edited entry.")

    edited_item = sanitize_edited_object(item, raw_edited, sec_key)
    diffs = compute_object_diffs(item, edited_item, sec_key)

    orig_text = _flatten_item_text(item)
    edit_text = _flatten_item_text(edited_item)
    guard = check_inline_hallucinations(orig_text, ins, edit_text)

    # Check dropped protected facts across the whole object
    orig_facts = extract_protected_facts(orig_text)
    edit_lower = edit_text.lower()
    edit_compact = re.sub(r"[\s\-]+", "", edit_lower)
    dropped_facts = [
        f for f in orig_facts
        if f.lower() not in edit_lower and re.sub(r"[\s\-]+", "", f.lower()) not in edit_compact
    ]

    return {
        "original_item": item,
        "edited_item": edited_item,
        "field_diffs": diffs["field_diffs"],
        "bullet_diffs": diffs["bullet_diffs"],
        "note": str(result.get("note") or "Updated entry per instruction").strip()[:140],
        "hallucination_warning": guard["hallucination_warning"],
        "flagged_additions": guard["flagged_additions"],
        "dropped_facts": dropped_facts[:8],
        "_usage": usage,
    }
