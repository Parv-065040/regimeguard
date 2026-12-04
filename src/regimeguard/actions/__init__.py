"""Action dispatching layer for n8n webhooks and local markdown/CSV fallback.

Purpose:
    Send RegimeGuard decisions to an n8n workflow or log them locally to
    `actions.md` and `tickets.csv` when n8n is unavailable.

Inputs:
    Structured action payload dictionaries.

Outputs:
    Dispatch status records and persisted local action/ticket logs.

Usage:
    >>> from regimeguard.actions.local_dispatcher import LocalDispatcher
"""
