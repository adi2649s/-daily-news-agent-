"""
Subscription Checkout Portal + Razorpay Webhook Server (Stdlib Python — zero extra dependencies)
- GET  /                 -> Broadsheet-styled subscription checkout page (pre-filled from ?email=&name=&plan=)
- POST /api/create-order -> Creates a Razorpay Order for embedded UPI/Card checkout
- POST /webhook/razorpay -> Verifies X-Razorpay-Signature, activates subscriber in subscribers.json
                            with editions matching their paid plan, and dispatches their first issue.

Run locally or on Render/Railway:
  python payment_webhook.py --port 8787
"""

import argparse
import base64
import hashlib
import hmac
import html
import json
import logging
import os
import subprocess
import sys
import threading
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
SUBSCRIBERS_FILE = BASE_DIR / "subscribers.json"
LOCK = threading.Lock()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv(BASE_DIR / ".env")

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()

PLAN_CATALOG = {
    "standard": {"name": "Standard Edition", "amount_inr": 999, "max_editions": 1},
    "custom_pro": {"name": "Custom Pro", "amount_inr": 1799, "max_editions": 2},
    "family": {"name": "Family Pack", "amount_inr": 3499, "max_editions": 3},
}
VALID_EDITIONS = ("tech", "finance", "auto_hindi")


def resolve_plan_and_editions(amount_inr: int, requested_plan: str, requested_editions: List[str]) -> Tuple[str, List[str]]:
    plan = requested_plan if requested_plan in PLAN_CATALOG else ""
    if not plan:
        if amount_inr >= 3000:
            plan = "family"
        elif amount_inr >= 1500:
            plan = "custom_pro"
        else:
            plan = "standard"

    max_ed = PLAN_CATALOG[plan]["max_editions"]
    cleaned = [e for e in requested_editions if e in VALID_EDITIONS]
    if plan == "family":
        cleaned = list(VALID_EDITIONS)
    elif not cleaned:
        cleaned = ["tech"] if max_ed == 1 else ["tech", "finance"][:max_ed]
    else:
        cleaned = cleaned[:max_ed]
    return plan, cleaned


def upsert_subscriber(
    email: str,
    name: str,
    plan: str,
    editions: List[str],
    status: str,
    amount_inr: int,
    payment_id: str,
) -> None:
    email_norm = email.strip().lower()
    if not email_norm:
        return
    with LOCK:
        data = json.loads(SUBSCRIBERS_FILE.read_text(encoding="utf-8")) if SUBSCRIBERS_FILE.exists() else {"plans": {}, "subscribers": []}
        subs = data.setdefault("subscribers", [])
        now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        existing = next((s for s in subs if s.get("email", "").strip().lower() == email_norm), None)
        if existing:
            existing["name"] = name or existing.get("name", "")
            existing["plan"] = plan
            existing["editions"] = editions
            existing["status"] = status
            existing["paid_amount_inr"] = amount_inr
            existing["payment_id"] = payment_id
            existing["updated_at"] = now_iso
        else:
            subs.append({
                "email": email_norm,
                "name": name,
                "plan": plan,
                "editions": editions,
                "status": status,
                "paid_amount_inr": amount_inr,
                "payment_id": payment_id,
                "created_at": now_iso,
            })
        SUBSCRIBERS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def deactivate_subscriber(email: str) -> None:
    email_norm = email.strip().lower()
    if not email_norm or not SUBSCRIBERS_FILE.exists():
        return
    with LOCK:
        data = json.loads(SUBSCRIBERS_FILE.read_text(encoding="utf-8"))
        for sub in data.get("subscribers", []):
            if sub.get("email", "").strip().lower() == email_norm:
                sub["status"] = "inactive"
        SUBSCRIBERS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def dispatch_first_newspaper(email: str) -> None:
    def _run() -> None:
        logging.info("Dispatching welcome newspaper edition to %s", email)
        try:
            subprocess.run([sys.executable, str(BASE_DIR / "news_agent.py"), "--only-email", email], cwd=str(BASE_DIR), check=False)
        except Exception as exc:
            logging.warning("Failed immediate dispatch to %s: %s", email, exc)

    threading.Thread(target=_run, daemon=True).start()


def verify_razorpay_signature(raw_body: bytes, signature: str) -> bool:
    if not RAZORPAY_WEBHOOK_SECRET:
        logging.warning("RAZORPAY_WEBHOOK_SECRET is not set; rejecting unverified webhook.")
        return False
    expected = hmac.new(RAZORPAY_WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def create_razorpay_order(amount_inr: int, notes: Dict[str, str]) -> Dict:
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
        raise RuntimeError("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be set in .env")
    payload = json.dumps({
        "amount": amount_inr * 100,
        "currency": "INR",
        "receipt": f"news_{int(datetime.now().timestamp())}",
        "notes": notes,
    }).encode("utf-8")
    auth = base64.b64encode(f"{RAZORPAY_KEY_ID}:{RAZORPAY_KEY_SECRET}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        "https://api.razorpay.com/v1/orders",
        data=payload,
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def render_checkout_page(default_email: str = "", default_name: str = "", default_plan: str = "custom_pro") -> str:
    if default_plan not in PLAN_CATALOG:
        default_plan = "custom_pro"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Subscribe — The Frontier Chronicle</title>
<script src="https://checkout.razorpay.com/v1/checkout.js"></script>
<style>
  body {{ margin:0; background:#e2dacb; color:#161513; font-family:Georgia,'Times New Roman',serif; }}
  .sheet {{ max-width:680px; margin:32px auto; background:#f8f4ec; border:2px solid #222; padding:28px 32px; box-shadow:0 18px 44px rgba(0,0,0,0.16); }}
  .mast {{ text-align:center; border-bottom:4px double #141414; padding-bottom:14px; margin-bottom:20px; }}
  .mast h1 {{ margin:6px 0 4px; font-size:30px; }}
  .sub {{ font-family:Arial,sans-serif; font-size:11px; letter-spacing:2px; text-transform:uppercase; color:#555; }}
  label {{ display:block; font-family:Arial,sans-serif; font-size:12px; font-weight:bold; margin:14px 0 6px; }}
  input[type=text], input[type=email], select {{ width:100%; padding:10px; border:1px solid #bfb6a6; background:#fff; font-size:14px; border-radius:4px; }}
  .editions {{ display:grid; gap:8px; margin-top:6px; font-family:Arial,sans-serif; font-size:13px; }}
  .editions label {{ font-weight:normal; margin:0; display:flex; align-items:center; gap:8px; background:#fcfaf5; padding:10px; border:1px solid #d5cbb9; cursor:pointer; }}
  .btn {{ margin-top:20px; width:100%; background:#1b4965; color:#fff; border:none; padding:13px; font-family:Arial,sans-serif; font-size:14px; font-weight:bold; border-radius:999px; cursor:pointer; }}
  .status {{ margin-top:14px; font-family:Arial,sans-serif; font-size:13px; color:#2d5a27; font-weight:bold; }}
</style>
</head>
<body>
  <div class="sheet">
    <div class="mast">
      <div class="sub">Daily 8:00 AM IST Broadsheet &bull; India (40%) &bull; Global (60%)</div>
      <h1>THE FRONTIER CHRONICLE</h1>
    </div>
    <form id="sub-form" onsubmit="startCheckout(event)">
      <label>Full Name</label>
      <input type="text" id="name" required value="{html.escape(default_name)}" placeholder="Your name" />
      <label>Email Address (where we send your newspaper)</label>
      <input type="email" id="email" required value="{html.escape(default_email)}" placeholder="you@example.com" />
      <label>Choose Subscription Plan</label>
      <select id="plan">
        <option value="standard" {"selected" if default_plan == "standard" else ""}>Standard — ₹999/year (Any 1 edition)</option>
        <option value="custom_pro" {"selected" if default_plan == "custom_pro" else ""}>Custom Pro — ₹1,799/year (Any 2 editions)</option>
        <option value="family" {"selected" if default_plan == "family" else ""}>Family Pack — ₹3,499/year (All 3 editions)</option>
      </select>
      <label>Select Newspaper Edition(s)</label>
      <div class="editions">
        <label><input type="checkbox" name="edition" value="tech" checked /> The Frontier Chronicle (English: AI, Tech, Space, Defence, Business)</label>
        <label><input type="checkbox" name="edition" value="finance" /> The Global &amp; India Financial Chronicle (English: Markets &amp; Finance)</label>
        <label><input type="checkbox" name="edition" value="auto_hindi" /> दैनिक ऑटो एवं रक्षा समाचार (Hindi: Automobile &amp; Defence)</label>
      </div>
      <button type="submit" class="btn">Pay &amp; Start Daily Delivery &rarr;</button>
      <div class="status" id="status"></div>
    </form>
  </div>
  <script>
    async function startCheckout(e) {{
      e.preventDefault();
      const status = document.getElementById('status');
      const name = document.getElementById('name').value.trim();
      const email = document.getElementById('email').value.trim();
      const plan = document.getElementById('plan').value;
      const editions = Array.from(document.querySelectorAll('input[name="edition"]:checked')).map(el => el.value);
      status.textContent = 'Creating Razorpay order...';
      const resp = await fetch('/api/create-order', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ name, email, plan, editions }})
      }});
      const data = await resp.json();
      if (!resp.ok) {{ status.textContent = data.error || 'Checkout error'; return; }}
      const rzp = new Razorpay({{
        key: data.key_id,
        amount: data.amount,
        currency: 'INR',
        name: 'The Frontier Chronicle',
        description: data.plan_name,
        order_id: data.order_id,
        prefill: {{ name, email }},
        handler: function() {{
          status.textContent = 'Payment successful! Your first newspaper edition is being dispatched to ' + email + '.';
        }}
      }});
      rzp.open();
    }}
  </script>
</body>
</html>"""


class WebhookHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, obj: Dict) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        from urllib.parse import parse_qs, urlparse
        parsed = urlparse(self.path)
        if parsed.path != "/":
            self._send_json(404, {"error": "Not found"})
            return
        qs = parse_qs(parsed.query)
        page = render_checkout_page(
            default_email=qs.get("email", [""])[0],
            default_name=qs.get("name", [""])[0],
            default_plan=qs.get("plan", ["custom_pro"])[0],
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)

        if self.path == "/api/create-order":
            try:
                body = json.loads(raw_body.decode("utf-8"))
                plan = body.get("plan", "standard")
                if plan not in PLAN_CATALOG:
                    self._send_json(400, {"error": "Invalid plan"})
                    return
                editions = body.get("editions") or ["tech"]
                amount_inr = PLAN_CATALOG[plan]["amount_inr"]
                order = create_razorpay_order(amount_inr, {
                    "email": body.get("email", ""),
                    "name": body.get("name", ""),
                    "plan": plan,
                    "editions": ",".join(editions),
                })
                self._send_json(200, {
                    "key_id": RAZORPAY_KEY_ID,
                    "order_id": order["id"],
                    "amount": order["amount"],
                    "plan_name": PLAN_CATALOG[plan]["name"],
                })
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return

        if self.path == "/webhook/razorpay":
            sig = self.headers.get("X-Razorpay-Signature", "")
            if not verify_razorpay_signature(raw_body, sig):
                self._send_json(401, {"error": "Invalid signature"})
                return
            event = json.loads(raw_body.decode("utf-8"))
            etype = event.get("event", "")
            payload = event.get("payload", {})
            pay_ent = (payload.get("payment") or {}).get("entity") or {}
            sub_ent = (payload.get("subscription") or {}).get("entity") or {}
            notes = pay_ent.get("notes") or sub_ent.get("notes") or {}
            email = (notes.get("email") or pay_ent.get("email") or "").strip()
            name = (notes.get("name") or "").strip()

            if etype in ("payment.captured", "order.paid", "subscription.activated", "subscription.charged"):
                amount_inr = int((pay_ent.get("amount") or 99900) // 100)
                req_ed = [x.strip() for x in (notes.get("editions") or "").split(",") if x.strip()]
                plan, editions = resolve_plan_and_editions(amount_inr, notes.get("plan", ""), req_ed)
                pid = pay_ent.get("id") or sub_ent.get("id") or "razorpay_event"
                upsert_subscriber(email, name, plan, editions, "active", amount_inr, pid)
                if email:
                    dispatch_first_newspaper(email)
                self._send_json(200, {"status": "activated", "email": email, "plan": plan, "editions": editions})
                return

            if etype in ("subscription.cancelled", "subscription.halted"):
                deactivate_subscriber(email)
                self._send_json(200, {"status": "deactivated", "email": email})
                return

            self._send_json(200, {"status": "ignored", "event": etype})
            return

        self._send_json(404, {"error": "Not found"})


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Razorpay checkout + webhook server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8787")))
    args = parser.parse_args()
    server = HTTPServer((args.host, args.port), WebhookHandler)
    logging.info("Subscription checkout & webhook server listening on http://%s:%d", args.host, args.port)
    server.serve_forever()


if __name__ == "__main__":
    main()
