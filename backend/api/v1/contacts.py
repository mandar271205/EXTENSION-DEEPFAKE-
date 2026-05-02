from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from db.database import get_conn, utc_now
from middleware.auth import require_client_id
from schemas.contacts import ContactEnrollRequest


router = APIRouter()


@router.post("/contacts/enroll")
def enroll_contact(payload: ContactEnrollRequest, _: str = Depends(require_client_id)):
    enrolled_at = utc_now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO contacts (name, handle, platform, enrolled_at) VALUES (?, ?, ?, ?)",
            (payload.name, payload.handle, payload.platform, enrolled_at),
        )
        contact_id = cur.lastrowid
    return {"id": contact_id, "message": "Contact enrolled", "enrolled_at": enrolled_at}


@router.get("/contacts")
def list_contacts(_: str = Depends(require_client_id)):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM contacts ORDER BY enrolled_at DESC").fetchall()
    return [dict(row) for row in rows]


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: int, _: str = Depends(require_client_id)):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Contact not found")
    return {"deleted": True, "id": contact_id}


@router.get("/view-contacts", response_class=HTMLResponse)
def view_contacts():
    with get_conn() as conn:
        contacts = conn.execute("SELECT * FROM contacts ORDER BY enrolled_at DESC").fetchall()
        scans = conn.execute("SELECT * FROM scan_logs ORDER BY created_at DESC LIMIT 10").fetchall()
    contact_rows = "".join(
        f"<tr><td>{row['name']}</td><td>{row['handle']}</td><td>{row['platform']}</td><td>{row['enrolled_at']}</td></tr>"
        for row in contacts
    )
    scan_rows = "".join(
        f"<tr><td>{row['scan_type']}</td><td>{row['status']}</td><td>{row['score']:.2f}</td><td>{row['label'] or ''}</td><td>{row['created_at']}</td></tr>"
        for row in scans
    )
    return f"""
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8">
      <title>TrustEngine Dashboard</title>
      <style>
        body {{ font-family: system-ui, sans-serif; margin: 32px; background: #f8fafc; color: #0f172a; }}
        h1 {{ margin-bottom: 8px; }}
        table {{ border-collapse: collapse; width: 100%; margin: 16px 0 32px; background: white; }}
        th, td {{ border: 1px solid #e2e8f0; padding: 10px; text-align: left; font-size: 14px; }}
        th {{ background: #e2e8f0; }}
      </style>
    </head>
    <body>
      <h1>TrustEngine Dashboard</h1>
      <h2>Contacts</h2>
      <table><thead><tr><th>Name</th><th>Handle</th><th>Platform</th><th>Enrolled</th></tr></thead><tbody>{contact_rows}</tbody></table>
      <h2>Recent Scans</h2>
      <table><thead><tr><th>Type</th><th>Status</th><th>Score</th><th>Label</th><th>Time</th></tr></thead><tbody>{scan_rows}</tbody></table>
    </body>
    </html>
    """
