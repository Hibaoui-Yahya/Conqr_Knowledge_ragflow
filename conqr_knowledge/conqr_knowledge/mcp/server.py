"""FastMCP server exposing the Gateway retrieve tool to ConqrAI agents.

Run:
    python -m conqr_knowledge.mcp.server                 # stdio (local agent)
    CK_MCP_TRANSPORT=streamable-http python -m conqr_knowledge.mcp.server

The ``mcp`` package is imported lazily so the rest of conqr_knowledge (and its
offline test suite) does not depend on it. Install with the extra:
    pip install ".[mcp]"

Authentication: each call needs a ConqrAI bearer token that maps to a Principal.
Over the HTTP transport the token is read from the ``Authorization`` header per
request (per-agent identity). Over stdio (single local agent) it falls back to
``CK_MCP_PRINCIPAL_TOKEN``. There is no anonymous access — a missing/invalid
token returns a tool error, never results.
"""

from __future__ import annotations

import os

from conqr_knowledge.gateway.audit import AuditLogger
from conqr_knowledge.gateway.auth import StaticPrincipalResolver
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.ragflow_client import HttpRagflowClient
from conqr_knowledge.mcp.tools import GatewayMCP, RetrieveToolError


def build_default_gateway() -> GatewayMCP:
    """Wire the MCP gateway from env / secret-ref files (same sources as REST)."""
    return GatewayMCP(
        TenantRegistry.from_env(),
        StaticPrincipalResolver.from_env(),
        HttpRagflowClient(),
        audit=AuditLogger(channel="mcp"),
    )


def _token_from_context(mcp, default_token: str | None) -> str | None:
    """Best-effort read of the per-request bearer token from the MCP context.

    Falls back to ``default_token`` (stdio / single-agent). Defensive against
    FastMCP version differences in how the HTTP request is exposed.
    """
    try:
        ctx = mcp.get_context()
        request = getattr(getattr(ctx, "request_context", None), "request", None)
        headers = getattr(request, "headers", None)
        if headers:
            auth = headers.get("authorization") or headers.get("Authorization")
            if auth and auth.lower().startswith("bearer "):
                return auth.split(None, 1)[1].strip()
    except Exception:  # noqa: BLE001 - context not available (e.g. stdio): use default
        pass
    return default_token


def build_mcp_server(gateway: GatewayMCP | None = None, *, default_token: str | None = None):
    """Build a FastMCP server exposing the governed ``knowledge_retrieve`` tool."""
    from mcp.server.fastmcp import FastMCP  # lazy import

    gateway = gateway or build_default_gateway()
    default_token = default_token if default_token is not None else os.environ.get("CK_MCP_PRINCIPAL_TOKEN")
    mcp = FastMCP("conqr-knowledge")

    @mcp.tool()
    def knowledge_retrieve(
        question: str,
        product_scope: list[str] | None = None,
        source_owner: list[str] | None = None,
        source_type: list[str] | None = None,
        tags: list[str] | None = None,
        top_k: int = 10,
        similarity_threshold: float = 0.30,
        vector_similarity_weight: float = 0.3,
    ) -> dict:
        """Retrieve tenant-isolated, filtered, cited knowledge through the Conqr
        Knowledge Gateway. The caller's tenant, visibility and sensitivity scope
        are derived from its authenticated identity and cannot be set here.
        Returns {status, total, answerable, results[], citations[]}; status
        'insufficient_evidence' means the retrieved evidence does not answer the
        question (or none was found) — answer that you don't have enough information.
        """
        token = _token_from_context(mcp, default_token)
        try:
            return gateway.retrieve(
                token=token,
                question=question,
                product_scope=product_scope,
                source_owner=source_owner,
                source_type=source_type,
                tags=tags,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                vector_similarity_weight=vector_similarity_weight,
            )
        except RetrieveToolError as exc:
            # Surfaced to the agent as a tool error — never as silent results.
            raise ValueError(str(exc)) from exc

    return mcp


def main() -> None:  # pragma: no cover - runtime entrypoint
    transport = os.environ.get("CK_MCP_TRANSPORT", "stdio")
    build_mcp_server().run(transport=transport)


if __name__ == "__main__":  # pragma: no cover
    main()
