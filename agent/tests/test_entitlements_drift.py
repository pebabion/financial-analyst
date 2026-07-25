"""Drift-lock: the agent's entitlements must agree with the backend's.

``agent_graph/entitlements.py`` is a deliberate copy of
``backend/app/core/entitlements.py`` — the agent is deployed separately and
cannot import backend code at runtime. A copy that silently drifts is how a
paywall ends up open on one service and shut on the other, so this compares
the two implementations against the same claims rather than trusting a comment.

The backend copy is imported by path via ``tests/conftest.py`` (monorepo,
test-only), the same way the schema and RLS modules are.
"""

import pytest
from app.core.entitlements import PRO_PLAN as BACKEND_PRO_PLAN
from app.core.entitlements import can_use_chat as backend_can_use_chat
from app.core.entitlements import has_pro as backend_has_pro

from agent_graph.entitlements import PRO_PLAN as AGENT_PRO_PLAN
from agent_graph.entitlements import can_use_chat as agent_can_use_chat
from agent_graph.entitlements import has_pro as agent_has_pro

CLAIM_FIXTURES = [
    {},
    {"sub": "user_1"},
    {"pla": ""},
    {"pla": "u:pro"},
    {"pla": "u:free"},
    {"pla": "u:pro,o:team"},
    {"pla": "o:team,u:pro"},
    {"pla": "o:team"},
    {"pla": "u:propro"},
    {"pla": "U:PRO"},
    {"pla": None},
]

IDS = [str(c) for c in CLAIM_FIXTURES]


def test_the_pro_plan_slug_matches():
    assert AGENT_PRO_PLAN == BACKEND_PRO_PLAN


@pytest.mark.parametrize("claims", CLAIM_FIXTURES, ids=IDS)
def test_has_pro_agrees(claims):
    assert agent_has_pro(claims) == backend_has_pro(claims)


@pytest.mark.parametrize("claims", CLAIM_FIXTURES, ids=IDS)
def test_can_use_chat_agrees(claims):
    assert agent_can_use_chat(claims) == backend_can_use_chat(claims)


@pytest.mark.parametrize("claims", CLAIM_FIXTURES, ids=IDS)
def test_both_fail_closed_on_anything_but_an_exact_pro_claim(claims):
    """Whatever the two agree on, they must only ever say yes to a real
    ``u:pro`` entry — substring or case-insensitive matching would open the
    paywall to a plan slug someone invents later."""
    expected = "u:pro" in {p for p in (claims.get("pla") or "").split(",") if p}
    assert agent_can_use_chat(claims) is expected
