# BCH Service, Warranty, Parts and IoT Prototype (role-based)

FastAPI + Angular 20. All data is **demonstration data**. IoT readings, pump commands and channels (WhatsApp/SMS/IVR/voice) are simulated. No real device, provider or hardware is connected.
Sign-in is an account picker for the demo. There are no passwords, so this is **not** production security, but every API endpoint enforces the role of the selected account.

## Roles (one app, different screens per login)
| Role | Screen | What they can do |
|---|---|---|
| Farmer | Phone | Several pumps per account. Start/stop with 3-stage confirmation, weekly schedules, 7-day water flow, health score, report a problem (WhatsApp/SMS/Call/Voice), register a new pump by serial number to start its warranty. |
| BCH admin | Web | Dashboard with **IoT health scan** (opens tickets from serious signs), create/assign/transfer tickets, service centers, devices and models with spare parts, product insights, all stock, simulated customer feedback. |
| Service center | Web | Its own tickets, assigns its workers, workers, its stock, product insights. |
| Worker | Phone | Own jobs: what IoT shows, site-visit advice, checks to do, parts and tools to carry, accept/start/resolve. |

## Ticket intelligence (admin, service center and worker all see it)
- Device history: last 14 days of voltage, dry runs, starts, plus earlier tickets and repairs on the same device.
- Rule-based signs (transparent thresholds in `backend/app/iot.py`): low/high voltage, dry running, overload, frequent starts, low flow with high current, low power factor, high temperature, device offline.
- Signs recommend a site visit and list checks. They are **evidence for inspection, not a warranty decision**.
- Suggested parts to carry come from the complaint plus IoT signs, with stock at the assigned center (or how many centers have it). Suspected parts are never treated as confirmed replacements.

## Pump control safety (simulated)
START/STOP goes Sent -> Pump received -> Motor confirmed. The pump shows as running only after confirmation. The simulated controller refuses a start on dry-run lock, low/high voltage or an offline device.

## Run
Backend (Python 3.12+):
```
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000      # creates and seeds bch_demo_v3.db on first start
python -m pytest -q                              # 15 tests, separate test database
```
Frontend (Node 20+):
```
cd frontend
npm install
npm start                                        # http://localhost:4200, proxies /api to :8000
```
API docs: http://localhost:8000/docs. Delete `backend/bch_demo_v3.db` to reset demo data.

## Suggested demo
1. **Admin** > Dashboard > Run IoT scan: tickets open for pumps with serious signs.
2. Open a ticket: site-visit advice, IoT signs, charts, history, parts to carry. Assign the best center.
3. **Service center manager**: assign a worker. **Worker** (phone): follow the checks, accept, resolve.
4. **Farmer** Gurpreet Singh: start the pump (watch the 3 stages), add a schedule, register serial BCH-3001, switch between two pumps.
5. **Farmer** Mahender Yadav: start is refused because of dry-run lock.

## Not included yet
Warranty claim workflow (initiate, reject, site decision, water-source acceptance), QR camera scanning (serial is typed), OTP-confirmed closure, real authentication, real IoT and channel integrations.
