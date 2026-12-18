"""Live Schema & Template Context Injector (replaces pgvector RAG).

Your templates and custom section schemas are compact, exact, structured records.
Injecting them directly from the database/canonical registry gives 100% deterministic
real-time architecture awareness with zero vector-DB RAM or embedding overhead.
"""
import json
from typing import Any, Dict, List, Optional, Tuple


# Canonical fallback mirroring frontend/src/lib/resume/sectionSchemas.js
CANONICAL_SECTIONS: Dict[str, Dict[str, Any]] = {
    "experience": {
        "label": "Work Experience",
        "required_fields": ["title", "company", "start_date", "points"],
        "fields": ["title", "company", "location", "start_date", "end_date", "current", "summary", "tech_stack", "points", "links"],
    },
    "education": {
        "label": "Education",
        "required_fields": ["institution", "degree"],
        "fields": ["institution", "degree", "location", "start_date", "end_date", "gpa", "points"],
    },
    "projects": {
        "label": "Projects",
        "required_fields": ["project_title", "points"],
        "fields": ["project_title", "role", "tech_stack", "summary", "points", "links"],
    },
    "skills": {
        "label": "Skills",
        "required_fields": ["category", "skills"],
        "fields": ["category", "skills"],
    },
    "certifications": {
        "label": "Certifications & Professional Qualifications",
        "required_fields": ["name"],
        "fields": ["name", "issuer", "date", "url"],
    },
    "summary": {
        "label": "Professional Summary",
        "required_fields": ["content"],
        "fields": ["content"],
    },
    "custom": {
        "label": "Custom Section",
        "required_fields": ["content"],
        "fields": ["content"],
    },
}

# Lightweight deterministic domain rules (beats pgvector at current scale)
DOMAIN_GUIDANCE: Dict[str, str] = {
    "software": "Prioritize concrete technical ownership, architecture, stack accuracy, and measurable latency/scale/reliability outcomes only if supported.",
    "finance": "Prioritize statutory compliance accuracy (GST, GSTR2, TDS, ER-1, Form 704, PF/ESIC, audits), ERP systems (Tally, SAP), reconciliation cadence, and multi-unit scope.",
    "accounting": "Prioritize statutory compliance accuracy (GST, GSTR2, TDS, ER-1, Form 704, PF/ESIC, audits), ERP systems (Tally, SAP), reconciliation cadence, and multi-unit scope.",
    "general": "Use clear reverse-chronological ordering, concise action-led bullets, modern contact header, and zero fabricated metrics.",
}


def _safe_json(val: Any, default: Any) -> Any:
    if isinstance(val, (dict, list)):
        return val
    if isinstance(val, str) and val.strip():
        try:
            return json.loads(val)
        except Exception:
            return default
    return default


def infer_domain_key(resume: Dict[str, Any], job_description: Optional[str] = None) -> str:
    corpus_parts = [job_description or ""]
    for sec in _safe_json(resume.get("sections_json") or resume.get("sections"), []):
        if isinstance(sec, dict):
            corpus_parts.append(str(sec.get("title") or ""))
            for it in sec.get("items") or []:
                if isinstance(it, dict):
                    corpus_parts.append(str(it.get("title") or it.get("role") or ""))
                    corpus_parts.extend(str(p) for p in (it.get("points") or [])[:4])
    low = " ".join(corpus_parts).lower()
    if any(k in low for k in ("tally", "gstr", "tds", "chartered accountant", "accountant", "excise", "balance sheet", "reconciliation", "sap fi", "gst")):
        return "accounting"
    if any(k in low for k in ("python", "fastapi", "react", "next.js", "kubernetes", "software engineer", "backend", "frontend", "devops", "microservices")):
        return "software"
    return "general"


def build_live_schema_context(
    resume: Dict[str, Any],
    db: Optional[Any] = None,
    template_key: Optional[str] = None,
    job_description: Optional[str] = None,
) -> Tuple[str, Dict[str, List[str]], Dict[str, Any]]:
    """
    Returns:
      (prompt_context_text, required_section_fields_map, metadata_summary)
    """
    settings = _safe_json(resume.get("settings_json") or resume.get("settings"), {})
    layout_style = str(settings.get("layoutStyle") or "single-column")
    merged_sections: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in CANONICAL_SECTIONS.items()}
    required_fields: Dict[str, List[str]] = {
        k: list(v["required_fields"]) for k, v in CANONICAL_SECTIONS.items()
    }

    active_template_meta: Dict[str, Any] = {
        "template_key": template_key or settings.get("templateKey") or "default",
        "layout_style": layout_style,
        "custom_schemas_loaded": 0,
    }

    if db is not None:
        try:
            from .models import CustomSectionSchema, ResumeTemplate

            # Load admin-defined CustomSectionSchema definitions in real time
            custom_rows = (
                db.query(CustomSectionSchema)
                .filter(CustomSectionSchema.is_active == True)
                .order_by(CustomSectionSchema.display_order.asc())
                .all()
            )
            for row in custom_rows:
                fields_raw = _safe_json(row.fields_json, [])
                field_keys = [f.get("key") for f in fields_raw if isinstance(f, dict) and f.get("key")]
                req_keys = [f.get("key") for f in fields_raw if isinstance(f, dict) and f.get("required") and f.get("key")]
                merged_sections[row.section_key] = {
                    "label": row.label,
                    "required_fields": req_keys,
                    "fields": field_keys,
                }
                if req_keys:
                    required_fields[row.section_key] = req_keys
            active_template_meta["custom_schemas_loaded"] = len(custom_rows)

            # Load active template schema if specified
            if template_key:
                tpl = (
                    db.query(ResumeTemplate)
                    .filter(
                        ResumeTemplate.template_key == template_key,
                        ResumeTemplate.is_deleted == False,
                    )
                    .first()
                )
                if tpl:
                    tpl_settings = _safe_json(tpl.settings_json, {})
                    tpl_schema = _safe_json(tpl.section_schema_json, {})
                    if tpl_settings.get("layoutStyle"):
                        layout_style = str(tpl_settings["layoutStyle"])
                        active_template_meta["layout_style"] = layout_style
                    active_template_meta["template_name"] = tpl.name
                    if isinstance(tpl_schema, dict):
                        for sk, sv in tpl_schema.items():
                            if isinstance(sv, dict) and sv.get("required_fields"):
                                required_fields[sk] = list(sv["required_fields"])
        except Exception as exc:
            print(f"[SchemaContext] Non-fatal DB read notice: {exc}")

    domain_key = infer_domain_key(resume, job_description)
    domain_note = DOMAIN_GUIDANCE[domain_key]

    lines = [
        f"Active Template Layout: {layout_style} (template: {active_template_meta.get('template_key')})",
        f"Density Guidance: {'Keep bullets concise for narrow dual-column rails.' if 'two-column' in layout_style else 'Use balanced single-column scannability (1-2 lines per bullet).'}",
        f"Inferred Domain Norms ({domain_key}): {domain_note}",
        "Supported Section Schemas (NEVER invent unsupported field names):",
    ]
    for sec_key, info in merged_sections.items():
        lines.append(f"- {sec_key} ({info['label']}): fields={info['fields']} required={info['required_fields']}")

    active_template_meta["schema_sections_count"] = len(merged_sections)
    active_template_meta["domain_key"] = domain_key

    return "\n".join(lines), required_fields, active_template_meta
