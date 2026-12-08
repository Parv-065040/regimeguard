# RegimeGuard n8n Workflow & Human Approval Setup

`n8n/workflow.json` implements the **RegimeGuard Decision Router & Approval** workflow.

## Workflow Routing Logic
1. **RegimeGuard Webhook** (`POST /webhook/regimeguard-decision`): Receives validated incident/decision payloads containing `event_id`, `recording_id`, `regime_status`, `severity`, `confidence`, `needs_human_review`, `diagnosis`, and `recommended_action`.
2. **Needs Human Approval?** (`severity >= 0.75` OR `confidence < 0.70`):
   - **True branch** → **Wait for Human Approval** (webhook resume URL returned to RegimeGuard) → **Approved?** (`$json.body.decision === "approved"`) → **Log Approved Ticket** (`human_approved_escalated`) or **Log Rejected Ticket** (`human_rejected_closed`).
   - **False branch** → **Notify Operator?** (`regime_status === "anomaly"` OR `severity >= 0.40`):
     - **True** → **Notify Configured Sink** (`POST` to `$env.NOTIFY_WEBHOOK_URL` or local `/webhook/notify-sink`; no third-party test sinks such as `webhook.site`).
     - **False** → **Auto-Log Ticket** (`auto_logged_normal`).

## Running n8n Locally (Docker)
```powershell
cd n8n
docker compose up -d
```
1. Open `http://localhost:5678` in your browser.
2. Import `n8n/workflow.json` (**Workflows → Import from File**) and toggle **Active** ON.
3. Optionally set `NOTIFY_WEBHOOK_URL` in `n8n/docker-compose.yml` (e.g., Slack, Discord, or Teams incoming webhook).
4. Test delivery from PowerShell:
   ```powershell
   .\.venv\Scripts\python.exe scripts/send_sample_payload.py
   ```

## Transparent Offline / Unavailable Fallback
When n8n is disabled (Offline Demo) or unreachable (`localhost:5678` offline), `N8nClient` probes once (`probe_timeout_seconds: 0.25`), records the probe error in `n8n_status.md` and `run_metadata.json`, and routes tickets and human approvals transparently to `LocalDispatcher` (`actions.md`, `tickets.csv`, `notifications.jsonl`, and `approvals.json`). Neither the CLI nor the Streamlit dashboard ever reports a local fallback write as an external n8n delivery.
