"""CITRAT stand-alone office-terminal time clock (UTC=Abidjan time)."""
import json
from datetime import datetime, timezone
from fastapi import HTTPException
from backend.permissions import may, within_scope, scope_record
from backend.rh_workflow import read_rows, create_row, write_row, lower

LABELS={"entry":"Arrivée","break_start":"Début de pause",
        "break_end":"Retour de pause","exit":"Départ"}
def time_minutes(value):
    h,m=map(int,str(value).split(":"))
    return h*60+m
def work_hours(start,end,break_start=None,break_end=None):
    entry=time_minutes(start)
    exit=time_minutes(end)
    if exit<=entry:
        return 0.0,0.0,0.0
    start_normal=max(entry,480)
    end_normal=min(exit,1020)
    minutes=max(0,end_normal-start_normal-60)
    if break_start and break_end:
        b0,b1=time_minutes(break_start),time_minutes(break_end)
        if b1>b0 and b1-b0>=30 and b0>=entry and b1<=exit:
            minutes=max(0,min(b0,1020)-start_normal)+max(0,end_normal-max(b1,480))
    worked=round(max(0,minutes)/60,2)
    overtime=round(max(0,exit-1020)/60,2)
    return worked,overtime,round(worked-8,2)

def run_pointage(db,current,body):
    if not isinstance(body,dict): raise HTTPException(422,"Paramètres invalides")
    action=str(body.get("action") or "")
    code=str(body.get("code") or "").strip().upper()
    if not code or len(code)>80: raise HTTPException(422,"Code salarié requis")
    if action not in ("punch","overtime"): raise HTTPException(422,"Action de pointage invalide")
    t=datetime.now(timezone.utc)
    today=t.date().isoformat()
    hhmm=t.strftime("%H:%M")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        office_matches=[office for _,office in read_rows(c,"OfficeTerminal")
                        if lower(office.get("email"))==lower(current["email"]) and office.get("email")]
        if len(office_matches)>1:
            raise HTTPException(409,"Ce compte est associé à plusieurs terminaux")
        terminal=office_matches[0] if office_matches else None
        if terminal and terminal.get("is_active") is False:
            raise HTTPException(403,"Terminal de pointage désactivé")
        if not terminal and current.get("role")!="admin":
            # Une autorisation explicite de saisie des pointages est nécessaire.
            may(current,db,"TimeEntry","create")
        employees=[(rid,emp) for rid,emp in read_rows(c,"Employee")
                   if str(emp.get("employee_code") or "").strip().upper()==code]
        if len(employees)!=1:
            raise HTTPException(404,"Code salarié introuvable ou non unique")
        eid,employee=employees[0]
        if employee.get("is_active") is False:
            raise HTTPException(403,"Fiche employé inactive")
        if employee.get("attendance_status")=="Actif - Pointage non requis":
            raise HTTPException(403,"Pointage non requis pour cet employé")
        if terminal:
            if lower(terminal.get("office_name"))!=lower(employee.get("office")):
                raise HTTPException(403,"L'agent ne relève pas de ce bureau")
        elif current["role"]!="admin":
            rule=may(current,db,"TimeEntry","create")
            record={"employee_id":eid,"office":employee.get("office"),
                    "bureau_id":employee.get("bureau_id")}
            if not within_scope(current,scope_record(db,"TimeEntry",record),rule["scope"]):
                raise HTTPException(403,"Cet employé est hors de votre périmètre")
        records=[(rid,item) for rid,item in read_rows(c,"TimeEntry")
                 if item.get("employee_id")==eid and item.get("date")==today]
        # Never use timestamps from the user's device.
        records.sort(key=lambda pair:str(pair[1].get("timestamp") or ""))
        if action=="overtime":
            reason=str(body.get("reason") or "").strip()
            if not reason: return {"data":{"success":True}}
            if len(reason)>1000: raise HTTPException(422,"Motif trop long")
            logs=[(rid,item) for rid,item in read_rows(c,"DailyWorkLog")
                  if item.get("employee_id")==eid and item.get("date")==today]
            if len(logs)!=1: raise HTTPException(409,"Journée de travail introuvable")
            rid,log=logs[0]
            write_row(c,"DailyWorkLog",rid,{**log,"overtime_reason":reason})
            c.execute("COMMIT")
            return {"data":{"success":True}}
        typ=body.get("type")
        if typ not in LABELS: raise HTTPException(422,"Type de pointage invalide")
        if not 6 <= t.hour < 22:
            raise HTTPException(422,"Pointage autorisé de 06h à 22h (heure d'Abidjan)")
        by_type={item.get("entry_type"):item for _,item in records}
        if typ in by_type:
            raise HTTPException(409,"Ce type de pointage est déjà enregistré aujourd'hui")
        if records:
            last=datetime.fromisoformat(records[-1][1]["timestamp"].replace("Z","+00:00"))
            seconds=(t-last).total_seconds()
            if seconds<30: raise HTTPException(409,"Attendre 30 secondes entre deux pointages")
        required={"break_start":"entry","break_end":"break_start","exit":"entry"}
        prerequisite=required.get(typ)
        if prerequisite and prerequisite not in by_type:
            raise HTTPException(409,"Un pointage précédent est requis")
        if typ=="entry" and records:
            raise HTTPException(409,"Arrivée déjà enregistrée")
        if typ in ("break_start","break_end") and "exit" in by_type:
            raise HTTPException(409,"La journée est déjà clôturée")
        if typ=="break_end":
            bstart=datetime.fromisoformat(by_type["break_start"]["timestamp"].replace("Z","+00:00"))
            minutes=(t-bstart).total_seconds()/60
            if not 15<=minutes<=180:
                raise HTTPException(409,"La pause doit durer entre 15 minutes et 3 heures")
        if typ=="exit":
            arrival=datetime.fromisoformat(by_type["entry"]["timestamp"].replace("Z","+00:00"))
            if (t-arrival).total_seconds()<1800:
                raise HTTPException(409,"Durée de présence minimale de 30 minutes")
            if "break_start" in by_type and "break_end" not in by_type:
                raise HTTPException(409,"Terminez la pause avant le départ")
        name=(str(employee.get("first_name") or "")+" "+str(employee.get("last_name") or "")).strip()
        created=create_row(c,"TimeEntry",{
            "employee_id":eid,"employee_code":code,"employee_email":employee.get("email",""),
            "employee_name":name,"office":employee.get("office",""),
            "entry_type":typ,"date":today,"time":hhmm,"timestamp":t.isoformat(),
            "location":(terminal.get("office_name") if terminal else employee.get("office")) or "",
        })
        result=None
        if typ=="exit":
            events={**by_type,"exit":created}
            worked,overtime,balance=work_hours(
                events["entry"]["time"],events["exit"]["time"],
                events.get("break_start",{}).get("time"),
                events.get("break_end",{}).get("time"))
            logs=[(rid,item) for rid,item in read_rows(c,"DailyWorkLog")
                  if item.get("employee_id")==eid and item.get("date")==today]
            other=[item for _,item in read_rows(c,"DailyWorkLog")
                   if item.get("employee_id")==eid and str(item.get("date") or "")<today]
            cumulative=round(sum(float(x.get("balance") or 0) for x in other)+balance,2)
            payload={
                "employee_id":eid,"employee_code":code,"employee_email":employee.get("email",""),
                "employee_name":name,"office":employee.get("office",""),
                "date":today,"entry_time":events["entry"]["time"],
                "break_start_time":events.get("break_start",{}).get("time"),
                "break_end_time":events.get("break_end",{}).get("time"),
                "exit_time":hhmm,"hours_worked":worked,"overtime_hours":overtime,
                "balance":balance,"cumulative_balance":cumulative}
            if logs:
                if len(logs)!=1: raise HTTPException(409,"Plusieurs journées de travail en double")
                oldid,old=logs[0]
                write_row(c,"DailyWorkLog",oldid,{**old,**payload})
            else:
                create_row(c,"DailyWorkLog",payload)
            if balance>=2: result={"hoursWorked":worked,"overtime":balance}
        c.execute("COMMIT")
        return {"data":{"success":True,
                        "message":f"{LABELS[typ]} enregistré pour {name}",
                        "employee":{k:employee.get(k) for k in ("first_name","last_name","position","department")},
                        "overtime":result}}
