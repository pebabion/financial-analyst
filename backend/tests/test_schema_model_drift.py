"""Drift-lock: the pydantic wire schemas must stay serializable from the ORM
models that back them.

Two invariants, each a whole class of prod 500s:
1. Every schema field is backed by a model column (a schema keeping a field
   the model dropped is exactly the 2026-07 incident).
2. A nullable column may only feed an Optional schema field — the first NULL
   row otherwise explodes at response-serialization time.
"""

import types
import typing

import pytest

from app.models.banking import Account, Balance, Enrollment, Transaction
from app.schemas.banking import (
    AccountResponse,
    BalanceResponse,
    EnrollmentResponse,
    TransactionResponse,
)

# (wire schema, ORM model, schema fields computed in the endpoint rather than
# read off a same-named column)
PAIRS = [
    (TransactionResponse, Transaction, set()),
    (BalanceResponse, Balance, set()),
    (AccountResponse, Account, {"institution"}),
    (EnrollmentResponse, Enrollment, {"state", "recovery_action"}),
]

IDS = [schema.__name__ for schema, _, _ in PAIRS]


def _accepts_none(annotation) -> bool:
    if annotation is type(None):
        return True
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        return type(None) in typing.get_args(annotation)
    return False


@pytest.mark.parametrize(("schema", "model", "computed"), PAIRS, ids=IDS)
def test_every_schema_field_is_backed_by_a_column(schema, model, computed):
    columns = {c.name for c in model.__table__.columns}
    for name in schema.model_fields:
        if name in computed:
            continue
        assert name in columns, (
            f"{schema.__name__}.{name} has no backing column on {model.__tablename__} — "
            "the endpoint will crash reading a nonexistent attribute"
        )


@pytest.mark.parametrize(("schema", "model", "computed"), PAIRS, ids=IDS)
def test_nullable_columns_only_feed_optional_fields(schema, model, computed):
    columns = {c.name: c for c in model.__table__.columns}
    for name, field in schema.model_fields.items():
        if name in computed:
            continue
        if columns[name].nullable:
            assert _accepts_none(field.annotation), (
                f"{model.__tablename__}.{name} is nullable but {schema.__name__}.{name} "
                "rejects None — the first NULL row 500s at serialization"
            )
