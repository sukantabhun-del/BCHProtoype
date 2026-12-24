"""Pump control over WhatsApp. The sender's number is the only identity; nothing else in the request grants rights."""
import re
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .models import *
from . import services as svc, iot

MAX_MEMBERS = 9  # plus the owner
HELP = ("Commands:\nMY DEVICE\nSTATUS@<pump>\nON@<pump>\nOFF@<pump>\nUNLOCK@<pump>\nTICKETS\n"
        "Owner only:\nUSERS@<pump>\nADD@<pump> <mobile>\nREMOVE@<pump> <mobile>\n"
        "<pump> is the serial number or village. Any other message from the owner is recorded as a complaint.")
COMMAND = re.compile(r"^(ON|START|OFF|STOP|STATUS|UNLOCK|USERS|ADD|REMOVE)\s*@\s*(.+?)(?:\s+(\+?\d{10,13}))?$", re.I)


def ten(phone: str) -> str:
    return re.sub(r"\D", "", phone)[-10:]


def pumps_of(db: Session, phone: str) -> list[tuple[Product, bool]]:
    """(pump, is_owner) for every pump this number may use."""
    owned = [(p, True) for f in db.scalars(select(Farmer)) if ten(f.phone) == phone for p in f.products]
    ids = {p.id for p, _ in owned}
    shared = [(db.get(Product, m.product_id), False) for m in db.scalars(select(DeviceMember).where(DeviceMember.phone == phone))
              if m.product_id not in ids]
    return owned + shared


def status_text(db: Session, p: Product) -> str:
    cmd = iot.settle(db, p)
    iot.guard_dry_run(db, p)
    lines = [f"{p.serial} ({p.village}): {'online' if p.online else 'OFFLINE'}, {'running' if p.running else 'stopped'}",
             iot.pressure(db, p)["text"]]
    if p.dry_lock:
        lines.append(f"LOCKED after dry running. Check the water, then send UNLOCK@{p.serial}")
    if cmd:
        lines.append(f"Last command {cmd.action}: {cmd.state.lower()}" + (f". {cmd.reject_reason}" if cmd.state == "REJECTED" else ""))
    return "\n".join(lines)


def answer(db: Session, phone: str, text: str, external_id: str, channel: str) -> str:
    pumps = pumps_of(db, phone)
    if not pumps:
        return "This number is not registered to any BCH pump."
    words = " ".join(text.split())
    if words.upper() in ("HELP", "HI"):
        return HELP
    if words.upper() in ("MY DEVICE", "MY DEVICES"):
        return "\n".join(f"{p.serial}, {p.village} ({'owner' if own else 'user'})" for p, own in pumps)
    if words.upper() in ("TICKETS", "MY TICKETS"):
        ids = [p.id for p, own in pumps if own]
        rows = db.scalars(select(Ticket).where(Ticket.product_id.in_(ids)).order_by(Ticket.id.desc()).limit(5))
        return "\n".join(f"{t.ref} ({t.product.serial}): {svc.label(t.status)}" for t in rows) or "No tickets yet."
    m = COMMAND.match(words)
    if not m:
        if "@" in words or not any(own for _, own in pumps):
            return HELP
        farmer = next(p.farmer for p, own in pumps if own)
        r = svc.ingest(db, channel, farmer.phone, words, external_id)
        return r.get("error") or f"Complaint recorded on ticket {r['ref']}."
    verb, target, mobile = m[1].upper(), m[2].strip().lower(), m[3]
    found = [x for x in pumps if x[0].serial.lower() == target] or [x for x in pumps if x[0].village.lower() == target]
    if not found:
        return "No pump of yours matches that. Send MY DEVICE to see your pumps."
    if len(found) > 1:
        return "You have more than one pump there. Use the serial number: " + ", ".join(p.serial for p, _ in found)
    p, owner = found[0]
    if verb == "STATUS":
        return status_text(db, p)
    if verb == "UNLOCK":
        iot.guard_dry_run(db, p)
        try:
            iot.reset_dry_lock(db, p)
        except ValueError as e:
            return str(e)
        warn = " Water still looks missing, so it may lock again." if iot.water_condition(db, p) == "NONE" else ""
        return f"{p.serial} unlocked.{warn} Send ON@{p.serial} to start."
    if verb in ("ON", "START", "OFF", "STOP"):
        iot.guard_dry_run(db, p)
        try:
            c = iot.issue_command(db, p, "START" if verb in ("ON", "START") else "STOP")
        except ValueError as e:
            return str(e)
        if c.reject_reason:
            return f"Not started. {c.reject_reason}"
        return f"{c.action} sent to {p.serial}. It is not confirmed yet. Send STATUS@{p.serial} in a few seconds."
    if not owner:
        return "Only the pump owner can manage users."
    members = list(db.scalars(select(DeviceMember).where(DeviceMember.product_id == p.id)))
    if verb == "USERS":
        return "\n".join([f"Owner: {ten(p.farmer.phone)}"] + [f"User: {x.phone}" for x in members])
    if not mobile:
        return f"Add the mobile number, for example: {verb}@{p.serial} 9800000000"
    number = ten(mobile)
    existing = next((x for x in members if x.phone == number), None)
    if verb == "ADD":
        if existing or number == ten(p.farmer.phone):
            return "That number already has access."
        if len(members) >= MAX_MEMBERS:
            return "User limit reached. Remove a user first."
        db.add(DeviceMember(product_id=p.id, phone=number))
        return f"{number} can now use {p.serial}."
    if not existing:
        return "That number is not a user of this pump."
    db.delete(existing)
    return f"{number} removed from {p.serial}."


def handle(db: Session, phone: str, text: str, external_id: str | None = None, channel: str = "WHATSAPP") -> dict:
    external_id = external_id or "wa-" + uuid4().hex
    log = WaLog(external_id=external_id, phone=ten(phone), text=text)
    db.add(log)
    try:
        db.commit()  # claim the id before acting, so a redelivery cannot act twice
    except IntegrityError:
        db.rollback()
        old = db.scalar(select(WaLog).where(WaLog.external_id == external_id))
        return {"duplicate": True, "reply": old.reply}
    log.reply = answer(db, ten(phone), text, external_id, channel)
    db.commit()
    return {"duplicate": False, "reply": log.reply}