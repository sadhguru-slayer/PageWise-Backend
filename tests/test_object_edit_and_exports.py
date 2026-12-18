"""Tests for whole-object quick edit sanitization/diffs and clean export download filenames."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.inline_edit import compute_object_diffs, sanitize_edited_object
from app.routers.exports import build_download_filename


def run_all_tests():
    # 1. Clean export download filenames (no UUID suffix, no double ext, legal filesystem chars)
    assert build_download_filename("Rajitha S Gurram Resume", "pdf", "Rajitha_817b2b5b.pdf") == "Rajitha S Gurram Resume.pdf"
    assert build_download_filename("My Resume.pdf", "pdf", "My_Resume_1234abcd.pdf") == "My Resume.pdf"
    assert build_download_filename('Asha / Senior: Eng?.', "png", "x_9999.png") == "Asha Senior Eng.png"
    assert build_download_filename("", "html", "Fallback_Resume_abcd1234.html") == "Fallback_Resume_abcd1234.html"
    assert build_download_filename("   ", "pdf") == "Resume.pdf"
    long_name = build_download_filename("A" * 200, "pdf")
    assert long_name.endswith(".pdf") and len(long_name) <= 125
    print("[PASS] Clean export download filenames strip illegal chars, prevent double extensions, and never leak UUID suffixes.")

    # 2. Whole-object schema whitelisting & id preservation
    orig_exp = {
        "id": "exp-1",
        "company": "Pukhraj Additives LLP",
        "title": "Sr. Account Executive",
        "start_date": "Jan 2016",
        "end_date": "Present",
        "current": True,
        "points": ["Bank Reconciliation", "Reconciliation of GSTR2"],
        "tech_stack": ["Tally"],
    }
    raw_llm = {
        "id": "hacked-id",
        "company": "Pukhraj Additives LLP",
        "title": "Sr. Account Executive",
        "start_date": "Jan 2016",
        "end_date": "Present",
        "current": True,
        "points": ["- <strong>Reconciled</strong> bank accounts", "Reconciled GSTR2 filings"],
        "tech_stack": ["Tally", "GST"],
        "injected_unknown_field": "should be stripped",
    }
    cleaned = sanitize_edited_object(orig_exp, raw_llm, "experience")
    assert cleaned["id"] == "exp-1"
    assert "injected_unknown_field" not in cleaned
    assert cleaned["points"][0] == "Reconciled bank accounts"
    print("[PASS] Whole-object sanitizer preserves id, strips HTML/unknown keys, and keeps canonical fields.")

    # 3. Per-field & per-bullet diffs (1-to-1 replace)
    diffs = compute_object_diffs(orig_exp, cleaned, "experience")
    assert any(d["field"] == "tech_stack" and d["kind"] == "tags" for d in diffs["field_diffs"])
    assert len(diffs["bullet_diffs"]) == 2
    assert diffs["bullet_diffs"][0]["kind"] == "replace"
    assert diffs["bullet_diffs"][0]["index"] == 0

    # 4. Structural group diff when bullet count changes (consolidate 2 -> 1)
    merged_obj = dict(cleaned, points=["Reconciled bank accounts and GSTR2 filings in Tally."])
    group_diffs = compute_object_diffs(orig_exp, merged_obj, "experience")
    assert len(group_diffs["bullet_diffs"]) == 1
    assert group_diffs["bullet_diffs"][0]["kind"] == "group"
    assert len(group_diffs["bullet_diffs"][0]["before_list"]) == 2
    assert len(group_diffs["bullet_diffs"][0]["after_list"]) == 1
    print("[PASS] Object diff generator handles scalar, tag, 1-to-1 bullet, and group consolidation diffs.")

    print("\nALL OBJECT EDIT & EXPORT FILENAME TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
