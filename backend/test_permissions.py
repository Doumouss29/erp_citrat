"""RBAC regression tests, using a dedicated disposable SQLite file in CI."""
import os
import uuid
import unittest
from fastapi.testclient import TestClient
from backend.main import app, db, hash_pw

class PermissionTests(unittest.TestCase):
    def test_hr_office_view_includes_employee_requests_and_time_entries(self):
        suffix=uuid.uuid4().hex[:8]
        grade="hr_office_"+suffix
        email="manager-"+suffix+"@example.invalid"
        with TestClient(app,base_url="https://testserver") as admin, TestClient(app,base_url="https://testserver") as rh:
            self.assertEqual(admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]}).status_code,200)
            permissions={module:{"view":True,"scope":"office"} for module in
                         ("employees","leave","time","reports")}
            res=admin.post("/api/entities/AccessProfile",json={
                "profile_id":grade,"name":"Responsable RH local",
                "apps":["rhcgesn"],"permissions":{"rhcgesn":permissions}})
            self.assertEqual(res.status_code,200,res.text)
            ab=admin.post("/api/entities/Employee",json={"first_name":"Marie","office":"ABIDJAN"})
            bk=admin.post("/api/entities/Employee",json={"first_name":"Fatou","office":"BOUAKE"})
            self.assertEqual(ab.status_code,200,ab.text)
            self.assertEqual(bk.status_code,200,bk.text)
            for record_type in ("LeaveRequest","TimeEntry","DailyWorkLog"):
                for emp in (ab.json(),bk.json()):
                    r=admin.post("/api/entities/"+record_type,json={
                        "employee_id":emp["id"],"employee_email":"test-"+emp["id"]+"@example.invalid",
                        "date":"2026-12-01"})
                    self.assertEqual(r.status_code,200,r.text)
            uid=str(uuid.uuid4())
            with db() as c:
                c.execute("""INSERT INTO users(id,email,name,password_hash,role,profile_json,account_status)
                             VALUES (?,?,?,?,?,?,?)""",
                    (uid,email,"RH Abidjan",hash_pw("ManagerRHTestPassword2026!"),"user",
                     '{"grade":"'+grade+'","office":"ABIDJAN"}',"active"))
            self.assertEqual(rh.post("/api/auth/login",json={
                "email":email,"password":"ManagerRHTestPassword2026!"}).status_code,200)
            self.assertEqual(rh.post("/api/auth/consent",json={"version":"1"}).status_code,200)
            grants=rh.get("/api/permissions/me")
            self.assertEqual(grants.status_code,200,grants.text)
            self.assertTrue(grants.json()["rhcgesn"]["employees"]["view"])
            for entity in ("Employee","LeaveRequest","TimeEntry","DailyWorkLog"):
                rows=rh.get("/api/entities/"+entity+"?limit=100")
                self.assertEqual(rows.status_code,200,rows.text)
                known_ids={ab.json()["id"],bk.json()["id"]}
                actual=[row for row in rows.json()
                        if (row.get("id") if entity=="Employee" else row.get("employee_id")) in known_ids]
                self.assertEqual(len(actual),1,entity+" "+rows.text)
                if entity=="Employee":
                    self.assertEqual(actual[0]["id"],ab.json()["id"])
                else:
                    self.assertEqual(actual[0]["employee_id"],ab.json()["id"])
            self.assertEqual(rh.get("/api/entities/LeaveRequest/export").status_code,403)
            self.assertEqual(rh.patch("/api/entities/Employee/"+ab.json()["id"],
                json={"first_name":"Malicious"}).status_code,403)

    def test_denial_by_default_and_office_isolation(self):
        suffix=uuid.uuid4().hex[:9]
        profile_id="limited_"+suffix
        email="restricted-"+suffix+"@example.invalid"
        pw="StrongAccessPassword2026!"
        with TestClient(app,base_url="https://testserver") as admin, TestClient(app,base_url="https://testserver") as staff:
            signin=admin.post("/api/auth/login",json={"email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]})
            self.assertEqual(signin.status_code,200,signin.text)
            rule={"view":True,"create":True,"edit":False,"delete":False,"export":False,"approve":False,"scope":"office"}
            p=admin.post("/api/entities/AccessProfile",json={
                "profile_id":profile_id,"name":"Profil limité",
                "apps":["rhcgesn"],"permissions":{"rhcgesn":{"employees":rule}}})
            self.assertEqual(p.status_code,200,p.text)
            pid=p.json()["id"]
            ab=admin.post("/api/entities/Employee",json={"name":"Equipe ABJ","office":"ABIDJAN"})
            bk=admin.post("/api/entities/Employee",json={"name":"Equipe BKE","office":"BOUAKE"})
            self.assertEqual(ab.status_code,200,ab.text)
            self.assertEqual(bk.status_code,200,bk.text)
            uid=str(uuid.uuid4())
            with db() as c:
                c.execute("""INSERT INTO users(id,email,name,password_hash,role,profile_json,account_status)
                             VALUES (?,?,?,?,?,?,?)""",
                    (uid,email,"Compte limité",hash_pw(pw),"user",
                     '{"grade":"'+profile_id+'","office":"ABIDJAN"}',"active"))
            self.assertEqual(staff.post("/api/auth/login",json={"email":email,"password":pw}).status_code,200)
            self.assertEqual(staff.get("/api/entities/Employee").status_code,403)
            consent=staff.post("/api/auth/consent",json={"version":"1"})
            self.assertEqual(consent.status_code,200,consent.text)
            listing=staff.get("/api/entities/Employee")
            self.assertEqual(listing.status_code,200,listing.text)
            self.assertIn(ab.json()["id"],[x["id"] for x in listing.json()])
            self.assertNotIn(bk.json()["id"],[x["id"] for x in listing.json()])
            filtering=staff.post("/api/entities/Employee/filter",json={"query":{},"limit":100})
            self.assertEqual(filtering.status_code,200,filtering.text)
            self.assertEqual(len(filtering.json()),1)
            self.assertEqual(staff.get("/api/entities/Employee/"+bk.json()["id"]).status_code,403)
            self.assertEqual(staff.get("/api/entities/Employee/export").status_code,403)
            self.assertEqual(staff.patch("/api/entities/Employee/"+ab.json()["id"],json={"name":"Hack"}).status_code,403)
            self.assertEqual(staff.delete("/api/entities/Employee/"+ab.json()["id"]).status_code,403)
            self.assertEqual(staff.post("/api/entities/Employee",json={"name":"BKE","office":"BOUAKE"}).status_code,403)
            self.assertEqual(staff.post("/api/entities/Employee/bulk",json=[
                {"name":"ABJ","office":"ABIDJAN"},{"name":"BKE","office":"BOUAKE"}
            ]).status_code,403)
            good=staff.post("/api/entities/Employee",json={"name":"New ABJ","office":"ABIDJAN"})
            self.assertEqual(good.status_code,200,good.text)
            self.assertEqual(staff.get("/api/entities/Absence").status_code,403)
            self.assertEqual(staff.get("/api/entities/OfficeTerminal").status_code,403)
            self.assertEqual(staff.patch("/api/admin/users/"+uid,json={"role":"admin"}).status_code,403)
            p_read=staff.get("/api/entities/AccessProfile")
            self.assertEqual(p_read.status_code,200,p_read.text)
            self.assertNotIn("permissions",p_read.json()[0])
            denied=admin.patch("/api/admin/users/"+uid,json={
                "permission_denials":{"rhcgesn":{"employees":["view"]}}})
            self.assertEqual(denied.status_code,200,denied.text)
            self.assertEqual(staff.get("/api/entities/Employee").status_code,403)
            self.assertEqual(staff.get("/api/permissions/me").status_code,200)
            self.assertFalse(staff.get("/api/permissions/me").json()["rhcgesn"]["employees"]["view"])
            bad=admin.patch("/api/entities/AccessProfile/"+pid,
               json={"permissions":{"rhcgesn":{"employees":{"scope":"unlimited"}}}})
            self.assertEqual(bad.status_code,422,bad.text)
            self.assertEqual(staff.get("/api/admin/access-events").status_code,403)

if __name__=="__main__":
    unittest.main()
