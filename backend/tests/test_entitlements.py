"""Plan entitlements derived from verified Clerk claims."""

from app.core.entitlements import has_pro


def test_has_pro_reads_pla_claim():
    assert has_pro({"pla": "u:pro"}) is True
    assert has_pro({"pla": "u:free"}) is False
    assert has_pro({}) is False


def test_has_pro_handles_multivalue_pla():
    assert has_pro({"pla": "u:pro,o:team"}) is True
