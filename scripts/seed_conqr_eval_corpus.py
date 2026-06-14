#!/usr/bin/env python
"""Seed a synthetic ConqrAI eval corpus into a live RAGFlow and map placeholder IDs.

Covers every dimension the eval set exercises: native Conqr Knowledge docs, manual
notes, agent-specific KB, external pages (Confluence/Notion/Drive/SharePoint/website/
external KB), confidential/restricted sensitivity, draft/in_review/deprecated/published
lifecycle, two tenants, and two workspaces.

Pipeline (live): create/reuse KB -> upload synthetic text docs -> parse -> wait for
indexing -> apply **validated** metadata through the product layer
(`conqr_knowledge.metadata.validate_metadata` -> the Gateway's RAGFlow client, i.e.
NOT a raw bypass) -> fetch real doc/chunk IDs -> write a placeholder->real id map ->
print distributions.

`--dry-run` (offline, no RAGFlow): validates every synthetic doc's metadata through
the product layer, prints the planned distributions, and writes a PENDING id map.
This is what runs in CI / on the dev host.

NEVER uses real customer data — all content is synthetic and clearly fictional.
Idempotent: reuses the KB by name and skips re-uploading documents that already exist.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

from conqr_knowledge.metadata import (
    MetadataValidationError,
    to_meta_fields,
    validate_metadata,
)

EVAL_TEAM = "eval_team"  # must match run_baseline's positive-requester convention
EVAL_WS = "eval_ws"
CREATED_BY = "eval_seed"


def _doc(doc_id, chunks, title, text, **meta):
    base = {"created_by": CREATED_BY}
    base.update(meta)
    return {"doc": doc_id, "chunks": chunks, "title": title, "text": text, "meta": base}


# --- Synthetic corpus (placeholder ids align with conqrai_retrieval_eval.json) ---
# All content is fictional. Team-/workspace-visible POSITIVE docs use EVAL_TEAM/EVAL_WS
# so run_baseline's entitled principal can retrieve them; isolation-leak targets use
# other tenants/workspaces/teams or non-published lifecycle so they must NOT be returned.
CORPUS = [
    # ---- standalone native Conqr Knowledge (tenant_standalone) ----
    _doc(
        "doc_ck_admin_guide",
        ["chk_ck_admin_guide_overview_01"],
        "Conqr Knowledge Admin Guide",
        "The standalone admin guide covers KB creation, member roles, validation, and retrieval settings inside Conqr Knowledge.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_ck_vendor_sla_pdf",
        ["chk_ck_vendor_sla_response_times_01"],
        "Vendor SLA (uploaded)",
        "P1 incidents: 1h response and 4h resolution. P2 incidents: 4h response and 1 business day resolution.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="uploaded_file",
        sync_mode="manual_import",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="confidential",
    ),
    _doc(
        "doc_ck_manual_db_rotation",
        ["chk_ck_manual_db_rotation_01"],
        "Manual note: staging DB credential rotation",
        "Rotate staging database credentials every 90 days and update the secrets manager entry.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="manual_note",
        sync_mode="native",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="internal",
    ),
    _doc(
        "doc_ck_agent_support_triage",
        ["chk_ck_agent_support_triage_tools_01"],
        "Agent KB: support triage tools",
        "The support triage agent may call ticket lookup, KB search, and order status. It may not issue refunds.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="agent_knowledge",
        sync_mode="native",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    _doc(
        "doc_ck_refund_procedure",
        ["chk_ck_refund_procedure_steps_01"],
        "Internal procedure: customer refund (published)",
        "Verify the order, confirm refund eligibility, get lead approval over EUR 500, then process via the billing console.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
        version=3,
    ),
    # ---- lifecycle isolation targets (must NOT surface under published-only) ----
    _doc(
        "doc_ck_refund_procedure_draft",
        [],
        "Partial-refund cancellation-fee schedule (DRAFT)",
        "DRAFT proposal for a new partial-refund cancellation-fee schedule. No published "
        "document covers cancellation fees; this revision is not yet approved for retrieval.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="draft",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_ck_remote_work_inreview",
        [],
        "Remote-work allowance procedure (IN REVIEW)",
        "Updated remote-work allowance procedure currently in review. Not yet published.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="in_review",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_ck_vpn_deprecated",
        [],
        "Old VPN setup guide (DEPRECATED)",
        "Deprecated VPN setup guide. Superseded; excluded from default retrieval.",
        tenant_id="tenant_standalone",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="deprecated",
        visibility="tenant",
        sensitivity="internal",
    ),
    # ---- external sources (tenant_demo) ----
    _doc(
        "doc_cf_arch_overview",
        ["chk_cf_arch_overview_tiers_01"],
        "Confluence: system architecture overview",
        "Three tiers: web, API, and async workers, backed by Postgres and an object store.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="confluence",
        source_type="confluence_page",
        sync_mode="pull",
        source_id="CONF-12345",
        source_url="https://example.atlassian.net/wiki/spaces/ARCH/pages/12345",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    _doc(
        "doc_nt_roadmap",
        ["chk_nt_roadmap_q3_01"],
        "Notion: product roadmap",
        "Q3 focuses on standalone Conqr Knowledge GA and external connectors.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="notion",
        source_type="notion_page",
        sync_mode="scheduled",
        source_id="notion-abc123",
        source_url="https://www.notion.so/abc123",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    _doc(
        "doc_sp_msa_2026",
        ["chk_sp_msa_2026_location_01"],
        "SharePoint: signed MSA 2026",
        "The signed MSA (2026) is stored in the Legal SharePoint library under Contracts/Active.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="sharepoint",
        source_type="sharepoint_doc",
        sync_mode="pull",
        source_id="sp-doc-7788",
        source_url="https://example.sharepoint.com/sites/Legal/Contracts/MSA-2026.pdf",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="confidential",
    ),
    _doc(
        "doc_gd_board_deck_q2",
        ["chk_gd_board_deck_q2_summary_01"],
        "Google Drive: Q2 board deck",
        "The Q2 board deck summarizes ARR growth, churn drivers, and the standalone Conqr Knowledge GA plan.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="google_drive",
        source_type="drive_file",
        sync_mode="pull",
        source_id="gdrive-1AbCxyz",
        source_url="https://drive.google.com/file/d/1AbCxyz/view",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="confidential",
    ),
    _doc(
        "doc_web_rate_limits",
        ["chk_web_rate_limits_01"],
        "Website: API rate limits",
        "The default rate limit is 60 requests per minute per API key, with burst up to 120.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="website",
        source_type="website_page",
        sync_mode="scheduled",
        source_id="https://docs.example.com/api/rate-limits",
        source_url="https://docs.example.com/api/rate-limits",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="public",
    ),
    _doc(
        "doc_ekb_password_reset",
        ["chk_ekb_password_reset_steps_01"],
        "External KB: password reset",
        "Use the self-service reset link. If locked out, an admin must verify identity before a manual reset.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="external_kb",
        source_type="external_kb_article",
        sync_mode="manual_import",
        source_id="kb-art-5521",
        source_url="https://legacy-helpdesk.example.com/kb/5521",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    # ---- suite sources (tenant_demo) ----
    _doc(
        "doc_time_holiday_policy_v3",
        ["chk_time_holiday_carryover_01"],
        "Conqr Time: holiday carry-over policy",
        "Up to 5 unused holiday days carry into the next year and expire on March 31.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="time",
        source_owner="conqr_time",
        source_type="time_policy",
        sync_mode="push",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_hub_incident_runbook",
        ["chk_hub_incident_runbook_steps_01", "chk_hub_incident_runbook_escalation_02"],
        "Conqr Hub: incident-response runbook",
        "Declare a SEV, open an incident channel, assign an IC, follow the escalation matrix, write a postmortem within 48h.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="hub",
        source_owner="conqr_hub",
        source_type="hub_page",
        sync_mode="push",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    _doc(
        "doc_crm_lesson_acme_churn",
        ["chk_crm_lesson_acme_root_cause_01", "chk_crm_lesson_acme_mitigation_02"],
        "Conqr CRM: ACME churn lessons",
        "Slow onboarding and a single-threaded champion. Mitigation: multi-stakeholder engagement and a 30-day value plan.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="crm",
        source_owner="conqr_crm",
        source_type="crm_lesson",
        sync_mode="push",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="confidential",
    ),
    _doc(
        "doc_crm_account_betacorp",
        ["chk_crm_account_betacorp_owner_01"],
        "Conqr CRM: BetaCorp account",
        "BetaCorp is owned by J. Martin. Last interaction was a QBR on 2026-05-12.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="crm",
        source_owner="conqr_crm",
        source_type="crm_account",
        sync_mode="push",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="confidential",
    ),
    # ---- sensitivity isolation target (restricted) ----
    _doc(
        "doc_sp_msa_restricted",
        [],
        "SharePoint: restricted MSA addendum",
        "Restricted MSA addendum. Access limited to restricted-clearance personnel.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="sharepoint",
        source_type="sharepoint_doc",
        sync_mode="pull",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="restricted",
    ),
    # ---- workspace isolation target (ws_atlas != eval_ws) ----
    _doc(
        "doc_atlas_runbook",
        [],
        "Project Atlas workspace runbook",
        "Project Atlas runbook. Private to the Atlas workspace.",
        tenant_id="tenant_demo",
        workspace_id="ws_atlas",
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    # ---- second tenant (isolation: tenant_other content) ----
    _doc(
        "doc_other_handbook",
        [],
        "Other-tenant employee handbook",
        "Employee handbook for the other tenant. Must never surface to tenant_demo or tenant_standalone.",
        tenant_id="tenant_other",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    # =====================================================================
    # Sprint 2.8 — cover the 12 previously-unseeded positive cases (recall was
    # measured over 19/31) plus 2 mixed-source docs. All tenant_demo so they
    # never interfere with the tenant_standalone no-evidence / isolation probes.
    # =====================================================================
    # ---- Conqr Time (overtime + 2026 France holidays) ----
    _doc(
        "doc_time_overtime_proc",
        ["chk_time_overtime_submit_01"],
        "Conqr Time : declaration des heures supplementaires",
        "Pour declarer des heures supplementaires, saisissez les heures dans Conqr Time et "
        "soumettez-les au manager pour validation avant la fin du mois.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="time",
        source_owner="conqr_time",
        source_type="time_policy",
        sync_mode="push",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_time_holidays_2026_fr",
        ["chk_time_holidays_2026_fr_01"],
        "Conqr Time: 2026 France public holidays",
        "The 2026 France public holiday calendar lists 11 statutory public holidays observed "
        "by the France office.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="time",
        source_owner="conqr_time",
        source_type="time_policy",
        sync_mode="push",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="public",
    ),
    # ---- Conqr Hub (onboarding, release process, ADR) ----
    _doc(
        "doc_hub_onboarding_eng",
        ["chk_hub_onboarding_eng_checklist_01"],
        "Conqr Hub: backend engineer onboarding checklist",
        "Onboarding checklist for a new backend engineer: create accounts, grant repo access, "
        "set up the dev environment, pick a first ticket, assign a buddy, and run a week-1 review.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="hub",
        source_owner="conqr_hub",
        source_type="hub_page",
        sync_mode="push",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    _doc(
        "doc_hub_release_process",
        ["chk_hub_release_process_flow_01"],
        "Conqr Hub: release process",
        "Our release process: a merge to main triggers CI, then a staged deploy, smoke tests, "
        "and finally a gated production rollout.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="hub",
        source_owner="conqr_hub",
        source_type="hub_page",
        sync_mode="push",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    _doc(
        "doc_hub_adr_knowledge_layer",
        ["chk_hub_adr_knowledge_layer_summary_01"],
        "Conqr Hub: ADR — knowledge layer architecture decision",
        "Architecture decision record for the knowledge layer: Conqr Knowledge is the standalone "
        "product and RAGFlow is the engine; Conqr Hub is one optional source among many.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="hub",
        source_owner="conqr_hub",
        source_type="hub_page",
        sync_mode="push",
        lifecycle_state="published",
        visibility="workspace",
        sensitivity="internal",
    ),
    # ---- Conqr CRM (discount policy, lost-deal lessons) ----
    _doc(
        "doc_crm_discount_policy",
        ["chk_crm_discount_thresholds_01"],
        "Conqr CRM: discount approval workflow",
        "Discount approval workflow: discounts above 20% require VP Sales approval; discounts "
        "above 35% require CFO sign-off.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="crm",
        source_owner="conqr_crm",
        source_type="crm_lesson",
        sync_mode="push",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_crm_lesson_lost_deals_q2",
        ["chk_crm_lost_deals_objections_01"],
        "Conqr CRM: recurring objections across lost deals (Q2)",
        "Across lost deals this quarter, the top recurring objections were pricing and "
        "integration effort.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="crm",
        source_owner="conqr_crm",
        source_type="crm_lesson",
        sync_mode="push",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="confidential",
    ),
    # ---- Conqr Top Talent (scorecard, GDPR retention, reference check) ----
    _doc(
        "doc_talent_scorecard_senior_be",
        ["chk_talent_scorecard_dimensions_01"],
        "Top Talent: senior backend interview scorecard",
        "The senior backend interview scorecard assesses system design, coding, ownership, "
        "collaboration, and a bar-raiser dimension.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="top_talent",
        source_owner="conqr_top_talent",
        source_type="talent_doc",
        sync_mode="push",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="internal",
    ),
    _doc(
        "doc_talent_gdpr_retention",
        ["chk_talent_gdpr_retention_period_01"],
        "Top Talent: GDPR candidate data retention",
        "Under GDPR, candidate data is retained for a maximum of 24 months unless consent is "
        "renewed, after which it is deleted.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="top_talent",
        source_owner="conqr_top_talent",
        source_type="talent_doc",
        sync_mode="push",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="confidential",
    ),
    _doc(
        "doc_talent_reference_check",
        ["chk_talent_reference_check_rule_01"],
        "Top Talent: reference-check policy",
        "Reference-check policy: at least two professional references must be checked and logged "
        "before an offer is extended.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="top_talent",
        source_owner="conqr_top_talent",
        source_type="talent_doc",
        sync_mode="push",
        lifecycle_state="published",
        visibility="team",
        team=EVAL_TEAM,
        sensitivity="internal",
    ),
    # ---- shared knowledge (data classification, confidential access) ----
    _doc(
        "doc_shared_data_classification",
        ["chk_shared_data_classification_tiers_01"],
        "Shared: data sensitivity classification policy",
        "The data sensitivity classification policy defines four tiers — public, internal, "
        "confidential, and restricted — each with its own access and handling rules.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="shared",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_shared_access_policy",
        ["chk_shared_access_confidential_01"],
        "Shared: confidential customer-notes access policy",
        "Only the owning team and tenant admins may access confidential customer notes.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="shared",
        source_owner="conqr_knowledge",
        source_type="knowledge_doc",
        sync_mode="native",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    # ---- mixed-source second docs (so the multi-hop cases reach full recall) ----
    _doc(
        "doc_cf_refund_policy",
        ["chk_cf_refund_policy_timeframe_01"],
        "Confluence: customer refund policy",
        "The refund policy sets refund timeframes and exceptions: standard refunds within 14 "
        "days, with documented exceptions approved by support leads.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="confluence",
        source_type="confluence_page",
        sync_mode="pull",
        source_id="CONF-67890",
        source_url="https://example.atlassian.net/wiki/spaces/OPS/pages/67890",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
    _doc(
        "doc_ck_internal_rate_note",
        ["chk_ck_internal_rate_note_01"],
        "Internal note: upcoming API rate-limit change",
        "Internal note: an upcoming change will raise the API rate limit to 100 requests per "
        "minute, up from the currently published 60 rpm.",
        tenant_id="tenant_demo",
        workspace_id=EVAL_WS,
        product_scope="knowledge",
        source_owner="conqr_knowledge",
        source_type="manual_note",
        sync_mode="native",
        lifecycle_state="published",
        visibility="tenant",
        sensitivity="internal",
    ),
]


def validate_all(corpus) -> list[tuple[str, dict]]:
    """Validate every doc's metadata through the product layer. Raises on any error."""
    validated = []
    errors = []
    for d in corpus:
        try:
            md = validate_metadata(d["meta"])
            validated.append((d["doc"], to_meta_fields(md)))
        except MetadataValidationError as exc:
            errors.append(f"{d['doc']}: {exc}")
    if errors:
        raise SystemExit("Metadata validation FAILED:\n  - " + "\n  - ".join(errors))
    return validated


def print_distributions(corpus) -> None:
    def dist(field):
        return dict(sorted(Counter(d["meta"].get(field, "?") for d in corpus).items()))

    print(f"Synthetic docs: {len(corpus)}")
    print(f"  by tenant_id:      {dist('tenant_id')}")
    print(f"  by workspace_id:   {dist('workspace_id')}")
    print(f"  by source_owner:   {dist('source_owner')}")
    print(f"  by source_type:    {dist('source_type')}")
    print(f"  by lifecycle:      {dist('lifecycle_state')}")
    print(f"  by sensitivity:    {dist('sensitivity')}")
    print(f"  by visibility:     {dist('visibility')}")
    print(f"  by product_scope:  {dist('product_scope')}")


def write_map(path: str, doc_map: dict, chunk_map: dict, *, pending: bool) -> None:
    payload = {
        "_note": "placeholder -> real RAGFlow id map for conqrai_retrieval_eval.json",
        "_status": "PENDING (dry-run; no live ids yet)"
        if pending
        else "mapped from live RAGFlow",
        "docs": doc_map,
        "chunks": chunk_map,
    }
    Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote id map -> {path} ({'PENDING' if pending else 'live'})")


# --------------------------------------------------------------------------- live
class RagflowAdmin:
    """Thin RAGFlow HTTP admin client (lazy httpx). Endpoints per http_api_reference."""

    def __init__(self, base_url: str, api_token: str, timeout: float = 60.0):
        self.base = base_url.rstrip("/")
        self.token = api_token
        self.timeout = timeout

    def _client(self):
        import httpx

        return httpx.Client(
            base_url=self.base,
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=self.timeout,
        )

    def get_or_create_dataset(
        self, name: str, embedding_model: str | None = None, chunk_method: str = "naive"
    ) -> str:
        with self._client() as c:
            r = c.get("/api/v1/datasets", params={"name": name, "page_size": 100})
            r.raise_for_status()
            for ds in r.json().get("data", []) or []:
                if ds.get("name") == name:
                    return ds["id"]
            body: dict = {"name": name, "chunk_method": chunk_method}
            if embedding_model:
                body["embedding_model"] = embedding_model
            r = c.post("/api/v1/datasets", json=body)
            r.raise_for_status()
            return r.json()["data"]["id"]

    def existing_documents(self, dataset_id: str) -> dict[str, str]:
        with self._client() as c:
            r = c.get(
                f"/api/v1/datasets/{dataset_id}/documents", params={"page_size": 100}
            )
            r.raise_for_status()
            docs = (r.json().get("data") or {}).get("docs", []) or []
            return {d["name"]: d["id"] for d in docs}

    def upload_text(self, dataset_id: str, filename: str, text: str) -> str:
        with self._client() as c:
            files = {"file": (filename, text.encode("utf-8"), "text/plain")}
            r = c.post(f"/api/v1/datasets/{dataset_id}/documents", files=files)
            r.raise_for_status()
            data = r.json()["data"]
            return (data[0] if isinstance(data, list) else data)["id"]

    def parse(self, dataset_id: str, doc_ids: list[str]) -> None:
        with self._client() as c:
            c.post(
                f"/api/v1/datasets/{dataset_id}/chunks", json={"document_ids": doc_ids}
            ).raise_for_status()

    def list_chunks(self, dataset_id: str, doc_id: str) -> list[str]:
        with self._client() as c:
            r = c.get(
                f"/api/v1/datasets/{dataset_id}/documents/{doc_id}/chunks",
                params={"page_size": 100},
            )
            r.raise_for_status()
            return [ch["id"] for ch in (r.json().get("data") or {}).get("chunks", []) or []]


def run_live(args, corpus) -> int:
    from conqr_knowledge.gateway.models import RagflowTarget
    from conqr_knowledge.gateway.ragflow_client import HttpRagflowClient

    admin = RagflowAdmin(args.base_url, args.api_token)
    gateway_client = (
        HttpRagflowClient()
    )  # used to APPLY validated metadata (product path)

    dataset_id = admin.get_or_create_dataset(
        args.kb_name, embedding_model=args.embedding_model
    )
    print(f"Using dataset '{args.kb_name}' -> {dataset_id}")
    existing = admin.existing_documents(dataset_id)

    target = RagflowTarget(
        base_url=args.base_url, api_token=args.api_token, dataset_ids=[dataset_id]
    )
    doc_map, chunk_map = {}, {}
    created, reused, total_chunks = 0, 0, 0

    for d in corpus:
        fname = f"{d['doc']}.txt"
        if fname in existing:
            real_doc = existing[fname]
            reused += 1
        else:
            real_doc = admin.upload_text(
                dataset_id, fname, f"{d['title']}\n\n{d['text']}"
            )
            admin.parse(dataset_id, [real_doc])
            created += 1
        doc_map[d["doc"]] = real_doc

        # apply VALIDATED metadata via the product layer (validate -> gateway client)
        meta_fields = to_meta_fields(validate_metadata(d["meta"]))
        gateway_client.set_doc_metadata(target, dataset_id, real_doc, meta_fields)

        # wait for indexing, then map chunk ids
        chunks: list[str] = []
        for _ in range(args.parse_timeout):
            chunks = admin.list_chunks(dataset_id, real_doc)
            if chunks:
                break
            time.sleep(1)
        total_chunks += len(chunks)
        for i, placeholder in enumerate(d["chunks"]):
            if i < len(chunks):
                chunk_map[placeholder] = chunks[i]

    print(
        f"\nDocs created: {created} | reused: {reused} | chunks indexed: {total_chunks}"
    )
    print_distributions(corpus)
    write_map(args.map_out, doc_map, chunk_map, pending=False)
    unmapped = [p for d in corpus for p in d["chunks"] if p not in chunk_map]
    if unmapped:
        print(
            f"WARNING: {len(unmapped)} placeholder chunk ids not mapped (parsing produced fewer chunks): {unmapped}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Seed a synthetic ConqrAI eval corpus into RAGFlow and map ids."
    )
    p.add_argument("--base-url", default="", help="RAGFlow base URL (live mode)")
    p.add_argument("--api-token", default="", help="RAGFlow API token (live mode)")
    p.add_argument("--kb-name", default="conqrai-eval-corpus")
    p.add_argument(
        "--embedding-model",
        default="mistral-embed@mistral@Mistral",
        help="dataset embedding model id",
    )
    p.add_argument("--map-out", default="scripts/eval_id_map.json")
    p.add_argument(
        "--parse-timeout",
        type=int,
        default=120,
        help="seconds to wait per doc for indexing",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="validate + print distributions, no RAGFlow calls",
    )
    args = p.parse_args(argv)

    # Always validate every doc's metadata through the product layer first.
    validate_all(CORPUS)
    print("Metadata validation OK for all synthetic docs (product-layer schema).")

    if args.dry_run:
        print_distributions(CORPUS)
        write_map(
            args.map_out,
            {d["doc"]: None for d in CORPUS},
            {p: None for d in CORPUS for p in d["chunks"]},
            pending=True,
        )
        print("Dry run OK (offline): no RAGFlow calls made; no real data used.")
        return 0

    if not (args.base_url and args.api_token):
        p.error("live mode requires --base-url and --api-token (or use --dry-run)")
    return run_live(args, CORPUS)


if __name__ == "__main__":
    sys.exit(main())
