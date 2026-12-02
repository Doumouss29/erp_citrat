"""End-to-end RH workflow migration tests; isolated database via CI DATA_DIR."""
import json
import os
import uuid
import unittest
from fastapi.testclient import TestClient
from backend.main import app,db,hash_pw

def make_user(admin, grade, office, name):
    suffix=uuid.uuid4().hex[:8]
    email=f"{name}-{suffix}@example.invalid"
    uid=str(uuid.uuid4())
    password="SecureRHIntegrationPassword2026!"
    with db() as c:
        c.execute("""INSERT INTO users (id,email,name,password_hash,role,profile_json,account_status)
                     VALUES (?,?,?,?,?,?,?)""",
                  (uid,email,name,hash_pw(password),"user",
                   json.dumps({"grade":grade,"office":office}),"active"))
    session=TestClient(app,base_url="https://testserver")
    assert session.post("/api/auth/login",json={"email":email,"password":password}).status_code==200
    assert session.post("/api/auth/consent",json={"version":"1"}).status_code==200
    return session,uid,email

class RhWorkflowMigrationTests(unittest.TestCase):
    def test_submit_review_and_office_scope(self):
        suffix=uuid.uuid4().hex[:8]
        staff_grade="employe_"+suffix
        manager_grade="responsable_"+suffix
        rules={"view":True,"create":False,"edit":False,"delete":False,"export":False,
               "approve":True,"scope":"office"}
        with TestClient(app,base_url="https://testserver") as admin:
            login=admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]})
            self.assertEqual(login.status_code,200,login.text)
            for grade,staff,rights in [
                (staff_grade,True,{}),
                (manager_grade,True,{"rhcgesn":{"leave":rules,"employees":{
                    **rules,"approve":False}}})
            ]:
                response=admin.post("/api/entities/AccessProfile",json={
                    "profile_id":grade,"name":grade,"is_staff":staff,
                    "apps":["rhcgesn"],"permissions":rights})
                self.assertEqual(response.status_code,200,response.text)
            agent,agent_id,agent_email=make_user(admin,staff_grade,"ABIDJAN","agent")
            manager,_,_=make_user(admin,manager_grade,"ABIDJAN","rh")
            outsider,_,_=make_user(admin,manager_grade,"BOUAKE","autre_rh")
            try:
                employee=admin.post("/api/entities/Employee",json={
                    "employee_code":"CI-"+suffix,"first_name":"Marie","last_name":"Traore",
                    "email":agent_email,"office":"ABIDJAN","department":"RH",
                    "position":"Technicienne","portal_user_id":agent_id,"is_active":True,
                    "remaining_year_days":15})
                self.assertEqual(employee.status_code,200,employee.text)
                # Rejet de champs protégés et de dates aberrantes.
                bad=agent.post("/api/functions/rhRequest",json={
                    "action":"submit","kind":"leave","data":{
                        "start_date":"2026-12-10","end_date":"2026-12-12","status":"approved"}})
                self.assertEqual(bad.status_code,422,bad.text)
                response=agent.post("/api/functions/rhRequest",json={
                    "action":"submit","kind":"leave",
                    "data":{"start_date":"2026-12-10","end_date":"2026-12-12","leave_type":"annuel"}})
                self.assertEqual(response.status_code,200,response.text)
                created=response.json()["data"]["record"]
                self.assertEqual(created["status"],"pending_review")
                self.assertEqual(created["total_days"],3)
                inbox=manager.get("/api/entities/Notification")
                self.assertEqual(inbox.status_code,200,inbox.text)
                self.assertTrue(any(x.get("related_id")==created["id"] for x in inbox.json()))
                self.assertFalse(any(x.get("related_id")==created["id"] for x in outsider.get("/api/entities/Notification").json()))
                notice=next(x for x in inbox.json() if x.get("related_id")==created["id"])
                self.assertEqual(manager.patch("/api/entities/Notification/"+notice["id"],
                    json={"is_read":True}).status_code,200)
                self.assertEqual(outsider.patch("/api/entities/Notification/"+notice["id"],
                    json={"is_read":True}).status_code,403)
                rid=created["id"]
                self.assertEqual(outsider.post("/api/functions/rhRequest",json={
                    "action":"review","kind":"leave","id":rid,"approved":True}).status_code,403)
                self.assertEqual(agent.post("/api/functions/rhRequest",json={
                    "action":"review","kind":"leave","id":rid,"approved":True}).status_code,403)
                self.assertEqual(manager.post("/api/functions/rhRequest",json={
                    "action":"review","kind":"leave","id":rid,"approved":False}).status_code,422)
                decision=manager.post("/api/functions/rhRequest",json={
                    "action":"review","kind":"leave","id":rid,"approved":True,"comment":"Validé"})
                self.assertEqual(decision.status_code,200,decision.text)
                self.assertEqual(decision.json()["data"]["record"]["status"],"approved")
                employee_inbox=agent.get("/api/entities/Notification")
                self.assertTrue(any(x.get("related_id")==rid for x in employee_inbox.json()))
                self.assertEqual(manager.post("/api/functions/rhRequest",json={
                    "action":"review","kind":"leave","id":rid,"approved":True}).status_code,409)
                employee_now=admin.get("/api/entities/Employee/"+employee.json()["id"])
                self.assertEqual(employee_now.json()["remaining_year_days"],12)
                # Nouvelle demande en attente : l'auteur peut la retirer.
                pending=agent.post("/api/functions/rhRequest",json={
                    "action":"submit","kind":"absence",
                    "data":{"start_date":"2026-12-14","end_date":"2026-12-14","absence_type":"autre"}})
                self.assertEqual(pending.status_code,200,pending.text)
                absent_id=pending.json()["data"]["record"]["id"]
                cancelled=agent.post("/api/functions/rhRequest",json={
                    "action":"cancel","kind":"absence","id":absent_id})
                self.assertEqual(cancelled.status_code,200,cancelled.text)
                self.assertEqual(admin.get("/api/entities/Absence/"+absent_id).status_code,404)
                self.assertEqual(manager.get("/api/entities/ConfigurationApp").status_code,403)
                self.assertEqual(manager.get("/api/rh/workflow/validators").status_code,200)
                # An HR manager with scope office only sees Abidjan.
                self.assertEqual(outsider.get("/api/entities/LeaveRequest").json(),[])
                self.assertEqual(len(manager.get("/api/entities/LeaveRequest").json()),1)
            finally:
                agent.close()
                manager.close()
                outsider.close()

    def test_unauthorized_delegate_and_balance_reconcile(self):
        with TestClient(app,base_url="https://testserver") as admin:
            self.assertEqual(admin.post("/api/auth/login",json={
                "email":os.environ["ADMIN_EMAIL"],"password":os.environ["ADMIN_PASSWORD"]}).status_code,200)
            result=admin.post("/api/functions/syncLeaveBalances",json={"year":2026})
            self.assertEqual(result.status_code,200,result.text)
            self.assertIn("updated",result.json()["data"])

if __name__=="__main__":
    unittest.main()
