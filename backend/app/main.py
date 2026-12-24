import random
from uuid import uuid4
from contextlib import asynccontextmanager
import os
import re
import secrets
from datetime import date, datetime, timedelta
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .models import *
from . import services as svc, iot, cases, whatsapp
from .seed import seed, LOCATIONS


def get_db():
    with SessionLocal() as db:
        yield db


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.scalar(select(func.count()).select_from(Farmer)):
            seed(db)
    yield

app = FastAPI(title="BCH Service Platform (demo data)", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------- demo auth and role checks (account picker, no passwords) ----------
def current(db: Session = Depends(get_db), x_user_id: int | None = Header(default=None)):
    u = db.get(User, x_user_id) if x_user_id else None
    if not u:
        raise HTTPException(401, "Sign in to continue")
    return u


def need(*roles):
    def dep(u: User = Depends(current)):
        if u.role not in roles:
            raise HTTPException(403, "Your role cannot do this")
        return u
    return dep


def can_see(u: User, t: Ticket):
    return (u.role == "ADMIN" or (u.role == "FARMER" and t.product.farmer_id == u.farmer_id)
            or (u.role == "SERVICE_CENTER" and t.station_id == u.station_id) or (u.role == "WORKER" and t.technician_id == u.technician_id))


def get_ticket(db, u, tid):
    t = db.get(Ticket, tid)
    if not t:
        raise HTTPException(404, "Ticket not found")
    if not can_see(u, t):
        raise HTTPException(403, "This ticket is not assigned to you")
    return t


def scoped(db, u):
    return [t for t in db.scalars(select(Ticket).order_by(Ticket.id.desc())) if can_see(u, t)]


# ---------- schemas ----------
class Inbound(BaseModel):
    channel: str = Field(pattern="^(WHATSAPP|SMS|IVR|VOICE|APP)$")
    phone: str
    text: str = Field(min_length=3)
    external_id: str


class Report(BaseModel):
    channel: str = Field(pattern="^(WHATSAPP|SMS|IVR|VOICE)$")
    serial: str | None = None


class NewTicket(BaseModel):
    product_id: int
    category: str
    description: str = Field(min_length=3)


class StationRef(BaseModel):
    station_id: int


class Transfer(StationRef):
    reason: str = Field(min_length=3)


class Pick(BaseModel):
    technician_id: int


class Status(BaseModel):
    status: str


class PartUse(BaseModel):
    part_id: int
    qty: int = Field(gt=0)


class Resolve(BaseModel):
    diagnosis: str = Field(min_length=3)
    component: str
    parts: list[PartUse] = []


class Feedback(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = ""


class Restock(BaseModel):
    station_id: int
    part_id: int
    qty: int = Field(gt=0)


class StationIn(BaseModel):
    name: str = Field(min_length=3)
    city: str = Field(min_length=2)
    lat: float
    lon: float
    models: list[str]
    response_hours: int = Field(ge=1, le=168)


class ModelsIn(BaseModel):
    models: list[str]


class WorkerIn(BaseModel):
    name: str = Field(min_length=3)
    skills: list[str] = Field(min_length=1)


class DeviceIn(BaseModel):
    serial: str = Field(min_length=3)
    model: str
    batch: str = Field(min_length=2)
    farmer_name: str = Field(min_length=3)
    phone: str = Field(pattern=r"^\+?\d{10,13}$")
    language: str = "Hindi"
    village: str
    warranty_start: str


class PartIn(BaseModel):
    code: str
    part_no: str = Field(min_length=3)
    name: str = Field(min_length=3)
    supplier: str = Field(min_length=2)
    lead_days: int = Field(ge=1, le=90)


class ModelIn(BaseModel):
    name: str = Field(min_length=3)
    warranty_months: int = Field(ge=1, le=120)
    covered: list[str]
    parts: list[PartIn] = []


def is_overdue(t: Ticket) -> bool:
    """Not yet accepted within the center's promised response time (24 h if unassigned)."""
    hours = t.station.response_hours if t.station else 24
    return t.status in ("NEW", "ASSIGNED") and datetime.now() - t.created_at > timedelta(hours=hours)


def ticket_row(t: Ticket):
    p = t.product
    return {"id": t.id, "ref": t.ref, "category": t.category, "description": t.description, "source": t.source,
            "priority": t.priority, "status": t.status, "warranty": t.warranty_verdict, "created_at": t.created_at,
            "resolved_at": t.resolved_at, "farmer": p.farmer.name, "phone": p.farmer.phone, "language": p.farmer.language,
            "product_id": p.id, "model": p.model, "serial": p.serial, "batch": p.batch, "region": p.region, "village": p.village,
            "station": t.station.name if t.station else None, "technician": t.technician.name if t.technician else None,
            "station_id": t.station_id, "technician_id": t.technician_id, "resolution": t.resolution,
            "rating": t.rating, "feedback": t.feedback, "overdue": is_overdue(t), "claim": t.case.claim_state if t.case else ""}


def workers_of(db, station_id):
    out = []
    for t in db.scalars(select(Technician).where(Technician.station_id == station_id)):
        n = db.scalar(select(func.count()).select_from(Ticket).where(Ticket.technician_id == t.id, Ticket.status.in_(svc.OPEN)))
        out.append({"id": t.id, "name": t.name, "skills": t.skills, "open": n})
    return out


# ---------- session ----------
@app.get("/api/health")
def health():
    return {"ok": True, "data": "demonstration data"}


@app.get("/api/users")
def users(db: Session = Depends(get_db)):
    order = {"ADMIN": 0, "SERVICE_CENTER": 1, "WORKER": 2, "FARMER": 3}
    return sorted([{"id": u.id, "name": u.name, "role": u.role, "subtitle": u.subtitle} for u in db.scalars(select(User))], key=lambda x: (order[x["role"]], x["id"]))


# ---------- farmer ----------
DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


class DeviceReg(BaseModel):
    serial: str = Field(min_length=3)
    purchase_date: str
    village: str


class CommandIn(BaseModel):
    action: str = Field(pattern="^(START|STOP)$")


class ScheduleIn(BaseModel):
    days: list[str] = Field(min_length=1)
    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    minutes: int = Field(ge=5, le=240)


def mine(db, u, pid) -> Product:
    p = db.get(Product, pid)
    if not p or p.farmer_id != u.farmer_id:
        raise HTTPException(404, "Device not found")
    return p


@app.get("/api/farmer/home")
def farmer_home(db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    f = db.get(Farmer, u.farmer_id)
    devs = []
    for p in f.products:
        iot.settle(db, p)
        iot.guard_dry_run(db, p)
        cases.sync_sign_alerts(db, p, iot.assess(db, p)["signs"])
        devs.append({"id": p.id, "serial": p.serial, "model": p.model, "village": p.village, "region": p.region, "running": p.running,
                     "online": p.online, "health": iot.assess(db, p)["health"]["level"], "warranty": svc.warranty_check(db, p, "UNKNOWN")})
    return {"name": f.name, "language": f.language, "devices": devs, "tickets": [ticket_row(t) for t in scoped(db, u)],
            "demo_serials": [x.serial for x in db.scalars(select(Unit).where(Unit.registered.is_(False)))][:4],
            "locations": [{"region": r, "village": v} for r, v, _, _ in LOCATIONS], "alerts": farmer_alerts(db, u)}


def farmer_alerts(db: Session, u: User):
    pumps = {p.id: p.serial for p in db.get(Farmer, u.farmer_id).products}
    q = select(Alert).where(Alert.product_id.in_(list(pumps)), Alert.active.is_(True)).order_by(Alert.at.desc(), Alert.id.desc()).limit(30)
    return [{"id": a.id, "serial": pumps[a.product_id], "ticket_id": a.ticket_id, "severity": a.severity, "title": a.title,
             "body": a.body, "at": a.at, "read": a.read} for a in db.scalars(q)]


@app.get("/api/farmer/alerts")
def get_alerts(db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    return farmer_alerts(db, u)


@app.post("/api/farmer/alerts/read")
def read_alerts(db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    ids = [p.id for p in db.get(Farmer, u.farmer_id).products]
    for a in db.scalars(select(Alert).where(Alert.product_id.in_(ids))):
        a.read = True
    db.commit()
    return farmer_alerts(db, u)


class Water(BaseModel):
    water: str = Field(pattern="^(AUTO|NORMAL|LOW|NONE)$")


@app.post("/api/farmer/devices/{pid}/simulate-water")  # demo only: stands in for the real pressure sensor
def simulate_water(pid: int, body: Water, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    p = mine(db, u, pid)
    iot.sensor_of(db, p).water = body.water
    db.commit()
    return iot.device_view(db, p)


@app.post("/api/farmer/devices/{pid}/reset-lock")
def farmer_reset_lock(pid: int, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    p = mine(db, u, pid)
    try:
        iot.reset_dry_lock(db, p)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return iot.device_view(db, p)


@app.get("/api/farmer/devices/{pid}")
def farmer_device(pid: int, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    return iot.device_view(db, mine(db, u, pid))


@app.post("/api/farmer/devices/{pid}/command")
def farmer_command(pid: int, body: CommandIn, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    p = mine(db, u, pid)
    try:
        iot.issue_command(db, p, body.action)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return iot.device_view(db, p)


def overlaps(db, p, days, start, minutes, skip=None):
    s0 = int(start[:2]) * 60 + int(start[3:])
    for ex in db.scalars(select(Schedule).where(Schedule.product_id == p.id, Schedule.enabled.is_(True))):
        if ex.id == skip or not set(ex.days.split(",")) & set(days):
            continue
        e0 = int(ex.start[:2]) * 60 + int(ex.start[3:])
        if s0 < e0 + ex.minutes and e0 < s0 + minutes:
            return True
    return False


@app.post("/api/farmer/devices/{pid}/schedules")
def add_schedule(pid: int, body: ScheduleIn, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    p = mine(db, u, pid)
    if not set(body.days) <= set(DAYS):
        raise HTTPException(422, "Choose valid days of the week")
    if int(body.start[:2]) * 60 + int(body.start[3:]) + body.minutes > 1440:
        raise HTTPException(422, "A schedule must finish before midnight")
    if overlaps(db, p, body.days, body.start, body.minutes):
        raise HTTPException(409, "This overlaps with another active schedule")
    db.add(Schedule(product_id=p.id, days=",".join(d for d in DAYS if d in body.days), start=body.start, minutes=body.minutes))
    db.commit()
    return iot.device_view(db, p)


@app.post("/api/farmer/devices/{pid}/schedules/{sid}/toggle")
def toggle_schedule(pid: int, sid: int, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    p = mine(db, u, pid)
    sc = db.get(Schedule, sid)
    if not sc or sc.product_id != p.id:
        raise HTTPException(404, "Schedule not found")
    if not sc.enabled and overlaps(db, p, sc.days.split(","), sc.start, sc.minutes, skip=sc.id):
        raise HTTPException(409, "This overlaps with another active schedule")
    sc.enabled = not sc.enabled
    db.commit()
    return iot.device_view(db, p)


@app.delete("/api/farmer/devices/{pid}/schedules/{sid}")
def delete_schedule(pid: int, sid: int, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    p = mine(db, u, pid)
    sc = db.get(Schedule, sid)
    if not sc or sc.product_id != p.id:
        raise HTTPException(404, "Schedule not found")
    db.delete(sc)
    db.commit()
    return iot.device_view(db, p)


@app.post("/api/farmer/devices")
def farmer_add_device(body: DeviceReg, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    serial = body.serial.strip().upper()
    unit = db.scalar(select(Unit).where(Unit.serial == serial))
    if not unit:
        raise HTTPException(404, "Serial number not found. Check the label or QR code on the pump.")
    if unit.registered or db.scalar(select(Product).where(Product.serial == serial)):
        raise HTTPException(409, "This device is already registered. If it is yours, contact BCH support.")
    try:
        pd = date.fromisoformat(body.purchase_date)
    except ValueError:
        raise HTTPException(422, "Enter a valid purchase date")
    if pd > date.today() or pd < date.today() - timedelta(days=365 * 5):
        raise HTTPException(422, "Purchase date must be in the past 5 years")
    loc = next((l for l in LOCATIONS if l[1] == body.village), None)
    if not loc:
        raise HTTPException(422, "Choose where the pump is installed")
    p = Product(serial=unit.serial, model=unit.model, batch=unit.batch, region=loc[0], village=loc[1], lat=loc[2], lon=loc[3],
                warranty_start=pd, farmer_id=u.farmer_id, online=True, last_seen=datetime.now())
    unit.registered = True
    db.add(p)
    db.commit()
    return {"id": p.id, "serial": p.serial, "model": p.model, "warranty": svc.warranty_check(db, p, "UNKNOWN")}


@app.post("/api/farmer/report")
def farmer_report(body: Report, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    f = db.get(Farmer, u.farmer_id)
    if body.serial:
        mine(db, u, next((p.id for p in f.products if p.serial == body.serial), 0))
    text = svc.compose(body.channel, random.choice(list(svc.COMPLAINTS)))
    return {**svc.ingest(db, body.channel, f.phone, text, "app-" + uuid4().hex[:12], body.serial), "text": text}


@app.post("/api/iot/scan")
def iot_scan(db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    return {"created": iot.scan(db)}


@app.post("/api/channels/inbound")  # stands in for a provider webhook (WhatsApp/SMS/IVR); not role-protected in the demo
def inbound(body: Inbound, db: Session = Depends(get_db)):
    r = svc.ingest(db, body.channel, body.phone, body.text, body.external_id)
    if "error" in r:
        raise HTTPException(404, r["error"])
    return r


# ---------- overview and insights ----------
@app.get("/api/overview")
def overview(db: Session = Depends(get_db), u: User = Depends(need("ADMIN", "SERVICE_CENTER"))):
    ts = scoped(db, u)
    done = [t for t in ts if t.resolved_at]
    avg = sum((t.resolved_at - t.created_at).total_seconds() for t in done) / len(done) / 3600 if done else 0
    rated = [t.rating for t in ts if t.rating]
    by = {}
    for t in ts:
        by[t.status] = by.get(t.status, 0) + 1
    rows = svc.stock_rows(db, u.station_id if u.role == "SERVICE_CENTER" else None)
    waiting = sum(1 for t in ts if (t.status == "NEW") if u.role == "ADMIN") if u.role == "ADMIN" else sum(1 for t in ts if t.status == "ASSIGNED" and not t.technician_id)
    return {"tickets": len(ts), "open": sum(1 for t in ts if t.status in svc.OPEN), "waiting": waiting, "by_status": by,
            "avg_resolution_hours": round(avg, 1), "rating": round(sum(rated) / len(rated), 1) if rated else None, "rated": len(rated),
            "stock_alerts": sum(1 for r in rows if r["status"] != "OK"), "stock_outs": sum(1 for r in rows if r["status"] == "OUT"),
            "devices": db.scalar(select(func.count()).select_from(Product)),
            "centers": db.scalar(select(func.count()).select_from(Station)),
            "workers": db.scalar(select(func.count()).select_from(Technician).where(*( [Technician.station_id == u.station_id] if u.role == "SERVICE_CENTER" else []))),
            "by_source": {s: sum(1 for t in ts if t.source == s) for s in sorted({t.source for t in ts})}}


@app.get("/api/insights/products")
def insights(db: Session = Depends(get_db), u: User = Depends(need("ADMIN", "SERVICE_CENTER"))):
    admin = u.role == "ADMIN"
    ts = scoped(db, u)
    found = {c.ticket_id: c.finding for c in db.scalars(select(TicketCase)) if c.finding}
    repaired = set(db.scalars(select(Repair.ticket_id)))
    outcomes: dict[str, int] = {}
    for t in ts:
        code = found.get(t.id) or ("PRODUCT_FAULT" if t.id in repaired and t.status in ("RESOLVED", "CLOSED") else None)
        if code:
            name = "Product fault (part replaced)" if code == "PRODUCT_FAULT" else cases.FINDINGS[code][0]
            outcomes[name] = outcomes.get(name, 0) + 1
    return {"concept": True, "models": svc.product_insights(db, ts, admin), "batches": svc.quality(db)["batches"] if admin else [],
            "outcomes": [{"name": k, "count": v} for k, v in sorted(outcomes.items(), key=lambda x: -x[1])]}


# ---------- tickets ----------
@app.get("/api/tickets")
def tickets(db: Session = Depends(get_db), u: User = Depends(current)):
    return [ticket_row(t) for t in scoped(db, u)]


@app.post("/api/tickets")
def create_ticket(body: NewTicket, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    p = db.get(Product, body.product_id)
    if not p or body.category not in svc.CATEGORIES:
        raise HTTPException(422, "Choose a registered device and a complaint type")
    t, created = svc.open_ticket(db, p, body.category, body.description, "ADMIN")
    db.commit()
    return {"created": created, "ticket_id": t.id, "ref": t.ref}


@app.get("/api/tickets/{tid}")
def ticket_detail(tid: int, db: Session = Depends(get_db), u: User = Depends(current)):
    t = get_ticket(db, u, tid)
    d = {**ticket_row(t), "warranty_detail": svc.warranty_check(db, t.product, t.category),
         "events": [{"text": e.text, "at": e.at} for e in t.events],
         "messages": [{"channel": m.channel, "text": m.text, "at": m.at} for m in t.messages],
         "suspected": svc.CATEGORIES.get(t.category, ([], []))[1], "tools": svc.TOOLS.get(t.category, [])}
    if u.role == "ADMIN" and t.status in svc.OPEN:
        d["recommendations"] = [r for r in svc.recommend(db, t) if r["station_id"] != t.station_id]
    if u.role in ("ADMIN", "SERVICE_CENTER", "WORKER"):
        ass = iot.assess(db, t.product)
        d["device"] = {**ass, "history": iot.device_history(db, t), "pressure": iot.pressure(db, t.product)}
        d["parts"] = iot.suggested_parts(db, t, ass["signs"])
    if u.role in ("SERVICE_CENTER", "WORKER") and t.station_id:
        d["stock"] = svc.stock_rows(db, t.station_id)
    if u.role == "SERVICE_CENTER":
        d["workers"] = workers_of(db, u.station_id)
    d["case"] = cases.view(db, t, d["warranty_detail"], iot.assess(db, t.product)["signs"])
    d["options"] = cases.options()
    return d


# ---------- warranty claim, site visit, finding, close and reopen ----------
class ClaimIn(BaseModel):
    note: str = ""


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(ACCEPTED|REJECTED)$")
    reason: str = ""
    note: str = ""


class VisitIn(BaseModel):
    date: str
    slot: str
    note: str = ""


class FindingIn(BaseModel):
    finding: str
    note: str = ""


class CloseIn(BaseModel):
    code: str
    note: str = ""


class ReopenIn(BaseModel):
    reason: str = Field(min_length=3)


def act(db, u, tid, fn, *args):
    t = get_ticket(db, u, tid)
    try:
        fn(db, t, *args)
    except ValueError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    return ticket_row(t)


@app.post("/api/tickets/{tid}/claim")
def claim(tid: int, body: ClaimIn, db: Session = Depends(get_db), u: User = Depends(need("FARMER", "ADMIN", "SERVICE_CENTER"))):
    return act(db, u, tid, cases.claim, body.note, u.name)


@app.post("/api/tickets/{tid}/claim/decision")
def claim_decision(tid: int, body: DecisionIn, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    return act(db, u, tid, cases.decide, body.decision, body.reason, body.note, u.name)


@app.post("/api/tickets/{tid}/visit")
def set_visit(tid: int, body: VisitIn, db: Session = Depends(get_db), u: User = Depends(current)):
    try:
        day = date.fromisoformat(body.date)
    except ValueError:
        raise HTTPException(422, "Choose a visit date")
    return act(db, u, tid, cases.visit, day, body.slot, body.note, u.name, u.role in ("SERVICE_CENTER", "WORKER"))


@app.post("/api/tickets/{tid}/visit/arrived")
def visit_arrived(tid: int, db: Session = Depends(get_db), u: User = Depends(need("WORKER"))):
    return act(db, u, tid, cases.arrived, u.name)


@app.post("/api/tickets/{tid}/finding")
def finding(tid: int, body: FindingIn, db: Session = Depends(get_db), u: User = Depends(need("WORKER", "SERVICE_CENTER"))):
    return act(db, u, tid, cases.record_finding, body.finding, body.note, u.name)


@app.post("/api/tickets/{tid}/close")
def close_ticket(tid: int, body: CloseIn, db: Session = Depends(get_db), u: User = Depends(need("FARMER", "ADMIN", "SERVICE_CENTER"))):
    return act(db, u, tid, cases.close, body.code, body.note, u.name, u.role == "FARMER")


@app.post("/api/tickets/{tid}/reopen")
def reopen_ticket(tid: int, body: ReopenIn, db: Session = Depends(get_db), u: User = Depends(need("FARMER", "ADMIN", "SERVICE_CENTER"))):
    return act(db, u, tid, cases.reopen, body.reason, u.name, u.role == "FARMER")


@app.post("/api/tickets/{tid}/reset-lock")
def staff_reset_lock(tid: int, db: Session = Depends(get_db), u: User = Depends(need("WORKER", "SERVICE_CENTER"))):
    return act(db, u, tid, lambda db_, t: iot.reset_dry_lock(db_, t.product))


@app.post("/api/tickets/{tid}/assign")
def assign(tid: int, body: StationRef, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    t = get_ticket(db, u, tid)
    if t.status not in ("NEW", "TRIAGED"):
        raise HTTPException(409, "Only NEW tickets can be assigned. Use transfer to move an assigned ticket.")
    st = db.get(Station, body.station_id)
    if not st or t.product.model not in st.models.split(","):
        raise HTTPException(422, "Service center is not authorised for this product model")
    t.station_id = st.id
    svc.log(db, t, f"Assigned to service center {st.name}")
    t.status = "ASSIGNED"
    db.commit()
    return ticket_row(t)


@app.post("/api/tickets/{tid}/transfer")
def transfer(tid: int, body: Transfer, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    t = get_ticket(db, u, tid)
    if t.status not in ("ASSIGNED", "ACCEPTED", "IN_PROGRESS", "WAITING_FOR_PARTS"):
        raise HTTPException(409, "Only tickets that are with a service center can be transferred")
    st = db.get(Station, body.station_id)
    if not st or t.product.model not in st.models.split(","):
        raise HTTPException(422, "Service center is not authorised for this product model")
    if st.id == t.station_id:
        raise HTTPException(422, "Ticket is already with this service center")
    svc.log(db, t, f"Transferred from {t.station.name} to {st.name}. Reason: {body.reason}")
    t.station_id, t.technician_id, t.status = st.id, None, "ASSIGNED"
    db.commit()
    return ticket_row(t)


@app.post("/api/tickets/{tid}/worker")
def pick_worker(tid: int, body: Pick, db: Session = Depends(get_db), u: User = Depends(need("SERVICE_CENTER"))):
    t = get_ticket(db, u, tid)
    if t.status != "ASSIGNED":
        raise HTTPException(409, "A worker can be set only before the job is accepted")
    w = db.get(Technician, body.technician_id)
    if not w or w.station_id != u.station_id:
        raise HTTPException(422, "Worker does not belong to your service center")
    t.technician_id = w.id
    svc.log(db, t, f"Worker assigned: {w.name}")
    db.commit()
    return ticket_row(t)


@app.post("/api/tickets/{tid}/status")
def status(tid: int, body: Status, db: Session = Depends(get_db), u: User = Depends(need("ADMIN", "SERVICE_CENTER", "WORKER"))):
    t = get_ticket(db, u, tid)
    if body.status in ("CLOSED", "CANCELLED"):
        raise HTTPException(409, "Use close ticket and give a reason")
    if body.status == "ACCEPTED" and not t.technician_id:
        raise HTTPException(409, "Assign a worker before the job can be accepted")
    try:
        svc.set_status(db, t, body.status)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return ticket_row(t)


@app.post("/api/tickets/{tid}/resolve")
def resolve(tid: int, body: Resolve, db: Session = Depends(get_db), u: User = Depends(need("SERVICE_CENTER", "WORKER"))):
    t = get_ticket(db, u, tid)
    try:
        svc.resolve(db, t, body.diagnosis, body.component, [p.model_dump() for p in body.parts])
        cases.product_fault_done(db, t)
    except ValueError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    return ticket_row(t)


@app.post("/api/tickets/{tid}/feedback")  # the end-client app will call this; admin can simulate it in the demo
def feedback(tid: int, body: Feedback, db: Session = Depends(get_db), u: User = Depends(need("FARMER", "ADMIN"))):
    t = get_ticket(db, u, tid)
    if t.status not in ("RESOLVED", "CLOSED"):
        raise HTTPException(409, "Feedback opens after the ticket is resolved")
    if t.rating:
        raise HTTPException(409, "Feedback was already submitted for this ticket")
    t.rating, t.feedback = body.rating, body.comment
    svc.log(db, t, f"Customer feedback: {body.rating}/5" + (" (simulated by admin)" if u.role == "ADMIN" else ""))
    db.commit()
    return ticket_row(t)


# ---------- service centers and workers ----------
def station_row(db, s: Station):
    ts = list(db.scalars(select(Ticket).where(Ticket.station_id == s.id)))
    rated = [t.rating for t in ts if t.rating]
    mgr = db.scalar(select(User).where(User.station_id == s.id, User.role == "SERVICE_CENTER"))
    return {"id": s.id, "name": s.name, "city": s.city, "models": s.models.split(",") if s.models else [], "response_hours": s.response_hours,
            "workers": len(s.technicians), "open": sum(1 for t in ts if t.status in svc.OPEN), "resolved": sum(1 for t in ts if t.resolved_at),
            "rating": round(sum(rated) / len(rated), 1) if rated else None, "login_user_id": mgr.id if mgr else None,
            "stock_alerts": sum(1 for r in svc.stock_rows(db, s.id) if r["status"] != "OK")}


@app.get("/api/stations")
def stations(db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    return [station_row(db, s) for s in db.scalars(select(Station))]


@app.post("/api/stations")
def add_station(body: StationIn, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    known = {m for m in db.scalars(select(WarrantyPolicy.model))}
    if not set(body.models) <= known:
        raise HTTPException(422, "Unknown product model selected")
    s = Station(name=body.name, city=body.city, lat=body.lat, lon=body.lon, models=",".join(body.models), response_hours=body.response_hours)
    db.add(s)
    db.flush()
    db.add(User(name=f"{s.name} Manager", role="SERVICE_CENTER", subtitle=s.city, station_id=s.id))
    for p in db.scalars(select(Part)):
        db.add(Stock(station_id=s.id, part_id=p.id, available=0, reserved=0, consumed=0, reorder_level=3))
    db.commit()
    return station_row(db, s)


@app.put("/api/stations/{sid}/models")
def station_models(sid: int, body: ModelsIn, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    s = db.get(Station, sid)
    if not s:
        raise HTTPException(404, "Service center not found")
    s.models = ",".join(body.models)
    db.commit()
    return station_row(db, s)


@app.get("/api/workers")
def workers(db: Session = Depends(get_db), u: User = Depends(need("ADMIN", "SERVICE_CENTER"))):
    q = select(Technician)
    if u.role == "SERVICE_CENTER":
        q = q.where(Technician.station_id == u.station_id)
    out = []
    for w in db.scalars(q):
        ts = list(db.scalars(select(Ticket).where(Ticket.technician_id == w.id)))
        out.append({"id": w.id, "name": w.name, "skills": w.skills.split(","), "station": w.station.name,
                    "open": sum(1 for t in ts if t.status in svc.OPEN), "done": sum(1 for t in ts if t.resolved_at)})
    return out


@app.post("/api/workers")
def add_worker(body: WorkerIn, db: Session = Depends(get_db), u: User = Depends(need("SERVICE_CENTER"))):
    w = Technician(name=body.name, skills=",".join(body.skills), station_id=u.station_id)
    db.add(w)
    db.flush()
    db.add(User(name=w.name, role="WORKER", subtitle=db.get(Station, u.station_id).name, technician_id=w.id))
    db.commit()
    return {"id": w.id, "name": w.name}


# ---------- devices and models ----------
@app.get("/api/lookups")
def lookups(db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    return {"products": [{"id": p.id, "serial": p.serial, "model": p.model, "farmer": p.farmer.name, "village": p.village} for p in db.scalars(select(Product))],
            "models": list(db.scalars(select(WarrantyPolicy.model))), "categories": list(svc.CATEGORIES),
            "locations": [{"region": r, "village": v} for r, v, _, _ in LOCATIONS],
            "components": ["CAPACITOR", "WINDING", "IMPELLER", "SEAL", "BEARING", "CONTROLLER", "CABLE"]}


@app.get("/api/devices")
def devices(db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    return [{"id": p.id, "serial": p.serial, "model": p.model, "batch": p.batch, "farmer": p.farmer.name, "phone": p.farmer.phone,
             "village": p.village, "region": p.region, "warranty_start": p.warranty_start.isoformat(),
             "warranty": svc.warranty_check(db, p, "UNKNOWN")["verdict"], "health": iot.assess(db, p)["health"]["level"]} for p in db.scalars(select(Product).order_by(Product.id.desc()))]


@app.post("/api/devices")
def add_device(body: DeviceIn, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    from datetime import date
    if db.scalar(select(Product).where(Product.serial == body.serial)):
        raise HTTPException(409, "A device with this serial number already exists")
    if not db.scalar(select(WarrantyPolicy).where(WarrantyPolicy.model == body.model)):
        raise HTTPException(422, "Register the product model first")
    loc = next((l for l in LOCATIONS if l[1] == body.village), None)
    if not loc:
        raise HTTPException(422, "Choose an installation location from the list")
    try:
        start = date.fromisoformat(body.warranty_start)
    except ValueError:
        raise HTTPException(422, "Warranty start must be a valid date")
    f = db.scalar(select(Farmer).where(Farmer.phone == body.phone))
    if not f:
        f = Farmer(name=body.farmer_name, phone=body.phone, language=body.language)
        db.add(f)
        db.flush()
        db.add(User(name=f.name, role="FARMER", subtitle=f"{loc[1]}, {loc[0]}", farmer_id=f.id))
    p = Product(serial=body.serial, model=body.model, batch=body.batch, region=loc[0], village=loc[1], lat=loc[2], lon=loc[3], warranty_start=start, farmer_id=f.id)
    db.add(p)
    db.commit()
    return {"id": p.id, "serial": p.serial}


@app.get("/api/models")
def models(db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    parts = list(db.scalars(select(Part)))
    return [{"name": w.model, "months": w.months, "covered": w.covered.split(","),
             "units": db.scalar(select(func.count()).select_from(Product).where(Product.model == w.model)),
             "parts": [{"part_no": p.part_no, "name": p.name, "code": p.code, "supplier": p.supplier, "lead_days": p.lead_days}
                       for p in parts if not p.models or w.model in p.models.split(",")]} for w in db.scalars(select(WarrantyPolicy))]


@app.post("/api/models")
def add_model(body: ModelIn, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    if db.scalar(select(WarrantyPolicy).where(WarrantyPolicy.model == body.name)):
        raise HTTPException(409, "This product model already exists")
    db.add(WarrantyPolicy(model=body.name, months=body.warranty_months, covered=",".join(body.covered)))
    for pi in body.parts:
        ex = db.scalar(select(Part).where(Part.part_no == pi.part_no))
        if ex:
            ex.models = ",".join(sorted(set((ex.models.split(",") if ex.models else []) + [body.name])))
            continue
        p = Part(code=pi.code, part_no=pi.part_no, name=pi.name, supplier=pi.supplier, lead_days=pi.lead_days, models=body.name)
        db.add(p)
        db.flush()
        for s in db.scalars(select(Station)):
            db.add(Stock(station_id=s.id, part_id=p.id, available=0, reserved=0, consumed=0, reorder_level=3))
    db.commit()
    return {"name": body.name}


# ---------- inventory ----------
@app.get("/api/inventory")
def inventory(db: Session = Depends(get_db), u: User = Depends(need("ADMIN", "SERVICE_CENTER"))):
    return svc.stock_rows(db, u.station_id if u.role == "SERVICE_CENTER" else None)


@app.post("/api/inventory/restock")
def restock(body: Restock, db: Session = Depends(get_db), u: User = Depends(need("ADMIN", "SERVICE_CENTER"))):
    if u.role == "SERVICE_CENTER" and body.station_id != u.station_id:
        raise HTTPException(403, "You can restock only your own service center")
    row = db.scalar(select(Stock).where(Stock.station_id == body.station_id, Stock.part_id == body.part_id))
    if not row:
        raise HTTPException(404, "Stock line not found")
    row.available += body.qty
    db.add(StockTxn(station_id=body.station_id, part_id=body.part_id, kind="RESTOCK", qty=body.qty))
    db.commit()
    return next(r for r in svc.stock_rows(db, body.station_id) if r["id"] == row.id)


@app.get("/api/inventory/transactions")
def txns(db: Session = Depends(get_db), u: User = Depends(need("ADMIN", "SERVICE_CENTER"))):
    q = select(StockTxn).order_by(StockTxn.id.desc()).limit(15)
    if u.role == "SERVICE_CENTER":
        q = q.where(StockTxn.station_id == u.station_id)
    return [{"kind": x.kind, "qty": x.qty, "station": db.get(Station, x.station_id).name, "part": db.get(Part, x.part_id).name,
             "ticket_id": x.ticket_id, "at": x.at} for x in db.scalars(q)]


# ---------- WhatsApp pump control ----------
class WaIn(BaseModel):
    phone: str = Field(pattern=r"^\+?\d{10,13}$")
    text: str = Field(min_length=1, max_length=500)
    external_id: str = Field(min_length=1, max_length=80)


class WaTest(BaseModel):
    phone: str = Field(pattern=r"^\+?\d{10,13}$")
    text: str = Field(min_length=1, max_length=500)


@app.post("/api/whatsapp/webhook")  # for the WhatsApp provider; closed until BCH_WEBHOOK_SECRET is set
def wa_webhook(body: WaIn, db: Session = Depends(get_db), x_webhook_secret: str = Header(default="")):
    secret = os.getenv("BCH_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(503, "WhatsApp is not configured")
    if not secrets.compare_digest(x_webhook_secret.encode(), secret.encode()):
        raise HTTPException(401, "Invalid webhook secret")
    return whatsapp.handle(db, body.phone, body.text, body.external_id)


@app.post("/api/whatsapp/simulate")  # demo only
def wa_simulate(body: WaTest, db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    return whatsapp.handle(db, body.phone, body.text)


class WaSay(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    channel: str = Field(default="WHATSAPP", pattern="^(WHATSAPP|SMS|IVR|APP)$")


@app.post("/api/farmer/whatsapp")  # the chat on the farmer screen: the number comes from the signed-in account
def wa_farmer(body: WaSay, db: Session = Depends(get_db), u: User = Depends(need("FARMER"))):
    return whatsapp.handle(db, db.get(Farmer, u.farmer_id).phone, body.text, channel=body.channel)


@app.get("/api/whatsapp/log")
def wa_log(db: Session = Depends(get_db), u: User = Depends(need("ADMIN"))):
    return [{"id": x.id, "phone": x.phone, "text": x.text, "reply": x.reply, "at": x.at}
            for x in db.scalars(select(WaLog).order_by(WaLog.id.desc()).limit(50))]