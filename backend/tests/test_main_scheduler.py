"""Units for the separate maintenance worker."""

from datetime import UTC, datetime, time
from unittest.mock import MagicMock, patch

from app.maintenance_worker import MAINTENANCE_AT_UTC, run_cost_maintenance, seconds_until


class TestSecondsUntil:
    def test_later_today(self):
        now = datetime(2026, 7, 23, 10, 0, tzinfo=UTC)
        assert seconds_until(time(hour=12, minute=30), now) == 2.5 * 3600

    def test_wraps_to_tomorrow_when_already_past(self):
        now = datetime(2026, 7, 23, 13, 0, tzinfo=UTC)
        assert seconds_until(time(hour=12, minute=30), now) == 23.5 * 3600

    def test_exact_boundary_schedules_tomorrow(self):
        now = datetime(2026, 7, 23, 12, 30, tzinfo=UTC)
        assert seconds_until(time(hour=12, minute=30), now) == 24 * 3600

    def test_configured_refresh_time(self):
        assert time(hour=12, minute=30) == MAINTENANCE_AT_UTC


class TestCostMaintenanceWorker:
    """Each daily job bounds provider spend, so none may skip another."""

    def test_runs_every_job(self):
        first, second = MagicMock(), MagicMock()
        with patch("app.maintenance_worker.JOBS", [("a", first), ("b", second)]):
            run_cost_maintenance()
        first.assert_called_once()
        second.assert_called_once()

    def test_a_failing_job_never_skips_the_rest_or_kills_the_worker(self):
        broken = MagicMock(side_effect=RuntimeError("provider down"))
        after = MagicMock()
        with patch("app.maintenance_worker.JOBS", [("broken", broken), ("after", after)]):
            run_cost_maintenance()  # must not raise
        after.assert_called_once()
