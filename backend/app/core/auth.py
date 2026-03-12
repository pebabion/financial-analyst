from fastapi import Depends, HTTPException, Request, status


def get_current_user_id(request: Request) -> str:
    """Extract and validate the Clerk session from the request.

    In production, use Clerk's JWT verification. This is a simplified version
    that reads the user ID from the session claims.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )
    # TODO: Verify JWT with Clerk's public keys in production
    # For now, extract the token for downstream use
    return auth_header.removeprefix("Bearer ")


CurrentUserId = Depends(get_current_user_id)
