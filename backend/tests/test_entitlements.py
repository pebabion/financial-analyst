"""Plan entitlements derived from verified Clerk claims."""

import pytest

from app.core.entitlements import (
    can_link_bank,
    can_use_chat,
    current_plan,
    has_pro,
    is_pro_plan,
)

CAPABILITIES = [has_pro, can_link_bank, can_use_chat]
IDS = [fn.__name__ for fn in CAPABILITIES]


def test_has_pro_reads_pla_claim():
    assert has_pro({"pla": "u:pro"}) is True
    assert has_pro({"pla": "u:free"}) is False
    assert has_pro({}) is False


def test_has_pro_handles_multivalue_pla():
    assert has_pro({"pla": "u:pro,o:team"}) is True


@pytest.mark.parametrize("capability", CAPABILITIES, ids=IDS)
def test_capabilities_are_denied_without_a_plan(capability):
    """Absent or unrecognised claims must fail closed — every capability
    behind these gates costs us money per use."""
    assert capability({}) is False
    assert capability({"pla": ""}) is False
    assert capability({"pla": "u:free"}) is False
    assert capability({"sub": "user_1"}) is False


@pytest.mark.parametrize("capability", CAPABILITIES, ids=IDS)
def test_capabilities_are_granted_on_pro(capability):
    assert capability({"pla": "u:pro"}) is True


@pytest.mark.parametrize("capability", CAPABILITIES, ids=IDS)
def test_trialing_users_are_treated_as_pro(capability):
    """Clerk grants a trialing user the plan's paid features, so the trial is
    indistinguishable from a paid subscription in the claim — deliberately, as
    nothing server-side needs to tell them apart."""
    assert capability({"pla": "u:pro", "sub": "user_trialing"}) is True


def test_current_plan_normalizes_for_persistence():
    assert current_plan({"pla": "u:pro"}) == "pro"
    assert current_plan({"pla": "u:free"}) == "free"
    assert current_plan({}) == "free"


def test_is_pro_plan_reads_persisted_values():
    assert is_pro_plan("pro") is True
    assert is_pro_plan("free") is False


def test_null_persisted_plan_is_not_pro():
    """NULL means never-synced (every row predating the column). Reading it as
    Pro would hand free refreshes and transaction subscriptions to users who
    never paid — the sweeps must fail closed."""
    assert is_pro_plan(None) is False


def test_unknown_persisted_plan_is_not_pro():
    assert is_pro_plan("enterprise") is False
    assert is_pro_plan("") is False
