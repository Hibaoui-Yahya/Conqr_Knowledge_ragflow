"""Conqr Knowledge Gateway — the brokered, governed retrieval path.

Apps/agents/eval call the Gateway; the Gateway holds RAGFlow credentials,
injects mandatory isolation filters (tenant/sensitivity/lifecycle) plus
per-scope visibility conditions, and normalizes citations. Nothing else calls
RAGFlow's `/api/v1/retrieval` directly.
"""
