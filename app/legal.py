from __future__ import annotations

from html import escape


STYLE = """
body { font-family: Arial, sans-serif; max-width: 820px; margin: 40px auto;
       padding: 0 20px; line-height: 1.65; color: #17212b; }
h1, h2 { color: #075e54; }
.notice { background: #f0f7f6; border-left: 4px solid #25d366; padding: 14px; }
code { background: #f3f4f6; padding: 2px 5px; }
footer { margin-top: 40px; color: #667085; }
"""


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><style>{STYLE}</style></head>
<body>{body}<footer>Last updated: August 17, 2026</footer></body></html>"""


def _contact(email: str) -> str:
    safe_email = escape(email.strip() or "Contact email not configured")
    if "@" not in safe_email:
        return safe_email
    return f'<a href="mailto:{safe_email}">{safe_email}</a>'


def privacy_html(email: str) -> str:
    return _page(
        "Privacy Policy - WhatsApp AI Bot",
        f"""
<h1>Privacy Policy</h1>
<p>This policy describes how the WhatsApp AI Bot ("the Bot") processes data
when a person sends it a WhatsApp message.</p>
<h2>Data we process</h2>
<ul><li>WhatsApp identifiers, such as the sender identifier supplied by Meta.</li>
<li>The message content the user voluntarily sends to the Bot.</li>
<li>Message identifiers, timestamps, conversation history, and technical logs.</li></ul>
<h2>How data is used</h2>
<p>Data is used only to receive messages, generate and deliver answers, maintain
conversation context, prevent duplicate processing, secure the service, and
diagnose failures.</p>
<h2>Service providers</h2>
<p>Messages are processed through Meta/WhatsApp and OpenAI. Hosting and database
providers may process data as necessary to operate the Bot. We do not sell
personal information.</p>
<h2>Retention and deletion</h2>
<p>Conversation data is retained as needed to provide the service. A user can send
<code>/reset</code> to clear conversation history, or <code>/delete-data</code>
to delete the user's stored conversation data and processed-message identifiers.
The user can also follow the <a href="/data-deletion">data deletion instructions</a>.</p>
<h2>Security and choices</h2>
<p>Reasonable technical safeguards are used, but no online system is completely
secure. Users should not send passwords, payment-card data, health records, or
other highly sensitive information to the Bot.</p>
<h2>Contact</h2><p>{_contact(email)}</p>
""",
    )


def terms_html(email: str) -> str:
    return _page(
        "Terms of Service - WhatsApp AI Bot",
        f"""
<h1>Terms of Service</h1>
<p>By messaging the WhatsApp AI Bot, you agree to these terms.</p>
<h2>Purpose</h2>
<p>The Bot provides automated, AI-generated answers for general informational
purposes. Answers may contain errors and must not be treated as professional,
medical, legal, or financial advice.</p>
<h2>Acceptable use</h2>
<p>Do not use the Bot for unlawful activity, abuse, spam, security attacks, or to
infringe the rights of others. Access may be limited or discontinued when needed.</p>
<h2>Availability</h2>
<p>The service is provided as available, without a guarantee of uninterrupted
operation or that every answer will be accurate or suitable for a specific use.</p>
<h2>Privacy</h2>
<p>Use of the Bot is also governed by the <a href="/privacy">Privacy Policy</a>.</p>
<h2>Contact</h2><p>{_contact(email)}</p>
""",
    )


def data_deletion_html(email: str) -> str:
    return _page(
        "User Data Deletion - WhatsApp AI Bot",
        f"""
<h1>User Data Deletion Instructions</h1>
<div class="notice"><strong>Fastest option:</strong> Send
<code>/delete-data</code> to the Bot from the same WhatsApp account. The Bot will
delete the stored conversation and processed-message identifiers for that user
and send a confirmation.</div>
<h2>Deletion by email</h2>
<p>Email {_contact(email)} with the subject “WhatsApp Bot Data Deletion”. Include
the WhatsApp number or identifier used with the Bot. We may request verification
that the requester controls that account before deleting its data.</p>
<h2>What is deleted</h2>
<p>The Bot deletes the user's stored conversation messages and inbound-message
identifiers from its application database. Some security or infrastructure logs
may remain temporarily according to the hosting provider's operational policies.</p>
""",
    )
