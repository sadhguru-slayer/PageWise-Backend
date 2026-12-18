import json
import re
from collections import OrderedDict
from typing import Any, Dict, List, Optional

from .ats_scorer import compute_legit_ats_evaluation
from .resume_diagnostics import compute_resume_fingerprint, detect_outliers
from .schema_context import build_live_schema_context
from .wiser_runtime import (
    async_generate_json,
    compact_previous_resumes,
    compact_resume,
    extract_plain_text,
    generate_json,
    load_prompt,
)
from .wiser_verifier import verify_and_normalize_analysis


# Bounded in-memory LRU cache keyed by deterministic resume+JD+template fingerprint.
# Keeps Oracle Free Tier RAM tiny while preventing redundant re-runs & churn.
_MAX_CACHE_ENTRIES = 64
_ANALYSIS_CACHE: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()


def _cache_get(fingerprint: str) -> Optional[Dict[str, Any]]:
    cached = _ANALYSIS_CACHE.get(fingerprint)
    if cached is not None:
        _ANALYSIS_CACHE.move_to_end(fingerprint)
        copied = json.loads(json.dumps(cached))
        meta = copied.setdefault("meta", {})
        meta["cache_hit"] = True
        return copied
    return None


def _cache_set(fingerprint: str, result: Dict[str, Any]) -> None:
    if not fingerprint or not isinstance(result, dict):
        return
    try:
        snapshot = json.loads(json.dumps({k: v for k, v in result.items() if k not in ("_usage",)}))
    except Exception:
        return
    _ANALYSIS_CACHE[fingerprint] = snapshot
    _ANALYSIS_CACHE.move_to_end(fingerprint)
    while len(_ANALYSIS_CACHE) > _MAX_CACHE_ENTRIES:
        _ANALYSIS_CACHE.popitem(last=False)


def _extract_text_corpus(current_resume: Any) -> str:
    """Extract plain text of entire current resume for factual verification."""
    if not current_resume:
        return ""
    if isinstance(current_resume, str):
        return extract_plain_text(current_resume)

    texts = []
    if isinstance(current_resume, dict):
        header = current_resume.get("header_json") or current_resume.get("header") or {}
        sections = current_resume.get("sections_json") or current_resume.get("sections") or []
    else:
        header = getattr(current_resume, "header_json", None) or getattr(current_resume, "header", None) or {}
        sections = getattr(current_resume, "sections_json", None) or getattr(current_resume, "sections", None) or []

    if isinstance(header, str):
        try:
            header = json.loads(header)
        except Exception:
            header = {}
    if isinstance(header, dict):
        for v in header.values():
            if isinstance(v, str):
                texts.append(v)

    if isinstance(sections, str):
        try:
            sections = json.loads(sections)
        except Exception:
            sections = []
    if isinstance(sections, list):
        for sec in sections:
            if isinstance(sec, dict):
                raw = sec.get("content") or sec.get("contentHtml") or ""
                if raw:
                    texts.append(extract_plain_text(raw))
                items = sec.get("items") or []
                if isinstance(items, list):
                    for it in items:
                        if isinstance(it, dict):
                            for key in [
                                "title", "company", "role", "project_title", "institution",
                                "degree", "summary", "name", "issuer", "category", "location",
                                "start_date", "end_date", "date", "gpa",
                            ]:
                                val = it.get(key)
                                if isinstance(val, str) and val.strip():
                                    texts.append(val.strip())
                            for p in it.get("points") or []:
                                if isinstance(p, str) and p.strip():
                                    texts.append(p.strip())
                            for s in it.get("skills") or []:
                                if isinstance(s, str) and s.strip():
                                    texts.append(s.strip())
                            for t in it.get("tech_stack") or []:
                                if isinstance(t, str) and t.strip():
                                    texts.append(t.strip())
            elif hasattr(sec, "content"):
                texts.append(extract_plain_text(getattr(sec, "content", "")))
    return " ".join(texts)


def _summarize_diagnostics_for_prompt(diagnostics: Dict[str, Any]) -> Dict[str, Any]:
    """Compact Stage 0 summary sent to the AI engine (omits verbose full fact manifest)."""
    return {
        "recommended_mode": diagnostics.get("recommended_mode"),
        "strong_section_ids": diagnostics.get("strong_section_ids") or [],
        "outlier_flags": [
            {
                "code": f.get("code"),
                "severity": f.get("severity"),
                "section_id": f.get("section_id"),
                "section_title": f.get("section_title"),
                "item_ids": f.get("item_ids") or [],
                "message": f.get("message"),
                "evidence": (f.get("evidence") or [])[:4],
            }
            for f in (diagnostics.get("outlier_flags") or [])[:16]
        ],
        "chronology_suggestions": diagnostics.get("chronology_suggestions") or [],
        "typo_count": len(diagnostics.get("typo_hits") or []),
    }


def _bold_rule(allow_bold_text: bool) -> str:
    if allow_bold_text:
        return "Use bold <strong> tags sparingly for keywords and metrics in enhanced_html. NEVER suggest a bullet change whose only modification is wrapping existing terms in bold tags."
    return "STRICT BAN ON BOLD TAGS: DO NOT include any <strong> or <b> tags in enhanced_html. Bullets must be clean plain text inside <li>...</li>."


def _build_jd_prompt(
    job_description: str,
    current_resume: Dict[str, Any],
    diagnostics: Dict[str, Any],
    schema_context_text: str,
    previous_resumes: Optional[List[Dict[str, Any]]] = None,
    allow_bold_text: bool = True,
    applied_bullet_ids: Optional[Any] = None,
) -> str:
    compact = compact_resume(current_resume, applied_bullet_ids=applied_bullet_ids)
    previous_resumes_block = compact_previous_resumes(previous_resumes, limit=2)
    prompt_template = load_prompt("jd_analyzer.prompt")

    jd_text = (job_description or "").strip()
    if len(jd_text) > 12000:
        jd_text = jd_text[:12000] + "\n[truncated]"

    return (
        prompt_template
        .replace("{{TEMPLATE_SCHEMA_CONTEXT}}", schema_context_text)
        .replace("{{DIAGNOSTICS_JSON}}", json.dumps(_summarize_diagnostics_for_prompt(diagnostics)))
        .replace("{{JOB_DESCRIPTION}}", jd_text)
        .replace("{{HEADER_JSON}}", json.dumps(compact.get("header_json") or {}))
        .replace("{{SECTIONS_JSON}}", json.dumps(compact.get("sections_json") or []))
        .replace("{{PREVIOUS_RESUMES_BLOCK}}", previous_resumes_block)
        .replace("{{BOLD_RULE}}", _bold_rule(allow_bold_text))
    )


def _build_ats_prompt(
    current_resume: Dict[str, Any],
    diagnostics: Dict[str, Any],
    schema_context_text: str,
    allow_bold_text: bool = True,
    applied_bullet_ids: Optional[Any] = None,
) -> str:
    compact = compact_resume(current_resume, applied_bullet_ids=applied_bullet_ids)
    prompt_template = load_prompt("wiser_ats.prompt")

    return (
        prompt_template
        .replace("{{TEMPLATE_SCHEMA_CONTEXT}}", schema_context_text)
        .replace("{{DIAGNOSTICS_JSON}}", json.dumps(_summarize_diagnostics_for_prompt(diagnostics)))
        .replace("{{HEADER_JSON}}", json.dumps(compact.get("header_json") or {}))
        .replace("{{SECTIONS_JSON}}", json.dumps(compact.get("sections_json") or []))
        .replace("{{BOLD_RULE}}", _bold_rule(allow_bold_text))
    )


def _verify_and_sanitize_analysis(
    data: Dict[str, Any],
    current_resume: Any,
    job_description: Optional[str] = None,
    applied_bullet_ids: Optional[Any] = None,
    diagnostics: Optional[Dict[str, Any]] = None,
    schema_meta: Optional[Dict[str, Any]] = None,
    fingerprint: str = "",
) -> Dict[str, Any]:
    """Full Stage 2 verification + deterministic ATS scoring."""
    resume_dict = current_resume if isinstance(current_resume, dict) else {}
    diag = diagnostics if diagnostics is not None else detect_outliers(resume_dict)
    source_corpus = _extract_text_corpus(resume_dict)

    verified = verify_and_normalize_analysis(
        raw_data=data,
        resume=resume_dict,
        diagnostics=diag,
        source_corpus=source_corpus,
        job_description=job_description,
        applied_bullet_ids=applied_bullet_ids,
    )

    legit_ats = compute_legit_ats_evaluation(
        current_resume=resume_dict,
        ai_data=verified,
        job_description=job_description,
        outlier_flags=diag.get("outlier_flags") or [],
    )
    verified["ats_check"] = legit_ats

    stats = verified.pop("_verifier_stats", {})
    verified["meta"] = {
        "fingerprint": fingerprint,
        "cache_hit": False,
        "template_key": (schema_meta or {}).get("template_key"),
        "layout_style": (schema_meta or {}).get("layout_style"),
        "domain_key": (schema_meta or {}).get("domain_key"),
        "schema_sections_count": (schema_meta or {}).get("schema_sections_count", 0),
        "outliers_detected": stats.get("outliers_detected", len(diag.get("outlier_flags") or [])),
        "proposals_before_filter": stats.get("proposals_before_filter", 0),
        "proposals_suppressed": stats.get("proposals_suppressed", 0),
    }
    verified["_ai_model"] = "Wiser AI"
    return verified


async def async_analyze_jd_and_ats(
    job_description: str,
    current_resume: Dict[str, Any],
    previous_resumes: Optional[List[Dict[str, Any]]] = None,
    allow_bold_text: bool = True,
    applied_bullet_ids: Optional[Any] = None,
    db: Optional[Any] = None,
    template_key: Optional[str] = None,
    force_refresh: bool = False,
    client_signature: Optional[str] = None,
) -> Dict[str, Any]:
    """3-stage cooperative JD alignment + outlier diagnostics + lossless verification."""
    eff_template_key = template_key or (current_resume.get("settings_json") or {}).get("templateKey")
    fingerprint = compute_resume_fingerprint(
        current_resume, job_description=job_description, template_key=eff_template_key, applied_bullet_ids=applied_bullet_ids, mode="jd"
    )
    if not force_refresh:
        cached = _cache_get(fingerprint)
        if cached:
            if client_signature:
                cached.setdefault("meta", {})["client_signature"] = client_signature
            print(f"[Wiser JD-ATS Help] Returning deterministic cache hit ({fingerprint}).")
            return cached

    schema_ctx, req_fields, schema_meta = build_live_schema_context(
        current_resume, db=db, template_key=eff_template_key, job_description=job_description
    )
    diagnostics = detect_outliers(current_resume, required_section_fields=req_fields)
    system_prompt = load_prompt("wiser_policy.prompt")
    prompt = _build_jd_prompt(
        job_description,
        current_resume,
        diagnostics=diagnostics,
        schema_context_text=schema_ctx,
        previous_resumes=previous_resumes,
        allow_bold_text=allow_bold_text,
        applied_bullet_ids=applied_bullet_ids,
    )

    print("[Wiser JD-ATS Help] Executing cooperative Wiser AI pipeline...")
    data = await async_generate_json(
        prompt,
        temperature=0.0,
        task="jd",
        system_prompt=system_prompt,
        required_keys=["ats_check"],
    )
    result = _verify_and_sanitize_analysis(
        data,
        current_resume,
        job_description,
        applied_bullet_ids=applied_bullet_ids,
        diagnostics=diagnostics,
        schema_meta=schema_meta,
        fingerprint=fingerprint,
    )
    if client_signature:
        result.setdefault("meta", {})["client_signature"] = client_signature
    _cache_set(fingerprint, result)
    return result


def analyze_jd_and_ats(
    job_description: str,
    current_resume: Dict[str, Any],
    previous_resumes: Optional[List[Dict[str, Any]]] = None,
    allow_bold_text: bool = True,
    applied_bullet_ids: Optional[Any] = None,
    db: Optional[Any] = None,
    template_key: Optional[str] = None,
) -> Dict[str, Any]:
    schema_ctx, req_fields, schema_meta = build_live_schema_context(
        current_resume, db=db, template_key=template_key, job_description=job_description
    )
    diagnostics = detect_outliers(current_resume, required_section_fields=req_fields)
    system_prompt = load_prompt("wiser_policy.prompt")
    prompt = _build_jd_prompt(
        job_description, current_resume, diagnostics, schema_ctx, previous_resumes, allow_bold_text, applied_bullet_ids
    )
    data = generate_json(prompt, temperature=0.0, task="jd", system_prompt=system_prompt, required_keys=["ats_check"])
    return _verify_and_sanitize_analysis(
        data, current_resume, job_description, applied_bullet_ids, diagnostics, schema_meta
    )


async def async_analyze_standalone_ats(
    current_resume: Dict[str, Any],
    allow_bold_text: bool = True,
    applied_bullet_ids: Optional[Any] = None,
    db: Optional[Any] = None,
    template_key: Optional[str] = None,
    force_refresh: bool = False,
    client_signature: Optional[str] = None,
) -> Dict[str, Any]:
    """3-stage cooperative standalone quality & outlier audit."""
    eff_template_key = template_key or (current_resume.get("settings_json") or {}).get("templateKey")
    fingerprint = compute_resume_fingerprint(
        current_resume, job_description=None, template_key=eff_template_key, applied_bullet_ids=applied_bullet_ids, mode="ats"
    )
    if not force_refresh:
        cached = _cache_get(fingerprint)
        if cached:
            if client_signature:
                cached.setdefault("meta", {})["client_signature"] = client_signature
            print(f"[Wiser Standalone ATS] Returning deterministic cache hit ({fingerprint}).")
            return cached

    schema_ctx, req_fields, schema_meta = build_live_schema_context(
        current_resume, db=db, template_key=eff_template_key
    )
    diagnostics = detect_outliers(current_resume, required_section_fields=req_fields)
    system_prompt = load_prompt("wiser_policy.prompt")
    prompt = _build_ats_prompt(
        current_resume,
        diagnostics=diagnostics,
        schema_context_text=schema_ctx,
        allow_bold_text=allow_bold_text,
        applied_bullet_ids=applied_bullet_ids,
    )

    print("[Wiser Standalone ATS] Executing cooperative Wiser AI pipeline...")
    data = await async_generate_json(
        prompt,
        temperature=0.0,
        task="jd",
        system_prompt=system_prompt,
        required_keys=["ats_check"],
    )
    result = _verify_and_sanitize_analysis(
        data,
        current_resume,
        applied_bullet_ids=applied_bullet_ids,
        diagnostics=diagnostics,
        schema_meta=schema_meta,
        fingerprint=fingerprint,
    )
    if client_signature:
        result.setdefault("meta", {})["client_signature"] = client_signature
    _cache_set(fingerprint, result)
    return result


def analyze_standalone_ats(
    current_resume: Dict[str, Any],
    allow_bold_text: bool = True,
    applied_bullet_ids: Optional[Any] = None,
    db: Optional[Any] = None,
    template_key: Optional[str] = None,
) -> Dict[str, Any]:
    schema_ctx, req_fields, schema_meta = build_live_schema_context(
        current_resume, db=db, template_key=template_key
    )
    diagnostics = detect_outliers(current_resume, required_section_fields=req_fields)
    system_prompt = load_prompt("wiser_policy.prompt")
    prompt = _build_ats_prompt(current_resume, diagnostics, schema_ctx, allow_bold_text, applied_bullet_ids)
    data = generate_json(prompt, temperature=0.0, task="jd", system_prompt=system_prompt, required_keys=["ats_check"])
    return _verify_and_sanitize_analysis(
        data, current_resume, applied_bullet_ids=applied_bullet_ids, diagnostics=diagnostics, schema_meta=schema_meta
    )


async def async_refine_proposal_with_answers(
    proposal: Dict[str, Any],
    answers: Dict[str, str],
    current_resume: Dict[str, Any],
    job_description: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Lightweight cooperative clarification pass: refines a single proposal
    using candidate-confirmed context without rewriting the entire resume.
    """
    system_prompt = load_prompt("wiser_policy.prompt")
    qa_lines = "\n".join(f"- Q: {q}\n  A: {a}" for q, a in (answers or {}).items() if str(a).strip())
    before_text = "\n".join(f"- {b}" for b in (proposal.get("before_preview") or []))
    current_after = "\n".join(f"- {a}" for a in (proposal.get("after_preview") or []))

    prompt = (
        "Refine ONLY this single resume proposal by incorporating the candidate's confirmed answers.\n"
        "Preserve every existing factual detail (tools, forms, dates, entities). NEVER invent numbers not in the answers or original text.\n"
        f"\nTarget Role / JD Context: {(job_description or 'General professional resume')[:1000]}\n"
        f"\nOriginal Points:\n{before_text}\n"
        f"\nPrevious Draft:\n{current_after}\n"
        f"\nCandidate Confirmed Answers:\n{qa_lines or 'No additional details provided.'}\n\n"
        "Return ONLY valid JSON:\n"
        '{"after_preview": ["Refined bullet 1"], "rationale": "One-sentence explanation of update", "retained_facts": []}'
    )

    refined = await async_generate_json(
        prompt,
        temperature=0.0,
        task="parse",
        system_prompt=system_prompt,
        required_keys=["after_preview"],
    )
    usage = refined.pop("_usage", {})
    refined.pop("_ai_model", None)

    updated = dict(proposal)
    after_list = refined.get("after_preview") or proposal.get("after_preview") or []
    if isinstance(after_list, str):
        after_list = [after_list]
    updated["after_preview"] = [re.sub(r"<[^>]+>", " ", str(x)).strip() for x in after_list if str(x).strip()]
    updated["rationale"] = str(refined.get("rationale") or proposal.get("rationale") or "")
    updated["missing_information"] = []
    updated["user_confirmation_required"] = False
    updated["needs_review"] = False
    updated["risk_level"] = "low"
    updated["auto_apply_safe"] = True
    updated["verification_status"] = "supported"
    updated["_usage"] = usage
    return updated
