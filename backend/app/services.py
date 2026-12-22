import math, random
from datetime import date, datetime
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .models import *

# complaint category -> keywords (English + Hinglish) and the components usually suspected
CATEGORIES = {
    "NOT_STARTING": (["not starting", "start nahi", "chalu nahi", "chal nahi", "nahi chal", "won't start"], ["CAPACITOR", "CONTROLLER"]),
    "STOPS_REPEATEDLY": (["stops", "band ho", "baar baar", "trip", "repeatedly"], ["CONTROLLER", "WINDING"]),
    "NO_WATER": (["no water", "paani nahi", "pani nahi", "water nahi"], ["IMPELLER", "SEAL"]),
    "LOW_FLOW": (["low flow", "kam paani", "paani kam", "pani kam", "low water"], ["IMPELLER"]),
    "NOISE": (["noise", "sound", "awaaz", "awaz", "shor"], ["BEARING"]),
    "HEATING": (["heat", "garam", "hot", "burning", "smell"], ["WINDING", "BEARING"]),
    "ELECTRICAL": (["current", "bijli", "shock", "spark", "voltage", "electrical"], ["WINDING", "CABLE"]),
}
HIGH = {"ELECTRICAL", "HEATING"}
OPEN = {"NEW", "TRIAGED", "ASSIGNED", "ACCEPTED", "IN_PROGRESS", "WAITING_FOR_PARTS"}
FLOW = {
    "NEW": ["TRIAGED", "ASSIGNED", "CANCELLED"],
    "TRIAGED": ["ASSIGNED", "CANCELLED"],
    "ASSIGNED": ["ACCEPTED", "CANCELLED"],
    "ACCEPTED": ["IN_PROGRESS"],
    "IN_PROGRESS": ["WAITING_FOR_PARTS", "RESOLVED"],
    "WAITING_FOR_PARTS": ["IN_PROGRESS"],
    "RESOLVED": [],  # closing and reopening need a reason: see cases.py
}
# Concept only: units shipped per batch (demo data, not real production figures)
BATCH_UNITS = {"B2406": 400, "B2410": 350, "B2503": 300, "B2504": 250}


def classify(text: str):
    t = text.lower()
    best, hits = "UNKNOWN", 0
    for cat, (kw, _) in CATEGORIES.items():
        n = sum(1 for k in kw if k in t)
        if n > hits:
            best, hits = cat, n
    return best, (min(0.95, 0.6 + 0.2 * hits) if hits else 0.3)


def log(db: Session, ticket: Ticket, text: str):
    db.add(TicketEvent(ticket_id=ticket.id, text=text))


def warranty_check(db: Session, product: Product, category: str) -> dict:
    pol = db.scalar(select(WarrantyPolicy).where(WarrantyPolicy.model == product.model))
    if not pol:
        return {"verdict": "NO_POLICY", "reason": "No warranty policy configured for this model."}
    m = product.warranty_start.month - 1 + pol.months
    end = date(product.warranty_start.year + m // 12, m % 12 + 1, min(product.warranty_start.day, 28))
    base = {"start": product.warranty_start.isoformat(), "end": end.isoformat(), "covered": pol.covered.split(",")}
    if date.today() > end:
        return {**base, "verdict": "EXPIRED", "reason": f"Warranty ended on {end:%d %b %Y}. Chargeable repair."}
    suspected = CATEGORIES.get(category, ([], []))[1]
    overlap = [c for c in suspected if c in base["covered"]]
    if overlap:
        return {**base, "verdict": "LIKELY_COVERED",
                "reason": f"In warranty. Suspected {', '.join(overlap)} is a covered component. Final decision after inspection."}
    return {**base, "verdict": "NEEDS_INSPECTION",
            "reason": "In warranty, but suspected component is not clearly covered. Technician inspection decides."}


def km(a_lat, a_lon, b_lat, b_lon):
    p = math.pi / 180
    x = math.sin((b_lat - a_lat) * p / 2) ** 2 + math.cos(a_lat * p) * math.cos(b_lat * p) * math.sin((b_lon - a_lon) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def recommend(db: Session, ticket: Ticket) -> list[dict]:
    """Rank authorised stations on distance, workload, skills, parts and SLA (weights sum to 100)."""
    prod = ticket.product
    suspected = CATEGORIES.get(ticket.category, ([], []))[1]
    out = []
    for st in db.scalars(select(Station)):
        if prod.model not in st.models.split(","):
            continue  # authorisation is a gate, not a score
        d = km(prod.lat, prod.lon, st.lat, st.lon)
        techs = st.technicians
        skilled = [t for t in techs if ticket.category in t.skills.split(",")]
        loads = {t.id: db.scalar(select(func.count()).select_from(Ticket).where(Ticket.technician_id == t.id, Ticket.status.in_(OPEN))) for t in techs}
        best = min(skilled or techs, key=lambda t: loads[t.id]) if techs else None
        have = 0
        for code in suspected:
            row = db.scalar(select(Stock).join(Part).where(Stock.station_id == st.id, Part.code == code))
            if row and row.available - row.reserved > 0:
                have += 1
        parts_ok = have / len(suspected) if suspected else 1
        b = {
            "distance": round(25 * max(0, 1 - d / 400), 1),
            "workload": round(20 * max(0, 1 - (loads[best.id] if best else 5) / 5), 1),
            "skills": 15.0 if skilled else 5.0,
            "parts": round(30 * parts_ok, 1),
            "response": round(10 * max(0, 1 - st.response_hours / 72), 1),
        }
        out.append({"station_id": st.id, "station": st.name, "city": st.city, "distance_km": round(d),
                    "technician_id": best.id if best else None, "technician": best.name if best else None,
                    "parts_available": f"{have}/{len(suspected)}", "response_hours": st.response_hours,
                    "score": round(sum(b.values())), "breakdown": b})
    return sorted(out, key=lambda r: -r["score"])


def next_ref(db: Session) -> str:
    return f"TKT-{(db.scalar(select(func.count()).select_from(Ticket)) or 0) + 1001}"


COMPLAINTS = {
    "NOT_STARTING": ["Pump chalu nahi ho raha, subah se try kar raha hoon", "Pump start nahi ho raha, switch on karne par bhi"],
    "STOPS_REPEATEDLY": ["Pump baar baar band ho jata hai", "Pump chalte chalte trip ho jata hai"],
    "NO_WATER": ["Paani nahi aa raha, pump chal raha hai", "Pump on hai lekin pani nahi aa raha"],
    "LOW_FLOW": ["Paani kam aa raha hai, pehle jaisa pressure nahi", "Pani kam aa raha hai khet tak"],
    "NOISE": ["Pump se tez awaaz aa rahi hai", "Motor mein shor ho raha hai"],
    "HEATING": ["Motor bahut garam ho rahi hai, smell bhi aa rahi hai", "Pump garam ho jata hai thodi der mein"],
    "ELECTRICAL": ["Pump chalate waqt current ka jhatka lag raha hai", "Bijli ki voltage bahut kam ho jaati hai pump pe"],
}
TOOLS = {
    "NOT_STARTING": ["Multimeter", "Capacitor tester"], "STOPS_REPEATEDLY": ["Clamp meter", "Multimeter"],
    "NO_WATER": ["Pressure gauge", "Pipe wrench"], "LOW_FLOW": ["Flow meter", "Pressure gauge"],
    "NOISE": ["Stethoscope", "Bearing puller"], "HEATING": ["IR thermometer", "Insulation tester"],
    "ELECTRICAL": ["Insulation tester", "Clamp meter"],
}


def compose(channel: str, cat: str) -> str:
    prefix = {"VOICE": "[Voice note, transcribed] ", "IVR": "[IVR, fault menu] ", "SMS": "COMPLAINT: "}.get(channel, "")
    return prefix + random.choice(COMPLAINTS[cat])


def open_ticket(db: Session, product: Product, cat: str, text: str, source: str, conf: float = 1.0):
    """One open ticket per pump. A new complaint on the same pump is attached as a follow-up."""
    ticket = db.scalar(select(Ticket).where(Ticket.product_id == product.id, Ticket.status.in_(OPEN)))
    created = ticket is None
    if created:
        ticket = Ticket(ref=next_ref(db), product_id=product.id, category=cat, description=text, source=source,
                        priority="HIGH" if cat in HIGH else "MEDIUM")
        ticket.warranty_verdict = warranty_check(db, product, cat)["verdict"]
        db.add(ticket)
        db.flush()
        log(db, ticket, f"Ticket created from {source} ({label(cat)}, confidence {conf:.0%})")
        log(db, ticket, f"Warranty check: {label(ticket.warranty_verdict)}")
        if cat == "UNKNOWN":
            log(db, ticket, "Category unclear, needs triage")
    else:
        log(db, ticket, f"Follow-up received on {source}, attached to same ticket")
    return ticket, created


def label(s: str) -> str:
    return s.replace("_", " ").capitalize()


def ingest(db: Session, channel: str, phone: str, text: str, external_id: str, serial: str | None = None) -> dict:
    """Any channel -> same farmer -> same open ticket for the product, else a new one."""
    dup = db.scalar(select(Message).where(Message.external_id == external_id))
    if dup:
        t = db.get(Ticket, dup.ticket_id)
        return {"duplicate": True, "ticket_id": dup.ticket_id, "ref": t.ref if t else None, "created": False}
    farmer = db.scalar(select(Farmer).where(Farmer.phone == phone))
    if not farmer or not farmer.products:
        return {"error": "Number not registered to any BCH product."}
    low = text.lower()
    product = (next((p for p in farmer.products if serial and p.serial == serial), None)
               or next((p for p in farmer.products if p.serial.lower() in low), farmer.products[0]))
    cat, conf = classify(text)
    ticket, created = open_ticket(db, product, cat, text, channel, conf)
    db.add(Message(external_id=external_id, channel=channel, farmer_id=farmer.id, text=text, category=cat,
                   confidence=conf, ticket_id=ticket.id))
    db.commit()
    return {"duplicate": False, "created": created, "ticket_id": ticket.id, "ref": ticket.ref, "category": cat, "confidence": conf}


def set_status(db: Session, ticket: Ticket, new: str):
    if new not in FLOW.get(ticket.status, []):
        raise ValueError(f"Cannot move {ticket.status} to {new}")
    log(db, ticket, f"Status {ticket.status} -> {new}")
    ticket.status = new
    db.commit()


def resolve(db: Session, ticket: Ticket, diagnosis: str, component: str, parts: list[dict]):
    if ticket.status != "IN_PROGRESS":
        raise ValueError("Ticket must be IN_PROGRESS to resolve")
    for p in parts:
        row = db.scalar(select(Stock).where(Stock.station_id == ticket.station_id, Stock.part_id == p["part_id"]))
        if not row or row.available < p["qty"]:
            raise ValueError("Not enough stock at assigned station")
        row.available -= p["qty"]
        row.consumed += p["qty"]
        db.add(StockTxn(station_id=ticket.station_id, part_id=p["part_id"], kind="CONSUME", qty=p["qty"], ticket_id=ticket.id))
    prod = ticket.product
    in_w = ticket.warranty_verdict in ("LIKELY_COVERED", "NEEDS_INSPECTION")
    db.add(Repair(ticket_id=ticket.id, model=prod.model, batch=prod.batch, region=prod.region, component=component,
                  in_warranty=in_w, cost=2800 if in_w else 0))
    ticket.resolution = diagnosis
    ticket.resolved_at = datetime.now()
    log(db, ticket, f"Resolved. Confirmed faulty component: {component}. Parts used: {len(parts)}")
    ticket.status = "RESOLVED"
    db.commit()


def stock_rows(db: Session, station_id: int | None = None):
    q = select(Stock)
    if station_id:
        q = q.where(Stock.station_id == station_id)
    rows = []
    for s in db.scalars(q):
        free = s.available - s.reserved
        rows.append({"id": s.id, "station_id": s.station_id, "station": s.station.name, "part_id": s.part_id,
                     "part_no": s.part.part_no, "part": s.part.name, "code": s.part.code, "supplier": s.part.supplier,
                     "lead_days": s.part.lead_days, "available": s.available, "reserved": s.reserved,
                     "consumed": s.consumed, "models": s.part.models, "reorder_level": s.reorder_level,
                     "status": "OUT" if free <= 0 else "LOW" if free <= s.reorder_level else "OK"})
    return rows


def quality(db: Session):
    reps = list(db.scalars(select(Repair)))
    by_model, by_batch, by_comp, by_region = {}, {}, {}, {}
    cell = {}
    for r in reps:
        by_model[r.model] = by_model.get(r.model, 0) + 1
        by_batch[r.batch] = by_batch.get(r.batch, 0) + 1
        by_comp[r.component] = by_comp.get(r.component, 0) + 1
        by_region[r.region] = by_region.get(r.region, 0) + 1
        cell[(r.model, r.component)] = cell.get((r.model, r.component), 0) + 1
    batches = sorted(({"batch": b, "repairs": n, "per_100": round(100 * n / BATCH_UNITS.get(b, 300), 1)} for b, n in by_batch.items()),
                     key=lambda x: -x["per_100"])
    avg = sum(b["per_100"] for b in batches) / len(batches) if batches else 0
    for b in batches:
        b["flag"] = b["per_100"] > 1.5 * avg
    hot = sorted(cell.items(), key=lambda kv: -kv[1])[:4]
    notes = [f"{m}: {c.title()} replaced {n} times. Share with design team for review." for (m, c), n in hot]
    return {"concept": True, "verified_repairs": len(reps), "warranty_cost": sum(r.cost for r in reps),
            "by_model": [{"model": k, "repairs": v} for k, v in sorted(by_model.items(), key=lambda x: -x[1])],
            "by_component": [{"component": k, "repairs": v} for k, v in sorted(by_comp.items(), key=lambda x: -x[1])],
            "by_region": [{"region": k, "repairs": v} for k, v in sorted(by_region.items(), key=lambda x: -x[1])],
            "batches": batches, "feedback": notes}


def bring_list(db: Session, t: Ticket):
    """Parts a worker should carry: stock lines at the station matching the suspected components."""
    codes = CATEGORIES.get(t.category, ([], []))[1]
    return [r for r in stock_rows(db, t.station_id)
            if r["code"] in codes and (not r["models"] or t.product.model in r["models"].split(","))]


def product_insights(db: Session, tickets: list, admin: bool):
    ids = {t.id for t in tickets}
    reps = [r for r in db.scalars(select(Repair)) if admin or r.ticket_id in ids]
    units = dict(db.execute(select(Product.model, func.count()).group_by(Product.model)).all())
    per: dict[str, list] = {}
    for t in tickets:
        per.setdefault(t.product.model, []).append(t)
    out = []
    for m, ts in per.items():
        n = len(ts)
        cats: dict[str, int] = {}
        per_prod: dict[int, int] = {}
        for t in ts:
            cats[t.category] = cats.get(t.category, 0) + 1
            per_prod[t.product_id] = per_prod.get(t.product_id, 0) + 1
        comps: dict[str, int] = {}
        for r in reps:
            if r.model == m:
                comps[r.component] = comps.get(r.component, 0) + 1
        rated = [t.rating for t in ts if t.rating]
        done = [t for t in ts if t.resolved_at]
        hrs = sum((t.resolved_at - t.created_at).total_seconds() for t in done) / len(done) / 3600 if done else 0
        top = sorted(cats.items(), key=lambda kv: -kv[1])
        topc = sorted(comps.items(), key=lambda kv: -kv[1])
        repeat = round(100 * sum(c for c in per_prod.values() if c > 1) / n)
        avg = round(sum(rated) / len(rated), 1) if rated else None
        tips = []
        if top:
            tips.append(f"{label(top[0][0])} is the most common complaint ({round(100 * top[0][1] / n)}% of {n} tickets).")
        if topc:
            tips.append(f"{label(topc[0][0])} is the most replaced component ({topc[0][1]} verified repairs). Worth a design and supplier review.")
        if repeat >= 30:
            tips.append(f"{repeat}% of tickets are repeat complaints on the same pump. Check first-visit fix quality.")
        if avg is not None and avg < 3.8:
            tips.append(f"Customer rating is low ({avg}/5). Read the feedback comments.")
        out.append({"model": m, "units": units.get(m, 0), "tickets": n, "avg_rating": avg, "avg_hours": round(hrs, 1), "repeat_pct": repeat,
                    "issues": [{"category": c, "count": k, "pct": round(100 * k / n)} for c, k in top],
                    "components": [{"component": c, "count": k} for c, k in topc], "insights": tips})
    return sorted(out, key=lambda x: -x["tickets"])
