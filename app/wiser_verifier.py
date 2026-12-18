"""Stage 2: Deterministic Lossless Verifier & No-Op Materiality Gate.

Runs identically on outputs from ANY underlying AI engine so Wiser AI remains
trustworthy, lossless, non-churning, and structurally intelligent:
1. Guarantees Stage 0 structural fixes (reverse chronology, typo cleanup,
   outdated declaration/personal-details flags, stale dates) are surfaced cleanly
   even if the LLM forgets them.
2. Checks lossless fact preservation on bullet_consolidate / bullet_polish /
   section_modernize proposals (retained_facts vs dropped_facts).
3. Suppresses cosmetic / bold-only / synonym-churn edits via materiality gate.
4. Flags any newly fabricated numbers/metrics/claims for user confirmation.
5. Projects valid bullet_polish proposals into backward-compatible
   section_enhancements for inline editor chips.
"""
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .ats_scorer import STRONG_ACTION_VERBS
from .resume_diagnostics import extract_protected_facts
from .wiser_contracts import ActionProposal, WiserDiagnosis


_TAG_RE = re.compile(r"<[^>]+>")
_METRIC_RE = re.compile(r"(?<!\w)(?:[$₹]?\d+(?:\.\d+)?%?|\d+[kKmMbB]\+?)(?!\w)")
_WORD_RE = re.compile(r"\b[a-zA-Z0-9]+\b")


def _strip_tags(val: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", str(val or ""))).strip()


def _normalize_fact_match(fact: str, haystack_lower: str) -> bool:
    """Fuzzy-safe check ensuring protected facts remain present after rewrites/merges."""
    f_low = fact.strip().lower()
    if not f_low:
        return True
    if f_low in haystack_lower:
        return True
    # Normalize spaces/hyphens (e.g., "ER 1" <-> "ER-1" <-> "ER1", "GSTR2" <-> "GSTR-2")
    f_compact = re.sub(r"[\s\-]+", "", f_low)
    h_compact = re.sub(r"[\s\-]+", "", haystack_lower)
    if len(f_compact) >= 3 and f_compact in h_compact:
        return True
    # Handle plural/gerund stem overlap for operational phrases (e.g., "Bank Reconciliation" <-> "reconciled bank")
    tokens = [t for t in re.findall(r"[a-z0-9]+", f_low) if len(t) >= 4]
    if tokens:
        matched = sum(1 for t in tokens if t[:5] in haystack_lower)
        if matched == len(tokens):
            return True
    return False


def _is_cosmetic_or_noop(before_texts: List[str], after_texts: List[str], action_type: str) -> bool:
    """Returns True if a rewrite offers no material clarity/structure/verb improvement."""
    if action_type in ("entry_reorder", "entry_move", "section_remove_flagged", "header_modernize", "clarification_request", "typo_cleanup"):
        return False
    if not before_texts or not after_texts:
        return False
    # Structural merges (N -> M where M < N) are inherently material
    if action_type == "bullet_consolidate" and len(before_texts) > len(after_texts):
        return False

    b_clean = " ".join(_strip_tags(x) for x in before_texts).lower()
    a_clean = " ".join(_strip_tags(x) for x in after_texts).lower()
    b_words = _WORD_RE.findall(b_clean)
    a_words = _WORD_RE.findall(a_clean)
    if not b_words or not a_words:
        return True
    if b_words == a_words:
        return True

    # Near-identical lateral synonym churn check (only for 1-to-1 wording tweaks)
    if len(before_texts) == 1 and len(after_texts) == 1:
        b_set = set(w for w in b_words if len(w) >= 3)
        a_set = set(w for w in a_words if len(w) >= 3)
        union = len(b_set | a_set)
        jaccard = len(b_set & a_set) / union if union else 1.0
        b_verb = b_words[0] in STRONG_ACTION_VERBS
        a_verb = a_words[0] in STRONG_ACTION_VERBS
        # If >= 88% identical tokens and no action-verb upgrade and similar length, suppress churn
        if jaccard >= 0.88 and not (a_verb and not b_verb) and abs(len(a_words) - len(b_words)) <= 2:
            return True
    return False


def _find_section_by_id(sections: List[Dict[str, Any]], section_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not section_id:
        return None
    for sec in sections:
        if isinstance(sec, dict) and str(sec.get("id") or "") == str(section_id):
            return sec
    return None


def _build_deterministic_proposals(
    resume: Dict[str, Any],
    diagnostics: Dict[str, Any],
    existing_proposals: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Guarantees critical structural outlier fixes are always surfaced cooperatively,
    even if a fallback/smaller engine omits them.
    """
    synthesized: List[Dict[str, Any]] = []
    existing_types_by_sec = {
        (p.get("action_type"), str(p.get("section_id") or ""))
        for p in existing_proposals
        if isinstance(p, dict)
    }

    sections = resume.get("sections_json") or resume.get("sections") or []
    if not isinstance(sections, list):
        sections = []

    # 1. Guaranteed Reverse-Chronology Reorder proposal
    for ch in diagnostics.get("chronology_suggestions") or []:
        sec_id = str(ch.get("section_id") or "")
        if ("entry_reorder", sec_id) in existing_types_by_sec:
            continue
        sec_obj = _find_section_by_id(sections, sec_id)
        if not sec_obj:
            continue
        item_ids = [str(it.get("id") or "") for it in (sec_obj.get("items") or []) if isinstance(it, dict)]
        ordered = [str(x) for x in ch.get("ordered_item_ids") or [] if str(x) in item_ids]
        if len(ordered) == len(item_ids) and ordered != item_ids:
            synthesized.append({
                "id": f"prop-reorder-{sec_id}",
                "action_type": "entry_reorder",
                "title": f"Sort {ch.get('section_title') or 'Section'} reverse-chronologically",
                "risk_level": "low",
                "auto_apply_safe": True,
                "user_confirmation_required": False,
                "section_id": sec_id,
                "section_title": ch.get("section_title"),
                "source_item_ids": ordered,
                "ordered_item_ids": ordered,
                "before_preview": ch.get("current_order_labels") or [],
                "after_preview": ch.get("recommended_order_labels") or [],
                "rationale": "Recruiters and ATS parsers expect your most recent experience first to evaluate current seniority.",
                "relevance_to_role": "Improves scan speed and structural parseability without altering any text.",
                "evidence_source": "current_resume",
                "verification_status": "supported",
                "change_type": "structure",
            })

    # 2. Guaranteed Typo Cleanup batch proposal (safe, deterministic)
    typo_hits = diagnostics.get("typo_hits") or []
    if typo_hits and not any(p.get("action_type") == "typo_cleanup" for p in existing_proposals):
        replacements = []
        before_prev = []
        after_prev = []
        seen_pairs: Set[Tuple[str, str]] = set()
        for t in typo_hits:
            wrong = str(t.get("wrong") or "").strip()
            right = str(t.get("right") or "").strip()
            if not wrong or not right or wrong.lower() == right.lower():
                continue
            key = (wrong.lower(), right.lower())
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            replacements.append({
                "wrong": wrong,
                "right": right,
                "section_id": str(t.get("section_id") or ""),
            })
            before_prev.append(wrong)
            after_prev.append(right)
        if replacements:
            synthesized.append({
                "id": "prop-typo-cleanup",
                "action_type": "typo_cleanup",
                "title": f"Fix {len(replacements)} spelling & formatting typo(s)",
                "risk_level": "low",
                "auto_apply_safe": True,
                "user_confirmation_required": False,
                "replacements": replacements,
                "before_preview": before_prev[:8],
                "after_preview": after_prev[:8],
                "rationale": "Corrects clear spelling/label errors without changing facts or meaning.",
                "relevance_to_role": "Eliminates distracting typos that lower recruiter confidence.",
                "evidence_source": "current_resume",
                "verification_status": "supported",
                "change_type": "typo_fix",
            })

    # 3. Guaranteed Outdated / Non-ATS section removal flags (confirmation required!)
    flagged_codes = {
        "OUTDATED_DECLARATION_BLOCK": "Remove outdated Declaration / Affirmation block",
        "SENSITIVE_PERSONAL_DETAILS": "Remove sensitive Personal Details section",
        "STALE_DATE_PLACEHOLDER": "Clean up stale date placeholder",
    }
    for flag in diagnostics.get("outlier_flags") or []:
        code = flag.get("code")
        sec_id = str(flag.get("section_id") or "")
        if code not in flagged_codes or not sec_id:
            continue
        if ("section_remove_flagged", sec_id) in existing_types_by_sec:
            continue
        existing_types_by_sec.add(("section_remove_flagged", sec_id))
        synthesized.append({
            "id": f"prop-remove-{sec_id}-{code.lower()[:8]}",
            "action_type": "section_remove_flagged",
            "title": flagged_codes[code],
            "risk_level": "medium",
            "auto_apply_safe": False,
            "user_confirmation_required": True,
            "section_id": sec_id,
            "section_title": flag.get("section_title"),
            "before_preview": flag.get("evidence") or [flag.get("section_title") or "Flagged section"],
            "after_preview": ["Optional: Hide or remove section (modern ATS standard)"],
            "rationale": flag.get("message") or "",
            "relevance_to_role": "Modern hiring standards omit declaration signatures, stale date blanks, and sensitive personal attributes.",
            "evidence_source": "current_resume",
            "verification_status": "needs_confirmation",
            "change_type": "modernization",
        })

    return synthesized


def verify_and_normalize_analysis(
    raw_data: Dict[str, Any],
    resume: Dict[str, Any],
    diagnostics: Dict[str, Any],
    source_corpus: str,
    job_description: Optional[str] = None,
    applied_bullet_ids: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Validates, normalizes, and verifies both typed `action_proposals` and
    backward-compatible `section_enhancements` against source facts.
    """
    if not isinstance(raw_data, dict):
        raw_data = {}

    sections = resume.get("sections_json") or resume.get("sections") or []
    if not isinstance(sections, list):
        sections = []

    source_lower = source_corpus.lower()
    source_numbers = set(_METRIC_RE.findall(source_corpus))
    applied_set = {str(k) for k in (applied_bullet_ids or [])}
    strong_sec_set = set(str(x) for x in (diagnostics.get("strong_section_ids") or []))

    raw_proposals = raw_data.get("action_proposals")
    if not isinstance(raw_proposals, list):
        raw_proposals = []

    # Merge deterministic structural proposals so weaker engines never miss obvious outliers
    det_proposals = _build_deterministic_proposals(resume, diagnostics, raw_proposals)
    combined_raw = det_proposals + raw_proposals

    verified_proposals: List[Dict[str, Any]] = []
    suppressed_count = 0
    seen_ids: Set[str] = set()

    for idx, raw_p in enumerate(combined_raw):
        if not isinstance(raw_p, dict):
            continue
        p = dict(raw_p)
        p_id = str(p.get("id") or f"prop-{idx + 1}")
        if p_id in seen_ids:
            p_id = f"{p_id}-{idx}"
        seen_ids.add(p_id)
        p["id"] = p_id

        action_type = str(p.get("action_type") or "bullet_polish").strip().lower()
        valid_types = {
            "bullet_polish", "bullet_consolidate", "entry_reorder", "entry_move",
            "section_modernize", "section_remove_flagged", "typo_cleanup",
            "clarification_request", "header_modernize",
        }
        if action_type not in valid_types:
            action_type = "bullet_polish"
        p["action_type"] = action_type

        before_prev = p.get("before_preview") or []
        after_prev = p.get("after_preview") or []
        if isinstance(before_prev, str):
            before_prev = [before_prev] if before_prev.strip() else []
        if isinstance(after_prev, str):
            after_prev = [after_prev] if after_prev.strip() else []
        p["before_preview"] = [_strip_tags(x) for x in before_prev if str(x).strip()]
        p["after_preview"] = [_strip_tags(x) for x in after_prev if str(x).strip()]

        # Validate entry_reorder preserves all items with zero loss/duplication
        if action_type == "entry_reorder":
            sec_obj = _find_section_by_id(sections, p.get("section_id"))
            if not sec_obj:
                suppressed_count += 1
                continue
            actual_ids = [str(it.get("id") or "") for it in (sec_obj.get("items") or []) if isinstance(it, dict)]
            proposed_order = [str(x) for x in (p.get("ordered_item_ids") or [])]
            if sorted(actual_ids) != sorted(proposed_order) or actual_ids == proposed_order:
                suppressed_count += 1
                continue

        # Suppress cosmetic / no-op / lateral churn
        if _is_cosmetic_or_noop(p["before_preview"], p["after_preview"], action_type):
            suppressed_count += 1
            continue

        # Skip proposals targeting already-enhanced bullets (for 1-to-1 polish only)
        if action_type == "bullet_polish" and p.get("source_item_ids") and p.get("source_point_indices"):
            sid0 = str(p["source_item_ids"][0])
            pidx0 = p["source_point_indices"][0]
            if f"{sid0}:{pidx0}" in applied_set or sid0 in applied_set:
                suppressed_count += 1
                continue

        # Lossless fact-preservation check for merges/polishes/modernizations
        retained: List[str] = list(p.get("retained_facts") or [])
        dropped: List[str] = list(p.get("dropped_facts") or [])
        if action_type in ("bullet_consolidate", "bullet_polish", "section_modernize") and p["before_preview"] and p["after_preview"]:
            before_blob = " ".join(p["before_preview"])
            after_blob = " ".join(p["after_preview"])
            expected_facts = extract_protected_facts(before_blob)
            retained = []
            dropped = []
            for fact in expected_facts:
                if _normalize_fact_match(fact, after_blob.lower()):
                    retained.append(fact)
                else:
                    dropped.append(fact)

        p["retained_facts"] = retained
        p["dropped_facts"] = dropped

        # Hallucination / new-metric guard
        after_blob_full = " ".join(p["after_preview"])
        before_blob_full = " ".join(p["before_preview"])
        new_metrics = (
            set(_METRIC_RE.findall(after_blob_full))
            - set(_METRIC_RE.findall(before_blob_full))
            - source_numbers
        )
        substantive_new_metrics = [m for m in new_metrics if not (len(m) == 1 and m.isdigit())]

        missing_info = p.get("missing_information") or []
        if not isinstance(missing_info, list):
            missing_info = []

        if substantive_new_metrics:
            p["risk_level"] = "high"
            p["auto_apply_safe"] = False
            p["user_confirmation_required"] = True
            p["needs_review"] = True
            p["verification_status"] = "needs_confirmation"
            p["review_reason"] = f"Introduces unverified figure(s): {', '.join(substantive_new_metrics)}"
            for m in substantive_new_metrics:
                q = f"Confirm whether '{m}' is accurate or provide your real figure."
                if q not in missing_info:
                    missing_info.append(q)
        elif dropped and action_type == "bullet_consolidate":
            # Never auto-apply a merge that silently drops facts!
            p["risk_level"] = "medium"
            p["auto_apply_safe"] = False
            p["user_confirmation_required"] = True
            p["needs_review"] = True
            p["verification_status"] = "needs_confirmation"
            p["review_reason"] = f"Check retained details — these source items were omitted: {', '.join(dropped[:5])}"
        elif action_type in ("section_remove_flagged", "entry_move", "section_modernize", "clarification_request"):
            p["auto_apply_safe"] = False
            p["user_confirmation_required"] = True
            if p.get("risk_level") not in ("low", "medium", "high"):
                p["risk_level"] = "medium"
        else:
            p.setdefault("risk_level", "low")
            if p["risk_level"] == "low" and not dropped:
                p["auto_apply_safe"] = True
                p["user_confirmation_required"] = False
            else:
                p["auto_apply_safe"] = False
                p["user_confirmation_required"] = True

        p["missing_information"] = missing_info

        # Clean up defaults via Pydantic contract
        try:
            validated = ActionProposal(**p).model_dump()
            verified_proposals.append(validated)
        except Exception:
            continue

    # Ensure backward-compatible section_enhancements also contain verified bullet_polish
    enhancements = raw_data.get("section_enhancements")
    if not isinstance(enhancements, list):
        enhancements = []

    seen_sug_targets: Set[str] = set()
    for sec in enhancements:
        if not isinstance(sec, dict):
            continue
        sec_id = str(sec.get("section_id") or "")
        sugs = sec.get("suggestions") or []
        if not isinstance(sugs, list):
            sec["suggestions"] = []
            continue
        clean_sugs = []
        for raw_sug in sugs:
            if not isinstance(raw_sug, dict):
                continue
            orig = str(raw_sug.get("original_text") or "").replace("[ALREADY_ENHANCED]", "").strip()
            raw_enh = str(raw_sug.get("enhanced_html") or "").replace("[ALREADY_ENHANCED]", "").strip()
            if not orig or not raw_enh:
                continue
            if _is_cosmetic_or_noop([orig], [raw_enh], "bullet_polish"):
                suppressed_count += 1
                continue
            # Ensure target still exists in resume
            orig_clean = _strip_tags(orig).lower()
            if len(orig_clean) >= 15 and orig_clean not in source_lower:
                toks = set(re.findall(r"\b\w{3,}\b", orig_clean))
                if toks and sum(1 for t in toks if t in source_lower) / len(toks) < 0.40:
                    continue
            item_id = raw_sug.get("item_id") or raw_sug.get("target_item_id")
            pt_idx = raw_sug.get("point_index")
            tkey = f"{item_id}:{pt_idx}" if item_id is not None and pt_idx is not None else f"text:{orig_clean[:60]}"
            if tkey in applied_set or (item_id and str(item_id) in applied_set) or tkey in seen_sug_targets:
                continue
            seen_sug_targets.add(tkey)
            raw_sug["original_text"] = orig
            raw_sug["enhanced_html"] = raw_enh if raw_enh.startswith("<li") else f"<li>{_strip_tags(raw_enh)}</li>"
            # Flag new numbers
            new_nums = (set(_METRIC_RE.findall(_strip_tags(raw_enh))) - set(_METRIC_RE.findall(orig))) - source_numbers
            sub_nums = [m for m in new_nums if not (len(m) == 1 and m.isdigit())]
            if sub_nums:
                raw_sug["factual_risk"] = "high"
                raw_sug["verification_status"] = "needs_confirmation"
                raw_sug["user_confirmation_required"] = True
                mi = list(raw_sug.get("missing_information") or [])
                for m in sub_nums:
                    q = f"Confirm whether you achieved '{m}' or provide your actual figure."
                    if q not in mi:
                        mi.append(q)
                raw_sug["missing_information"] = mi
            else:
                raw_sug.setdefault("factual_risk", "low")
                raw_sug.setdefault("verification_status", "supported")
                raw_sug.setdefault("user_confirmation_required", False)
            clean_sugs.append(raw_sug)
        sec["suggestions"] = clean_sugs

        # Also mirror into action_proposals if not already represented
        for cs in clean_sugs:
            item_id = cs.get("item_id") or cs.get("target_item_id")
            pt_idx = cs.get("point_index")
            already_present = any(
                vp["action_type"] == "bullet_polish"
                and vp.get("section_id") == sec_id
                and item_id is not None
                and str(item_id) in vp.get("source_item_ids", [])
                and pt_idx is not None
                and pt_idx in vp.get("source_point_indices", [])
                for vp in verified_proposals
            )
            if not already_present:
                orig_t = _strip_tags(cs.get("original_text") or "")
                enh_t = _strip_tags(cs.get("enhanced_html") or "")
                if orig_t and enh_t:
                    verified_proposals.append(ActionProposal(
                        id=str(cs.get("id") or f"prop-pol-{len(verified_proposals) + 1}"),
                        action_type="bullet_polish",
                        title=f"Polish bullet in {sec.get('section_title') or 'section'}",
                        risk_level=cs.get("factual_risk") if cs.get("factual_risk") in ("low", "medium", "high") else "low",
                        auto_apply_safe=(cs.get("factual_risk", "low") == "low"),
                        user_confirmation_required=bool(cs.get("user_confirmation_required", False)),
                        section_id=sec_id,
                        section_title=sec.get("section_title"),
                        source_item_ids=[str(item_id)] if item_id else [],
                        source_point_indices=[int(pt_idx)] if isinstance(pt_idx, int) else [],
                        before_preview=[orig_t],
                        after_preview=[enh_t],
                        retained_facts=[f for f in extract_protected_facts(orig_t) if _normalize_fact_match(f, enh_t.lower())],
                        dropped_facts=[f for f in extract_protected_facts(orig_t) if not _normalize_fact_match(f, enh_t.lower())],
                        missing_information=list(cs.get("missing_information") or []),
                        rationale=str(cs.get("reasoning") or ""),
                        relevance_to_role=str(cs.get("relevance_to_role") or cs.get("reasoning") or ""),
                        evidence_source=str(cs.get("evidence_source") or "current_resume"),
                        verification_status=str(cs.get("verification_status") or "supported"),
                        change_type=str(cs.get("change_type") or "wording"),
                    ).model_dump())

    # Build final diagnosis (explicitly supporting Optimal / Zero Changes Needed!)
    raw_diag = raw_data.get("diagnosis") if isinstance(raw_data.get("diagnosis"), dict) else {}
    outlier_flags = diagnostics.get("outlier_flags") or []
    has_restructure = any(p["action_type"] in ("entry_reorder", "entry_move", "bullet_consolidate", "section_remove_flagged", "section_modernize") for p in verified_proposals)
    if not verified_proposals and not outlier_flags:
        final_mode = "optimal"
        no_change_reason = raw_diag.get("no_change_reason") or "All sections are well-structured, reverse-chronological, and clearly written. No unnecessary rewrites recommended."
    elif has_restructure or diagnostics.get("recommended_mode") == "restructure_recommended":
        final_mode = "restructure_recommended"
        no_change_reason = None
    elif verified_proposals:
        final_mode = "targeted_polish"
        no_change_reason = None
    else:
        final_mode = "optimal"
        no_change_reason = "No material bullet or structural changes needed on this run."

    diagnosis = WiserDiagnosis(
        mode=final_mode,
        summary=str(raw_diag.get("summary") or (
            "Your resume already meets industry standards — no changes needed."
            if final_mode == "optimal"
            else f"Detected {len(outlier_flags)} structural signal(s) and prepared {len(verified_proposals)} targeted cooperative proposal(s)."
        )),
        strengths=list(raw_diag.get("strengths") or []),
        outlier_summary=[f["message"] for f in outlier_flags[:5]],
        no_change_reason=no_change_reason,
        strong_section_ids=sorted(strong_sec_set),
    ).model_dump()

    raw_data["diagnosis"] = diagnosis
    raw_data["outlier_flags"] = outlier_flags
    raw_data["action_proposals"] = verified_proposals
    raw_data["section_enhancements"] = enhancements
    raw_data["_verifier_stats"] = {
        "proposals_before_filter": len(combined_raw),
        "proposals_suppressed": suppressed_count,
        "outliers_detected": len(outlier_flags),
    }

    return raw_data
