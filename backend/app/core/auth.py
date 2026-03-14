import json
from base64 import urlsafe_b64decode

from fastapi import Depends, HTTPException, Request, status


def get_current_user_id(request: Request) -> str:
    """Extract the Clerk user ID (sub claim) from the JWT in the Authorization header.

    TODO: Verify JWT signature with Clerk's public keys in production.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )
    token = auth_header.removeprefix("Bearer ")
    try:
        payload_b64 = token.split(".")[1]
        # Add padding for base64 decoding
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = json.loads(urlsafe_b64decode(payload_b64))
        return payload["sub"]
    except (IndexError, KeyError, ValueError, json.JSONDecodeError) as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        ) from e


CurrentUserId = Depends(get_current_user_id)
