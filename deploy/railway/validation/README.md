# ConqrAI Knowledge OS — live validation suite

> **STATUS: NONE OF THESE HAVE BEEN EXECUTED LIVE.** They are runnable and gate a
> deploy (non-zero exit = fail). No result here may be reported as "passed" until
> it has actually run against a live Railway stack. See
> `../../../API_MCP_AGENT_VALIDATION.md` for the full procedure and result tables.

Run order (each must pass before the next is meaningful):

| # | Script | Phase | Where to run |
|---|--------|-------|--------------|
| 1 | `validate_ragflow_api.py` | D — RAGFlow private API | `railway run --service ragflow-api` |
| 2 | `validate_gateway_rest.py` | D — Gateway public REST | any host that can reach the public Gateway |
| 3 | `validate_gateway_mcp.py` | E — Gateway MCP | `railway run --service knowledge-gateway` |
| 4 | `agent_scenario_runner.py` | F — Agent over MCP only | `railway run --service knowledge-gateway` |
| 5 | `run_leakage_gate.sh` | G — leakage/filter gate (BLOCKING) | `railway run --service knowledge-gateway` |
| 6 | `validate_backblaze_storage.py` | H — Backblaze B2 object storage (list/read/write/delete) | any host with boto3 + B2 creds |
| 7 | `persistence_check.sh` | H — restart/redeploy persistence (incl. B2 object survival) | local + manual redeploy |

Dependencies: `pip install -e "conqr_knowledge[gateway]"` (and `[mcp]` for the MCP
protocol smoke). Tokens/URLs are passed via environment variables documented at
the top of each script.

`validate_backblaze_storage.py` has two modes: read/write validation always runs;
**delete validation runs only when `B2_EXPECT_DELETE=true`** (set it for the separate
**staging** bucket; for the **production** bucket `ConqrKnowledge` leave it unset —
the prod key omits `deleteFiles` unless hard deletion is the chosen policy). Each
environment uses a **separate bucket + its own bucket-restricted B2 Application Key**
(never the master key).

**Go-live rule:** customer production is blocked until scripts 1–7 all pass live,
`run_leakage_gate.sh` returns 0 (leakage_rate==0, filter_correctness==1.0),
`validate_backblaze_storage.py` confirms B2 upload/read + object survival across
redeploy and delete behavior matching the chosen policy, and the backup/restore
drill in `../../../BACKUP_RESTORE_RUNBOOK.md` succeeds.
