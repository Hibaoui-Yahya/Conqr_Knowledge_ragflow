"""Principal resolution.

Sprint-2 placeholder: opaque ConqrAI tokens map to principals from a secret-ref
mapping. Real ConqrAI IdP/JWT integration is a later sprint. Apps hold ConqrAI
tokens; they never receive a RAGFlow key.
"""

from __future__ import annotations

from conqr_knowledge.gateway.models import Principal


class AuthError(Exception):
    pass


def parse_bearer(authorization: str | None) -> str:
    """Extract the token from an `Authorization: Bearer <token>` header."""
    if not authorization:
        raise AuthError("missing Authorization header")
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthError("malformed Authorization header (expected 'Bearer <token>')")
    return parts[1].strip()


class StaticPrincipalResolver:
    def __init__(self, token_map: dict[str, Principal]):
        self._map = dict(token_map)

    def resolve(self, token: str) -> Principal:
        principal = self._map.get(token)
        if principal is None:
            raise AuthError("invalid or expired token")
        return principal
