"""Time terminal integration: office isolation and same-day punch sequence."""
import json
import os
import uuid
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app, db, hash_pw

class ClockDate(datetime):
    at=datetime(2026,12,2,8,30,tzinfo=timezone.utc)
    @classmethod
    def now(cls, tz=None):
        return cls.at

class PointageTests(unittest.TestCase):
    def test_terminal_scope_and_server_time(self):
        suffix=uuid.uuid4().hex[:8]
        email=f"terminal-{suffix}@example.invalid"
        pw="SecureTerminalPassword2026!"
        with TestClient(app,base_url="https://testserver") as admin, TestClient(app,base_url="https://testserver") as terminal:
            login=admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]})
            self.assertEqual(login.status_code,200,login.text)
            self.assertEqual(admin.post("/api/entities/OfficeTerminal",json={
                "office_name":"ABIDJAN","email":email,"is_active":True}).status_code,200)
            aid=admin.post("/api/entities/Employee",json={
                "first_name":"Marie","last_name":"Traore","office":"ABIDJAN",
                "employee_code":"ABJ-"+suffix,"position":"Technicienne","is_active":True})
            other=admin.post("/api/entities/Employee",json={
                "first_name":"Autre","last_name":"Agence","office":"BOUAKE",
                "employee_code":"BKE-"+suffix,"is_active":True})
            self.assertEqual(aid.status_code,200,aid.text)
            self.assertEqual(other.status_code,200,other.text)
            uid=str(uuid.uuid4())
            with db() as c:
                c.execute("""INSERT INTO users (id,email,name,password_hash,role,profile_json,account_status)
                             VALUES (?,?,?,?,?,?,?)""",
                          (uid,email,"Bureau Abidjan",hash_pw(pw),"user","{}","active"))
            self.assertEqual(terminal.post("/api/auth/login",json={
                "email":email,"password":pw}).status_code,200)
            with patch("backend.pointage.datetime", ClockDate):
                rejected=terminal.post("/api/functions/pointage",json={
                    "action":"punch","code":"BKE-"+suffix,"type":"entry"})
                self.assertEqual(rejected.status_code,403,rejected.text)
                first=terminal.post("/api/functions/pointage",json={
                    "action":"punch","code":"ABJ-"+suffix,"type":"entry"})
                self.assertEqual(first.status_code,200,first.text)
                self.assertTrue(first.json()["data"]["success"])
                duplicate=terminal.post("/api/functions/pointage",json={
                    "action":"punch","code":"ABJ-"+suffix,"type":"entry"})
                self.assertEqual(duplicate.status_code,409,duplicate.text)
                ClockDate.at=datetime(2026,12,2,17,30,tzinfo=timezone.utc)
                exit_resp=terminal.post("/api/functions/pointage",json={
                    "action":"punch","code":"ABJ-"+suffix,"type":"exit"})
                self.assertEqual(exit_resp.status_code,200,exit_resp.text)
                worklogs=admin.post("/api/entities/DailyWorkLog/filter",json={
                    "query":{"employee_id":aid.json()["id"]}})
                self.assertEqual(worklogs.status_code,200,worklogs.text)
                self.assertEqual(len(worklogs.json()),1)
                self.assertEqual(worklogs.json()[0]["entry_time"],"08:30")
                self.assertEqual(worklogs.json()[0]["exit_time"],"17:30")
                self.assertEqual(worklogs.json()[0]["hours_worked"],7.5)

if __name__=="__main__":
    unittest.main()
