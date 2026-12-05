"""
Send an interactive broadsheet-styled Subscription Choice email to a prospective reader.
Usage:
  python subscription_invite.py --to reader@example.com --name "Rohan"
"""

import argparse
import html
import os
import smtplib
import urllib.parse
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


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


def build_invite_email_html(recipient_email: str, recipient_name: str) -> str:
    portal_url = os.getenv("SUBSCRIPTION_PORTAL_URL", "http://localhost:8787").rstrip("/")
    q_email = urllib.parse.quote(recipient_email)
    q_name = urllib.parse.quote(recipient_name)

    link_standard = os.getenv("RAZORPAY_LINK_STANDARD", "").strip() or f"{portal_url}/?plan=standard&email={q_email}&name={q_name}"
    link_pro = os.getenv("RAZORPAY_LINK_PRO", "").strip() or f"{portal_url}/?plan=custom_pro&email={q_email}&name={q_name}"
    link_family = os.getenv("RAZORPAY_LINK_FAMILY", "").strip() or f"{portal_url}/?plan=family&email={q_email}&name={q_name}"

    greeting = f"Dear {html.escape(recipient_name)}," if recipient_name else "Hello,"

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0; padding:0; background:#e7e0d3; font-family:Georgia,'Times New Roman',serif;">
  <div style="max-width:680px; margin:24px auto; background:#f7f3ea; border:2px solid #222; padding:28px;">
    <div style="text-align:center; border-bottom:4px double #141414; padding-bottom:14px; margin-bottom:20px;">
      <div style="font-size:10px; letter-spacing:2.4px; text-transform:uppercase; color:#555; font-family:Arial,sans-serif;">
        Daily 8:00 AM IST Broadsheet &bull; India (40%) &bull; Global (60%)
      </div>
      <h1 style="margin:6px 0 4px; font-size:30px; color:#111;">THE FRONTIER CHRONICLE</h1>
      <div style="font-size:12px; color:#444; font-family:Arial,sans-serif;">Choose Your Daily Newspaper Subscription</div>
    </div>

    <p style="font-size:15px; line-height:1.6; color:#222;">{greeting}</p>
    <p style="font-size:15px; line-height:1.6; color:#222;">
      Select a plan below to start receiving your personalized daily broadsheet + interactive 3D Three.js web newspaper every morning at <strong>8:00 AM IST</strong>. Once payment is complete, your first edition is dispatched automatically.
    </p>

    <table width="100%" cellpadding="0" cellspacing="12" style="margin:18px 0;">
      <tr valign="top">
        <td width="33%" style="background:#fcfaf5; border:1px solid #d5cbb9; padding:16px; text-align:center;">
          <div style="font-family:Arial,sans-serif; font-size:11px; text-transform:uppercase; letter-spacing:1px; color:#1b4965; font-weight:bold;">Standard</div>
          <div style="font-size:26px; font-weight:bold; margin:8px 0; color:#111;">&#8377;999<span style="font-size:12px; font-weight:normal; color:#555;">/yr</span></div>
          <p style="font-size:12.5px; line-height:1.5; color:#333; min-height:58px;">Any <strong>1 edition</strong> daily (Tech &amp; Defence, Finance, or Hindi Auto &amp; Defence).</p>
          <a href="{html.escape(link_standard)}" style="display:inline-block; background:#1b4965; color:#fff; text-decoration:none; padding:9px 14px; font-family:Arial,sans-serif; font-size:12px; font-weight:bold; border-radius:999px;">Choose Standard &rarr;</a>
        </td>
        <td width="33%" style="background:#fcfaf5; border:2px solid #8b1e1e; padding:16px; text-align:center;">
          <div style="font-family:Arial,sans-serif; font-size:11px; text-transform:uppercase; letter-spacing:1px; color:#8b1e1e; font-weight:bold;">Custom Pro</div>
          <div style="font-size:26px; font-weight:bold; margin:8px 0; color:#111;">&#8377;1,799<span style="font-size:12px; font-weight:normal; color:#555;">/yr</span></div>
          <p style="font-size:12.5px; line-height:1.5; color:#333; min-height:58px;">Any <strong>2 editions</strong> daily + full Quick View summaries &amp; 3D web edition.</p>
          <a href="{html.escape(link_pro)}" style="display:inline-block; background:#8b1e1e; color:#fff; text-decoration:none; padding:9px 14px; font-family:Arial,sans-serif; font-size:12px; font-weight:bold; border-radius:999px;">Choose Custom Pro &rarr;</a>
        </td>
        <td width="33%" style="background:#fcfaf5; border:1px solid #d5cbb9; padding:16px; text-align:center;">
          <div style="font-family:Arial,sans-serif; font-size:11px; text-transform:uppercase; letter-spacing:1px; color:#2d5a27; font-weight:bold;">Family Pack</div>
          <div style="font-size:26px; font-weight:bold; margin:8px 0; color:#111;">&#8377;3,499<span style="font-size:12px; font-weight:normal; color:#555;">/yr</span></div>
          <p style="font-size:12.5px; line-height:1.5; color:#333; min-height:58px;"><strong>All 3 editions</strong> daily (Tech &amp; Defence, Finance, and Hindi Auto &amp; Defence).</p>
          <a href="{html.escape(link_family)}" style="display:inline-block; background:#2d5a27; color:#fff; text-decoration:none; padding:9px 14px; font-family:Arial,sans-serif; font-size:12px; font-weight:bold; border-radius:999px;">Choose Family &rarr;</a>
        </td>
      </tr>
    </table>

    <div style="font-size:11.5px; color:#666; text-align:center; border-top:1px solid #d5cbb9; padding-top:12px; font-family:Arial,sans-serif;">
      Supports UPI AutoPay, Visa / Mastercard / RuPay Cards &amp; Netbanking via Razorpay.
    </div>
  </div>
</body>
</html>"""


def send_invite(recipient_email: str, recipient_name: str, preview: bool = False) -> None:
    html_body = build_invite_email_html(recipient_email, recipient_name)
    if preview:
        out_path = BASE_DIR / "latest_invite_preview.html"
        out_path.write_text(html_body, encoding="utf-8")
        print(f"Saved invite preview to {out_path}")
        return

    sender = os.getenv("GMAIL_SENDER_EMAIL", "").strip()
    app_pw = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    if not sender or not app_pw:
        raise RuntimeError("GMAIL_SENDER_EMAIL and GMAIL_APP_PASSWORD must be set in .env")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Choose Your Daily Newspaper Subscription — The Frontier Chronicle"
    msg["From"] = sender
    msg["To"] = recipient_email
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(sender, app_pw)
        server.sendmail(sender, [recipient_email], msg.as_string())
    print(f"Sent subscription invite email to {recipient_email}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Send newspaper subscription choice email")
    parser.add_argument("--to", required=True, help="Recipient email address")
    parser.add_argument("--name", default="", help="Recipient name")
    parser.add_argument("--preview", action="store_true", help="Write latest_invite_preview.html without sending")
    args = parser.parse_args()
    send_invite(args.to.strip(), args.name.strip(), preview=args.preview)


if __name__ == "__main__":
    main()
