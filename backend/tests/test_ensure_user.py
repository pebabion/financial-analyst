import datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi import BackgroundTasks
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import _ACTIVITY_WRITE_INTERVAL, ensure_user_synced
from app.models.user import User

FREE = {"sub": "user_x"}
PRO = {"sub": "user_x", "pla": "u:pro"}


def _clerk_profile(email="new@test.com", first="Test", last="User"):
    mock_email = MagicMock()
    mock_email.id = "email_1"
    mock_email.email_address = email
    profile = MagicMock()
    profile.email_addresses = [mock_email] if email else []
    profile.primary_email_address_id = "email_1"
    profile.first_name = first
    profile.last_name = last
    return profile


# ─── Profile sync ──────────────────────────────────────────────────


def test_returns_existing_user(db: Session):
    db.add(User(id="user_existing", email="existing@test.com", name="Existing"))
    db.commit()

    assert (
        ensure_user_synced(BackgroundTasks(), user_id="user_existing", claims=FREE, db=db)
        == "user_existing"
    )


@patch("app.core.auth._clerk")
def test_syncs_new_user_from_clerk(mock_clerk, db: Session):
    mock_clerk.users.get.return_value = _clerk_profile()

    assert (
        ensure_user_synced(BackgroundTasks(), user_id="user_new", claims=FREE, db=db) == "user_new"
    )

    saved = db.query(User).filter(User.id == "user_new").first()
    assert saved is not None
    assert saved.email == "new@test.com"
    assert saved.name == "Test User"


@patch("app.core.auth._clerk")
def test_handles_clerk_api_failure(mock_clerk, db: Session):
    mock_clerk.users.get.side_effect = Exception("API down")

    assert (
        ensure_user_synced(BackgroundTasks(), user_id="user_fail", claims=FREE, db=db)
        == "user_fail"
    )
    assert db.query(User).filter(User.id == "user_fail").first() is None


@patch("app.core.auth._clerk")
def test_syncs_user_without_email(mock_clerk, db: Session):
    mock_clerk.users.get.return_value = _clerk_profile(email="", first=None, last=None)

    assert (
        ensure_user_synced(BackgroundTasks(), user_id="user_noemail", claims=FREE, db=db)
        == "user_noemail"
    )

    saved = db.query(User).filter(User.id == "user_noemail").first()
    assert saved is not None
    assert saved.email == ""
    assert saved.name is None


# ─── Plan and activity mirroring ───────────────────────────────────


@pytest.mark.parametrize(
    ("claims", "expected"),
    [(FREE, "free"), (PRO, "pro")],
    ids=["free", "pro"],
)
def test_mirrors_plan_from_claims(db: Session, claims, expected):
    db.add(User(id="user_x", email="x@test.com"))
    db.commit()

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=claims, db=db)

    saved = db.get(User, "user_x")
    assert saved.plan == expected
    assert saved.plan_synced_at is not None
    assert saved.last_active_at is not None


@patch("app.core.auth._clerk")
def test_mirrors_plan_on_first_sync_too(mock_clerk, db: Session):
    """A brand-new Pro user must not be recorded as free until their second request."""
    mock_clerk.users.get.return_value = _clerk_profile()

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=PRO, db=db)

    assert db.get(User, "user_x").plan == "pro"


def test_records_plan_upgrade_and_downgrade(db: Session):
    db.add(User(id="user_x", email="x@test.com"))
    db.commit()

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=FREE, db=db)
    first_sync = db.get(User, "user_x").plan_synced_at

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=PRO, db=db)
    upgraded = db.get(User, "user_x")
    assert upgraded.plan == "pro"
    assert upgraded.plan_synced_at > first_sync

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=FREE, db=db)
    assert db.get(User, "user_x").plan == "free"


def test_activity_write_is_throttled(db: Session):
    """A fresh stamp must not be rewritten on every request of a busy session."""
    db.add(User(id="user_x", email="x@test.com"))
    db.commit()

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=FREE, db=db)
    first = db.get(User, "user_x").last_active_at

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=FREE, db=db)
    assert db.get(User, "user_x").last_active_at == first


def test_activity_refreshes_once_stale(db: Session):
    db.add(User(id="user_x", email="x@test.com"))
    db.commit()
    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=FREE, db=db)

    stale = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - (
        _ACTIVITY_WRITE_INTERVAL + datetime.timedelta(minutes=1)
    )
    db.get(User, "user_x").last_active_at = stale
    db.commit()

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=FREE, db=db)
    assert db.get(User, "user_x").last_active_at > stale


def test_plan_change_beats_the_activity_throttle(db: Session):
    """An upgrade must land immediately, not wait out the throttle window."""
    db.add(User(id="user_x", email="x@test.com"))
    db.commit()
    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=FREE, db=db)

    ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=PRO, db=db)
    assert db.get(User, "user_x").plan == "pro"


# ─── Stripe reconciliation on plan change ──────────────────────────


def _scheduled(background: BackgroundTasks) -> list[tuple]:
    """(user_id, is_pro) for each reconciliation task queued on the response."""
    return [tuple(task.args) for task in background.tasks]


def test_downgrade_schedules_stripe_reconciliation(db: Session):
    """Losing Pro must stop the recurring transactions charge."""
    db.add(User(id="user_x", email="x@test.com", plan="pro"))
    db.commit()

    background = BackgroundTasks()
    ensure_user_synced(background, user_id="user_x", claims=FREE, db=db)

    assert _scheduled(background) == [("user_x", False)]


def test_upgrade_schedules_stripe_reconciliation(db: Session):
    db.add(User(id="user_x", email="x@test.com", plan="free"))
    db.commit()

    background = BackgroundTasks()
    ensure_user_synced(background, user_id="user_x", claims=PRO, db=db)

    assert _scheduled(background) == [("user_x", True)]


def test_unchanged_plan_schedules_nothing(db: Session):
    """Reconciling on every request would mean a Stripe round trip per page view."""
    db.add(User(id="user_x", email="x@test.com", plan="pro"))
    db.commit()

    background = BackgroundTasks()
    ensure_user_synced(background, user_id="user_x", claims=PRO, db=db)

    assert _scheduled(background) == []


def test_sync_failure_does_not_fail_the_request(db: Session):
    """The identity is already verified — a degraded sync beats a 500."""
    db.add(User(id="user_x", email="x@test.com"))
    db.commit()

    # A claims object that blows up the moment it is read.
    class Exploding(dict):
        def get(self, *_args, **_kwargs):
            raise RuntimeError("claims unavailable")

    assert (
        ensure_user_synced(BackgroundTasks(), user_id="user_x", claims=Exploding(), db=db)
        == "user_x"
    )


# ─── Legacy rows (the #70 lesson) ──────────────────────────────────


def test_pre_existing_rows_read_as_free_and_dormant(db: Session):
    """Rows written before this column existed have NULL for all three.

    NULL must never be mistaken for a fresh Pro user — the refresh sweep and
    the unsubscribe sweep both spend money on that reading.
    """
    db.execute(
        text("INSERT INTO users (id, email, name) VALUES ('user_legacy', 'l@test.com', 'Legacy')")
    )
    db.commit()

    legacy = db.get(User, "user_legacy")
    assert legacy.plan is None
    assert legacy.plan_synced_at is None
    assert legacy.last_active_at is None

    from app.core.entitlements import is_pro_plan

    assert is_pro_plan(legacy.plan) is False


def test_legacy_row_is_adopted_on_next_request(db: Session):
    db.execute(
        text("INSERT INTO users (id, email, name) VALUES ('user_legacy', 'l@test.com', 'Legacy')")
    )
    db.commit()

    ensure_user_synced(BackgroundTasks(), user_id="user_legacy", claims=PRO, db=db)

    adopted = db.get(User, "user_legacy")
    assert adopted.plan == "pro"
    assert adopted.last_active_at is not None


# ─── Returning from dormancy ───────────────────────────────────────


def test_a_returning_user_is_reconciled_even_though_their_plan_did_not_change(db: Session):
    """The other half of the dormancy sweep.

    The sweep unsubscribes anyone quiet for 30+ days, paying users included.
    Their plan never changes, so a plan-change-only trigger would leave a
    returning subscriber permanently cut off from their own transactions.
    """
    from app.services.stripe_subscriptions import DORMANT_AFTER

    db.add(
        User(
            id="user_x",
            email="x@test.com",
            plan="pro",
            last_active_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
            - (DORMANT_AFTER + datetime.timedelta(days=1)),
        )
    )
    db.commit()

    background = BackgroundTasks()
    ensure_user_synced(background, user_id="user_x", claims=PRO, db=db)

    assert _scheduled(background) == [("user_x", True)]


def test_a_merely_busy_user_is_not_reconciled(db: Session):
    """Reconciling on every quiet week would mean a Stripe round trip for
    anyone who takes a holiday."""
    db.add(
        User(
            id="user_x",
            email="x@test.com",
            plan="pro",
            last_active_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
            - datetime.timedelta(days=3),
        )
    )
    db.commit()

    background = BackgroundTasks()
    ensure_user_synced(background, user_id="user_x", claims=PRO, db=db)

    assert _scheduled(background) == []


def test_a_brand_new_user_is_not_treated_as_returning(db: Session):
    """NULL last_active_at means never seen — there is nothing to restore, and
    the plan-change trigger already covers their first request."""
    db.add(User(id="user_x", email="x@test.com", plan="pro"))
    db.commit()

    background = BackgroundTasks()
    ensure_user_synced(background, user_id="user_x", claims=PRO, db=db)

    assert _scheduled(background) == []
