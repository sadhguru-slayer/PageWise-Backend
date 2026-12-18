"""Tests for Ctrl+L inline edit safety/sanitization and ATS/JD freshness fingerprinting."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.inline_edit import check_inline_hallucinations, sanitize_inline_html
from app.resume_diagnostics import compute_resume_fingerprint


def run_all_tests():
    # 1. HTML whitelist sanitization
    dirty_rich = '<script>alert(1)</script><b>Built</b> <span style="color:red">FastAPI</span> <ul><li>APIs</li></ul>'
    clean_rich = sanitize_inline_html(dirty_rich, mode="rich_text")
    assert "<script>" not in clean_rich
    assert "<span" not in clean_rich
    assert "<strong>Built</strong>" in clean_rich
    assert "<ul><li>APIs</li></ul>" in clean_rich

    clean_plain = sanitize_inline_html("<strong>Reconciled</strong> bank accounts.", mode="plain_text")
    assert clean_plain == "Reconciled bank accounts."
    print("[PASS] Inline edit HTML sanitization enforces mode-aware whitelist.")

    # 2. Zero-hallucination guard
    g_clean = check_inline_hallucinations(
        source_text="Built APIs in Python handling 50k requests.",
        instruction="make concise",
        edited_text="Built Python APIs handling 50k requests.",
    )
    assert g_clean["hallucination_warning"] is False

    g_bad = check_inline_hallucinations(
        source_text="Reconciled monthly bank statements in Tally.",
        instruction="fix grammar",
        edited_text="Reconciled monthly bank statements in Tally, reducing errors by 42%.",
    )
    assert g_bad["hallucination_warning"] is True
    assert "42%" in g_bad["flagged_additions"]

    g_user_supplied = check_inline_hallucinations(
        source_text="Managed regional accounting units.",
        instruction="add that it was 4 units",
        edited_text="Managed 4 regional accounting units.",
    )
    assert g_user_supplied["hallucination_warning"] is False

    g_url = check_inline_hallucinations(
        source_text="Created portfolio app.",
        instruction="polish wording",
        edited_text="Created portfolio app at https://fake-site.example.com.",
    )
    assert g_url["hallucination_warning"] is True
    print("[PASS] Zero-hallucination guard catches fabricated numbers/URLs while permitting user-confirmed facts.")

    # 3. Fingerprint freshness & mode isolation
    r1 = {
        "header_json": {"name": "Asha", "email": "old@example.com"},
        "sections_json": [{"id": "s1", "type": "experience", "items": [{"id": "e1", "points": ["Old bullet"]}]}],
    }
    r2 = {
        "header_json": {"name": "Asha", "email": "old@example.com"},
        "sections_json": [{"id": "s1", "type": "experience", "items": [{"id": "e1", "points": ["New edited bullet"]}]}],
    }
    r3 = {
        "header_json": {"name": "Asha", "email": "new@example.com"},
        "sections_json": [{"id": "s1", "type": "experience", "items": [{"id": "e1", "points": ["Old bullet"]}]}],
    }
    fp_ats = compute_resume_fingerprint(r1, mode="ats")
    fp_jd = compute_resume_fingerprint(r1, mode="jd")
    fp_edited = compute_resume_fingerprint(r2, mode="ats")
    fp_header = compute_resume_fingerprint(r3, mode="ats")

    assert fp_ats != fp_jd, "ATS and JD mode fingerprints must never collide"
    assert fp_ats != fp_edited, "Editing a bullet must change fingerprint"
    assert fp_ats != fp_header, "Updating header email must change fingerprint"
    print("[PASS] Resume fingerprint isolates ATS/JD modes and invalidates immediately on edits.")

    print("\nALL INLINE EDIT & FRESHNESS TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
