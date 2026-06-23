from sqlalchemy.orm import Session

from app.core.database import get_db


def test_get_db_yields_session_and_closes():
    gen = get_db()
    session = next(gen)
    assert isinstance(session, Session)
    # Exhausting the generator runs the finally: block (db.close()).
    gen.close()
