from unittest.mock import MagicMock, patch

from sqlalchemy.orm import Session

from app.core.auth import ensure_user_synced
from app.models.user import User


def test_returns_existing_user(db: Session):
    user = User(id="user_existing", email="existing@test.com", name="Existing")
    db.add(user)
    db.commit()

    result = ensure_user_synced(user_id="user_existing", db=db)
    assert result == "user_existing"


@patch("app.core.auth._clerk")
def test_syncs_new_user_from_clerk(mock_clerk, db: Session):
    mock_email = MagicMock()
    mock_email.id = "email_1"
    mock_email.email_address = "new@test.com"

    mock_user = MagicMock()
    mock_user.email_addresses = [mock_email]
    mock_user.primary_email_address_id = "email_1"
    mock_user.first_name = "Test"
    mock_user.last_name = "User"

    mock_clerk.users.get.return_value = mock_user

    result = ensure_user_synced(user_id="user_new", db=db)
    assert result == "user_new"

    saved = db.query(User).filter(User.id == "user_new").first()
    assert saved is not None
    assert saved.email == "new@test.com"
    assert saved.name == "Test User"


@patch("app.core.auth._clerk")
def test_handles_clerk_api_failure(mock_clerk, db: Session):
    mock_clerk.users.get.side_effect = Exception("API down")

    result = ensure_user_synced(user_id="user_fail", db=db)
    assert result == "user_fail"

    # User should not be saved
    assert db.query(User).filter(User.id == "user_fail").first() is None


@patch("app.core.auth._clerk")
def test_syncs_user_without_email(mock_clerk, db: Session):
    mock_user = MagicMock()
    mock_user.email_addresses = []
    mock_user.first_name = None
    mock_user.last_name = None

    mock_clerk.users.get.return_value = mock_user

    result = ensure_user_synced(user_id="user_noemail", db=db)
    assert result == "user_noemail"

    saved = db.query(User).filter(User.id == "user_noemail").first()
    assert saved is not None
    assert saved.email == ""
    assert saved.name is None
