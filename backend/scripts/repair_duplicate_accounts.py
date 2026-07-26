"""Preview or repair duplicate logical accounts created by provider metadata drift.

Examples:

    cd backend
    uv run python scripts/repair_duplicate_accounts.py candidates --user-email me@example.com
    uv run python scripts/repair_duplicate_accounts.py merge \
      --canonical-account acc_original --duplicate-account acc_new
    uv run python scripts/repair_duplicate_accounts.py merge \
      --canonical-account acc_original --duplicate-account acc_new --apply

``merge`` is a dry run unless ``--apply`` is explicitly supplied.
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.database import SessionLocal
from app.models.user import User
from app.services.account_reconciliation import (
    find_duplicate_candidates,
    merge_duplicate_accounts,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    candidates = commands.add_parser("candidates", help="list high-confidence pairs")
    user = candidates.add_mutually_exclusive_group()
    user.add_argument("--user-id")
    user.add_argument("--user-email")
    candidates.add_argument("--enrollment-id")

    merge = commands.add_parser("merge", help="preview or apply one explicit merge")
    merge.add_argument("--canonical-account", required=True)
    merge.add_argument("--duplicate-account", required=True)
    merge.add_argument(
        "--apply",
        action="store_true",
        help="commit the merge; omitted means dry run",
    )
    return parser


def main() -> None:
    args = _parser().parse_args()
    with SessionLocal() as db:
        if args.command == "candidates":
            user_id = args.user_id
            if args.user_email:
                row = db.query(User.id).filter(User.email == args.user_email).one_or_none()
                if row is None:
                    raise SystemExit(f"No user found for {args.user_email}")
                user_id = row[0]
            rows = find_duplicate_candidates(
                db,
                user_id=user_id,
                enrollment_id=args.enrollment_id,
            )
            print(json.dumps([asdict(row) for row in rows], indent=2, default=str))
            return

        report = merge_duplicate_accounts(
            db,
            canonical_account_id=args.canonical_account,
            duplicate_account_id=args.duplicate_account,
            apply=args.apply,
        )
        print(json.dumps(report.to_dict(), indent=2, default=str))
        if not args.apply:
            print("\nDry run only. Re-run with --apply after verifying these account ids.")


if __name__ == "__main__":
    main()
