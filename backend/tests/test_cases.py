import time
from datetime import date
from .test_api import c, H  # noqa: F401  (same demo database fixture)


def new_ticket(c, serial_owner):
    adm = H(c, "ADMIN")
    pid = next(p["id"] for p in c.get("/api/lookups", headers=adm).json()["products"] if p["farmer"] == serial_owner)
    return c.post("/api/tickets", json={"product_id": pid, "category": "NOT_STARTING", "description": "Pump does not start"}, headers=adm).json()["ticket_id"]


def test_claim_close_and_reopen(c):
    fh, adm = H(c, "FARMER", "Rakesh Kumar"), H(c, "ADMIN")
    tid = new_ticket(c, "Rakesh Kumar")
    url = f"/api/tickets/{tid}"
    assert c.post(url + "/claim", json={}, headers=fh).status_code == 200
    assert c.post(url + "/claim", json={}, headers=fh).status_code == 409
    assert c.post(url + "/claim/decision", json={"decision": "ACCEPTED"}, headers=fh).status_code == 403
    assert c.post(url + "/claim/decision", json={"decision": "REJECTED"}, headers=adm).status_code == 409  # reason needed
    assert c.post(url + "/claim/decision", json={"decision": "REJECTED", "reason": "MISUSE"}, headers=adm).status_code == 200
    assert c.post(url + "/status", json={"status": "CLOSED"}, headers=adm).status_code == 409
    assert c.post(url + "/close", json={"code": "SELF_FIXED"}, headers=fh).status_code == 409             # must say what fixed it
    assert c.post(url + "/close", json={"code": "SELF_FIXED", "note": "Fuse changed"}, headers=fh).json()["status"] == "CLOSED"
    assert c.post(url + "/reopen", json={"reason": "Stopped again"}, headers=fh).json()["status"] == "NEW"
    d = c.get(url, headers=fh).json()
    assert d["case"]["reopen_count"] == 1 and d["case"]["claim_state"] == "CLAIMED"


def test_visit_and_non_product_finding(c):
    adm = H(c, "ADMIN")
    tid = new_ticket(c, "Sachin Patil")
    url = f"/api/tickets/{tid}"
    st = c.get(url, headers=adm).json()["recommendations"][0]
    c.post(url + "/assign", json={"station_id": st["station_id"]}, headers=adm)
    mgr = H(c, "SERVICE_CENTER", st["station"] + " Manager")
    w = c.get(url, headers=mgr).json()["workers"][0]
    c.post(url + "/worker", json={"technician_id": w["id"]}, headers=mgr)
    wk = H(c, "WORKER", w["name"])
    day = date.today().isoformat()
    assert c.post(url + "/visit", json={"date": "2000-01-01", "slot": "MORNING"}, headers=mgr).status_code == 409
    assert c.post(url + "/visit", json={"date": day, "slot": "MORNING"}, headers=mgr).status_code == 200
    assert c.post(url + "/finding", json={"finding": "EXTERNAL_FUSE"}, headers=wk).status_code == 409  # not accepted yet
    c.post(url + "/status", json={"status": "ACCEPTED"}, headers=wk)
    assert c.post(url + "/visit/arrived", headers=wk).json()["status"] == "IN_PROGRESS"
    assert c.post(url + "/finding", json={"finding": "EXTERNAL_FUSE", "note": "Blown fuse"}, headers=wk).json()["status"] == "RESOLVED"
    d = c.get(url, headers=adm).json()
    assert d["case"]["visit_state"] == "DONE" and d["case"]["finding"]
    assert c.post(url + "/close", json={"code": "COMPLETED"}, headers=mgr).json()["status"] == "CLOSED"


def test_pressure_alerts_and_dry_run_cutoff(c):
    fh = H(c, "FARMER", "Sachin Patil")
    pid = c.get("/api/farmer/home", headers=fh).json()["devices"][0]["id"]
    base = f"/api/farmer/devices/{pid}"
    c.post(base + "/simulate-water", json={"water": "NONE"}, headers=fh)
    c.post(base + "/command", json={"action": "START"}, headers=fh)
    time.sleep(3.3)
    assert c.get(base, headers=fh).json()["pressure"]["state"] == "CHECKING"
    time.sleep(5.2)
    assert c.get(base, headers=fh).json()["pressure"]["state"] == "NOT_DETECTED"
    time.sleep(10)
    v = c.get(base, headers=fh).json()
    assert v["running"] is False and v["dry_lock"] is True
    assert any(a["title"] == "Pump stopped: no water" for a in c.get("/api/farmer/alerts", headers=fh).json())
    assert c.post(base + "/reset-lock", headers=fh).json()["dry_lock"] is False
    assert all(a["read"] for a in c.post("/api/farmer/alerts/read", headers=fh).json())
