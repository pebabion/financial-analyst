from app.models.user import User


def test_user_model_tablename() -> None:
    assert User.__tablename__ == "users"


def test_user_model_columns() -> None:
    columns = {c.name for c in User.__table__.columns}
    assert columns == {"id", "email", "name"}
