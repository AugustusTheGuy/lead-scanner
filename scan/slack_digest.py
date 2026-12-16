"""Turn ranked leads into a Slack incoming-webhook payload.

No webhook URL, no network. post_digest is the only function that sends.
"""
import json
import urllib.request


def _band(rank):
    try:
        n = float(rank)
    except (TypeError, ValueError):
        n = 0
    if n >= 20:
        return "high"
    if n >= 8:
        return "mid"
    return "low"


def build_payload(leads, limit=8):
    """Dedup by URL, drop scam-risk, keep the top ranks, group by band."""
    seen = set()
    rows = []
    for lead in leads or []:
        url = (lead.get("url") or "").strip()
        key = url or (lead.get("title") or "")
        if not key or key in seen:
            continue
        flags = lead.get("flags") or []
        if "scam-risk" in flags:
            continue
        seen.add(key)
        rows.append(lead)
    rows.sort(key=lambda lead: -float(lead.get("rank") or 0))
    rows = rows[:limit]
    lines = []
    for lead in rows:
        band = _band(lead.get("rank"))
        title = (lead.get("title") or "untitled").replace("\n", " ")[:80]
        lines.append(f"[{band}] {lead.get('rank')} {lead.get('source')} — {title}")
    text = "Lead scan\n" + ("\n".join(lines) if lines else "No leads in this batch.")
    return {"text": text, "bands": [_band(r.get("rank")) for r in rows]}


def should_retry(status):
    return status in (429, 500, 502, 503, 504)


def post_digest(url, payload, attempts=3, opener=None):
    """POST the payload. Retry only on should_retry statuses and network errors."""
    if not url:
        return {"ok": False, "error": "no webhook"}
    body = json.dumps({"text": payload.get("text", "")}).encode()
    open_url = opener or urllib.request.urlopen
    last = "failed"
    for i in range(max(1, attempts)):
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        try:
            with open_url(req, timeout=8) as res:
                status = getattr(res, "status", 200)
                if 200 <= status < 300:
                    return {"ok": True, "status": status, "attempt": i + 1}
                last = f"status {status}"
                if not should_retry(status):
                    return {"ok": False, "error": last, "attempt": i + 1}
        except Exception as e:
            last = str(e)
    return {"ok": False, "error": last}
