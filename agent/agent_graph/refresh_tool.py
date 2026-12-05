"""The agent's one write-ish tool: ask the user's bank for fresh data.

Everything else the model can do is a read. This tool does not write either —
it asks the backend to ask the bank-data provider — but it is the one tool
that *spends money*, so it is built to make that hard to do twice:

* it takes **no arguments**. The user it acts for is closed over from the
  verified auth context, exactly like ``sql_tool``, so the model cannot aim it
  at another user, and there is no knob for it to turn to force a re-refresh;
* the spend guards (TTL, claim-before-call) live in the backend
  (``services/refresh.py``), not here, so calling this ten times can cost no
  more than one round of provider calls. Until the Plaid refresh is built the
  backend reports refreshing as unavailable, and the tool says so;
* it reports asks, not answers. The provider replies asynchronously by
  webhook, so a successful call means "in flight", and the tool description
  says so — the model must not re-query and present stored numbers as
  refreshed.
"""

import json

import httpx
from langchain_core.tools import BaseTool, tool

from agent_graph.config import settings

_REFRESH_PATH = "/internal/refresh"
# Generous connect, short read: the backend only claims rows and fires
# provider requests, it does not wait for the data to come back.
_REQUEST_TIMEOUT = httpx.Timeout(20.0, connect=5.0)


def build_refresh_tool(user_id: str) -> BaseTool:
    """Build the refresh tool bound to the authenticated caller's identity."""
    base_url = settings.BACKEND_INTERNAL_URL.rstrip("/")
    token = settings.INTERNAL_API_TOKEN

    @tool
    def refresh_bank_data() -> str:
        """Ask the user's bank(s) for updated balances and transactions.

        Use when the user asks to refresh, update, re-sync, or "check again for"
        their accounts or transactions, or when they say recent activity is
        missing and the stored data genuinely ends earlier than it should.

        This is asynchronous. It asks the bank and returns immediately; new data
        typically lands within a few minutes, and you CANNOT see it in this
        turn. Never re-run a query afterwards and present the stored numbers as
        refreshed, and never say the refresh finished.

        Each account is asked at most once per 24 hours. If nothing was due the
        result says so and gives retry_after_minutes — report that honestly
        instead of calling this again. Call it at most once per turn.

        Returns JSON: {"status": ..., "balances_requested": n,
        "transactions_requested": n, "accounts": n, "retry_after_minutes": n}.
        """
        if not token:
            return json.dumps(
                {
                    "status": "unavailable",
                    "error": "Refreshing is not configured for this deployment.",
                }
            )

        try:
            response = httpx.post(
                f"{base_url}{_REFRESH_PATH}",
                headers={"X-Internal-Token": token, "Content-Type": "application/json"},
                json={"user_id": user_id},
                timeout=_REQUEST_TIMEOUT,
            )
            response.raise_for_status()
        except httpx.TimeoutException:
            # Ambiguous: the backend may already have asked the provider. Say so
            # rather than inviting a retry that the TTL would refuse anyway.
            return json.dumps(
                {
                    "status": "unknown",
                    "error": "The refresh request timed out; it may still have been sent. "
                    "Do not retry in this turn.",
                }
            )
        except httpx.HTTPStatusError as exc:
            return json.dumps(
                {
                    "status": "unavailable",
                    "error": f"The refresh service returned HTTP {exc.response.status_code}.",
                }
            )
        except httpx.RequestError:
            return json.dumps(
                {
                    "status": "unavailable",
                    "error": "The refresh service is temporarily unreachable.",
                }
            )

        try:
            result = response.json()
        except ValueError:
            return json.dumps(
                {"status": "unavailable", "error": "The refresh service returned an invalid reply."}
            )
        if not isinstance(result, dict):
            return json.dumps(
                {
                    "status": "unavailable",
                    "error": "The refresh service returned an unexpected reply.",
                }
            )

        return json.dumps({"status": _status_for(result), **result})

    return refresh_bank_data


def _status_for(result: dict) -> str:
    """Name the outcome so the model does not have to infer it from counts.

    The distinction that matters: "nothing was due because your data is already
    fresh" is not the same answer as "you have no accounts to refresh", and
    neither is "we asked".

    ``already_fresh`` requires a wait to report. Without one, nothing was due
    for some other reason (an unsubscribed transaction feed, say) — calling that
    "refreshed recently" would put a false statement in the model's mouth, so it
    gets its own neutral status instead.
    """
    if not result.get("provider_configured", True):
        return "unavailable"
    if not result.get("accounts"):
        return "no_accounts"
    if result.get("balances_requested") or result.get("transactions_requested"):
        return "requested"
    if result.get("retry_after_minutes"):
        return "already_fresh"
    return "nothing_due"
