"""Cost-per-user report: what the chat agent actually costs us.

``llm_calls`` has recorded per-call token usage since migration e5f8a2c4b7d1.
This script reads it to answer the question any tier or pricing decision
depends on: what does an active user cost us per month in LLM spend?

Bank-data provider fees are not covered yet; Plaid's are added with its sync
and refresh work. Run it before and after a model change to see the effect on
real data.

    cd backend && .venv/bin/python scripts/cost_report.py --days 30
    .venv/bin/python scripts/cost_report.py --since 2026-07-01 --user user_abc
    .venv/bin/python scripts/cost_report.py --rates my_rates.json

⚠️  The rate tables below are hand-maintained defaults, not an API. Verify them
against your Anthropic rate card before treating any number here as
authoritative — ``--rates`` takes a JSON file so you never have to edit code to
correct them.
"""

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.llm_call import LLMCall
from app.models.user import User

# ── Rate cards ──────────────────────────────────────────────────────
# USD per million tokens, matched by longest model-name prefix. Anthropic
# prices cache reads at 0.1x base input and 5-minute cache writes at 1.25x.
_MODEL_RATES: dict[str, dict[str, float]] = {
    "claude-opus": {"input": 15.00, "cache_read": 1.50, "cache_write": 18.75, "output": 75.00},
    "claude-sonnet": {"input": 3.00, "cache_read": 0.30, "cache_write": 3.75, "output": 15.00},
    "claude-haiku": {"input": 1.00, "cache_read": 0.10, "cache_write": 1.25, "output": 5.00},
}
_FALLBACK_RATE = {"input": 15.00, "cache_read": 1.50, "cache_write": 18.75, "output": 75.00}

_MILLION = Decimal(1_000_000)


def _rate_for(model: str | None) -> dict[str, float]:
    if not model:
        return _FALLBACK_RATE
    matches = [prefix for prefix in _MODEL_RATES if model.startswith(prefix)]
    if not matches:
        return _FALLBACK_RATE
    return _MODEL_RATES[max(matches, key=len)]


@dataclass
class Usage:
    """Token and cost totals for one grouping (a user, or the whole window)."""

    calls: int = 0
    errors: int = 0
    traces: set[str] = field(default_factory=set)
    threads: set[str] = field(default_factory=set)
    fresh_input: int = 0
    cache_read: int = 0
    cache_write: int = 0
    output: int = 0
    reasoning: int = 0
    cost: Decimal = Decimal(0)

    @property
    def turns(self) -> int:
        """A turn is one agent run — many model calls share a trace_id."""
        return len(self.traces)

    @property
    def cost_per_turn(self) -> Decimal:
        return self.cost / self.turns if self.turns else Decimal(0)

    @property
    def cache_hit_rate(self) -> float:
        total_in = self.fresh_input + self.cache_read + self.cache_write
        return self.cache_read / total_in if total_in else 0.0


def _detail(value, key: str) -> int:
    """Read one counter out of a *_token_details JSONB blob."""
    if not isinstance(value, dict):
        return 0
    return int(value.get(key) or 0)


def _split_tokens(row: LLMCall) -> tuple[int, int, int, int]:
    """(fresh_input, cache_read, cache_write, output) for one call."""
    cache_read = _detail(row.input_token_details, "cache_read")
    cache_write = _detail(row.input_token_details, "cache_creation")
    # LangChain's input_tokens is the total, cache included — subtract to get
    # the tokens we actually paid full price for.
    fresh = max((row.prompt_tokens or 0) - cache_read - cache_write, 0)
    return fresh, cache_read, cache_write, row.completion_tokens or 0


def _row_cost(row: LLMCall) -> Decimal:
    fresh, cache_read, cache_write, output = _split_tokens(row)
    rate = _rate_for(row.model)
    return (
        Decimal(fresh) * Decimal(str(rate["input"]))
        + Decimal(cache_read) * Decimal(str(rate["cache_read"]))
        + Decimal(cache_write) * Decimal(str(rate["cache_write"]))
        + Decimal(output) * Decimal(str(rate["output"]))
    ) / _MILLION


def _accumulate(usage: Usage, row: LLMCall) -> None:
    usage.calls += 1
    if row.status != "success":
        usage.errors += 1
    if row.trace_id:
        usage.traces.add(row.trace_id)
    if row.thread_id:
        usage.threads.add(row.thread_id)

    fresh, cache_read, cache_write, output = _split_tokens(row)
    usage.fresh_input += fresh
    usage.cache_read += cache_read
    usage.cache_write += cache_write
    usage.output += output
    usage.reasoning += _detail(row.output_token_details, "reasoning")
    usage.cost += _row_cost(row)


def _fmt_money(value: Decimal) -> str:
    return f"${value:,.2f}"


def _fmt_tokens(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}k"
    return str(value)


def _percentile(values: list[Decimal], pct: float) -> Decimal:
    if not values:
        return Decimal(0)
    ordered = sorted(values)
    index = min(int(pct * len(ordered)), len(ordered) - 1)
    return ordered[index]


def _print_table(headers: list[str], rows: list[list[str]]) -> None:
    if not rows:
        print("  (no rows)")
        return
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    # First column left-aligned (identifiers), the rest right-aligned (numbers).
    def line(cells: list[str]) -> str:
        out = [cells[0].ljust(widths[0])]
        out += [cells[i].rjust(widths[i]) for i in range(1, len(cells))]
        return "  ".join(out)

    print("  " + line(headers))
    print("  " + "-" * (sum(widths) + 2 * (len(widths) - 1)))
    for row in rows:
        print("  " + line(row))


def build_report(since: datetime, until: datetime, only_user: str | None) -> None:
    days = max((until - since).days, 1)

    with SessionLocal() as db:
        query = select(LLMCall).where(LLMCall.created_at >= since, LLMCall.created_at < until)
        if only_user:
            query = query.where(LLMCall.user_id == only_user)
        calls = db.execute(query).scalars().all()

        emails = dict(db.execute(select(User.id, User.email)).all())

    overall = Usage()
    per_user: dict[str, Usage] = defaultdict(Usage)
    per_trace: dict[str, Decimal] = defaultdict(Decimal)
    models: set[str] = set()

    for row in calls:
        _accumulate(overall, row)
        _accumulate(per_user[row.user_id or "(unattributed)"], row)
        if row.model:
            models.add(row.model)
        if row.trace_id:
            per_trace[row.trace_id] += _row_cost(row)

    print()
    print(f"Cost report  {since.date()} → {until.date()}  ({days} days)")
    print("=" * 78)

    # ── LLM ──────────────────────────────────────────────────────────
    print()
    print("LLM (chat agent)")
    print(f"  models seen:      {', '.join(sorted(models)) or '(none)'}")
    print(f"  calls:            {overall.calls:,}   ({overall.errors:,} errored)")
    print(f"  turns:            {overall.turns:,}   across {len(overall.threads):,} threads")
    print(f"  users:            {len(per_user):,}")
    print(
        f"  tokens in:        {_fmt_tokens(overall.fresh_input)} fresh / "
        f"{_fmt_tokens(overall.cache_read)} cache-read / "
        f"{_fmt_tokens(overall.cache_write)} cache-write "
        f"({overall.cache_hit_rate:.0%} of input served from cache)"
    )
    print(
        f"  tokens out:       {_fmt_tokens(overall.output)} "
        f"(of which {_fmt_tokens(overall.reasoning)} reasoning)"
    )
    print(f"  total cost:       {_fmt_money(overall.cost)}")

    if per_trace:
        turn_costs = list(per_trace.values())
        print(
            f"  cost per turn:    p50 {_fmt_money(_percentile(turn_costs, 0.50))}   "
            f"p95 {_fmt_money(_percentile(turn_costs, 0.95))}   "
            f"max {_fmt_money(max(turn_costs))}"
        )

    # ── Per user ─────────────────────────────────────────────────────
    print()
    print("Per user (monthly figure is the window's LLM spend scaled to 30 days)")
    print()

    rows = []
    for user_id, usage in sorted(per_user.items(), key=lambda kv: kv[1].cost, reverse=True):
        llm_monthly = usage.cost / Decimal(days) * Decimal(30)
        rows.append(
            [
                (emails.get(user_id) or user_id)[:34],
                str(usage.turns),
                _fmt_money(usage.cost),
                _fmt_money(usage.cost_per_turn),
                _fmt_money(llm_monthly),
            ]
        )

    _print_table(["user", "turns", "llm $", "$/turn", "llm $/mo"], rows)

    # ── Bottom line ──────────────────────────────────────────────────
    llm_monthly_total = overall.cost / Decimal(days) * Decimal(30)
    print()
    print("Estimated run-rate")
    print("-" * 78)
    print(f"  LLM:              {_fmt_money(llm_monthly_total)}/mo")
    if per_user:
        per_head = llm_monthly_total / Decimal(len(per_user))
        print(f"  Per user:         {_fmt_money(per_head)}/mo  across {len(per_user)} user(s)")
    print()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--days", type=int, default=30, help="window size, ending now (default 30)")
    parser.add_argument("--since", type=date.fromisoformat, help="start date (YYYY-MM-DD)")
    parser.add_argument("--until", type=date.fromisoformat, help="end date, exclusive")
    parser.add_argument("--user", help="restrict the LLM figures to one Clerk user id")
    parser.add_argument("--rates", type=Path, help="JSON file overriding the built-in rate cards")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    until = (
        datetime.combine(args.until, datetime.min.time(), tzinfo=UTC)
        if args.until
        else datetime.now(UTC)
    )
    since = (
        datetime.combine(args.since, datetime.min.time(), tzinfo=UTC)
        if args.since
        else until - timedelta(days=args.days)
    )

    rates = json.loads(args.rates.read_text()) if args.rates else {}
    if "models" in rates:
        _MODEL_RATES.update(rates["models"])

    build_report(since, until, args.user)


if __name__ == "__main__":
    main()
