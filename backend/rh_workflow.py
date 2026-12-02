"""CITRAT standalone RH workflows backed by SQLite.

These functions replace legacy Base44 functions; never invoke Base44 or grant
privileges based on a grade name. Every workflow write is atomic and audited.
"""
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from fastapi import HTTPException
from backend.permissions import may, within_scope, scope_record, resolve_rule
from backend.hr_link import active_staff_profile

ENTITIES={"leave":"LeaveRequest","absence":"Absence"}
LEAVE_TYPES={"annuel","maladie","maternite","special","sans_solde"}
ABSENCE_TYPES={"maladie","accident_travail","formation","mission","personnel","autre",
    "mariage_travailleur","mariage_enfant_frere_soeur","deces_conjoint",
    "deces_enfant_pere_mere","deces_frere_soeur","deces_beau_parent",
    "naissance_enfant","bapteme_enfant","premiere_communion","demenagement"}
HOLIDAYS={(1,1),(5,1),(8,7),(8,15),(11,1),(11,15),(12,25)}
VALID_FIELDS={"start_date","end_date","reason","leave_type","leave_period",
              "absence_type","deduct_from_leave","is_urgent","justification_url",
              "justification_file_url"}
STATE_LEVELS={"pending_level1":1,"pending_level2":2,"pending_level3":3,"pending_review":0}

def now():
    return datetime.now(timezone.utc).isoformat()

def lower(value):
    return str(value or "").strip().casefold()

def read_rows(conn,entity):
    return [(row["id"],json.loads(row["payload"])) for row in
            conn.execute("SELECT id,payload FROM records WHERE entity=?",(entity,))]

def write_row(conn,entity,record_id,obj):
    conn.execute("UPDATE records SET payload=?,updated_date=? WHERE entity=? AND id=?",
                 (json.dumps(obj,ensure_ascii=False),now(),entity,record_id))

def create_row(conn,entity,obj):
    record_id=str(uuid.uuid4())
    stamp=now()
    conn.execute("INSERT INTO records (entity,id,payload,created_date,updated_date) VALUES (?,?,?,?,?)",
                 (entity,record_id,json.dumps(obj,ensure_ascii=False),stamp,stamp))
    return {**obj,"id":record_id,"created_date":stamp,"updated_date":stamp}

def employee_for(conn,user,employee_id=None):
    rows=read_rows(conn,"Employee")
    if employee_id:
        matches=[(rid,emp) for rid,emp in rows if rid==employee_id]
    else:
        matches=[(rid,emp) for rid,emp in rows if emp.get("portal_user_id")==user["id"]]
        if not matches:
            matches=[(rid,emp) for rid,emp in rows if lower(emp.get("email"))==lower(user["email"])]
    if len(matches)!=1:
        raise HTTPException(409,"Fiche RH absente ou liaison ambiguë : contactez l'administrateur")
    rid,emp=matches[0]
    return {**emp,"id":rid}

def validators(conn):
    records=[p for _,p in read_rows(conn,"ConfigurationApp") if p.get("cle")=="workflow_validators"]
    if len(records)>1:
        raise HTTPException(409,"Plusieurs configurations de validation RH existent")
    v=records[0].get("valeur") if records else {}
    return v if isinstance(v,dict) else {}

def next_reviewer(cfg,employee,level):
    if level==1:
        rows=[x for x in cfg.get("level1",[]) if x.get("actif") is not False and x.get("email")]
        office=lower(employee.get("office"))
        department=lower(employee.get("department"))
        code=lower(employee.get("employee_code"))
        specific=next((x for x in cfg.get("level1_by_employee",[])
                       if lower(x.get("employee_code"))==code and code),None)
        if specific: return specific["email"]
        return next((x["email"] for x in rows if lower(x.get("localite"))==office
                     and lower(x.get("departement"))==department),None) or next(
                       (x["email"] for x in rows if lower(x.get("localite"))==office
                        and not x.get("departement")),None) or next(
                       (x["email"] for x in rows if lower(x.get("localite"))=="__default__"),"")
    person=cfg.get("level2" if level==2 else "level3") or {}
    return str(person.get("email") or "").strip()

def initial_review_state(cfg,employee,requester):
    # Existing configured 1→2→3 chain is preserved. New deployments with no
    # configured validators use one approval stage, still subject to RBAC.
    chain=[level for level in (1,2,3) if next_reviewer(cfg,employee,level)]
    if not chain: return "pending_review",{},[]
    # A configured chain must have explicit next approvers, no phantom approval.
    start=chain[0]
    changes={}
    for n in (1,2,3):
        changes[f"level{n}_approver_email"]=next_reviewer(cfg,employee,n)
        changes[f"level{n}_status"]="pending" if n in chain else "not_applicable"
    return f"pending_level{start}",changes,chain

def valid_dates(kind,data):
    try:
        start=date.fromisoformat(str(data.get("start_date") or ""))
        end=date.fromisoformat(str(data.get("end_date") or ""))
    except ValueError:
        raise HTTPException(422,"Dates requises au format AAAA-MM-JJ")
    span=(end-start).days+1
    if not 1<=span<=366:
        raise HTTPException(422,"La durée doit être comprise entre 1 et 366 jours")
    if kind=="leave": return start,end,span
    total=0
    current=start
    while current<=end:
        if current.weekday()!=6 and (current.month,current.day) not in HOLIDAYS:
            total+=1
        current+=timedelta(days=1)
    return start,end,total

def ensure_rh_member(conn,current):
    if current["role"]=="admin": return
    if current.get("consentement_version")!="1":
        raise HTTPException(403,"Notice de confidentialité à accepter")
    grade=current.get("grade")
    profiles=[p for _,p in read_rows(conn,"AccessProfile") if p.get("profile_id")==grade]
    if not profiles or "rhcgesn" not in (profiles[0].get("apps") or []):
        raise HTTPException(403,"RH-CITRAT n'est pas attribué à votre profil")

def enforce_scope(current,db,entity,action,record):
    rule=may(current,db,entity,action)
    candidate=scope_record(db,entity,record)
    if not within_scope(current,candidate,rule["scope"]):
        raise HTTPException(403,"Données hors de votre périmètre")

def balance_apply(conn,employee,kind,request,sign=1):
    """Update explicit balances only; do not invent 15-day entitlements."""
    if not employee: return
    days=float(request.get("total_days") or 0)
    if days<=0: return
    changes={}
    if kind=="absence":
        changes["absence_days_used"]=max(0,float(employee.get("absence_days_used") or 0)+sign*days)
    else:
        key=("remaining_december_days" if request.get("leave_period") in ("collectif","decembre")
             else "remaining_year_days")
        if employee.get(key) is not None:
            changes[key]=max(0,float(employee[key])-sign*days)
    if changes:
        write_row(conn,"Employee",employee["id"],{**employee,**changes})

def notify(conn,email,kind,title,message,related_id):
    email=lower(email)
    if not email or "@" not in email:
        return
    create_row(conn,"Notification",{
        "user_email":email,"type":kind,"title":title[:160],
        "message":message[:1000],"related_id":related_id,"is_read":False,
        "mail_status":"pending","mail_attempts":0
    })

def notification_recipients(db,conn,kind,employee,requester):
    """Recipients allowed to approve this exact employee's request."""
    target={"employee_id":employee["id"],"office":employee.get("office"),
            "bureau_id":employee.get("bureau_id"),"department":employee.get("department")}
    accounts=conn.execute("SELECT id,email,role,profile_json,account_status FROM users").fetchall()
    result=set()
    for row in accounts:
        if row["account_status"]!="active" or lower(row["email"])==lower(requester):
            continue
        profile=json.loads(row["profile_json"] or "{}")
        identity={**profile,"id":row["id"],"email":row["email"],"role":row["role"],
                  "consentement_version":profile.get("consentement_version")}
        try:
            enforce_scope(identity,db,ENTITIES[kind],"approve",target)
        except HTTPException:
            continue
        result.add(row["email"])
    return sorted(result)

def workflow(db,current,body):
    if not isinstance(body,dict): raise HTTPException(422,"Objet JSON attendu")
    action=body.get("action")
    kind=body.get("kind")
    if kind not in ENTITIES or action not in ("submit","review","cancel"):
        raise HTTPException(422,"Action RH inconnue")
    entity=ENTITIES[kind]
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        ensure_rh_member(c,current)
        cfg=validators(c)
        if action=="submit":
            raw=body.get("data") or {}
            if not isinstance(raw,dict): raise HTTPException(422,"Demande invalide")
            # Whitelist, never trust identity, status, validators, balances or totals.
            if set(raw)-VALID_FIELDS: raise HTTPException(422,"Champ de demande inconnu")
            for key in ("justification_url","justification_file_url"):
                url=raw.get(key)
                if url and (not isinstance(url,str) or not url.startswith("https://")
                            or any(ch.isspace() for ch in url) or len(url)>2000):
                    raise HTTPException(422,"Lien de justificatif HTTPS requis")
            employee_id=body.get("for_employee_id")
            if employee_id:
                employee=employee_for(c,current,str(employee_id))
                enforce_scope(current,db,"Employee","view",employee)
                enforce_scope(current,db,entity,"create",{
                    "employee_id":employee["id"],"office":employee.get("office"),
                    "bureau_id":employee.get("bureau_id"),"department":employee.get("department")
                })
            else:
                if current["role"]!="admin" and not active_staff_profile(c,current.get("grade")):
                    raise HTTPException(403,"Seul le personnel interne peut déposer une demande")
                employee=employee_for(c,current)
            if employee.get("is_active") is False:
                raise HTTPException(409,"Fiche employé inactive")
            start_day,end_day,days=valid_dates(kind,raw)
            # Contrôle métier côté serveur : deux demandes actives ne doivent
            # pas réserver simultanément la même période pour le même salarié.
            for request_entity in ("LeaveRequest","Absence"):
                for _,existing in read_rows(c,request_entity):
                    if existing.get("employee_id") != employee["id"]:
                        continue
                    if existing.get("status") not in (*STATE_LEVELS,"approved","pending"):
                        continue
                    try:
                        old_start=date.fromisoformat(str(existing.get("start_date") or ""))
                        old_end=date.fromisoformat(str(existing.get("end_date") or ""))
                    except ValueError:
                        continue
                    if start_day<=old_end and end_day>=old_start:
                        raise HTTPException(409,"Une demande déjà active chevauche ces dates")
            if kind=="leave":
                leave_type=raw.get("leave_type") or "annuel"
                period=raw.get("leave_period") or "individuel"
                if leave_type not in LEAVE_TYPES or period not in ("individuel","collectif","maternite","decembre"):
                    raise HTTPException(422,"Type ou période de congé invalide")
                key=("remaining_december_days" if period in ("collectif","decembre")
                     else "remaining_year_days")
                if employee.get(key) is not None and days>float(employee[key]):
                    raise HTTPException(409,"Solde de congés insuffisant")
            else:
                if (raw.get("absence_type") or "autre") not in ABSENCE_TYPES:
                    raise HTTPException(422,"Type d'absence invalide")
                limit=employee.get("absence_days_entitlement")
                if limit is not None and days+float(employee.get("absence_days_used") or 0)>float(limit):
                    raise HTTPException(409,"Plafond d'absences dépassé")
            state,configured,chain=initial_review_state(cfg,employee,current)
            record={k:v for k,v in raw.items() if k in VALID_FIELDS}
            record.update({
                "employee_id":employee["id"],"employee_email":employee.get("email",""),
                "employee_code":employee.get("employee_code",""),
                "employee_name":f'{employee.get("first_name","")} {employee.get("last_name","")}'.strip(),
                "employee_location":employee.get("office",""),
                "office":employee.get("office",""),"bureau_id":employee.get("bureau_id",""),
                "department":employee.get("department",""),
                "user_id":current["id"],"created_by_id":current["id"],
                "requested_date":now(),"total_days":days,
                "status":state,**configured,
            })
            if kind=="leave":
                record["leave_type"]=raw.get("leave_type") or "annuel"
                record["leave_period"]=raw.get("leave_period") or "individuel"
            else: record["absence_type"]=raw.get("absence_type") or "autre"
            created=create_row(c,entity,record)
            candidates=(notification_recipients(db,c,kind,employee,current["email"])
                        if state=="pending_review" else
                        [record.get(f"level{STATE_LEVELS[state]}_approver_email")])
            for recipient in set(x for x in candidates if x):
                notify(c,recipient,kind,"Nouvelle demande RH",
                       "Une demande de congé ou d'absence attend une décision dans votre périmètre.",
                       created["id"])
            c.execute("COMMIT")
            return {"data":{"success":True,"record":created}}
        rid=body.get("id")
        if not isinstance(rid,str) or not rid:
            raise HTTPException(422,"Identifiant requis")
        row=c.execute("SELECT * FROM records WHERE entity=? AND id=?",(entity,rid)).fetchone()
        if not row: raise HTTPException(404,"Demande introuvable")
        item=json.loads(row["payload"])
        own=lower(item.get("employee_email"))==lower(current["email"]) or item.get("created_by_id")==current["id"]
        status=str(item.get("status") or "")
        if action=="cancel":
            if not own:
                enforce_scope(current,db,entity,"delete",item)
            if status not in STATE_LEVELS:
                raise HTTPException(409,"Une demande déjà décidée ne peut pas être retirée")
            c.execute("DELETE FROM records WHERE entity=? AND id=?",(entity,rid))
            c.execute("COMMIT")
            return {"data":{"success":True}}
        if status not in STATE_LEVELS:
            raise HTTPException(409,"Cette demande n'est plus en attente")
        if own:
            raise HTTPException(403,"Vous ne pouvez pas valider votre propre demande")
        enforce_scope(current,db,entity,"approve",item)
        if lower(current["email"]) in {lower(x.get("email")) for x in cfg.get("read_only",[])}:
            raise HTTPException(403,"Validateur en lecture seule")
        approved=body.get("approved")
        if type(approved) is not bool: raise HTTPException(422,"Décision invalide")
        comment=str(body.get("comment") or "").strip()
        if len(comment)>2000: raise HTTPException(422,"Commentaire trop long")
        if not approved and not comment: raise HTTPException(422,"Motif du refus obligatoire")
        level=STATE_LEVELS[status]
        updates={"review_date":now(),"reviewed_by":current.get("name") or current["email"],
                 "review_comment":comment}
        if level:
            # Only the assigned validator, or a scoped RH approver explicitly
            # delegated via RBAC, may approve. RBAC scope always applies.
            updates.update({f"level{level}_status":"approved" if approved else "rejected",
                            f"level{level}_date":now(),
                            f"level{level}_comment":comment,
                            f"level{level}_decided_by_email":current["email"]})
        if not approved:
            updates["status"]="rejected"
            updates["rejection_reason"]=comment
        else:
            remaining=[n for n in range(level+1,4) if level and item.get(f"level{n}_approver_email")]
            updates["status"]=f"pending_level{remaining[0]}" if remaining else "approved"
            if updates["status"]=="approved":
                updates["approved_date"]=now()
                updates["approver_email"]=current["email"]
                updates["approver_name"]=current.get("name") or current["email"]
                employee_row=c.execute("SELECT payload FROM records WHERE entity='Employee' AND id=?",
                                       (str(item.get("employee_id") or ""),)).fetchone()
                if employee_row:
                    emp=json.loads(employee_row["payload"])
                    _,_,validated_days=valid_dates(kind,item)
                    balance_apply(c,{**emp,"id":item["employee_id"]},kind,
                                  {**item,"total_days":validated_days})
        if updates.get("status")=="approved":
            # Never trust stored total_days from historical imported records.
            _,_,counted=valid_dates(kind,item)
            if counted!=item.get("total_days"):
                updates["total_days"]=counted
        updated={**item,**updates}
        write_row(c,entity,rid,updated)
        if updated["status"] in ("approved","rejected"):
            notify(c,item.get("employee_email"),kind,"Décision sur votre demande RH",
                   ("Votre demande a été approuvée." if approved else
                    "Votre demande a été refusée. Consultez votre espace RH pour le détail."),
                   rid)
        elif updated["status"] in STATE_LEVELS and STATE_LEVELS[updated["status"]]:
            next_email=item.get(f"level{STATE_LEVELS[updated['status']]}_approver_email")
            notify(c,next_email,kind,"Demande RH à valider",
                   "Une demande attend votre décision.",rid)
        c.execute("COMMIT")
        return {"data":{"success":True,"record":{**updated,"id":rid},"level":f"level{level}" if level else "review"}}

def sync_employee_email(db,current,body):
    employee_id=body.get("employee_id")
    if not employee_id: raise HTTPException(422,"Identifiant salarié requis")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM records WHERE entity='Employee' AND id=?",(str(employee_id),)).fetchone()
        if not row: raise HTTPException(404,"Fiche employé introuvable")
        employee={**json.loads(row["payload"]),"id":str(employee_id)}
        enforce_scope(current,db,"Employee","edit",employee)
        email=employee.get("email")
        if not email or "@" not in email: raise HTTPException(422,"Adresse e-mail salarié invalide")
        result={}
        for entity in ("LeaveRequest","Absence","TimeEntry","DailyWorkLog"):
            count=0
            for rid,item in read_rows(c,entity):
                if item.get("employee_id")==str(employee_id):
                    if lower(item.get("employee_email"))!=lower(email):
                        write_row(c,entity,rid,{**item,"employee_email":email})
                        count+=1
            result[entity]=count
        c.execute("COMMIT")
    return {"data":{"success":True,"updated":sum(result.values()),"details":result}}

def sync_balances(db,current,body):
    if current["role"]!="admin":
        raise HTTPException(403,"Recalcul global réservé à l'administration")
    year=int(body.get("year") or date.today().year)
    if not 2000<=year<=2100: raise HTTPException(422,"Année invalide")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        employees=read_rows(c,"Employee")
        leaves=[item for _,item in read_rows(c,"LeaveRequest")
                if item.get("status")=="approved" and str(item.get("start_date","")).startswith(str(year))]
        absences=[item for _,item in read_rows(c,"Absence")
                  if item.get("status")=="approved" and str(item.get("start_date","")).startswith(str(year))]
        updated=0
        for eid,emp in employees:
            if emp.get("contract_type")=="Prestation": continue
            def owned(row):
                return row.get("employee_id")==eid or (
                    not row.get("employee_id") and lower(row.get("employee_email"))==lower(emp.get("email")))
            mine_leaves=[x for x in leaves if owned(x)]
            mine_absences=[x for x in absences if owned(x)]
            year_days=sum(float(x.get("total_days") or 0) for x in mine_leaves
                          if x.get("leave_period") not in ("collectif","decembre"))
            december_days=sum(float(x.get("total_days") or 0) for x in mine_leaves
                              if x.get("leave_period") in ("collectif","decembre"))
            used_absences=sum(float(x.get("total_days") or 0) for x in mine_absences)
            new={**emp}
            # Existing explicit allowances/entitlements are authoritative.
            if emp.get("leave_year_entitlement") is not None:
                new["remaining_year_days"]=max(0,float(emp["leave_year_entitlement"])-year_days)
            if emp.get("leave_december_entitlement") is not None:
                new["remaining_december_days"]=max(0,float(emp["leave_december_entitlement"])-december_days)
            new["absence_days_used"]=used_absences
            if new!=emp:
                write_row(c,"Employee",eid,new)
                updated+=1
        c.execute("COMMIT")
    return {"data":{"success":True,"message":f"Recalcul terminé ({year}) : {updated} fiches mises à jour",
                    "updated":updated,"year":year}}
