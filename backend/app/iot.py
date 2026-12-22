"""Simulated IoT layer: telemetry history, rule-based misuse/site-condition signs, pump commands and health.
Stage 1 only (transparent rules). Signs are evidence for inspection, never a warranty verdict."""
import random
from datetime import date, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import *
from . import services as svc, cases

LOOKBACK = 14
LOW_V, HIGH_V = 180, 255          # supply voltage window (V)
SEV = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
PENALTY = {"HIGH": 25, "MEDIUM": 12, "LOW": 5}

SIGNS = {
    "LOW_VOLTAGE": {"label": "Low supply voltage", "category": "ELECTRICAL", "parts": ["CAPACITOR", "CONTROLLER", "WINDING"],
                    "checks": ["Measure incoming voltage at the pump panel while the pump runs", "Check starter, capacitor and cable joints for heat marks"],
                    "farmer": "Power supply voltage is often too low for the pump."},
    "HIGH_VOLTAGE": {"label": "High supply voltage", "category": "ELECTRICAL", "parts": ["CONTROLLER", "CAPACITOR"],
                     "checks": ["Measure incoming voltage and check for surges", "Inspect controller board for burn marks"],
                     "farmer": "Power supply voltage is sometimes too high."},
    "DRY_RUN": {"label": "Dry running", "category": "NO_WATER", "parts": ["SEAL", "IMPELLER", "WINDING"],
                "checks": ["Check borewell or tank water level and the foot valve", "Inspect mechanical seal and impeller for dry-run damage"],
                "farmer": "The pump has been running without enough water."},
    "OVERLOAD": {"label": "Motor overload", "category": "HEATING", "parts": ["WINDING", "BEARING", "CAPACITOR"],
                 "checks": ["Compare motor current with the nameplate value", "Check bearings and shaft for drag"],
                 "farmer": "The motor has been drawing too much current."},
    "FREQUENT_STARTS": {"label": "Frequent starts", "category": "STOPS_REPEATEDLY", "parts": ["CONTROLLER", "CAPACITOR"],
                        "checks": ["Check float switch, pressure switch and controller settings", "Look for pipe leaks or a very small tank causing short cycling"],
                        "farmer": "The pump is starting and stopping too often."},
    "BLOCKED_FLOW": {"label": "Low flow with high current", "category": "LOW_FLOW", "parts": ["IMPELLER", "BEARING"],
                     "checks": ["Check delivery pipe, valves and filter for blockage", "Inspect impeller for wear or debris"],
                     "farmer": "Water output is low while the motor works harder."},
    "LOW_PF": {"label": "Low power factor", "category": "ELECTRICAL", "parts": ["CAPACITOR", "WINDING"],
               "checks": ["Test the run capacitor", "Check winding insulation resistance"],
               "farmer": "Electrical efficiency is poor, which can mean a weak capacitor."},
    "HIGH_TEMP": {"label": "High motor temperature", "category": "HEATING", "parts": ["BEARING", "WINDING"],
                  "checks": ["Check cooling, ventilation and ambient heat", "Inspect bearings for wear"],
                  "farmer": "The motor is getting too hot."},
    "OFFLINE": {"label": "Device not reporting", "category": "NOT_STARTING", "parts": ["CONTROLLER"],
                "checks": ["Check device power, SIM or network signal and antenna"],
                "farmer": "The device has stopped sending data."},
}

PROFILES = {0: ["low_v"], 1: [], 2: ["dry"], 3: ["overload"], 4: ["low_v", "short"], 5: ["blocked"], 6: [], 7: ["short"]}


def seed(db: Session, prods: list):
    """Generate 30 days of demo telemetry. Every row is simulated demonstration data."""
    for i, p in enumerate(prods):
        rnd = random.Random(100 + i)
        prof, skip = PROFILES.get(i, []), (2 if i == 7 else 0)
        for d in range(29, -1, -1):
            if d < skip:
                continue
            recent = d < LOOKBACK
            avg_v = rnd.gauss(228, 3); min_v = None
            avg_a = rnd.gauss(6.5, .4); max_a = avg_a + rnd.uniform(1, 2); pf = rnd.uniform(.84, .9)
            hrs = rnd.uniform(2, 5) if d else rnd.uniform(.5, 2); starts = rnd.randint(3, 7)
            dry = ov = lf = 0; temp = rnd.uniform(60, 72); rate = 110
            if recent:
                if "low_v" in prof and rnd.random() < .6:
                    avg_v = rnd.uniform(185, 205); min_v = rnd.uniform(150, 175)
                if "dry" in prof and rnd.random() < .7:
                    dry = rnd.randint(1, 3); rate *= .7
                if "overload" in prof and rnd.random() < .6:
                    ov = rnd.randint(1, 3); max_a = rnd.uniform(11, 14); avg_a = rnd.uniform(8.5, 9.5); temp = rnd.uniform(86, 95); pf = rnd.uniform(.76, .82)
                if "short" in prof:
                    starts = rnd.randint(16, 28)
                if "blocked" in prof:
                    lf = rnd.randint(1, 4); avg_a = rnd.uniform(8.6, 9.6); rate *= .55
            min_v = min_v if min_v is not None else avg_v - rnd.uniform(8, 15)
            db.add(Telemetry(product_id=p.id, day=date.today() - timedelta(days=d), avg_v=round(avg_v, 1), min_v=round(min_v, 1), max_v=round(avg_v + rnd.uniform(5, 10), 1),
                             avg_a=round(avg_a, 1), max_a=round(max_a, 1), pf=round(pf, 2), run_hours=round(hrs, 1), starts=starts, dry_runs=dry,
                             overloads=ov, low_flow=lf, flow_l=round(hrs * 60 * rate), temp_max=round(temp, 1)))


def rows_of(db: Session, p: Product, days: int = 30):
    return list(db.scalars(select(Telemetry).where(Telemetry.product_id == p.id, Telemetry.day >= date.today() - timedelta(days=days)).order_by(Telemetry.day)))


def signs_for(rows: list, p: Product) -> list[dict]:
    r = [x for x in rows if x.day >= date.today() - timedelta(days=LOOKBACK - 1)]
    out: list[dict] = []

    def add(code, sev, evidence):
        s = SIGNS[code]
        out.append({"code": code, "severity": sev, "label": s["label"], "evidence": evidence, "parts": s["parts"], "checks": s["checks"], "farmer": s["farmer"], "category": s["category"]})
    if r:
        low = [x for x in r if x.min_v < LOW_V]
        if len(low) >= 2:
            add("LOW_VOLTAGE", "HIGH" if len(low) >= 5 else "MEDIUM", f"Voltage fell below {LOW_V} V on {len(low)} of the last {len(r)} days (lowest {min(x.min_v for x in low):.0f} V).")
        hi = [x for x in r if x.max_v > HIGH_V]
        if len(hi) >= 2:
            add("HIGH_VOLTAGE", "HIGH" if len(hi) >= 5 else "MEDIUM", f"Voltage went above {HIGH_V} V on {len(hi)} days.")
        dry = sum(x.dry_runs for x in r)
        if dry >= 3:
            add("DRY_RUN", "HIGH" if dry >= 8 else "MEDIUM", f"{dry} dry-run events in the last {len(r)} days.")
        ov = sum(x.overloads for x in r)
        if ov >= 3:
            add("OVERLOAD", "HIGH" if ov >= 8 else "MEDIUM", f"{ov} overload trips in the last {len(r)} days.")
        st = sum(x.starts for x in r) / len(r)
        if st > 14:
            add("FREQUENT_STARTS", "HIGH" if st >= 20 else "MEDIUM", f"Average {st:.0f} starts per day (normal is under 10).")
        lf = sum(x.low_flow for x in r)
        if lf >= 4:
            add("BLOCKED_FLOW", "HIGH" if lf >= 12 else "MEDIUM", f"{lf} low-flow events with high current in {len(r)} days.")
        pf = sum(x.pf for x in r) / len(r)
        if pf < .7:
            add("LOW_PF", "MEDIUM", f"Average power factor {pf:.2f} (healthy is above 0.8).")
        hot = [x for x in r if x.temp_max > 85]
        if len(hot) >= 2:
            add("HIGH_TEMP", "HIGH" if len(hot) >= 4 else "MEDIUM", f"Motor temperature above 85 C on {len(hot)} days.")
    if not p.online:
        hrs = int((datetime.now() - p.last_seen).total_seconds() // 3600) if p.last_seen else None
        add("OFFLINE", "MEDIUM", f"No data for {hrs} hours." if hrs is not None else "Device has not reported yet.")
    return sorted(out, key=lambda s: -SEV[s["severity"]])


def health(signs: list, rows: list) -> dict:
    if not rows and not signs:
        return {"score": None, "level": "NO_DATA", "label": "No readings yet", "reasons": []}
    score = max(5, 100 - sum(PENALTY[s["severity"]] for s in signs))
    level, label = ("GOOD", "Good") if score >= 85 else ("WATCH", "Needs watching") if score >= 60 else ("POOR", "Needs attention")
    return {"score": score, "level": level, "label": label, "reasons": [s["farmer"] for s in signs]}


def assess(db: Session, p: Product) -> dict:
    rows = rows_of(db, p)
    signs = signs_for(rows, p)
    checks: list[str] = []
    for s in signs:
        for c in s["checks"]:
            if c not in checks:
                checks.append(c)
    summary = ("IoT shows: " + "; ".join(s["label"].lower() for s in signs) + ". Some of these point to site conditions (supply, water, wiring) rather than a product defect. Inspect on site before deciding warranty."
               if signs else "No abnormal signs in the last 14 days. Rely on the on-site inspection.")
    daily = [{"day": x.day.strftime("%d %b"), "min_v": x.min_v, "max_v": x.max_v, "avg_a": x.avg_a, "dry_runs": x.dry_runs, "starts": x.starts, "overloads": x.overloads,
              "flow_l": x.flow_l, "temp_max": x.temp_max, "pf": x.pf} for x in rows if x.day >= date.today() - timedelta(days=LOOKBACK - 1)]
    return {"health": health(signs, rows), "signs": signs, "needs_site_visit": any(s["severity"] in ("HIGH", "MEDIUM") for s in signs),
            "site_checks": checks, "summary": summary, "daily": daily, "online": p.online}


def device_history(db: Session, t: Ticket) -> list[dict]:
    prev = list(db.scalars(select(Ticket).where(Ticket.product_id == t.product_id, Ticket.id != t.id).order_by(Ticket.id.desc())))[:8]
    comps = {r.ticket_id: r.component for r in db.scalars(select(Repair).where(Repair.ticket_id.in_([x.id for x in prev])))} if prev else {}
    return [{"ref": x.ref, "category": x.category, "status": x.status, "created_at": x.created_at, "station": x.station.name if x.station else None,
             "component": comps.get(x.id), "resolution": x.resolution} for x in prev]


def suggested_parts(db: Session, t: Ticket, signs: list) -> list[dict]:
    """Parts to carry: union of components suspected from the complaint and from IoT signs. Suspected only, never confirmed."""
    why: dict[str, list[str]] = {}
    for c in svc.CATEGORIES.get(t.category, ([], []))[1]:
        why.setdefault(c, []).append(f"Complaint: {svc.label(t.category).lower()}")
    for s in signs:
        for c in SIGNS[s["code"]]["parts"]:
            why.setdefault(c, []).append(f"IoT: {s['label'].lower()}")
    stations = [st for st in db.scalars(select(Station)) if t.product.model in st.models.split(",")]
    out = []
    for code, reasons in why.items():
        part = next((p for p in db.scalars(select(Part).where(Part.code == code)) if not p.models or t.product.model in p.models.split(",")), None)
        if not part:
            continue
        avail = status = None
        if t.station_id:
            row = db.scalar(select(Stock).where(Stock.station_id == t.station_id, Stock.part_id == part.id))
            avail = row.available if row else 0
            free = avail - (row.reserved if row else 0)
            status = "OUT" if free <= 0 else "LOW" if row and free <= row.reorder_level else "OK"
        have = sum(1 for st in stations if (db.scalar(select(Stock.available).where(Stock.station_id == st.id, Stock.part_id == part.id)) or 0) > 0)
        out.append({"code": code, "part_id": part.id, "part_no": part.part_no, "name": part.name, "reasons": reasons, "available": avail,
                    "status": status, "centers_with_stock": have, "centers_total": len(stations)})
    return sorted(out, key=lambda x: (-len(x["reasons"]), x["code"]))


def scan(db: Session) -> list[dict]:
    """IoT health scan: open a ticket for any device with a HIGH sign and no open ticket."""
    out = []
    for p in db.scalars(select(Product)):
        high = [s for s in assess(db, p)["signs"] if s["severity"] == "HIGH"]
        if not high or db.scalar(select(Ticket).where(Ticket.product_id == p.id, Ticket.status.in_(svc.OPEN))):
            continue
        s = high[0]
        t, _ = svc.open_ticket(db, p, s["category"], f"IoT alert: {s['label']}. {s['evidence']}", "IOT")
        out.append({"ref": t.ref, "serial": p.serial, "farmer": p.farmer.name, "reason": s["label"]})
    db.commit()
    return out


# ---------- water pressure (simulated sensor) ----------
PRESSURE_WAIT = 5      # seconds after start before pressure can be judged
DRY_CUTOFF = 15        # seconds without pressure before the controller stops the motor


def sensor_of(db: Session, p: Product) -> PumpSensor:
    s = db.get(PumpSensor, p.id)
    if not s:
        s = PumpSensor(product_id=p.id, water="AUTO")
        db.add(s)
        db.flush()
    return s


def water_condition(db: Session, p: Product) -> str:
    s = db.get(PumpSensor, p.id)
    if s and s.water != "AUTO":
        return s.water
    codes = {x["code"] for x in signs_for(rows_of(db, p), p)}
    return "NONE" if "DRY_RUN" in codes else "LOW" if "BLOCKED_FLOW" in codes else "NORMAL"


def pressure(db: Session, p: Product) -> dict:
    """state: OFFLINE | OFF | CHECKING | DETECTED | LOW | NOT_DETECTED"""
    def out(state, bar, text):
        return {"state": state, "bar": bar, "text": text}
    if not p.online:
        return out("OFFLINE", None, "Pump is offline. Pressure is unknown.")
    if not p.running:
        return out("OFF", None, "Pump is off. Pressure is checked when it starts.")
    s = db.get(PumpSensor, p.id)
    if s and s.started_at and (datetime.now() - s.started_at).total_seconds() < PRESSURE_WAIT:
        return out("CHECKING", None, "Checking for water pressure")
    w = water_condition(db, p)
    if w == "NONE":
        return out("NOT_DETECTED", 0.0, "No water pressure. The motor will stop to protect the pump.")
    if w == "LOW":
        return out("LOW", 0.9, "Low water pressure. Check the filter, valve and pipe.")
    return out("DETECTED", 2.4, "Water pressure detected")


def guard_dry_run(db: Session, p: Product):
    s = db.get(PumpSensor, p.id)
    if not (p.running and p.online and s and s.started_at):
        return
    if (datetime.now() - s.started_at).total_seconds() < DRY_CUTOFF or water_condition(db, p) != "NONE":
        return
    p.running, p.dry_lock, s.started_at = False, True, None
    cases.alert(db, p.id, "HIGH", "Pump stopped: no water", "No water pressure after starting, so the motor was stopped. Check the water level and foot valve, then reset the lock.")
    db.commit()


def reset_dry_lock(db: Session, p: Product):
    if not p.dry_lock:
        raise ValueError("The pump is not locked")
    p.dry_lock = False
    db.commit()


# ---------- pump commands (simulated controller with local interlocks) ----------
def settle(db: Session, p: Product):
    """Advance the simulated command: SUBMITTED -> ACKNOWLEDGED -> CONFIRMED or REJECTED (by the controller's interlock)."""
    cmd = db.scalar(select(Command).where(Command.product_id == p.id).order_by(Command.id.desc()))
    if not cmd or cmd.state in ("CONFIRMED", "REJECTED"):
        return cmd
    el = (datetime.now() - cmd.created_at).total_seconds()
    if el >= 3:
        if cmd.reject_reason:
            cmd.state = "REJECTED"
        else:
            cmd.state = "CONFIRMED"
            p.running = cmd.action == "START"
            sensor_of(db, p).started_at = datetime.now() if p.running else None
    elif el >= 1.2:
        cmd.state = "ACKNOWLEDGED"
    db.commit()
    return cmd


def issue_command(db: Session, p: Product, action: str) -> Command:
    cmd = settle(db, p)
    if cmd and cmd.state in ("SUBMITTED", "ACKNOWLEDGED"):
        raise ValueError("The previous command is still in progress")
    if not p.online:
        raise ValueError("Device is offline. The command was not sent.")
    if action == "START" and p.running:
        raise ValueError("Pump is already running")
    if action == "STOP" and not p.running:
        raise ValueError("Pump is already stopped")
    reason = ""
    if action == "START":
        if p.dry_lock:
            reason = "Pump is locked after dry running. Check the water level, then ask service to reset it."
        elif p.live_voltage < LOW_V:
            reason = f"Supply voltage is too low ({p.live_voltage:.0f} V). Try again when the voltage is normal."
        elif p.live_voltage > HIGH_V:
            reason = f"Supply voltage is too high ({p.live_voltage:.0f} V). Try again when the voltage is normal."
    c = Command(product_id=p.id, action=action, reject_reason=reason)
    db.add(c)
    db.commit()
    return c


def device_view(db: Session, p: Product) -> dict:
    cmd = settle(db, p)
    guard_dry_run(db, p)
    a = assess(db, p)
    rows = rows_of(db, p, 7)
    today = next((x for x in rows if x.day == date.today()), None)
    return {"id": p.id, "serial": p.serial, "model": p.model, "village": p.village, "region": p.region, "online": p.online, "running": p.running,
            "voltage": p.live_voltage, "last_seen": p.last_seen, "today_hours": today.run_hours if today else 0,
            "health": a["health"], "pressure": pressure(db, p), "dry_lock": p.dry_lock, "water": (db.get(PumpSensor, p.id) or PumpSensor(water="AUTO")).water,
            "signs": [{"label": s["label"], "farmer": s["farmer"], "severity": s["severity"]} for s in a["signs"]],
            "weekly": [{"day": x.day.strftime("%a"), "litres": x.flow_l, "hours": x.run_hours} for x in rows[-7:]],
            "daily": a["daily"],
            "weekly_total": sum(x.flow_l for x in rows[-7:]), "warranty": svc.warranty_check(db, p, "UNKNOWN"),
            "schedules": [{"id": s.id, "days": s.days.split(","), "start": s.start, "minutes": s.minutes, "enabled": s.enabled}
                          for s in db.scalars(select(Schedule).where(Schedule.product_id == p.id).order_by(Schedule.id))],
            "command": {"id": cmd.id, "action": cmd.action, "state": cmd.state, "reject_reason": cmd.reject_reason, "at": cmd.created_at} if cmd else None}
