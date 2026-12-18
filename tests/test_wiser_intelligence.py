"""Unit tests for Wiser AI Cooperative Intelligence pipeline.

Tests Stage 0 diagnostics, Live Schema Context Injection, Stage 2 lossless
verifier, no-op materiality gate, and compact_sections metadata preservation.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.resume_diagnostics import (
    compute_resume_fingerprint,
    detect_outliers,
    extract_protected_facts,
)
from app.schema_context import build_live_schema_context
from app.wiser_runtime import compact_sections
from app.wiser_verifier import verify_and_normalize_analysis


def _rajitha_fixture():
    return {
        "header_json": {
            "name": "Rajitha S Gurram",
            "location": "B7/847, Gurupushpamrut Society charkop sector 8, kandivali west , Mumbai 400067",
            "phone": "7718892727",
            "email": "rajithathatipally@gmail.com",
        },
        "settings_json": {"layoutStyle": "single-column", "templateKey": "ivy-league"},
        "sections_json": [
            {
                "id": "sec-obj",
                "type": "objective",
                "title": "Objective",
                "contentHtml": "<p>To pursue a well groomed carrier in a reputed organization & to gain expertise in my field by facing every challenge.</p>",
            },
            {
                "id": "sec-edu",
                "type": "education",
                "title": "EDUCATIONAL QUALIFICATIONS",
                "items": [
                    {"id": "edu-1", "institution": "Mumbai University", "degree": "T.Y.B.com", "end_date": "2006", "points": ["Passed securing fist Class"]},
                    {"id": "edu-2", "institution": "IPCC – (CA) GROUP (I)", "degree": "", "end_date": "2013", "points": ["Passed 2013"]},
                ],
            },
            {
                "id": "sec-add",
                "type": "custom",
                "title": "ADDITIONAL QUALIFICATIONS",
                "contentHtml": "<p>Windows 2000, MS Office, MS Words, MS Excel, Tally 9 ERP, Banking, taxation. English Typing Speed 25 W.P.M.</p>",
            },
            {
                "id": "sec-exp",
                "type": "experience",
                "title": "WORK EXPRIENCES",
                "items": [
                    {
                        "id": "exp-1",
                        "company": "Ferm Institute",
                        "title": "Astt. MIS",
                        "start_date": "July 2006",
                        "end_date": "Aug 2007",
                        "points": [
                            "Daily follow up with clients regarding loan documents",
                            "Same coordinate with correspondent",
                            "Data updating of new clients and existing client in excel and server",
                        ],
                    },
                    {
                        "id": "exp-2",
                        "company": "S.R.I Pukhraj Additives LLP",
                        "title": "Accountant",
                        "start_date": "June 2010",
                        "end_date": "Jan 2015",
                        "points": [
                            "Purchase , sales , payment & receipt entries in tally",
                            "Bank Reconciliation",
                            "Petty cash payments and tallying of petty cash",
                            "Recording of stock in software",
                            "Preparing and filling of excise Return Monthly (ER 1)",
                            "Assisting in filling of sales tax Audit return (704)",
                            "Online TDS payment and return Filling",
                        ],
                    },
                    {
                        "id": "exp-3",
                        "company": "Pukhraj Additives LLP",
                        "title": "Sr. Account Executive",
                        "start_date": "Jan 2016",
                        "end_date": "Present",
                        "current": True,
                        "points": [
                            "Purchase , sales , payment & receipt entries in tally",
                            "Bank Reconciliation",
                            "Online TDS payment and return Filling",
                            "GST final entries in tally and providing data to consultant",
                            "Reconciliation of GSTR2",
                            "Co-ordination with HR for Salary related ( PF , ESIC )",
                            "Co-Ordinating with CA for completing audit of Financial statement",
                        ],
                    },
                ],
            },
            {
                "id": "sec-personal",
                "type": "custom",
                "title": "PERSONAL DETAILS",
                "contentHtml": "<p>Date of Birth: 21st April 1986. Marital Status: Married. Gender: Female.</p>",
            },
            {
                "id": "sec-decl",
                "type": "custom",
                "title": "Declaration",
                "contentHtml": "<p>I hereby affirm that the information in this document is accurate and true to the best of my knowledge. Date: ___/___/_200_</p>",
            },
        ],
    }


def _strong_swe_fixture():
    return {
        "header_json": {
            "name": "Asha Rao",
            "location": "Bengaluru, India",
            "phone": "+91 9876543210",
            "email": "asha@example.com",
            "linkedin": "https://linkedin.com/in/asha-rao",
        },
        "settings_json": {"layoutStyle": "single-column", "templateKey": "silicon-valley"},
        "sections_json": [
            {
                "id": "sec-exp",
                "type": "experience",
                "title": "Work Experience",
                "items": [
                    {
                        "id": "e1",
                        "company": "Acme Cloud",
                        "title": "Senior Backend Engineer",
                        "location": "Bengaluru",
                        "start_date": "2023-01",
                        "end_date": "Present",
                        "current": True,
                        "points": [
                            "Architected FastAPI event ingestion service processing 120K events per minute with PostgreSQL partitioning.",
                            "Reduced p95 checkout API latency by 42% by introducing Redis read-through caching and query tuning.",
                        ],
                    },
                    {
                        "id": "e2",
                        "company": "Beta Systems",
                        "title": "Software Engineer",
                        "location": "Pune",
                        "start_date": "2020-06",
                        "end_date": "2022-12",
                        "points": [
                            "Developed automated CI/CD deployment workflows using Docker and GitHub Actions across 6 microservices.",
                            "Built resilient billing reconciliation jobs in Python processing 45K monthly invoices accurately.",
                        ],
                    },
                ],
            }
        ],
    }


def run_all_tests():
    # 1. Stage 0 outlier detection on Rajitha extreme outlier resume
    rajitha = _rajitha_fixture()
    diag = detect_outliers(rajitha)
    codes = {f["code"] for f in diag["outlier_flags"]}
    expected_codes = {
        "VERBOSE_HEADER_ADDRESS",
        "OBJECTIVE_INSTEAD_OF_SUMMARY",
        "MISPLACED_QUALIFICATION",
        "OBSOLETE_LOW_SIGNAL_SKILL",
        "REVERSE_CHRONOLOGY_VIOLATION",
        "DUPLICATE_EMPLOYER_STINTS",
        "FRAGMENTED_BULLET_CLUSTER",
        "REPEATED_BULLETS_ACROSS_ROLES",
        "COMMON_TYPOS_AND_CASING",
        "SENSITIVE_PERSONAL_DETAILS",
        "OUTDATED_DECLARATION_BLOCK",
        "STALE_DATE_PLACEHOLDER",
    }
    missing = expected_codes - codes
    assert not missing, f"Missing expected outlier codes: {missing} (got {codes})"
    assert diag["recommended_mode"] == "restructure_recommended"
    chron_by_sec = {c["section_id"]: c["ordered_item_ids"] for c in diag["chronology_suggestions"]}
    assert chron_by_sec.get("sec-exp") == ["exp-3", "exp-2", "exp-1"], f"Got {chron_by_sec}"
    assert chron_by_sec.get("sec-edu") == ["edu-2", "edu-1"], f"Got {chron_by_sec}"
    print("[PASS] Stage 0 detects all 12 extreme outlier classes & reverse chronology on both Experience and Education.")

    # 2. Optimal detection on clean SWE resume
    swe = _strong_swe_fixture()
    swe_diag = detect_outliers(swe)
    assert swe_diag["outlier_flags"] == [], f"Unexpected flags on clean SWE resume: {swe_diag['outlier_flags']}"
    assert swe_diag["recommended_mode"] == "optimal"
    assert "sec-exp" in swe_diag["strong_section_ids"]
    swe_verified = verify_and_normalize_analysis(
        raw_data={"diagnosis": {}, "action_proposals": [], "section_enhancements": []},
        resume=swe,
        diagnostics=swe_diag,
        source_corpus="FastAPI PostgreSQL Redis Python Docker",
    )
    assert swe_verified["diagnosis"]["mode"] == "optimal"
    assert swe_verified["action_proposals"] == []
    print("[PASS] Clean SWE resume returns Optimal / 0 unnecessary changes.")

    # 3. compact_sections preserves metadata (dates, locations, tech_stack, type)
    comp = compact_sections(swe["sections_json"])
    assert comp[0]["type"] == "experience"
    assert comp[0]["items"][0]["start_date"] == "2023-01"
    assert comp[0]["items"][0]["end_date"] == "Present"
    assert comp[0]["items"][0]["location"] == "Bengaluru"
    print("[PASS] compact_sections preserves full structured metadata.")

    # 4. Lossless verification flags dropped GSTR2 & allows lossless consolidation
    dropped_case = verify_and_normalize_analysis(
        raw_data={
            "action_proposals": [
                {
                    "id": "p-drop",
                    "action_type": "bullet_consolidate",
                    "section_id": "sec-exp",
                    "source_item_ids": ["exp-3"],
                    "source_point_indices": [3, 4],
                    "before_preview": [
                        "GST final entries in tally and providing data to consultant",
                        "Reconciliation of GSTR2",
                    ],
                    "after_preview": [
                        "Handled GST final entries in Tally and coordinated with external consultant.",
                    ],
                },
                {
                    "id": "p-good",
                    "action_type": "bullet_consolidate",
                    "section_id": "sec-exp",
                    "source_item_ids": ["exp-3"],
                    "source_point_indices": [3, 4],
                    "before_preview": [
                        "GST final entries in tally and providing data to consultant",
                        "Reconciliation of GSTR2",
                    ],
                    "after_preview": [
                        "Finalized GST entries in Tally, completed GSTR2 reconciliations, and coordinated data submissions with the external consultant.",
                    ],
                },
                {
                    "id": "p-cosmetic",
                    "action_type": "bullet_polish",
                    "section_id": "sec-exp",
                    "source_item_ids": ["exp-3"],
                    "source_point_indices": [1],
                    "before_preview": ["Bank Reconciliation"],
                    "after_preview": ["<strong>Bank Reconciliation</strong>"],
                },
                {
                    "id": "p-hallucinate",
                    "action_type": "bullet_polish",
                    "section_id": "sec-exp",
                    "source_item_ids": ["exp-3"],
                    "source_point_indices": [1],
                    "before_preview": ["Bank Reconciliation"],
                    "after_preview": ["Reconciled bank accounts reducing discrepancies by 47%."],
                },
            ]
        },
        resume=rajitha,
        diagnostics=diag,
        source_corpus="Tally GST GSTR2 Bank Reconciliation TDS ER 1 704 PF ESIC",
    )
    by_id = {p["id"]: p for p in dropped_case["action_proposals"]}
    assert "p-cosmetic" not in by_id, "Cosmetic bold-only edit should be suppressed"
    assert any("gstr2" in f.lower() for f in by_id["p-drop"]["dropped_facts"])
    assert by_id["p-drop"]["auto_apply_safe"] is False
    assert by_id["p-drop"]["needs_review"] is True
    assert by_id["p-good"]["dropped_facts"] == []
    assert by_id["p-good"]["auto_apply_safe"] is True
    assert by_id["p-hallucinate"]["risk_level"] == "high"
    assert by_id["p-hallucinate"]["auto_apply_safe"] is False
    assert "prop-reorder-sec-exp" in by_id
    assert "prop-typo-cleanup" in by_id
    print("[PASS] Verifier blocks dropped facts, cosmetic churn, and hallucinated metrics; synthesizes deterministic reorder & typo cleanup.")

    # 5. Live Schema Context Injection works without pgvector
    ctx, req, meta = build_live_schema_context(rajitha, db=None, template_key="ivy-league")
    assert "ivy-league" in ctx
    assert "accounting" in meta["domain_key"]
    assert "experience" in req
    assert "certifications" in req
    print("[PASS] Live Schema Context Injection builds domain-aware architecture contract.")

    # 6. Fingerprint stability
    fp1 = compute_resume_fingerprint(swe, job_description="Backend Python", template_key="silicon-valley")
    fp2 = compute_resume_fingerprint(swe, job_description="  backend   python ", template_key="silicon-valley")
    fp3 = compute_resume_fingerprint(rajitha, job_description="Backend Python", template_key="silicon-valley")
    assert fp1 == fp2 and fp1 != fp3
    print("[PASS] Deterministic fingerprint cache key is normalized and collision-free.")

    # 7. Protected facts cover Rajitha statutory terms
    facts = [f.lower() for f in extract_protected_facts("ER 1, audit return (704), GSTR2, TDS, PF, ESIC, Tally 9 ERP, SAP")]
    for term in ("er 1", "704", "gstr2", "tds", "pf", "esic", "sap"):
        assert any(term in f for f in facts), f"Expected '{term}' in {facts}"
    print("[PASS] Protected fact extractor preserves statutory/domain terms.")

    print("\nALL WISER INTELLIGENCE TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
