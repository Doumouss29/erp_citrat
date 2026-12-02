"""Tests de création et de synchronisation des fiches RH des comptes Personnel interne."""
import json
import os
import re
import unittest
import uuid
from fastapi.testclient import TestClient
from backend import account_workflow
from backend.main import app

class StaffProvisioningTests(unittest.TestCase):
    def test_staff_hr_creation_idempotence_and_reassignment(self):
        old_ready,old_send=account_workflow.mail_ready,account_workflow.send_mail
        messages=[]
        account_workflow.mail_ready=lambda:True
        account_workflow.send_mail=lambda to,subject,content:messages.append(content)
        try:
            suffix=uuid.uuid4().hex[:8]
            grade="staff_"+suffix
            office="BUREAU_"+suffix.upper()
            em="staff-"+suffix+"@example.invalid"
            with TestClient(app,base_url="https://testserver") as admin, TestClient(app,base_url="https://testserver") as visitor:
                login=admin.post("/api/auth/login",json={
                    "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]})
                self.assertEqual(login.status_code,200,login.text)
                p=admin.post("/api/entities/AccessProfile",json={
                    "profile_id":grade,"name":"Personnel de test",
                    "apps":["rhcgesn"],"is_staff":True})
                self.assertEqual(p.status_code,200,p.text)
                o=admin.post("/api/entities/OfficeTerminal",json={"office_name":office,"code":"ABJ"})
                self.assertEqual(o.status_code,200,o.text)
                signup=visitor.post("/api/public/signup",json={
                    "email":em,"first_name":"Marie","last_name":"Kouassi",
                    "telephone":"+225 0700000000","password":"SecureTestPassword2026!"})
                self.assertEqual(signup.status_code,200,signup.text)
                otp=re.search(r"\b\d{6}\b",messages[-1]).group(0)
                self.assertEqual(visitor.post("/api/public/signup/verify",json={"email":em,"otp":otp}).status_code,200)
                req=next(x for x in admin.get("/api/admin/registrations").json() if x["email"]==em)
                approval=admin.post(f"/api/admin/registrations/{req['id']}/decision",json={
                    "action":"approve","grade":grade,"office":office})
                self.assertEqual(approval.status_code,200,approval.text)
                user=next(x for x in admin.get("/api/admin/users").json() if x["email"]==em)
                employees=[x for x in admin.get("/api/entities/Employee").json() if x.get("portal_user_id")==user["id"]]
                self.assertEqual(len(employees),1)
                emp=employees[0]
                self.assertEqual(emp["email"],em)
                self.assertEqual(emp["office"],office)
                self.assertEqual(emp["rh_status"],"a_completer")
                self.assertEqual(emp["position"],"À compléter par les RH")
                self.assertEqual(emp["first_name"],"Marie")
                # L'agent accède à sa propre fiche, même sans droit de lecture
                # sur le répertoire global des employés.
                self.assertEqual(visitor.post("/api/auth/login",json={
                    "email":em,"password":"SecureTestPassword2026!"}).status_code,200)
                self.assertEqual(visitor.post("/api/auth/consent",json={"version":"1"}).status_code,200)
                own=visitor.get("/api/rh/my-employee")
                self.assertEqual(own.status_code,200,own.text)
                self.assertEqual(own.json()["id"],emp["id"])
                self.assertEqual(own.json()["portal_user_id"],user["id"])
                self.assertNotIn("contract_history",own.json())
                self.assertEqual(visitor.get("/api/entities/Employee").status_code,403)

                # RH edits remain RH-owned when account details sync.
                updated=admin.patch("/api/entities/Employee/"+emp["id"],json={
                    "position":"Technicienne","contract_type":"CDI","hire_date":"2026-01-05"})
                self.assertEqual(updated.status_code,200,updated.text)
                edited=admin.patch("/api/admin/users/"+user["id"],json={"telephone":"+225 0102030405"})
                self.assertEqual(edited.status_code,200,edited.text)
                again=admin.post(f"/api/admin/accounts/{user['id']}/sync-employee",json={})
                self.assertEqual(again.status_code,200,again.text)
                self.assertFalse(again.json()["created"])
                emps=[x for x in admin.get("/api/entities/Employee").json() if x.get("portal_user_id")==user["id"]]
                self.assertEqual(len(emps),1)
                self.assertEqual(emps[0]["phone"],"+225 0102030405")
                self.assertEqual(emps[0]["position"],"Technicienne")
                self.assertEqual(emps[0]["contract_type"],"CDI")
                # New office updates the existing RH record, no duplicate.
                other="BUREAU2_"+suffix.upper()
                self.assertEqual(admin.post("/api/entities/OfficeTerminal",json={"office_name":other}).status_code,200)
                self.assertEqual(admin.patch("/api/admin/users/"+user["id"],json={"office":other}).status_code,200)
                emps=[x for x in admin.get("/api/entities/Employee").json() if x.get("portal_user_id")==user["id"]]
                self.assertEqual(len(emps),1)
                self.assertEqual(emps[0]["office"],other)
                # Re-approving does not repeat the provisioning.
                repeat=admin.post(f"/api/admin/registrations/{req['id']}/decision",
                    json={"action":"approve","grade":grade,"office":office})
                self.assertEqual(repeat.status_code,409,repeat.text)

        finally:
            account_workflow.mail_ready=old_ready
            account_workflow.send_mail=old_send

    def test_existing_staff_account_can_self_provision_only_own_employee(self):
        suffix=uuid.uuid4().hex[:8]
        grade="legacy_staff_"+suffix
        em="legacy-"+suffix+"@example.invalid"
        password="ExistingStaffSecret2026!"
        with TestClient(app,base_url="https://testserver") as admin, TestClient(app,base_url="https://testserver") as staff:
            result=admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]})
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(admin.post("/api/entities/AccessProfile",json={
                "profile_id":grade,"name":"Personnel existant",
                "apps":["rhcgesn"],"is_staff":True}).status_code,200)
            uid=str(uuid.uuid4())
            from backend.main import db, hash_pw
            with db() as c:
                c.execute("""INSERT INTO users (id,email,name,password_hash,role,profile_json,account_status)
                             VALUES (?,?,?,?,?,?,?)""",
                          (uid,em,"Compte antérieur",hash_pw(password),"user",
                           json.dumps({"first_name":"Fatou","last_name":"Traore",
                                       "grade":grade,"office":"ABIDJAN"}),"active"))
            self.assertEqual(staff.post("/api/auth/login",json={
                "email":em,"password":password}).status_code,200)
            self.assertEqual(staff.post("/api/auth/consent",json={"version":"1"}).status_code,200)
            self.assertEqual(staff.get("/api/rh/my-employee").status_code,404)
            created=staff.post("/api/rh/ensure-my-employee",json={})
            self.assertEqual(created.status_code,200,created.text)
            self.assertTrue(created.json()["created"])
            repeat=staff.post("/api/rh/ensure-my-employee",json={})
            self.assertEqual(repeat.status_code,200,repeat.text)
            self.assertFalse(repeat.json()["created"])
            self.assertEqual(repeat.json()["employee_id"],created.json()["employee_id"])
            personal=staff.get("/api/rh/my-employee")
            self.assertEqual(personal.status_code,200,personal.text)
            self.assertEqual(personal.json()["portal_user_id"],uid)
            self.assertEqual(staff.get("/api/entities/Employee").status_code,403)
            self.assertEqual(staff.post("/api/admin/accounts/"+uid+"/sync-employee",json={}).status_code,403)

    def test_calendar_replaces_base44_function_and_hides_other_offices(self):
        suffix=uuid.uuid4().hex[:8]
        grade="cal_"+suffix
        staff_email="calendar-"+suffix+"@example.invalid"
        from backend.main import db, hash_pw
        with TestClient(app,base_url="https://testserver") as admin, TestClient(app,base_url="https://testserver") as agent:
            self.assertEqual(admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]}).status_code,200)
            self.assertEqual(admin.post("/api/entities/AccessProfile",json={
                "profile_id":grade,"name":"Calendrier test","apps":["rhcgesn"],"is_staff":True}).status_code,200)
            uid=str(uuid.uuid4())
            with db() as c:
                c.execute("""INSERT INTO users (id,email,name,password_hash,role,profile_json,account_status)
                             VALUES (?,?,?,?,?,?,?)""",
                          (uid,staff_email,"Agent calendrier",hash_pw("SecureCalendarPassword2026!"),
                           "user",json.dumps({"grade":grade,"office":"ABIDJAN"}),"active"))
            for office,name,email in [
                ("ABIDJAN","Agent calendrier",staff_email),
                ("BOUAKE","Autre collègue","colleague-"+suffix+"@example.invalid")
            ]:
                response=admin.post("/api/entities/LeaveRequest",json={
                    "employee_name":name,"employee_email":email,"office":office,
                    "start_date":"2026-12-10","end_date":"2026-12-12","status":"approved",
                    "reason":"CONFIDENTIEL"})
                self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(agent.post("/api/auth/login",json={
                "email":staff_email,"password":"SecureCalendarPassword2026!"}).status_code,200)
            self.assertEqual(agent.post("/api/auth/consent",json={"version":"1"}).status_code,200)
            response=agent.get("/api/rh/team-calendar?start=2026-12-01&end=2026-12-31")
            self.assertEqual(response.status_code,200,response.text)
            events=response.json()["events"]
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]["employee_name"],"Agent calendrier")
            self.assertNotIn("reason",str(events))
            self.assertEqual(agent.get("/api/rh/team-calendar?start=2026-12-31&end=2026-12-01").status_code,422)

    def test_external_profile_never_creates_employee(self):
        suffix=uuid.uuid4().hex[:8]
        grade="external_"+suffix
        with TestClient(app,base_url="https://testserver") as admin:
            login=admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]})
            self.assertEqual(login.status_code,200)
            p=admin.post("/api/entities/AccessProfile",json={
                "profile_id":grade,"name":"Externe","apps":[],"is_staff":False})
            self.assertEqual(p.status_code,200,p.text)
            uid=str(uuid.uuid4())
            from backend.main import db, hash_pw
            with db() as c:
                c.execute("""INSERT INTO users (id,email,name,password_hash,role,profile_json,account_status)
                             VALUES (?,?,?,?,?,?,?)""",
                          (uid,"externe-"+suffix+"@example.invalid","Externe",
                           hash_pw("SecureExternalPassword2026!"),"user",
                           json.dumps({"grade":grade,"office":"ABIDJAN"}),"active"))
            response=admin.post("/api/admin/accounts/"+uid+"/sync-employee",json={})
            self.assertEqual(response.status_code,422,response.text)
            emps=admin.get("/api/entities/Employee").json()
            self.assertFalse(any(x.get("portal_user_id")==uid for x in emps))
            with TestClient(app,base_url="https://testserver") as external:
                self.assertEqual(external.post("/api/auth/login",json={
                    "email":"externe-"+suffix+"@example.invalid",
                    "password":"SecureExternalPassword2026!"}).status_code,200)
                self.assertEqual(external.get("/api/rh/my-employee").status_code,403)

