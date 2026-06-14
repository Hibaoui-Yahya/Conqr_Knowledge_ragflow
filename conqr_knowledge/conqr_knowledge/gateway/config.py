"""Per-tenant RAGFlow target registry.

Loaded from a secret-ref mount (a JSON file path in `CK_TENANTS_FILE`) — never
literals in code. Requesting an unconfigured tenant fails fast (no silent
fallback to a wrong target).
"""

from __future__ import annotations

import json
import os

from conqr_knowledge.gateway.models import RagflowTarget


class TenantNotConfigured(Exception):
    pass


class TenantRegistry:
    def __init__(self, targets: dict[str, RagflowTarget]):
        self._targets = dict(targets)

    def __len__(self) -> int:  # used by main.py fail-fast
        return len(self._targets)

    @classmethod
    def from_mapping(cls, mapping: dict) -> TenantRegistry:
        return cls({tid: RagflowTarget(**cfg) for tid, cfg in mapping.items()})

    @classmethod
    def from_file(cls, path: str) -> TenantRegistry:
        with open(path, encoding="utf-8") as fh:
            return cls.from_mapping(json.load(fh))

    @classmethod
    def from_env(cls, env_var: str = "CK_TENANTS_FILE") -> TenantRegistry:
        path = os.environ.get(env_var)
        if not path:
            return cls({})
        return cls.from_file(path)

    def get(self, tenant_id: str) -> RagflowTarget:
        target = self._targets.get(tenant_id)
        if target is None:
            raise TenantNotConfigured(f"no RAGFlow target configured for tenant '{tenant_id}'")
        return target
