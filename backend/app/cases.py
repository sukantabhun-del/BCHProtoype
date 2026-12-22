"""Ticket lifecycle after triage: warranty claim, site visit, technician finding, close and reopen, farmer alerts.
The system only suggests a warranty decision; a person takes it."""
from datetime import date, datetime, timedelta
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import *
from . import services as svc

OPEN_STATES = svc.OPEN
FINISHED = {"RESOLVED", "CLOSED", "CANCELLED"}
REOPEN_DAYS = 30  # farmer can reopen within this window

REJECT_REASONS = {
    "EXPIRED": "Warranty period is over",
    "MISUSE": "Misuse or physical damage",
    "SITE_ISSUE": "Site condition (power, water or wiring), not a product defect",
    "NOT_COVERED": "Faulty part is not covered",
    "NO_DEFECT": "No defect found",
}
# code -> (label, advice sent to the farmer). PRODUCT_FAULT is recorded by the normal resolve step.
FINDINGS = {
    "EXTERNAL_FUSE": ("Fuse, MCB, starter or wiring fault", "Get the panel wiring and fuse rating checked before the next run."),
    "POWER_SUPPLY": ("Power supply problem", "Voltage at your site is outside the safe range. Contact the electricity department and use a voltage protector."),
    "WATER_SOURCE": ("Water source problem", "Water level in the borewell or tank is low. Do not run the pump dry."),
    "PIPE_BLOCKAGE": ("Pipe, valve or filter blockage", "Clean the filter and check the delivery pipe and valves regularly."),
    "INSTALLATION": ("Installation fault", "Ask your dealer to correct the installation."),
    "MISUSE": ("Misuse or physical damage", "This damage may not be covered by warranty."),
    "NO_FAULT": ("No fault found", "The pump tested normal. Tell us if the problem returns."),
    "FARMER_DECLINED": ("Farmer declined the repair", "You can report the problem again at any time."),
}
CLOSE_FARMER = {
    "SELF_FIXED": "I fixed it myself",
    "WORKING_NOW": "Problem went away, pump is working",
    "LOCAL_REPAIR": "I will get it repaired outside the service center",
    "NOT_NEEDED": "I do not want a service visit",
    "BY_MISTAKE": "Raised by mistake",
}
CLOSE_STAFF = {
    "COMPLETED": "Work completed and confirmed",
    "SELF_FIXED": "Farmer fixed it",
    "NOT_NEEDED": "Farmer does not want service",
    "UNREACHABLE": "Farmer not reachable",
    "DUPLICATE": "Duplicate ticket",
    "BY_MISTAKE": "Raised by mistake",
}
SLOTS = ["MORNING", "AFTERNOON", "EVENING"]


def case_of(db: Session, t: Ticket) -> TicketCase:
    c = db.get(TicketCase, t.id)
    if not c:
        c = TicketCase(ticket_id=t.id, claim_state="", claim_reason="", claim_note="", visit_state="", visit_slot="", visit_note="",
                       finding="", finding_note="", close_code="", close_note="", closed_by="", reopen_count=0)
        db.add(c)
        db.flush()
    return c


def alert(db: Session, product_id: int, severity: str, title: str, body: str, ticket_id: int | None = None, key: str | None = None):
    db.add(Alert(product_id=product_id, ticket_id=ticket_id, key=key or f"ev:{uuid4().hex}", severity=severity, title=title, body=body))


def sync_sign_alerts(db: Session, p: Product, signs: list):
    """One live alert per abnormal sign; it is retired when the sign disappears."""
    live = {f"sign:{p.id}:{s['code']}": s for s in signs}
    known = {a.key: a for a in db.scalars(select(Alert).where(Alert.product_id == p.id, Alert.key.like("sign:%")))}
    for key, s in live.items():
        a = known.get(key)
        if not a:
            alert(db, p.id, s["severity"], s["label"], f"{s['farmer']} {s['checks'][0]}.", key=key)
        elif not a.active:
            a.active, a.read, a.at = True, False, datetime.now()
    for key, a in known.items():
        if key not in live:
            a.active = False
    db.commit()


def suggestion(t: Ticket, c: TicketCase, warranty: dict, signs: list) -> dict:
    def s(decision, reason, text):
        return {"decision": decision, "reason": reason, "text": text}
    if warranty["verdict"] == "EXPIRED":
        return s("REJECTED", "EXPIRED", "Warranty has ended. Offer a paid repair.")
    if c.finding == "MISUSE":
        return s("REJECTED", "MISUSE", "The technician recorded misuse or physical damage.")
    if c.finding in ("EXTERNAL_FUSE", "POWER_SUPPLY", "WATER_SOURCE", "PIPE_BLOCKAGE", "INSTALLATION"):
        return s("REJECTED", "SITE_ISSUE", f"The technician found: {FINDINGS[c.finding][0].lower()}.")
    if c.finding == "NO_FAULT":
        return s("REJECTED", "NO_DEFECT", "The technician found no fault.")
    if c.finding == "PRODUCT_FAULT":
        repair_covered = warranty["verdict"] != "NO_POLICY"
        return s("ACCEPTED" if repair_covered else "", "", "Technician confirmed a product fault. Check the replaced component is covered.")
    if signs:
        return s("", "", f"Wait for a site visit. Readings show {', '.join(x['label'].lower() for x in signs)}.")
    return s("", "", "Wait for a site visit before deciding.")


def claim(db: Session, t: Ticket, note: str, who: str):
    c = case_of(db, t)
    if t.status in ("CLOSED", "CANCELLED"):
        raise ValueError("Reopen the ticket before claiming warranty")
    if c.claim_state not in ("", "WITHDRAWN"):
        raise ValueError("A warranty claim already exists on this ticket")
    c.claim_state, c.claim_note, c.claim_reason = "CLAIMED", note, ""
    svc.log(db, t, f"Warranty claimed by {who}" + (f": {note}" if note else ""))
    alert(db, t.product_id, "INFO", f"Warranty claim received for {t.ref}", "BCH will accept or reject it after checking.", t.id)
    db.commit()


def decide(db: Session, t: Ticket, decision: str, reason: str, note: str, who: str):
    c = case_of(db, t)
    if c.claim_state != "CLAIMED":
        raise ValueError("Only a pending claim can be decided")
    if decision == "REJECTED" and reason not in REJECT_REASONS:
        raise ValueError("Choose a reason for rejection")
    c.claim_state, c.claim_reason, c.claim_note = decision, reason if decision == "REJECTED" else "", note
    for r in db.scalars(select(Repair).where(Repair.ticket_id == t.id)):
        r.in_warranty = decision == "ACCEPTED"
        r.cost = 2800 if r.in_warranty else 0
    why = f" ({REJECT_REASONS[reason]})" if decision == "REJECTED" else ""
    svc.log(db, t, f"Warranty claim {decision.lower()} by {who}{why}" + (f": {note}" if note else ""))
    alert(db, t.product_id, "INFO" if decision == "ACCEPTED" else "MEDIUM", f"Warranty claim {decision.lower()} for {t.ref}",
          "Covered parts will be repaired under warranty." if decision == "ACCEPTED" else f"{REJECT_REASONS[reason]}. {note}".strip(), t.id)
    db.commit()


def visit(db: Session, t: Ticket, day: date, slot: str, note: str, who: str, confirm: bool):
    """confirm=True: the service center or worker fixes the date. Otherwise it is only a request."""
    if t.status in FINISHED:
        raise ValueError("A visit can be requested only on an open ticket")
    if day < date.today():
        raise ValueError("Visit date cannot be in the past")
    if slot not in SLOTS:
        raise ValueError("Choose a time slot")
    c = case_of(db, t)
    if c.visit_state == "ON_SITE":
        raise ValueError("The technician is already on site")
    c.visit_state = "SCHEDULED" if confirm and t.station_id else "REQUESTED"
    c.visit_date, c.visit_slot, c.visit_note = day, slot, note
    word = "scheduled" if c.visit_state == "SCHEDULED" else "requested"
    when = f"{day:%d %b}, {slot.lower()}"
    svc.log(db, t, f"Site visit {word} by {who} for {when}" + (f": {note}" if note else ""))
    alert(db, t.product_id, "INFO", f"Site visit {word} for {t.ref}", f"Date: {when}.", t.id)
    db.commit()


def arrived(db: Session, t: Ticket, who: str):
    c = case_of(db, t)
    if t.status not in ("ACCEPTED", "IN_PROGRESS", "WAITING_FOR_PARTS"):
        raise ValueError("Accept the job before marking arrival")
    c.visit_state = "ON_SITE"
    svc.log(db, t, f"{who} reached the site")
    if t.status == "ACCEPTED":
        svc.log(db, t, "Status ACCEPTED -> IN_PROGRESS")
        t.status = "IN_PROGRESS"
    db.commit()


def record_finding(db: Session, t: Ticket, finding: str, note: str, who: str):
    """Job ends with a cause that is not a faulty product part: no stock used, no failure counted."""
    if finding not in FINDINGS:
        raise ValueError("Choose what was found")
    if t.status not in ("ACCEPTED", "IN_PROGRESS", "WAITING_FOR_PARTS"):
        raise ValueError("Accept the job before recording a finding")
    c = case_of(db, t)
    name, advice = FINDINGS[finding]
    c.finding, c.finding_note = finding, note
    if c.visit_state:
        c.visit_state = "DONE"
    t.status, t.resolved_at, t.resolution = "RESOLVED", datetime.now(), f"{name}. {note}".strip()
    svc.log(db, t, f"Finding by {who}: {name}. {note}".strip())
    alert(db, t.product_id, "MEDIUM" if finding in ("MISUSE", "POWER_SUPPLY", "WATER_SOURCE") else "INFO", f"{t.ref}: {name}", advice, t.id)
    db.commit()


def product_fault_done(db: Session, t: Ticket):
    """Called after the normal resolve step."""
    c = case_of(db, t)
    c.finding, c.finding_note = "PRODUCT_FAULT", t.resolution
    if c.visit_state:
        c.visit_state = "DONE"
    if c.claim_state in ("ACCEPTED", "REJECTED"):  # an earlier decision wins over the automatic estimate
        db.flush()
        for r in db.scalars(select(Repair).where(Repair.ticket_id == t.id)):
            r.in_warranty = c.claim_state == "ACCEPTED"
            r.cost = 2800 if r.in_warranty else 0
    alert(db, t.product_id, "INFO", f"{t.ref} marked fixed", "Please check the pump and confirm, or reopen the ticket.", t.id)
    db.commit()


def close(db: Session, t: Ticket, code: str, note: str, who: str, farmer: bool):
    if t.status in ("CLOSED", "CANCELLED"):
        raise ValueError("Ticket is already closed")
    if farmer and code == "CONFIRMED":
        if t.status != "RESOLVED":
            raise ValueError("You can confirm only after the ticket is marked fixed")
    elif code not in (CLOSE_FARMER if farmer else CLOSE_STAFF):
        raise ValueError("Choose why the ticket is being closed")
    if code == "SELF_FIXED" and len(note.strip()) < 3:
        raise ValueError("Write what fixed it, for example: fuse replaced")
    if not farmer and code == "COMPLETED" and t.status != "RESOLVED":
        raise ValueError("Only a resolved ticket can be closed as completed")
    c = case_of(db, t)
    if t.status != "RESOLVED":
        if c.claim_state == "CLAIMED":
            c.claim_state = "WITHDRAWN"
        if c.visit_state != "DONE":
            c.visit_state = ""
    c.close_code, c.close_note, c.closed_by, c.closed_at = code, note, who, datetime.now()
    text = "Farmer confirmed the pump is working" if code == "CONFIRMED" else (CLOSE_FARMER if farmer else CLOSE_STAFF)[code]
    svc.log(db, t, f"Closed by {who}: {text}" + (f". {note}" if note else ""))
    t.status = "CLOSED"
    db.commit()


def reopen(db: Session, t: Ticket, reason: str, who: str, farmer: bool):
    if t.status not in FINISHED:
        raise ValueError("Ticket is already open")
    c = case_of(db, t)
    if farmer:
        ended = c.closed_at or t.resolved_at or t.created_at
        if datetime.now() - ended > timedelta(days=REOPEN_DAYS):
            raise ValueError(f"Reopening is allowed for {REOPEN_DAYS} days. Please raise a new ticket.")
    other = db.scalar(select(Ticket).where(Ticket.product_id == t.product_id, Ticket.id != t.id, Ticket.status.in_(OPEN_STATES)))
    if other:
        raise ValueError(f"This pump already has an open ticket, {other.ref}")
    t.status = "ASSIGNED" if t.station_id else "NEW"
    t.resolved_at, t.rating, t.feedback = None, None, ""
    c.reopen_count += 1
    c.claim_state = "CLAIMED" if c.claim_state in ("ACCEPTED", "REJECTED", "CLAIMED") else ""
    c.claim_reason = c.finding = c.finding_note = c.close_code = c.close_note = c.closed_by = c.visit_state = c.visit_slot = c.visit_note = ""
    c.closed_at = c.visit_date = None
    svc.log(db, t, f"Reopened by {who}: {reason}")
    alert(db, t.product_id, "INFO", f"{t.ref} reopened", "The service team will look at it again.", t.id)
    db.commit()


def view(db: Session, t: Ticket, warranty: dict, signs: list) -> dict:
    c = db.get(TicketCase, t.id) or TicketCase(ticket_id=t.id, claim_state="", claim_reason="", claim_note="", visit_state="", visit_slot="",
                                               visit_note="", finding="", finding_note="", close_code="", close_note="", closed_by="", reopen_count=0)
    return {"claim_state": c.claim_state, "claim_reason": REJECT_REASONS.get(c.claim_reason, ""), "claim_note": c.claim_note,
            "visit_state": c.visit_state, "visit_date": c.visit_date, "visit_slot": c.visit_slot, "visit_note": c.visit_note,
            "finding": FINDINGS.get(c.finding, ("Product fault" if c.finding == "PRODUCT_FAULT" else "",))[0], "finding_note": c.finding_note,
            "close_reason": "Farmer confirmed it works" if c.close_code == "CONFIRMED" else CLOSE_FARMER.get(c.close_code) or CLOSE_STAFF.get(c.close_code, ""),
            "close_note": c.close_note, "closed_by": c.closed_by, "reopen_count": c.reopen_count, "suggestion": suggestion(t, c, warranty, signs)}


def options() -> dict:
    pack = lambda d: [{"code": k, "label": v[0] if isinstance(v, tuple) else v} for k, v in d.items()]
    return {"reject": pack(REJECT_REASONS), "findings": pack(FINDINGS), "close_farmer": pack(CLOSE_FARMER), "close_staff": pack(CLOSE_STAFF), "slots": SLOTS}
