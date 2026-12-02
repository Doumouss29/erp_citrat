"""Durable SMTP outbox integration tests: no network or real emails."""
import os
import unittest
import uuid
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app,db
from backend import notification_worker as worker

class OutboxTests(unittest.TestCase):
    def test_delivery_is_separate_and_idempotent(self):
        with TestClient(app,base_url="https://testserver") as admin:
            login=admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]})
            self.assertEqual(login.status_code,200,login.text)
            unique=uuid.uuid4().hex[:8]
            notice=admin.post("/api/entities/Notification",json={
                "user_email":"recipient-"+unique+"@example.invalid",
                "type":"leave","title":"Votre demande RH","message":"Une demande attend votre décision",
                "mail_status":"pending","mail_attempts":0,"is_read":False})
            self.assertEqual(notice.status_code,200,notice.text)
            sent=[]
            with patch.object(worker,"mail_ready",return_value=True),patch.object(
                worker,"send_mail",side_effect=lambda to,subject,content:sent.append((to,subject,content))):
                self.assertTrue(worker.deliver_one())
            self.assertEqual(len(sent),1)
            self.assertEqual(sent[0][0],"recipient-"+unique+"@example.invalid")
            updated=admin.get("/api/entities/Notification/"+notice.json()["id"])
            self.assertEqual(updated.json()["mail_status"],"sent")
            self.assertEqual(updated.json()["mail_attempts"],1)
            self.assertFalse(worker.due(updated.json(),worker.datetime.now(worker.timezone.utc)))
if __name__=="__main__":
    unittest.main()
