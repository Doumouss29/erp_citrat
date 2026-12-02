"""Synchronisation idempotente entre compte portail SQLite et fiche RH Employee.

Les profils AccessProfile.is_staff=True sont seuls éligibles.
L'identifiant users.id est le lien stable; l'adresse e-mail n'est qu'un outil
de rapprochement pour les anciennes fiches dépourvues de ce lien.
"""
import json
import uuid
from datetime import datetime, timezone

def active_staff_profile(conn, grade):
    if not grade:
        return False
    rows=conn.execute("SELECT payload FROM records WHERE entity='AccessProfile'").fetchall()
    return any(p.get("profile_id")==grade and p.get("is_staff") is True
               for row in rows for p in [json.loads(row["payload"])])

def sync_employee(conn, uid, account, profile, create_if_missing=True):
    """Must run inside caller's SQLite transaction. Returns (id, created) or None.

    Only synchronized contact and office fields are updated; RH-controlled
    contract information, balances and validation state are left unchanged.
    """
    if not active_staff_profile(conn, profile.get("grade")):
        return None
    email=account["email"].strip().lower()
    rows=conn.execute("SELECT * FROM records WHERE entity='Employee'").fetchall()
    linked=[]
    email_matches=[]
    for row in rows:
        item=json.loads(row["payload"])
        if item.get("portal_user_id")==uid:
            linked.append((row,item))
        elif not item.get("portal_user_id") and str(item.get("email") or "").strip().lower()==email:
            email_matches.append((row,item))
    if len(linked)>1 or (not linked and len(email_matches)>1):
        raise ValueError("Plusieurs fiches RH correspondent au même compte : rapprochement manuel nécessaire")
    choice=(linked or email_matches)
    if not choice and not create_if_missing:
        return None
    first=str(profile.get("first_name") or "").strip()
    last=str(profile.get("last_name") or "").strip()
    office=str(profile.get("office") or "").strip()
    department=str(profile.get("department") or "").strip()
    changes={
        "portal_user_id":uid,
        "user_id":uid,
        "email":email,
        "first_name":first,
        "last_name":last,
        "phone":str(profile.get("telephone") or "").strip(),
        "office":office,
        "department":department,
        "portal_grade":str(profile.get("grade") or ""),
        "bureau_id":str(profile.get("bureau_id") or ""),
    }
    stamp=datetime.now(timezone.utc).isoformat()
    if choice:
        row,item=choice[0]
        # Never silently replace an existing, HR-managed field with an empty value.
        for key,value in changes.items():
            if value or key in ("department","office"):
                item[key]=value
        if not item.get("rh_status"):
            item["rh_status"]="a_completer" if not item.get("hire_date") else "complete"
        item["rh_synced_at"]=stamp
        conn.execute("UPDATE records SET payload=?,updated_date=? WHERE entity='Employee' AND id=?",
                     (json.dumps(item,ensure_ascii=False),stamp,row["id"]))
        return (row["id"],False)
    employee_id=str(uuid.uuid4())
    data={
        **changes,
        "employee_code":"CIT-"+uid.split("-")[0].upper(),
        "position":"À compléter par les RH",
        "rh_status":"a_completer",
        "rh_synced_at":stamp,
        "is_active":True,
        # No hire date, contract type, leave balances or sensitive details invented.
    }
    conn.execute("INSERT INTO records (entity,id,payload,created_date,updated_date) VALUES ('Employee',?,?,?,?)",
                 (employee_id,json.dumps(data,ensure_ascii=False),stamp,stamp))
    return (employee_id,True)

def normalize_office_assignment(conn, profile):
    """Update office IDs from the configured office name; refuse nonexistent offices."""
    name=str(profile.get("office") or "").strip()
    if not name:
        profile.update({"bureau_id":"","bureau_ids":[],"bureau_code":""})
        return profile
    offices=conn.execute("SELECT id,payload FROM records WHERE entity='OfficeTerminal'").fetchall()
    selected=[(row,json.loads(row["payload"])) for row in offices
              if str(json.loads(row["payload"]).get("office_name") or "").strip().casefold()==name.casefold()]
    if len(selected)!=1:
        raise ValueError("Le bureau sélectionné est introuvable ou ambigu")
    row,office=selected[0]
    profile.update({"office":office["office_name"],"bureau_id":row["id"],
                    "bureau_ids":[row["id"]],"bureau_code":office.get("code","")})
    return profile

def sync_user_from_db(conn,uid,create_if_missing=True):
    row=conn.execute("SELECT id,email,profile_json,account_status FROM users WHERE id=?",(uid,)).fetchone()
    if not row:
        return None
    if row["account_status"]!="active":
        return None
    return sync_employee(conn,row["id"],row, json.loads(row["profile_json"] or "{}"),create_if_missing)
