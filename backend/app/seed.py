import random
from datetime import date, timedelta, datetime
from sqlalchemy import select
from .models import *
from . import services as svc, iot

MODELS = ["AquaMax 5HP Submersible", "AquaMax 3HP Submersible", "FlowPro 7.5HP Monoblock"]
COMP = ["CAPACITOR", "WINDING", "IMPELLER", "SEAL", "BEARING", "CONTROLLER", "CABLE"]
LOCATIONS = [("Punjab", "Jagraon", 30.79, 75.47), ("Punjab", "Khanna", 30.70, 76.22), ("Haryana", "Assandh", 29.52, 76.60),
             ("Haryana", "Indri", 29.88, 77.05), ("Gujarat", "Gondal", 21.96, 70.80), ("Gujarat", "Jetpur", 21.75, 70.62),
             ("Maharashtra", "Niphad", 20.08, 74.11), ("Maharashtra", "Sinnar", 19.85, 74.00),
             ("Punjab", "Amritsar", 31.63, 74.87), ("Haryana", "Hisar", 29.15, 75.72), ("Gujarat", "Morbi", 22.82, 70.84),
             ("Maharashtra", "Dhule", 20.90, 74.77)]
FARMERS = [("Gurpreet Singh", "Punjabi"), ("Jaswant Singh", "Punjabi"), ("Mahender Yadav", "Haryanvi"), ("Rakesh Kumar", "Hindi"),
           ("Bharat Patel", "Gujarati"), ("Kiran Solanki", "Gujarati"), ("Sachin Patil", "Marathi"), ("Vishal More", "Marathi")]
WORKERS = ["Ravi Kumar", "Imran Khan", "Suresh Yadav", "Mahesh Verma", "Dinesh Patel", "Anil Joshi", "Rohit Pawar", "Sandeep Shinde"]


def seed(db):
    random.seed(7)
    for m, mo, cov in [(MODELS[0], 24, "WINDING,CAPACITOR,CONTROLLER"), (MODELS[1], 24, "WINDING,CAPACITOR,CONTROLLER"),
                       (MODELS[2], 18, "WINDING,IMPELLER,CONTROLLER")]:
        db.add(WarrantyPolicy(model=m, months=mo, covered=cov))
    sts = []
    for n, c, la, lo, ms, rh in [("Sharma Electricals", "Ludhiana", 30.90, 75.85, MODELS[:2], 12), ("Kisan Pump Care", "Karnal", 29.69, 76.99, MODELS, 24),
                                 ("Patel Service Hub", "Rajkot", 22.30, 70.80, MODELS, 18), ("Deccan Motors", "Nashik", 20.00, 73.79, [MODELS[0], MODELS[2]], 36)]:
        s = Station(name=n, city=c, lat=la, lon=lo, models=",".join(ms), response_hours=rh)
        db.add(s); sts.append(s)
    db.flush()
    cats = list(svc.CATEGORIES)
    techs = []
    for i, w in enumerate(WORKERS):
        t = Technician(name=w, station_id=sts[i // 2].id, skills=",".join(random.sample(cats, 4)))
        db.add(t); techs.append(t)
    parts = [("CAPACITOR", "BCH-CAP-45", "Run capacitor 45uF", "Elcap India", 5), ("WINDING", "BCH-WND-5H", "Motor winding kit", "Rewind Works", 12),
             ("IMPELLER", "BCH-IMP-12", "Impeller set", "Hydro Cast", 9), ("SEAL", "BCH-SEL-02", "Mechanical seal", "SealTech", 6),
             ("BEARING", "BCH-BRG-06", "Bearing set", "RollWell", 4), ("CONTROLLER", "BCH-CTL-10", "Controller board", "Circuitry Labs", 15),
             ("CABLE", "BCH-CBL-20", "Submersible cable 20m", "Polycab Supply", 3)]
    ps = []
    for code, no, nm, sup, lead in parts:
        p = Part(code=code, part_no=no, name=nm, supplier=sup, lead_days=lead, models=",".join(MODELS)); db.add(p); ps.append(p)
    db.flush()
    for s in sts:
        for p in ps:
            av = random.randint(2, 12)
            if s.city == "Ludhiana" and p.code == "CAPACITOR": av = 1  # demo: low stock
            if s.city == "Karnal" and p.code == "CONTROLLER": av = 0   # demo: stock-out
            db.add(Stock(station_id=s.id, part_id=p.id, available=av, reserved=0, consumed=random.randint(2, 20), reorder_level=3))
    prods, farmers = [], []
    for i, (name, lang) in enumerate(FARMERS):
        rg, vil, la, lo = LOCATIONS[i]
        f = Farmer(name=name, phone=f"+91900000{1000+i}", language=lang)
        db.add(f); db.flush()
        pr = Product(serial=f"BCH-{2400+i*7}", model=MODELS[i % 3], batch=["B2406", "B2410", "B2503", "B2410"][i % 4], region=rg, village=vil, lat=la, lon=lo,
                     warranty_start=date.today() - timedelta(days=[120, 300, 900, 200, 60, 780, 400, 150][i]), farmer_id=f.id)
        db.add(pr); db.flush()
        prods.append(pr); farmers.append(f)
    iot.seed(db, prods)  # simulated 30-day telemetry
    prods[2].dry_lock = True            # demo: controller refuses to start after dry running
    prods[0].live_voltage, prods[4].live_voltage = 226.0, 171.0
    prods[1].running = True
    for i, pr in enumerate(prods):
        pr.last_seen = datetime.now() - timedelta(hours=52 if i == 7 else 0)
    prods[7].online = False
    for i, (m, b) in enumerate([(MODELS[0], "B2601"), (MODELS[1], "B2601"), (MODELS[2], "B2601"), (MODELS[0], "B2602"), (MODELS[1], "B2602"), (MODELS[2], "B2602")]):
        db.add(Unit(serial=f"BCH-{3001+i}", model=m, batch=b, registered=False))
    # accounts
    db.add(User(name="BCH Admin", role="ADMIN", subtitle="Head office"))
    for s in sts:
        db.add(User(name=f"{s.name} Manager", role="SERVICE_CENTER", subtitle=s.city, station_id=s.id))
    for t in techs:
        db.add(User(name=t.name, role="WORKER", subtitle=db.get(Station, t.station_id).name, technician_id=t.id))
    for f, p in zip(farmers, prods):
        db.add(User(name=f.name, role="FARMER", subtitle=f"{p.village}, {p.region}", farmer_id=f.id))
    db.flush()
    # verified repair history not tied to a ticket (older fleet data)
    for b in ["B2410"] * 24 + ["B2406"] * 8 + ["B2503"] * 8 + ["B2504"] * 6:
        m = MODELS[0] if b == "B2410" and random.random() < .6 else random.choice(MODELS)
        c = random.choices(COMP, [35, 30, 8, 8, 8, 8, 3])[0] if b == "B2410" else random.choice(COMP)
        db.add(Repair(model=m, batch=b, region=random.choice(["Punjab", "Haryana", "Gujarat", "Maharashtra"]), component=c,
                      in_warranty=random.random() < .8, cost=2800, at=datetime.now() - timedelta(days=random.randint(5, 200))))
    # historical tickets with ratings, for product-wise insights
    skew = {MODELS[0]: ["NOT_STARTING", "ELECTRICAL", "HEATING"], MODELS[1]: ["NOISE", "LOW_FLOW", "STOPS_REPEATEDLY"], MODELS[2]: ["NO_WATER", "LOW_FLOW", "NOISE"]}
    for _ in range(44):
        p = random.choice(prods)
        cat = random.choice(skew[p.model] * 3 + cats)
        st = min((s for s in sts if p.model in s.models.split(",")), key=lambda s: svc.km(p.lat, p.lon, s.lat, s.lon))
        tech = random.choice(st.technicians) if st.technicians else None
        created = datetime.now() - timedelta(days=random.randint(3, 160), hours=random.randint(0, 20))
        slow = st.city == "Nashik"
        t = Ticket(ref=svc.next_ref(db), product_id=p.id, category=cat, description=random.choice(svc.COMPLAINTS[cat]),
                   source=random.choice(["WHATSAPP", "SMS", "IVR", "VOICE", "APP"]), priority="HIGH" if cat in svc.HIGH else "MEDIUM",
                   status=random.choice(["RESOLVED", "CLOSED", "CLOSED"]), station_id=st.id, technician_id=tech.id if tech else None,
                   warranty_verdict=svc.warranty_check(db, p, cat)["verdict"], created_at=created)
        t.resolved_at = created + timedelta(hours=random.randint(30, 110) if slow else random.randint(6, 60))
        t.rating = random.choice([3, 2, 2, 3, 4, 1] if slow else [5, 5, 4, 4, 4, 3])
        t.feedback = ""
        comp = random.choice(svc.CATEGORIES[cat][1])
        t.resolution = f"Replaced {comp.lower()}"
        db.add(t); db.flush()
        db.add(Repair(ticket_id=t.id, model=p.model, batch=p.batch, region=p.region, component=comp, in_warranty=t.warranty_verdict != "EXPIRED", cost=2800, at=t.resolved_at))
        db.add(TicketEvent(ticket_id=t.id, text=f"Ticket created from {t.source}", at=created))
        db.add(TicketEvent(ticket_id=t.id, text=f"Resolved at {st.name}", at=t.resolved_at))
    # live tickets so the first screen is not empty
    def live(pi, cat, src, status, si=None, ti=None):
        p = prods[pi]
        t = Ticket(ref=svc.next_ref(db), product_id=p.id, category=cat, description=random.choice(svc.COMPLAINTS[cat]), source=src,
                   priority="HIGH" if cat in svc.HIGH else "MEDIUM", status=status, station_id=sts[si].id if si is not None else None,
                   technician_id=techs[ti].id if ti is not None else None, warranty_verdict=svc.warranty_check(db, p, cat)["verdict"])
        db.add(t); db.flush()
        svc.log(db, t, f"Ticket created from {src}")
        if si is not None: svc.log(db, t, f"Assigned to {sts[si].name}")
        if ti is not None: svc.log(db, t, f"Worker assigned: {techs[ti].name}")
    live(3, "HEATING", "WHATSAPP", "NEW")
    live(2, "NO_WATER", "VOICE", "ASSIGNED", si=1)
    live(4, "NOT_STARTING", "SMS", "IN_PROGRESS", si=2, ti=4)
    db.commit()
