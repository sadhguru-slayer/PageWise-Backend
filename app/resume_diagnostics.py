"""Stage 0: Deterministic Pre-Flight Resume Diagnostics & Fact Manifest.

Runs with ZERO LLM tokens and guarantees identical outlier detection across
all underlying AI engines. Detects structural/extreme outlier conditions
across ANY section (experience, projects, education, skills, summary, custom)
and extracts a lossless fact manifest used in Stage 2 verification.
"""
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .wiser_runtime import extract_plain_text


# ─── Date Parsing Helpers ─────────────────────────────────────────────────────
_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_CURRENT_RE = re.compile(r"\b(present|current|currently|till\s*date|to\s*date|now|ongoing)\b", re.I)

# Common typos and noisy labels frequently found in naive/OCR resumes
_TYPO_RULES: List[Tuple[re.Pattern, str, str]] = [
    (re.compile(r"\bwork\s+expriences?\b", re.I), "WORK EXPRIENCES", "Work Experience"),
    (re.compile(r"\bexpriences?\b", re.I), "expriences", "Experience"),
    (re.compile(r"\bpresentry\b", re.I), "presentry", "Present"),
    (re.compile(r"\bfist\s+class\b", re.I), "fist Class", "First Class"),
    (re.compile(r"\bwell\s+groomed\s+carrier\b", re.I), "carrier", "career"),
    (re.compile(r"\bcarrier\b", re.I), "carrier", "career"),
    (re.compile(r"\bfilling\s+of\b", re.I), "Filling of", "Filing of"),
    (re.compile(r"\breturn\s+filling\b", re.I), "return Filling", "return filing"),
    (re.compile(r"\bmangament\b", re.I), "mangament", "management"),
    (re.compile(r"\breconcilation\b", re.I), "reconcilation", "reconciliation"),
    (re.compile(r"\bcoordiantion\b", re.I), "coordiantion", "coordination"),
    (re.compile(r"\baccountings\b", re.I), "accountings", "accounting"),
    (re.compile(r"\bms\s+words\b", re.I), "MS Words", "MS Word"),
    (re.compile(r"\bastt\.?\b", re.I), "Astt.", "Assistant"),
    (re.compile(r"\bexperiance\b", re.I), "experiance", "experience"),
    (re.compile(r"\bresponsbilities\b", re.I), "responsbilities", "responsibilities"),
    (re.compile(r"\bskillls\b", re.I), "skillls", "skills"),
    (re.compile(r"\bseperat(?:e|ely)\b", re.I), "seperate", "separate"),
    (re.compile(r"\breciev(?:e|ed)\b", re.I), "recieve", "receive"),
]

_DECLARATION_RE = re.compile(
    r"\b(hereby\s+affirm|hereby\s+declare|declaration|information\s+in\s+this\s+document\s+is\s+(?:accurate|true)|best\s+of\s+my\s+knowledge|true\s+to\s+the\s+best)\b",
    re.I,
)
_SENSITIVE_PERSONAL_RE = re.compile(
    r"\b(date\s+of\s+birth|d\.?\s*o\.?\s*b\.?|marital\s+status|nationality\s*:|gender\s*:|sex\s*:|father'?s?\s+name|passport\s+no|married\b|unmarried\b|female\b|male\b)\b",
    re.I,
)
_STALE_DATE_RE = re.compile(r"(__+/\s*__+/\s*[_xX\d]*200[_xX]|___/___/|\b200_\b|\bXX/XX\b|\bDD/MM/YYYY\b)", re.I)
_OBSOLETE_SKILL_RE = re.compile(
    r"\b(windows\s*(?:95|98|2000|xp|vista|me)|typing\s+speed\s*\d*\s*w\.?p\.?m\.?|ms\s+paint|ms\s+dos|internet\s+explorer|lotus\s+1-2-3|floppy)\b",
    re.I,
)
_PROFESSIONAL_EXAM_RE = re.compile(
    r"\b(ipcc|ca\s*(?:inter|final|group|foundation)|icwa|cma\b|cs\s*(?:executive|professional)|cfa\s*level|cpa\b|acca\b|pmp\b|frm\b)\b",
    re.I,
)
_OBJECTIVE_TITLE_RE = re.compile(r"^(career\s+)?objective$", re.I)
_STRONG_STARTER_RE = re.compile(
    r"^(architected|engineered|built|designed|developed|implemented|deployed|automated|optimized|reduced|increased|improved|streamlined|consolidated|reconciled|filed|prepared|audited|managed|led|directed|coordinated|resolved|delivered|maintained|launched|migrated|created|analyzed|established|handled|processed|finalized|verified|monitored|administered|spearheaded|authored|refactored|scaled|integrated|configured)\b",
    re.I,
)
_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "into", "over", "under",
    "all", "per", "via", "using", "used", "work", "done", "entries", "entry",
    "daily", "monthly", "quarterly", "yearly", "annual", "related", "regarding",
    "same", "new", "existing", "issue", "issues", "problem", "problems", "solving",
    "providing", "data", "software", "system", "team", "work", "company", "client",
    "clients", "including", "various", "other", "also", "have", "has", "was", "were",
    "are", "our", "their", "your", "been", "being", "will", "would", "can", "could",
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


def _parse_date_tuple(raw: Any, is_end: bool = False) -> Optional[Tuple[int, int]]:
    """Converts date strings like '2016-01', 'June 1st 2010', 'JAN 2016', 'Present' to (year, month)."""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    if is_end and _CURRENT_RE.search(s):
        return (9999, 12)
    if _CURRENT_RE.search(s):
        return (9999, 12)

    # ISO YYYY-MM
    m_iso = re.search(r"\b((?:19|20)\d{2})[-/](\d{1,2})\b", s)
    if m_iso:
        return (int(m_iso.group(1)), min(max(int(m_iso.group(2)), 1), 12))

    # Year + optional month name
    m_year = re.search(r"\b((?:19|20)\d{2})\b", s)
    if not m_year:
        return None
    year = int(m_year.group(1))
    month = 12 if is_end else 1
    low = s.lower()
    for name, num in _MONTH_MAP.items():
        if re.search(rf"\b{name}\b", low):
            month = num
            break
    return (year, month)


def _norm_company(name: str) -> str:
    if not name:
        return ""
    cleaned = re.sub(r"\([^)]*\)", " ", name.lower())
    cleaned = re.sub(r"\b(llp|ltd|limited|pvt|private|inc|corp|corporation|co|company|services|india|s\.?r\.?i\.?)\b", " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned).strip()
    return cleaned


def _get_item_text_lines(item: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    for k in ("summary",):
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            lines.append(v.strip())
    for p in item.get("points") or []:
        if isinstance(p, str) and p.strip():
            lines.append(re.sub(r"<[^>]+>", " ", p).strip())
    return lines


def _tokenize_content(text: str) -> Set[str]:
    words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9\-\+\.\/]*", (text or "").lower())
    return {w for w in words if len(w) >= 3 and w not in _STOPWORDS}


# ─── Fact Manifest Extraction (for Lossless Verification) ─────────────────────
_DOMAIN_TERM_PATTERNS = [
    # ERP / Accounting / Finance / Statutory Forms / Tech codes
    re.compile(r"\b(?:ER\s*[-]?\s*1|GSTR\s*[-]?\s*[1239]A?B?|Form\s*704|\b704\b|TDS|GST|PF|ESIC|EPF|SAP|Tally(?:\s*9)?(?:\s*ERP)?|MS\s+Excel|MS\s+Word|MS\s+Office|MIS|CA\b|IPCC|IFRS|GAAP|SOX|KYC|AML|ROC|ITR|VAT)\b", re.I),
    # Numbers, percentages, years, currencies
    re.compile(r"(?:\$|₹|Rs\.?|INR|USD)?\s*\d+(?:\.\d+)?%?(?:\+|\s*(?:W\.?P\.?M\.?|units?|years?|months?|k|m|b))?", re.I),
    # Acronyms / uppercase abbreviations (2-6 chars) excluding generic noise
    re.compile(r"\b[A-Z][A-Z0-9]{1,5}\b"),
    # Capitalized proper tools/techs (e.g. FastAPI, PostgreSQL, Kubernetes, React, Python)
    re.compile(r"\b(?:[A-Z][a-z]+[A-Z][A-Za-z0-9]*|Python|Java|Go|Rust|Docker|Redis|Kafka|AWS|GCP|Azure|SQL|HTML|CSS|Excel|Word|Tally|Power\s*BI|Tableau|Jira|Git)\b"),
]

_NOISE_ACRONYMS = {
    "TO", "OF", "IN", "ON", "AT", "BY", "OR", "AS", "IS", "IT", "NO", "ST", "ND",
    "RD", "TH", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP",
    "OCT", "NOV", "DEC", "ALL", "THE", "AND", "FOR", "WITH", "FROM", "DATE", "NAME",
    "MOB", "DOB", "SR", "JR", "TY", "FY", "CO", "LLP", "PVT", "LTD", "INC", "NOT",
    "AND", "ARE", "WAS", "PDF", "DOC", "NEW", "OLD", "YES", "PER", "VIA", "DAY",
}


def extract_protected_facts(text: str) -> List[str]:
    """Extracts concrete factual tokens (tools, forms, acronyms, numbers, dates) from text."""
    if not text:
        return []
    plain = re.sub(r"<[^>]+>", " ", text)
    found: List[str] = []
    seen_lower: Set[str] = set()

    def _add(tok: str):
        t = re.sub(r"\s+", " ", tok).strip(" ,.;:()[]{}")
        if not t or len(t) < 2:
            return
        if t.upper() in _NOISE_ACRONYMS:
            return
        # Skip plain small digits like "1", "2" unless part of ER 1 / Form 704
        if t.isdigit() and len(t) < 3:
            return
        low = t.lower()
        if low not in seen_lower:
            seen_lower.add(low)
            found.append(t)

    for pat in _DOMAIN_TERM_PATTERNS:
        for m in pat.finditer(plain):
            _add(m.group(0))

    # Also capture distinctive multi-word operational phrases (e.g. "bank reconciliation", "petty cash", "tally synchronization")
    key_phrases = [
        "bank reconciliation", "petty cash", "stock", "audit", "payroll", "salary",
        "synchronization", "purchase", "sales", "receipt", "payment", "sales tax",
        "service tax", "excise", "loan documents", "financial statement", "monthly closing",
        "all unit", "consultant", "correspondent", "taxation", "banking",
    ]
    plain_low = plain.lower()
    for phrase in key_phrases:
        if phrase in plain_low:
            _add(phrase.title())

    return found


def extract_fact_manifest(resume: Dict[str, Any]) -> Dict[str, Any]:
    """Builds a section/item-level fact manifest of all protected entities."""
    sections = _safe_json(resume.get("sections_json") or resume.get("sections"), [])
    manifest: Dict[str, Any] = {"by_item": {}, "by_section": {}, "all_facts": []}
    all_seen: Set[str] = set()

    for sec in sections or []:
        if not isinstance(sec, dict):
            continue
        sec_id = str(sec.get("id") or sec.get("title") or "")
        sec_facts: List[str] = []
        items = sec.get("items") or []
        if isinstance(items, list) and items:
            for it in items:
                if not isinstance(it, dict):
                    continue
                item_id = str(it.get("id") or it.get("item_id") or "")
                chunks = [
                    str(it.get(k) or "")
                    for k in ("title", "company", "role", "project_title", "institution", "degree", "name", "issuer", "summary")
                ]
                chunks.extend(str(p) for p in (it.get("points") or []) if isinstance(p, str))
                chunks.extend(str(s) for s in (it.get("skills") or []) if s)
                chunks.extend(str(t) for t in (it.get("tech_stack") or []) if t)
                item_facts = extract_protected_facts(" ".join(chunks))
                if item_id:
                    manifest["by_item"][item_id] = item_facts
                sec_facts.extend(item_facts)
        else:
            raw = sec.get("contentHtml") or sec.get("content") or ""
            sec_facts = extract_protected_facts(extract_plain_text(raw))

        dedup_sec: List[str] = []
        s_seen: Set[str] = set()
        for f in sec_facts:
            low = f.lower()
            if low not in s_seen:
                s_seen.add(low)
                dedup_sec.append(f)
            if low not in all_seen:
                all_seen.add(low)
                manifest["all_facts"].append(f)
        manifest["by_section"][sec_id] = dedup_sec

    return manifest


# ─── Fingerprint for Deterministic Caching / No-Op Detection ──────────────────
def compute_resume_fingerprint(
    resume: Dict[str, Any],
    job_description: Optional[str] = None,
    template_key: Optional[str] = None,
    applied_bullet_ids: Optional[Any] = None,
    mode: str = "ats",
) -> str:
    payload = {
        "mode": (mode or "ats").strip().lower(),
        "header": _safe_json(resume.get("header_json") or resume.get("header"), {}),
        "sections": _safe_json(resume.get("sections_json") or resume.get("sections"), []),
        "template_key": (template_key or "").strip().lower(),
        "jd": re.sub(r"\s+", " ", (job_description or "").strip().lower()),
        "applied": sorted(str(x) for x in (applied_bullet_ids or [])),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


# ─── Outlier & Quality Diagnostics ────────────────────────────────────────────
def detect_outliers(
    resume: Dict[str, Any],
    required_section_fields: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """
    Scans every section (header, summary/objective, experience, projects, education,
    skills, certifications, custom) and returns deterministic outlier flags,
    typo matches, chronology recommendations, and strong-section markers.
    """
    header = _safe_json(resume.get("header_json") or resume.get("header"), {})
    sections = _safe_json(resume.get("sections_json") or resume.get("sections"), [])

    flags: List[Dict[str, Any]] = []
    typo_hits: List[Dict[str, Any]] = []
    strong_section_ids: List[str] = []
    chronology_suggestions: List[Dict[str, Any]] = []

    def _add_flag(
        code: str,
        severity: str,
        message: str,
        section_id: Optional[str] = None,
        section_title: Optional[str] = None,
        item_ids: Optional[List[str]] = None,
        evidence: Optional[List[str]] = None,
    ):
        flags.append({
            "code": code,
            "severity": severity,
            "section_id": section_id,
            "section_title": section_title,
            "item_ids": item_ids or [],
            "message": message,
            "evidence": (evidence or [])[:6],
        })

    # 1. Header checks
    raw_loc = str(header.get("location") or header.get("address") or "")
    if len(raw_loc) > 45 or re.search(r"\b(flat|society|sector|bldg|floor|road|lane|block|pin\s*code|\d{6})\b", raw_loc, re.I):
        _add_flag(
            code="VERBOSE_HEADER_ADDRESS",
            severity="info",
            message="Header contains a full street address. Modern resumes only need City, State/Country.",
            evidence=[raw_loc[:100]],
        )

    # Track bullets across roles for duplicate/repetition detection
    all_role_bullets: List[Tuple[str, str, str, Set[str]]] = []  # (sec_id, item_id, text, tokens)

    # 2. Per-section audit
    for sec in sections or []:
        if not isinstance(sec, dict):
            continue
        sec_id = str(sec.get("id") or "")
        sec_title = str(sec.get("title") or "").strip()
        sec_type = str(sec.get("type") or "").lower().strip()
        sec_title_low = sec_title.lower()
        items = sec.get("items") or []
        raw_html = sec.get("contentHtml") or sec.get("content") or ""
        plain_sec = extract_plain_text(raw_html) if not items else ""

        # Check typos in section title
        for pat, wrong, right in _TYPO_RULES:
            if pat.search(sec_title):
                typo_hits.append({
                    "section_id": sec_id,
                    "scope": "section_title",
                    "wrong": pat.search(sec_title).group(0),
                    "right": right,
                })

        # Outdated Objective section
        if _OBJECTIVE_TITLE_RE.match(sec_title) or sec_type == "objective":
            _add_flag(
                code="OBJECTIVE_INSTEAD_OF_SUMMARY",
                severity="warning",
                section_id=sec_id,
                section_title=sec_title,
                message="Uses a legacy 'Objective' statement. Replace with a factual, concise Professional Summary.",
                evidence=[plain_sec[:160]] if plain_sec else [],
            )

        # Outdated Declaration / Signature block
        combined_sec_text = plain_sec
        if items:
            combined_sec_text = " ".join(" ".join(_get_item_text_lines(it)) for it in items if isinstance(it, dict))
        combined_with_title = f"{sec_title} {combined_sec_text}"

        if _DECLARATION_RE.search(combined_with_title):
            _add_flag(
                code="OUTDATED_DECLARATION_BLOCK",
                severity="critical",
                section_id=sec_id,
                section_title=sec_title,
                message="Contains an outdated declaration / affirmation block not used in modern ATS resumes.",
                evidence=[sec_title or combined_sec_text[:100]],
            )

        if _STALE_DATE_RE.search(combined_with_title):
            m_stale = _STALE_DATE_RE.search(combined_with_title)
            _add_flag(
                code="STALE_DATE_PLACEHOLDER",
                severity="critical",
                section_id=sec_id,
                section_title=sec_title,
                message=f"Contains an unfilled or stale date placeholder ('{m_stale.group(0)}').",
                evidence=[m_stale.group(0)],
            )

        # Sensitive Personal Details
        if "personal" in sec_title_low or _SENSITIVE_PERSONAL_RE.search(combined_sec_text):
            matches = sorted({m.group(0) for m in _SENSITIVE_PERSONAL_RE.finditer(combined_sec_text)})
            _add_flag(
                code="SENSITIVE_PERSONAL_DETAILS",
                severity="warning",
                section_id=sec_id,
                section_title=sec_title,
                message="Contains personal details (DOB, marital status, gender, etc.) typically omitted from modern resumes to prevent bias and save space.",
                evidence=matches or [sec_title],
            )

        # Obsolete / Low-signal skills
        if _OBSOLETE_SKILL_RE.search(combined_sec_text):
            obs = sorted({m.group(0) for m in _OBSOLETE_SKILL_RE.finditer(combined_sec_text)})
            _add_flag(
                code="OBSOLETE_LOW_SIGNAL_SKILL",
                severity="info",
                section_id=sec_id,
                section_title=sec_title,
                message="Lists outdated or low-signal technical/clerical items that may dilute modern skills.",
                evidence=obs,
            )

        # Misplaced professional qualification inside Education
        if sec_type == "education" or "education" in sec_title_low or "academic" in sec_title_low:
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    edu_blob = " ".join(
                        str(it.get(k) or "") for k in ("institution", "degree", "summary")
                    ) + " " + " ".join(str(p) for p in (it.get("points") or []))
                    m_prof = _PROFESSIONAL_EXAM_RE.search(edu_blob)
                    if m_prof:
                        _add_flag(
                            code="MISPLACED_QUALIFICATION",
                            severity="info",
                            section_id=sec_id,
                            section_title=sec_title,
                            item_ids=[str(it.get("id") or "")],
                            message=f"Professional qualification ('{m_prof.group(0)}') is nested inside Education; consider moving it to Certifications & Professional Qualifications.",
                            evidence=[edu_blob.strip()[:120]],
                        )

        # Typos inside section text / items
        text_to_scan = [plain_sec] if plain_sec else []
        if isinstance(items, list):
            for it in items:
                if not isinstance(it, dict):
                    continue
                for k in ("title", "company", "institution", "degree", "summary"):
                    if isinstance(it.get(k), str):
                        text_to_scan.append(it[k])
                text_to_scan.extend(str(p) for p in (it.get("points") or []) if isinstance(p, str))

        for chunk in text_to_scan:
            for pat, _wrong, right in _TYPO_RULES:
                m = pat.search(chunk)
                if m:
                    typo_hits.append({
                        "section_id": sec_id,
                        "wrong": m.group(0),
                        "right": right,
                    })

        # Structured items deep checks (chronology, duplicates, fragmented bullets, strong sections)
        is_exp = sec_type == "experience" or any(k in sec_title_low for k in ("experience", "employment", "work", "career"))
        is_edu = sec_type == "education" or any(k in sec_title_low for k in ("education", "academic"))
        is_proj = sec_type == "projects" or "project" in sec_title_low

        if isinstance(items, list) and items:
            # A. Reverse-chronological order check
            if (is_exp or is_edu) and len(items) >= 2:
                dated_entries: List[Tuple[int, str, Tuple[int, int], Tuple[int, int], str]] = []
                for idx, it in enumerate(items):
                    if not isinstance(it, dict):
                        continue
                    item_id = str(it.get("id") or f"idx-{idx}")
                    end_raw = "Present" if it.get("current") else str(it.get("end_date") or it.get("date") or "")
                    start_raw = str(it.get("start_date") or "")
                    end_t = _parse_date_tuple(end_raw, is_end=True) or _parse_date_tuple(start_raw, is_end=False)
                    start_t = _parse_date_tuple(start_raw, is_end=False) or end_t
                    label = str(it.get("company") or it.get("institution") or it.get("title") or item_id)
                    if end_t:
                        dated_entries.append((idx, item_id, end_t, start_t or end_t, label))

                if len(dated_entries) >= 2:
                    current_order = [e[1] for e in dated_entries]
                    sorted_entries = sorted(dated_entries, key=lambda e: (e[2], e[3]), reverse=True)
                    target_order = [e[1] for e in sorted_entries]
                    if current_order != target_order:
                        # Include undated items at end preserving their relative order
                        dated_ids = set(current_order)
                        all_ordered = target_order + [
                            str(it.get("id")) for it in items if isinstance(it, dict) and str(it.get("id")) not in dated_ids
                        ]
                        chronology_suggestions.append({
                            "section_id": sec_id,
                            "section_title": sec_title,
                            "current_order_labels": [e[4] for e in dated_entries],
                            "recommended_order_labels": [e[4] for e in sorted_entries],
                            "ordered_item_ids": all_ordered,
                        })
                        _add_flag(
                            code="REVERSE_CHRONOLOGY_VIOLATION",
                            severity="critical",
                            section_id=sec_id,
                            section_title=sec_title,
                            item_ids=target_order,
                            message=f"{sec_title} is not in reverse-chronological order (most recent entry should appear first).",
                            evidence=[f"Current: {' → '.join(e[4] for e in dated_entries[:4])}", f"Recommended: {' → '.join(e[4] for e in sorted_entries[:4])}"],
                        )

            # B. Duplicate / returning employer detection
            if is_exp and len(items) >= 2:
                by_company: Dict[str, List[Dict[str, Any]]] = {}
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    c_norm = _norm_company(str(it.get("company") or ""))
                    if c_norm and len(c_norm) >= 4:
                        by_company.setdefault(c_norm, []).append(it)
                for _c_norm, group in by_company.items():
                    if len(group) >= 2:
                        ids = [str(g.get("id") or "") for g in group]
                        names = [f"{g.get('company')} ({g.get('title')}, {g.get('start_date')}-{g.get('end_date') or 'Present'})" for g in group]
                        _add_flag(
                            code="DUPLICATE_EMPLOYER_STINTS",
                            severity="info",
                            section_id=sec_id,
                            section_title=sec_title,
                            item_ids=ids,
                            message="Same employer appears in multiple entries. Highlight career progression clearly or note returning tenure.",
                            evidence=names,
                        )

            # C. Fragmented bullet cluster & strong-section assessment
            sec_bullet_total = 0
            sec_strong_bullets = 0
            sec_had_fragmented = False

            for it in items:
                if not isinstance(it, dict):
                    continue
                item_id = str(it.get("id") or "")
                pts = [str(p).strip() for p in (it.get("points") or []) if isinstance(p, str) and p.strip()]
                if not pts:
                    continue
                sec_bullet_total += len(pts)

                short_count = sum(1 for p in pts if len(p.split()) <= 8)
                no_verb_count = sum(1 for p in pts if not _STRONG_STARTER_RE.search(p.strip()))

                if (is_exp or is_proj) and len(pts) >= 4 and (short_count / len(pts) >= 0.5 or no_verb_count / len(pts) >= 0.65):
                    sec_had_fragmented = True
                    _add_flag(
                        code="FRAGMENTED_BULLET_CLUSTER",
                        severity="warning",
                        section_id=sec_id,
                        section_title=sec_title,
                        item_ids=[item_id],
                        message=f"'{it.get('company') or it.get('project_title') or it.get('title')}' has {len(pts)} fragmented/duty-style points ({short_count} very short). Combine related points losslessly into concise, action-led bullets.",
                        evidence=pts[:5],
                    )

                for p in pts:
                    words = p.split()
                    if len(words) >= 10 and _STRONG_STARTER_RE.search(p):
                        sec_strong_bullets += 1
                    if is_exp or is_proj:
                        toks = _tokenize_content(p)
                        if len(toks) >= 2:
                            all_role_bullets.append((sec_id, item_id, p, toks))

            # D. Schema drift check (optional required fields from active template/CustomSectionSchema)
            if required_section_fields and sec_type in required_section_fields:
                req_fields = required_section_fields[sec_type]
                missing_msgs = []
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    for rf in req_fields:
                        val = it.get(rf)
                        if val in (None, "", []):
                            missing_msgs.append(f"{it.get('title') or it.get('company') or it.get('institution') or 'Entry'}: missing '{rf}'")
                if missing_msgs:
                    _add_flag(
                        code="TEMPLATE_SCHEMA_DRIFT",
                        severity="info",
                        section_id=sec_id,
                        section_title=sec_title,
                        message="Some entries are missing fields expected by your active template schema.",
                        evidence=missing_msgs[:4],
                    )

            # E. Mark genuinely strong sections so Wiser doesn't churn them
            if (is_exp or is_proj) and sec_bullet_total >= 2 and not sec_had_fragmented:
                if sec_strong_bullets / max(sec_bullet_total, 1) >= 0.75:
                    has_sec_flag = any(f["section_id"] == sec_id and f["severity"] in ("warning", "critical") for f in flags)
                    if not has_sec_flag:
                        strong_section_ids.append(sec_id)

    # 3. Cross-role duplicate/near-duplicate bullet detection
    dup_pairs: List[str] = []
    dup_item_ids: Set[str] = set()
    for i in range(len(all_role_bullets)):
        sec_a, item_a, text_a, tok_a = all_role_bullets[i]
        for j in range(i + 1, len(all_role_bullets)):
            sec_b, item_b, text_b, tok_b = all_role_bullets[j]
            if item_a == item_b:
                continue
            inter = len(tok_a & tok_b)
            union = len(tok_a | tok_b)
            if union > 0 and (inter / union) >= 0.75:
                dup_pairs.append(f"'{text_a[:60]}' ≈ '{text_b[:60]}'")
                dup_item_ids.add(item_a)
                dup_item_ids.add(item_b)
    if dup_pairs:
        _add_flag(
            code="REPEATED_BULLETS_ACROSS_ROLES",
            severity="warning",
            item_ids=sorted(dup_item_ids),
            message=f"Detected {len(dup_pairs)} near-identical bullet(s) repeated across different roles. Differentiate scope/growth or tighten older roles.",
            evidence=dup_pairs[:4],
        )

    # Deduplicate typo hits by (section_id, wrong.lower())
    dedup_typos: List[Dict[str, Any]] = []
    seen_t: Set[Tuple[str, str]] = set()
    for th in typo_hits:
        key = (th.get("section_id") or "", str(th.get("wrong") or "").lower())
        if key not in seen_t:
            seen_t.add(key)
            dedup_typos.append(th)

    if dedup_typos:
        _add_flag(
            code="COMMON_TYPOS_AND_CASING",
            severity="warning",
            message=f"Found {len(dedup_typos)} likely spelling/formatting typo(s).",
            evidence=[f"'{t['wrong']}' → '{t['right']}'" for t in dedup_typos[:6]],
        )

    # Infer recommended diagnosis mode before LLM runs
    crit_count = sum(1 for f in flags if f["severity"] == "critical")
    warn_count = sum(1 for f in flags if f["severity"] == "warning")
    if crit_count >= 1 or warn_count >= 3:
        recommended_mode = "restructure_recommended"
    elif warn_count >= 1 or len(flags) >= 1:
        recommended_mode = "targeted_polish"
    else:
        recommended_mode = "optimal"

    return {
        "recommended_mode": recommended_mode,
        "outlier_flags": flags,
        "typo_hits": dedup_typos,
        "chronology_suggestions": chronology_suggestions,
        "strong_section_ids": strong_section_ids,
        "fact_manifest": extract_fact_manifest(resume),
    }
