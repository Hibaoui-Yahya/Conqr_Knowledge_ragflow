"""Conqr Knowledge Gateway MCP surface.

Exposes retrieval to ConqrAI agents as an MCP tool that runs through the SAME
governed path as the REST API (``gateway.retrieve``) — mandatory tenant /
lifecycle / sensitivity / visibility filters always applied. This is the only
MCP an agent may use; RAGFlow's own MCP server stays private and unexposed.

The tool surface deliberately exposes ONLY narrowing inputs (question,
product_scope, source_owner, source_type, tags, top_k, thresholds). There is no
parameter through which an agent can set tenant_id, visibility, sensitivity,
owner, team or workspace_id — those come from the authenticated Principal.
"""

from conqr_knowledge.mcp.tools import GatewayMCP, RetrieveToolError, knowledge_retrieve

__all__ = ["GatewayMCP", "RetrieveToolError", "knowledge_retrieve"]
