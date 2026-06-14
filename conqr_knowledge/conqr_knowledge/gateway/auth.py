"""Principal resolution.

Opaque ConqrAI tokens map to principals from a secret-ref mapping (a JSON file
referenced by ``CK_PRINCIPALS_FILE`` — never literals in code). Real ConqrAI
IdP/JWT integration is a later sprint; the resolver interface stays the same.
Apps/agents hold ConqrAI tokens; they never receive a RAGFlow key.
"""

from __future__ import annotations

import json
import os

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
    """Resolve an opaque bearer token to a :class:`Principal`.

    The token map is loaded from a secret-ref JSON file shaped as
    ``{"<token>": {"tenant_id": ..., "user_id": ..., "clearance": ..., ...}}``.
    An unknown token fails closed (``AuthError``) — there is no anonymous or
    default principal.
    """

    def __init__(self, token_map: dict[str, Principal]):
        self._map = dict(token_map)

    def __len__(self) -> int:  # used by main.py fail-fast
        return len(self._map)

    @classmethod
    def from_mapping(cls, mapping: dict) -> StaticPrincipalResolver:
        return cls({token: Principal(**cfg) for token, cfg in mapping.items()})

    @classmethod
    def from_file(cls, path: str) -> StaticPrincipalResolver:
        with open(path, encoding="utf-8") as fh:
            return cls.from_mapping(json.load(fh))

    @classmethod
    def from_env(cls, env_var: str = "CK_PRINCIPALS_FILE") -> StaticPrincipalResolver:
        path = os.environ.get(env_var)
        if not path:
            return cls({})
        return cls.from_file(path)

    def resolve(self, token: str) -> Principal:
        principal = self._map.get(token)
        if principal is None:
            raise AuthError("invalid or expired token")
        return principal
