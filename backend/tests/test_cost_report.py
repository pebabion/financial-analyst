"""Pricing math for scripts/cost_report.py.

The script itself lives outside `app` (so outside coverage), but the token
split and per-call pricing are the numbers we make tier and pricing decisions
from — a silent error there is expensive in a way a broken dev script is not.
"""

import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from cost_report import (  # noqa: E402
    StripeExposure,
    Usage,
    _accumulate,
    _load_stripe_exposure,
    _rate_for,
    _row_cost,
    _split_tokens,
)


class FakeCall:
    """An llm_calls row shaped like LLMCall, without needing the DB."""

    def __init__(self, **kwargs):
        self.status = kwargs.get("status", "success")
        self.trace_id = kwargs.get("trace_id")
        self.thread_id = kwargs.get("thread_id")
        self.model = kwargs.get("model", "claude-opus-4-8")
        self.prompt_tokens = kwargs.get("prompt_tokens")
        self.completion_tokens = kwargs.get("completion_tokens")
        self.input_token_details = kwargs.get("input_token_details")
        self.output_token_details = kwargs.get("output_token_details")


def test_split_subtracts_cache_from_total_input():
    """LangChain's input_tokens is the total — cache must not be double-counted."""
    call = FakeCall(
        prompt_tokens=10_000,
        completion_tokens=500,
        input_token_details={"cache_read": 8_000, "cache_creation": 1_000},
    )
    assert _split_tokens(call) == (1_000, 8_000, 1_000, 500)


def test_split_never_returns_negative_fresh_input():
    """Defensive: a provider reporting details larger than the total must not
    produce a negative (and therefore cost-reducing) fresh-token count."""
    call = FakeCall(prompt_tokens=100, input_token_details={"cache_read": 5_000})
    fresh, _, _, _ = _split_tokens(call)
    assert fresh == 0


def test_split_handles_missing_usage():
    assert _split_tokens(FakeCall()) == (0, 0, 0, 0)


def test_row_cost_prices_each_token_class_at_its_own_rate():
    call = FakeCall(
        model="claude-opus-4-8",
        prompt_tokens=1_000_000,
        completion_tokens=1_000_000,
        input_token_details={"cache_read": 400_000, "cache_creation": 200_000},
    )
    # 400k fresh @ $15 + 400k cache-read @ $1.50 + 200k cache-write @ $18.75
    # + 1M output @ $75  ==  6.00 + 0.60 + 3.75 + 75.00
    assert _row_cost(call) == Decimal("85.35")


def test_rate_lookup_prefers_the_longest_matching_prefix():
    assert _rate_for("claude-opus-4-8")["output"] == 75.00
    assert _rate_for("claude-haiku-4-5-20251001")["output"] == 5.00
    # Unknown models fall back to the most expensive card, so a new model
    # never silently under-reports what it costs us.
    assert _rate_for("some-future-model")["output"] == 75.00
    assert _rate_for(None)["output"] == 75.00


def test_usage_counts_turns_by_trace_not_by_call():
    """One turn is many model calls; per-turn cost is meaningless otherwise."""
    usage = Usage()
    for _ in range(4):
        _accumulate(usage, FakeCall(trace_id="trace-1", prompt_tokens=1_000))
    _accumulate(usage, FakeCall(trace_id="trace-2", prompt_tokens=1_000))
    assert usage.calls == 5
    assert usage.turns == 2


def test_usage_tracks_errored_calls():
    usage = Usage()
    _accumulate(usage, FakeCall(status="error"))
    _accumulate(usage, FakeCall(status="success"))
    assert usage.calls == 2
    assert usage.errors == 1


RATES = {
    "balance_refresh_per_call": 0.10,
    "transactions_per_institution_month": 0.30,
    "balance_refreshes_per_account_month": 30.0,
}


def test_stripe_exposure_prices_refresh_cadence_not_just_accounts():
    """The whole point of the report: balances bill per call, so cadence —
    not account count — is what drives the bill."""
    exposure = StripeExposure(
        accounts=4, institutions=2, refreshable_accounts=4, subscribed_institutions=2
    )
    # 4 accounts * 30 refreshes * $0.10 + 2 institutions * $0.30
    assert exposure.monthly_cost(RATES) == Decimal("12.60")

    # Dropping the cadence to weekly is the lever, and it dominates.
    weekly = {**RATES, "balance_refreshes_per_account_month": 4.0}
    assert exposure.monthly_cost(weekly) == Decimal("2.20")


def test_a_downgraded_user_costs_nothing_despite_linked_accounts():
    """Free users are not refreshed and get unsubscribed, so their accounts
    stay visible in the report while contributing zero spend."""
    exposure = StripeExposure(
        accounts=4, institutions=2, refreshable_accounts=0, subscribed_institutions=0
    )
    assert exposure.monthly_cost(RATES) == Decimal(0)


def test_partially_billable_user_is_priced_on_the_billable_part_only():
    exposure = StripeExposure(
        accounts=4, institutions=2, refreshable_accounts=4, subscribed_institutions=0
    )
    assert exposure.monthly_cost(RATES) == Decimal("12.00")


def test_stripe_exposure_is_zero_without_accounts():
    assert StripeExposure().monthly_cost(RATES) == Decimal(0)


def test_report_counts_only_recently_active_pro_accounts_as_refreshable(
    db, user_factory, enrollment_factory, account_factory
):
    now = datetime.now(UTC)
    active = user_factory("active_pro")
    active.plan = "pro"
    active.last_active_at = now
    active_enrollment = enrollment_factory(user_id=active.id, id="enr_active")
    account_factory(active_enrollment, id="acc_active")

    dormant = user_factory("dormant_pro")
    dormant.plan = "pro"
    dormant.last_active_at = now - timedelta(days=30)
    dormant_enrollment = enrollment_factory(user_id=dormant.id, id="enr_dormant")
    account_factory(dormant_enrollment, id="acc_dormant")

    free = user_factory("active_free")
    free.plan = "free"
    free.last_active_at = now
    free_enrollment = enrollment_factory(user_id=free.id, id="enr_free")
    account_factory(free_enrollment, id="acc_free")
    db.commit()

    exposure = _load_stripe_exposure(db)

    assert exposure[active.id].refreshable_accounts == 1
    assert exposure[dormant.id].refreshable_accounts == 0
    assert exposure[free.id].refreshable_accounts == 0
