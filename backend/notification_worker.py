"""CITRAT standalone Brevo SMTP outbox worker.

Dedicated worker process: sends after business commits, never holds a database
write lock during SMTP, and retries transient failures without blocking the UI.
"""
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from backend.main import db
from backend.account_workflow import mail_ready, send_mail

LOG=logging.getLogger("citrat.mail")
logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
MAX_ATTEMPTS=5
INTERVAL=max(10,int(os.getenv("MAIL_WORKER_INTERVAL","60")))
PUBLIC_URL=os.getenv("PUBLIC_URL","").rstrip("/")

def iso_now():
    return datetime.now(timezone.utc).isoformat()

def due(data,clock):
    state=data.get("mail_status")
    if state=="pending": return True
    if state not in ("retry","sending"): return False
    attempts=int(data.get("mail_attempts") or 0)
    if attempts>=MAX_ATTEMPTS: return False
    when=data.get("mail_attempt_at")
    if not when: return True
    try:
        last=datetime.fromisoformat(when)
        delay=600 if state=="sending" else min(3600,60*(2**min(attempts,5)))
        return (clock-last).total_seconds()>=delay
    except (ValueError,TypeError):
        return True

def reserve():
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        current=datetime.now(timezone.utc)
        rows=c.execute("SELECT id,payload FROM records WHERE entity='Notification' ORDER BY created_date LIMIT 200").fetchall()
        candidates=[]
        for row in rows:
            data=json.loads(row["payload"])
            if due(data,current):
                candidates.append((row["id"],data))
        if not candidates:
            c.execute("COMMIT")
            return None
        rid,data=candidates[0]
        data.update(mail_status="sending",
                    mail_attempts=int(data.get("mail_attempts") or 0)+1,
                    mail_attempt_at=iso_now())
        c.execute("UPDATE records SET payload=?,updated_date=? WHERE entity='Notification' AND id=?",
                  (json.dumps(data,ensure_ascii=False),iso_now(),rid))
        c.execute("COMMIT")
    return rid,data

def finish(rid, status, error=""):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM records WHERE entity='Notification' AND id=?",(rid,)).fetchone()
        if row:
            data=json.loads(row["payload"])
            if data.get("mail_status")=="sending":
                data["mail_status"]=status
                data["mail_error"]=error[:240] if error else ""
                c.execute("UPDATE records SET payload=?,updated_date=? WHERE entity='Notification' AND id=?",
                          (json.dumps(data,ensure_ascii=False),iso_now(),rid))
        c.execute("COMMIT")

def deliver_one():
    if not mail_ready():
        return False
    candidate=reserve()
    if not candidate: return False
    rid,data=candidate
    recipient=str(data.get("user_email") or "").strip()
    if not recipient or "\n" in recipient or "\r" in recipient or "@" not in recipient:
        finish(rid,"failed","Adresse destinataire invalide")
        return True
    subject=str(data.get("title") or "Notification CITRAT").replace("\r"," ").replace("\n"," ")[:150]
    message=str(data.get("message") or "")[:1000]
    # Do not place employee names, medical reasons, or RH documents in emails.
    content=("Une notification RH vous attend sur CITRAT.\n\n"
             +message+"\n\nAccédez à votre espace sécurisé : "+PUBLIC_URL
             +"\n\nCordialement,\nPortail digital CITRAT")
    try:
        send_mail(recipient,subject,content)
    except Exception as exc:
        attempts=int(data.get("mail_attempts") or 1)
        finish(rid,"failed" if attempts>=MAX_ATTEMPTS else "retry",
               type(exc).__name__)
        LOG.warning("Envoi SMTP échoué pour notification %s (tentative %d)",rid,attempts)
    else:
        finish(rid,"sent")
        LOG.info("Notification SMTP envoyée %s",rid)
    return True

def run():
    LOG.info("Démarrage du traitement des notifications CITRAT")
    while True:
        try:
            if not mail_ready():
                LOG.warning("SMTP non configuré : notifications conservées en attente")
                time.sleep(INTERVAL)
                continue
            sent=0
            while sent<25 and deliver_one():
                sent+=1
        except Exception:
            LOG.exception("Erreur transitoire dans le worker")
        time.sleep(INTERVAL)

if __name__=="__main__":
    run()
