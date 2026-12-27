"""Local outbox. Delivery requires a separate explicit command, opt-in and endpoint."""

import os
from email.message import EmailMessage
import smtplib
import requests
from .store import CFG, now, digest, encode

CHANNELS = ("dashboard", "telegram", "discord", "email", "webhook")


def preview(channel, event):
    if channel not in CHANNELS:
        raise ValueError("Unsupported channel")
    message = encode(event)
    if channel == "telegram":
        return {"text": message}
    if channel == "discord":
        return {"content": message}
    if channel == "email":
        return {"subject": "Discovery · paper", "body": message}
    return event


def enqueue(db, event, t, channels=None):
    for channel in channels if channels is not None else CFG["scanner"]["alerts"]:
        payload = preview(channel, event)
        key = digest([channel, payload, t // CFG["strategies"]["cooldown"]])
        if not db.last("alert", channel, t, key):
            db.put("alert", channel, t, {"payload": payload}, key)


def deliver(db, key):
    if os.getenv("EXTERNAL_NOTIFICATIONS_ENABLED") != "true":
        raise ValueError("External notifications disabled")
    for channel in CFG["scanner"]["alerts"]:
        row = db.last("alert", channel, now(), key)
        if channel == "dashboard" or not row or db.last("sent", channel, now(), key):
            continue
        payload = row["payload"]
        if channel == "email":
            mail = EmailMessage()
            mail["From"] = os.environ["SMTP_USER"]
            mail["To"] = os.environ["ALERT_EMAIL"]
            mail["Subject"] = payload["subject"]
            mail.set_content(payload["body"])
            with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], 465, timeout=10) as client:
                client.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
                client.send_message(mail)
        else:
            if channel == "telegram":
                url = "https://api.telegram.org/bot" + os.environ["TELEGRAM_TOKEN"] + "/sendMessage"
                payload["chat_id"] = os.environ["TELEGRAM_CHAT"]
            else:
                url = os.environ[channel.upper() + "_URL"]
            if not url.startswith("https://"):
                raise ValueError("HTTPS required")
            r = requests.post(url, json=payload, timeout=10, allow_redirects=False)
            if not 200 <= r.status_code < 300:
                raise ValueError("Delivery failed")
        db.put("sent", channel, now(), {"alert": key}, key)
        return True
    return False
