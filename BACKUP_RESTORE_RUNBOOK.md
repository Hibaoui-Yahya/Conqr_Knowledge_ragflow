# Backup / Restore / DR Runbook — ConqrAI Knowledge OS on Railway

**STATUS: procedures defined, NOT YET EXERCISED.** No backup has been taken or
restored. Do not claim DR readiness until the drill below has succeeded.

## What is authoritative vs derived (drives priority)

| Store | Role | Loss impact | Priority |
|---|---|---|---|
| **MySQL** | tenants, KBs, users, API keys, document records | **catastrophic** — identity/config of the whole KB | **P0** |
| **Backblaze B2** (object store) | raw uploaded files — **source of truth for native uploads** | **catastrophic in standalone/native** (B2 is the canonical copy); re-derivable in suite/external mode | **P0 (native) / P2 (suite)** |
| **Elasticsearch** | vector + keyword index | recoverable by **reindex from source**, but slow/expensive | **P1** |
| **Redis** | task queue + cache | minor — only in-flight parse jobs | **P3** |

> Architecture principle: **Hub is source of truth, RAGFlow is a derived index.**
> ES is always rebuildable by re-ingesting from MySQL + the raw files in **Backblaze
> B2** (native) or Hub/connectors (suite/external) — this is the ultimate backstop
> behind the snapshots. **There is no Railway MinIO volume to back up** — object
> durability is Backblaze B2's responsibility (versioning + lifecycle).

## Backup strategy

| Store | Method | Cadence | Retention |
|---|---|---|---|
| MySQL | Railway managed snapshot + **`mysqldump` cron** to external store (app-consistent) | snapshot daily; dump every 6 h | 30 d |
| Object store | **Backblaze B2 Object Lock / versioning + lifecycle rules** (B2-native; no Railway volume to snapshot). **Separate bucket per env** (production = `ConqrKnowledge` @ us-east-005; staging = its own bucket) so a staging restore/hard-delete drill can never touch production objects. | continuous (versioning) | 30–90 d |
| Elasticsearch | Railway **volume backup** (incremental CoW) + documented reindex path | daily | 14 d |
| Redis | volume backup (AOF) | daily | 7 d |

Railway volume backups: incremental/Copy-on-Write, scheduled daily/weekly/monthly;
manual capped at 50% of volume size. Postgres (if used for managed metadata) adds
snapshot + 7-day PITR (Pro opt-in). MySQL/ES/MinIO on volumes get snapshots only —
hence the **`mysqldump` cron** for app-consistent metadata backups.

## RPO / RTO targets (proposed — confirm after the drill)

| Tier | RPO (max data loss) | RTO (max downtime) |
|---|---|---|
| MySQL metadata | ≤ 6 h (dump cadence) | ≤ 1 h (restore into new env + cutover) |
| Backblaze B2 (versioned) | ≈ 0 (B2 versioning/Object Lock) | ≤ 1 h (re-point new env to same bucket) |
| Elasticsearch index | ≤ 24 h via snapshot; or 0 via **reindex from source** (hours, corpus-dependent) | snapshot ≤ 1 h; full reindex = hours |
| Redis | ≤ 24 h (irrelevant — transient) | minutes |

## Restore drill (must pass before go-live)

1. **Take backups** of mysql + elasticsearch volumes + a `mysqldump`. (Object
   storage is in Backblaze B2 — nothing to back up on Railway; rely on B2
   versioning.)
2. **Create a NEW Railway environment** (Railway restores always create a new
   service/DB — the running instance is never touched).
3. **Restore** mysql_data + esdata volumes (or import the `mysqldump`). Point the
   new env's `S3_*` vars at the **same Backblaze B2 bucket** (read-only or a
   restored version) — no object copy needed.
4. Deploy ragflow-api/worker + gateway pointing at the restored stores + B2.
5. **Verify**: `validate_ragflow_api.py` (health/ready, retrieval) and
   `validate_gateway_rest.py` against the restored env return PASS, and a known
   query returns the same chunks/citations as production.
6. **Record** actual RPO (timestamp gap) and RTO (wall-clock) → update the table.

## Reindex-from-source (DR for the index, or after an ES wipe)

1. Stand up fresh `elasticsearch` (empty volume) + ragflow-worker.
2. Re-ingest from source of truth:
   - **suite mode:** replay Hub/CRM/Time/Top-Talent publish events (`sync_mode=push`),
   - **native mode:** re-ingest the raw files straight from **Backblaze B2** (the
     canonical copy),
   - **external mode:** re-run connectors (`sync_mode=pull|scheduled`).
3. Confirm parse reaches DONE for all docs; run `run_leakage_gate.sh` — the
   blocking gates must still be green on the rebuilt index before serving.

## Persistence checks (PHASE H)
`deploy/railway/validation/persistence_check.sh`: validate retrieval, redeploy a
stateful service, re-validate — identical results prove restart/redeploy
persistence. Repeat per stateful service (elasticsearch, mysql, redis). For
object storage, set `S3_VERIFY_KEY` and run `validate_backblaze_storage.py` to
confirm the B2 object survives the redeploy (it lives off Railway, so it must).
