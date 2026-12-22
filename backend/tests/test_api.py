import os
os.environ["BCH_DB_URL"] = "sqlite:///./bch_test.db"
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.models import Base, engine
import time
from app import services as svc


@pytest.fixture(scope="module")
def c():
    Base.metadata.drop_all(engine)
    with TestClient(app) as client:
        yield client
    Base.metadata.drop_all(engine)


def uid(c, role, name=None):
    return next(u["id"] for u in c.get("/api/users").json() if u["role"] == role and (name is None or u["name"] == name))


def H(c, role, name=None):
    return {"X-User-Id": str(uid(c, role, name))}


def test_complaint_texts_classify_correctly():
    for cat, texts in svc.COMPLAINTS.items():
        for t in texts:
            assert svc.classify(t)[0] == cat, t


def test_requires_sign_in(c):
    assert c.get("/api/tickets").status_code == 401


def test_farmer_one_ticket_across_channels(c):
    h = H(c, "FARMER", "Gurpreet Singh")
    a = c.post("/api/farmer/report", json={"channel": "WHATSAPP"}, headers=h).json()
    b = c.post("/api/farmer/report", json={"channel": "SMS"}, headers=h).json()
    assert a["created"] and not b["created"] and a["ticket_id"] == b["ticket_id"]
    mine = c.get("/api/tickets", headers=h).json()
    assert a["ticket_id"] in [t["id"] for t in mine]
    assert len([t for t in mine if t["status"] == "NEW"]) == 1 and all(t["farmer"] == "Gurpreet Singh" for t in mine)


def test_farmer_blocked_from_admin_actions(c):
    h = H(c, "FARMER", "Gurpreet Singh")
    assert c.get("/api/stations", headers=h).status_code == 403
    assert c.get("/api/inventory", headers=h).status_code == 403
    other = next(t for t in c.get("/api/tickets", headers=H(c, "ADMIN")).json() if t["farmer"] != "Gurpreet Singh")
    assert c.get(f"/api/tickets/{other['id']}", headers=h).status_code == 403


def test_duplicate_provider_message(c):
    body = {"channel": "WHATSAPP", "phone": "+919000001001", "text": "pump awaaz kar raha hai", "external_id": "dup-1"}
    assert c.post("/api/channels/inbound", json=body).json()["created"] is True
    assert c.post("/api/channels/inbound", json=body).json()["duplicate"] is True


def test_admin_creates_ticket_and_it_attaches_to_open_one(c):
    h = H(c, "ADMIN")
    pid = next(p["id"] for p in c.get("/api/lookups", headers=h).json()["products"] if p["farmer"] == "Kiran Solanki")
    r = c.post("/api/tickets", json={"product_id": pid, "category": "NOISE", "description": "Customer called about noise"}, headers=h).json()
    assert r["created"]
    assert c.post("/api/tickets", json={"product_id": pid, "category": "NOISE", "description": "Called again"}, headers=h).json()["created"] is False


def test_full_flow_assign_worker_resolve_feedback(c):
    adm = H(c, "ADMIN")
    t = next(t for t in c.get("/api/tickets", headers=adm).json() if t["status"] == "NEW" and t["farmer"] == "Gurpreet Singh")
    d = c.get(f"/api/tickets/{t['id']}", headers=adm).json()
    assert d["warranty_detail"]["verdict"] and [r["score"] for r in d["recommendations"]] == sorted([r["score"] for r in d["recommendations"]], reverse=True)
    best = d["recommendations"][0]
    assert c.post(f"/api/tickets/{t['id']}/assign", json={"station_id": best["station_id"]}, headers=adm).status_code == 200
    mgr = {"X-User-Id": str(next(u["id"] for u in c.get("/api/users").json() if u["role"] == "SERVICE_CENTER" and best["station"] in u["name"]))}
    assert c.get(f"/api/tickets/{t['id']}", headers=mgr).status_code == 200
    # worker cannot see it before being assigned, cannot accept without worker
    d2 = c.get(f"/api/tickets/{t['id']}", headers=mgr).json()
    assert c.post(f"/api/tickets/{t['id']}/status", json={"status": "ACCEPTED"}, headers=mgr).status_code == 409
    w = d2["workers"][0]
    assert c.post(f"/api/tickets/{t['id']}/worker", json={"technician_id": w["id"]}, headers=mgr).status_code == 200
    wk = {"X-User-Id": str(next(u["id"] for u in c.get("/api/users").json() if u["role"] == "WORKER" and u["name"] == w["name"]))}
    assert any(x["id"] == t["id"] for x in c.get("/api/tickets", headers=wk).json())
    for s in ("ACCEPTED", "IN_PROGRESS"):
        assert c.post(f"/api/tickets/{t['id']}/status", json={"status": s}, headers=wk).status_code == 200
    dw = c.get(f"/api/tickets/{t['id']}", headers=wk).json()
    assert dw["parts"] and dw["tools"] and dw["device"]["signs"] is not None
    part = next(x for x in dw["stock"])
    c.post("/api/inventory/restock", json={"station_id": best["station_id"], "part_id": part["part_id"], "qty": 3}, headers=mgr)
    before = next(x for x in c.get("/api/inventory", headers=mgr).json() if x["part_id"] == part["part_id"])
    r = c.post(f"/api/tickets/{t['id']}/resolve", json={"diagnosis": "Replaced part", "component": "CAPACITOR", "parts": [{"part_id": part["part_id"], "qty": 1}]}, headers=wk)
    assert r.status_code == 200 and r.json()["status"] == "RESOLVED"
    after = next(x for x in c.get("/api/inventory", headers=mgr).json() if x["part_id"] == part["part_id"])
    assert after["available"] == before["available"] - 1 and after["consumed"] == before["consumed"] + 1
    fh = H(c, "FARMER", "Gurpreet Singh")
    assert c.post(f"/api/tickets/{t['id']}/feedback", json={"rating": 5, "comment": "Fixed fast"}, headers=fh).status_code == 200
    assert c.post(f"/api/tickets/{t['id']}/feedback", json={"rating": 1}, headers=fh).status_code == 409


def test_transfer_and_isolation(c):
    adm = H(c, "ADMIN")
    t = next(t for t in c.get("/api/tickets", headers=adm).json() if t["status"] == "ASSIGNED" and t["station"] == "Kisan Pump Care")
    d = c.get(f"/api/tickets/{t['id']}", headers=adm).json()
    tgt = d["recommendations"][0]
    assert c.post(f"/api/tickets/{t['id']}/transfer", json={"station_id": tgt["station_id"], "reason": "Closer center"}, headers=adm).status_code == 200
    old = H(c, "SERVICE_CENTER", "Kisan Pump Care Manager")
    assert c.get(f"/api/tickets/{t['id']}", headers=old).status_code == 403
    assert c.post(f"/api/tickets/{t['id']}/transfer", json={"station_id": tgt["station_id"], "reason": "again"}, headers=adm).status_code == 422


def test_register_station_model_device(c):
    adm = H(c, "ADMIN")
    m = {"name": "FlowPro 10HP Monoblock", "warranty_months": 24, "covered": ["WINDING"], "parts": [{"code": "WINDING", "part_no": "BCH-WND-10H", "name": "Winding kit 10HP", "supplier": "Rewind Works", "lead_days": 10}]}
    assert c.post("/api/models", json=m, headers=adm).status_code == 200
    assert c.post("/api/models", json=m, headers=adm).status_code == 409
    s = c.post("/api/stations", json={"name": "Hisar Pump Point", "city": "Hisar", "lat": 29.15, "lon": 75.72, "models": [m["name"]], "response_hours": 20}, headers=adm)
    assert s.status_code == 200 and s.json()["login_user_id"]
    assert c.post("/api/stations", json={"name": "Bad Center", "city": "Hisar", "lat": 1, "lon": 1, "models": ["Nope"], "response_hours": 10}, headers=adm).status_code == 422
    dev = {"serial": "BCH-9001", "model": m["name"], "batch": "B2601", "farmer_name": "Test Farmer", "phone": "+919811112222", "village": "Hisar", "warranty_start": "2026-11-01"}
    assert c.post("/api/devices", json=dev, headers=adm).status_code == 200
    assert c.post("/api/devices", json=dev, headers=adm).status_code == 409
    assert any(x["part_no"] == "BCH-WND-10H" for x in c.get("/api/inventory", headers=adm).json())


def test_product_insights(c):
    r = c.get("/api/insights/products", headers=H(c, "ADMIN")).json()
    assert r["models"] and r["models"][0]["issues"] and r["models"][0]["insights"] and any(b["flag"] for b in r["batches"])
    assert c.get("/api/insights/products", headers=H(c, "WORKER")).status_code == 403


def test_ticket_shows_iot_history_signs_and_parts_to_every_staff_role(c):
    adm = H(c, "ADMIN")
    t = next(t for t in c.get("/api/tickets", headers=adm).json() if t["farmer"] == "Mahender Yadav" and t["status"] in ("ASSIGNED", "NEW"))
    d = c.get(f"/api/tickets/{t['id']}", headers=adm).json()
    assert any(s["code"] == "DRY_RUN" for s in d["device"]["signs"]) and d["device"]["needs_site_visit"] and d["device"]["site_checks"]
    assert len(d["device"]["daily"]) >= 10 and isinstance(d["device"]["history"], list)
    codes = {p["code"] for p in d["parts"]}
    assert {"SEAL", "IMPELLER"} <= codes and any(any(r.startswith("IoT:") for r in p["reasons"]) for p in d["parts"])
    fh = H(c, "FARMER", "Mahender Yadav")
    assert "device" not in c.get(f"/api/tickets/{t['id']}", headers=fh).json()


def test_farmer_multiple_devices_register_with_serial_and_warranty(c):
    fh = H(c, "FARMER", "Jaswant Singh")
    home = c.get("/api/farmer/home", headers=fh).json()
    n = len(home["devices"]); serial = home["demo_serials"][0]
    r = c.post("/api/farmer/devices", json={"serial": serial, "purchase_date": "2026-11-20", "village": "Amritsar"}, headers=fh)
    assert r.status_code == 200 and r.json()["warranty"]["verdict"] != "EXPIRED"
    assert len(c.get("/api/farmer/home", headers=fh).json()["devices"]) == n + 1
    assert c.post("/api/farmer/devices", json={"serial": serial, "purchase_date": "2026-11-20", "village": "Amritsar"}, headers=H(c, "FARMER", "Gurpreet Singh")).status_code == 409
    assert c.post("/api/farmer/devices", json={"serial": "BCH-0000", "purchase_date": "2026-11-20", "village": "Amritsar"}, headers=fh).status_code == 404
    assert c.post("/api/farmer/devices", json={"serial": "BCH-3002", "purchase_date": "2031-01-01", "village": "Amritsar"}, headers=fh).status_code == 422
    new = r.json()["id"]
    assert c.get(f"/api/farmer/devices/{new}", headers=fh).json()["health"]["level"] == "NO_DATA"
    assert c.get(f"/api/farmer/devices/{new}", headers=H(c, "FARMER", "Gurpreet Singh")).status_code == 404


def test_pump_command_states_and_interlocks(c):
    fh = H(c, "FARMER", "Gurpreet Singh")
    pid = c.get("/api/farmer/home", headers=fh).json()["devices"][0]["id"]
    r = c.post(f"/api/farmer/devices/{pid}/command", json={"action": "START"}, headers=fh).json()
    assert r["command"]["state"] == "SUBMITTED" and r["running"] is False          # never running just because ON was sent
    assert c.post(f"/api/farmer/devices/{pid}/command", json={"action": "STOP"}, headers=fh).status_code == 409  # previous still in progress
    time.sleep(3.3)
    v = c.get(f"/api/farmer/devices/{pid}", headers=fh).json()
    assert v["command"]["state"] == "CONFIRMED" and v["running"] is True
    assert c.post(f"/api/farmer/devices/{pid}/command", json={"action": "START"}, headers=fh).status_code == 409   # already running
    # dry-run lock: controller rejects the start
    mh = H(c, "FARMER", "Mahender Yadav")
    mp = c.get("/api/farmer/home", headers=mh).json()["devices"][0]["id"]
    c.post(f"/api/farmer/devices/{mp}/command", json={"action": "START"}, headers=mh)
    time.sleep(3.3)
    v = c.get(f"/api/farmer/devices/{mp}", headers=mh).json()
    assert v["command"]["state"] == "REJECTED" and "dry" in v["command"]["reject_reason"].lower() and v["running"] is False
    # offline device
    vh = H(c, "FARMER", "Vishal More")
    vp = c.get("/api/farmer/home", headers=vh).json()["devices"][0]["id"]
    assert c.post(f"/api/farmer/devices/{vp}/command", json={"action": "START"}, headers=vh).status_code == 409


def test_schedule_validation(c):
    fh = H(c, "FARMER", "Rakesh Kumar")
    pid = c.get("/api/farmer/home", headers=fh).json()["devices"][0]["id"]
    ok = {"days": ["MON", "WED"], "start": "06:00", "minutes": 45}
    assert c.post(f"/api/farmer/devices/{pid}/schedules", json=ok, headers=fh).status_code == 200
    assert c.post(f"/api/farmer/devices/{pid}/schedules", json={**ok, "start": "06:30"}, headers=fh).status_code == 409   # overlap
    assert c.post(f"/api/farmer/devices/{pid}/schedules", json={**ok, "start": "23:30"}, headers=fh).status_code == 422   # past midnight
    assert c.post(f"/api/farmer/devices/{pid}/schedules", json={**ok, "minutes": 500}, headers=fh).status_code == 422
    assert c.post(f"/api/farmer/devices/{pid}/schedules", json={"days": [], "start": "06:00", "minutes": 30}, headers=fh).status_code == 422
    sid = c.get(f"/api/farmer/devices/{pid}", headers=fh).json()["schedules"][0]["id"]
    assert c.post(f"/api/farmer/devices/{pid}/schedules/{sid}/toggle", headers=fh).json()["schedules"][0]["enabled"] is False
    assert c.delete(f"/api/farmer/devices/{pid}/schedules/{sid}", headers=fh).json()["schedules"] == []


def test_iot_scan_creates_tickets_once(c):
    adm = H(c, "ADMIN")
    first = c.post("/api/iot/scan", headers=adm).json()["created"]
    assert first and all(x["ref"] for x in first)
    assert c.post("/api/iot/scan", headers=adm).json()["created"] == []
    assert c.post("/api/iot/scan", headers=H(c, "FARMER", "Gurpreet Singh")).status_code == 403
