from datetime import date, datetime
from sqlalchemy import ForeignKey, String, Integer, Float, Date, DateTime, Boolean, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

import os
DB_URL = os.getenv("BCH_DB_URL", "sqlite:///./bch_demo_v3.db")
if DB_URL.startswith("sqlite"):
    engine = create_engine(DB_URL, connect_args={"check_same_thread": False})  # local demo
else:
    # Postgres (Neon) on Vercel: no pool kept between serverless calls, drop dead connections
    from sqlalchemy.pool import NullPool
    engine = create_engine(DB_URL, poolclass=NullPool, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Farmer(Base):
    __tablename__ = "farmers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(20), unique=True)
    language: Mapped[str] = mapped_column(String(20), default="Hindi")
    products: Mapped[list["Product"]] = relationship(back_populates="farmer")


class WarrantyPolicy(Base):
    __tablename__ = "warranty_policies"
    id: Mapped[int] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(String(60), unique=True)
    months: Mapped[int] = mapped_column(Integer)
    covered: Mapped[str] = mapped_column(Text)  # comma separated component codes


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    serial: Mapped[str] = mapped_column(String(30), unique=True)
    model: Mapped[str] = mapped_column(String(60))
    batch: Mapped[str] = mapped_column(String(20))
    region: Mapped[str] = mapped_column(String(40))
    village: Mapped[str] = mapped_column(String(60))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    warranty_start: Mapped[date] = mapped_column(Date)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id"))
    running: Mapped[bool] = mapped_column(Boolean, default=False)
    online: Mapped[bool] = mapped_column(Boolean, default=True)
    dry_lock: Mapped[bool] = mapped_column(Boolean, default=False)
    live_voltage: Mapped[float] = mapped_column(Float, default=228.0)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    farmer: Mapped[Farmer] = relationship(back_populates="products")


class Station(Base):
    __tablename__ = "stations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    city: Mapped[str] = mapped_column(String(40))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    models: Mapped[str] = mapped_column(Text)  # authorised models, comma separated
    response_hours: Mapped[int] = mapped_column(Integer, default=24)
    technicians: Mapped[list["Technician"]] = relationship(back_populates="station")


class Technician(Base):
    __tablename__ = "technicians"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    skills: Mapped[str] = mapped_column(Text)  # complaint categories
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    station: Mapped[Station] = relationship(back_populates="technicians")


class Part(Base):
    __tablename__ = "parts"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20))  # component code e.g. CAPACITOR
    part_no: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    supplier: Mapped[str] = mapped_column(String(60))
    lead_days: Mapped[int] = mapped_column(Integer, default=7)
    models: Mapped[str] = mapped_column(Text, default="")  # compatible models, empty = all


class Stock(Base):
    __tablename__ = "stock"
    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id"))
    available: Mapped[int] = mapped_column(Integer, default=0)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    consumed: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=3)
    part: Mapped[Part] = relationship()
    station: Mapped[Station] = relationship()


class StockTxn(Base):
    __tablename__ = "stock_txns"
    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id"))
    kind: Mapped[str] = mapped_column(String(12))  # RESTOCK | CONSUME
    qty: Mapped[int] = mapped_column(Integer)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(20), unique=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    category: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20))
    priority: Mapped[str] = mapped_column(String(10), default="MEDIUM")
    status: Mapped[str] = mapped_column(String(20), default="NEW")
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"), nullable=True)
    technician_id: Mapped[int | None] = mapped_column(ForeignKey("technicians.id"), nullable=True)
    warranty_verdict: Mapped[str] = mapped_column(String(30), default="")
    resolution: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feedback: Mapped[str] = mapped_column(Text, default="")
    product: Mapped[Product] = relationship()
    case: Mapped["TicketCase | None"] = relationship(viewonly=True, uselist=False)
    station: Mapped[Station | None] = relationship()
    technician: Mapped[Technician | None] = relationship()
    events: Mapped[list["TicketEvent"]] = relationship(order_by="TicketEvent.id")
    messages: Mapped[list["Message"]] = relationship(order_by="Message.id")


class TicketEvent(Base):
    __tablename__ = "ticket_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(60), unique=True)
    channel: Mapped[str] = mapped_column(String(20))
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id"))
    text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(30))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Repair(Base):
    """Verified repair outcome: confirmed faulty component recorded by a technician."""
    __tablename__ = "repairs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)
    model: Mapped[str] = mapped_column(String(60))
    batch: Mapped[str] = mapped_column(String(20))
    region: Mapped[str] = mapped_column(String(40))
    component: Mapped[str] = mapped_column(String(20))
    in_warranty: Mapped[bool] = mapped_column(Boolean, default=True)
    cost: Mapped[int] = mapped_column(Integer, default=0)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class User(Base):
    """Demo accounts. No passwords: the prototype signs in by picking an account."""
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(20))  # ADMIN | SERVICE_CENTER | WORKER | FARMER
    subtitle: Mapped[str] = mapped_column(String(120), default="")
    farmer_id: Mapped[int | None] = mapped_column(ForeignKey("farmers.id"), nullable=True)
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"), nullable=True)
    technician_id: Mapped[int | None] = mapped_column(ForeignKey("technicians.id"), nullable=True)


class Telemetry(Base):
    """Daily roll-up of simulated device readings."""
    __tablename__ = "telemetry"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    day: Mapped[date] = mapped_column(Date)
    avg_v: Mapped[float] = mapped_column(Float)
    min_v: Mapped[float] = mapped_column(Float)
    max_v: Mapped[float] = mapped_column(Float)
    avg_a: Mapped[float] = mapped_column(Float)
    max_a: Mapped[float] = mapped_column(Float)
    pf: Mapped[float] = mapped_column(Float)
    run_hours: Mapped[float] = mapped_column(Float)
    starts: Mapped[int] = mapped_column(Integer)
    dry_runs: Mapped[int] = mapped_column(Integer, default=0)
    overloads: Mapped[int] = mapped_column(Integer, default=0)
    low_flow: Mapped[int] = mapped_column(Integer, default=0)
    flow_l: Mapped[float] = mapped_column(Float, default=0)
    temp_max: Mapped[float] = mapped_column(Float, default=65)


class Command(Base):
    __tablename__ = "commands"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    action: Mapped[str] = mapped_column(String(8))  # START | STOP
    state: Mapped[str] = mapped_column(String(14), default="SUBMITTED")  # SUBMITTED | ACKNOWLEDGED | CONFIRMED | REJECTED
    reject_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Schedule(Base):
    __tablename__ = "schedules"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    days: Mapped[str] = mapped_column(String(40))
    start: Mapped[str] = mapped_column(String(5))
    minutes: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class Unit(Base):
    """Factory registry: serials printed on the QR label. A farmer claims a unit by registering it."""
    __tablename__ = "units"
    id: Mapped[int] = mapped_column(primary_key=True)
    serial: Mapped[str] = mapped_column(String(30), unique=True)
    model: Mapped[str] = mapped_column(String(60))
    batch: Mapped[str] = mapped_column(String(20))
    registered: Mapped[bool] = mapped_column(Boolean, default=False)


class TicketCase(Base):
    """Warranty claim, site visit, outcome and closure of one ticket. A separate table so old databases keep working."""
    __tablename__ = "ticket_cases"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    claim_state: Mapped[str] = mapped_column(String(12), default="")  # "" | CLAIMED | ACCEPTED | REJECTED | WITHDRAWN
    claim_reason: Mapped[str] = mapped_column(String(30), default="")
    claim_note: Mapped[str] = mapped_column(Text, default="")
    visit_state: Mapped[str] = mapped_column(String(12), default="")  # "" | REQUESTED | SCHEDULED | ON_SITE | DONE
    visit_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    visit_slot: Mapped[str] = mapped_column(String(12), default="")
    visit_note: Mapped[str] = mapped_column(Text, default="")
    finding: Mapped[str] = mapped_column(String(20), default="")
    finding_note: Mapped[str] = mapped_column(Text, default="")
    close_code: Mapped[str] = mapped_column(String(24), default="")
    close_note: Mapped[str] = mapped_column(Text, default="")
    closed_by: Mapped[str] = mapped_column(String(80), default="")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reopen_count: Mapped[int] = mapped_column(Integer, default=0)


class Alert(Base):
    """Warning shown to the farmer. `key` stops the same warning being raised twice."""
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    severity: Mapped[str] = mapped_column(String(10))  # HIGH | MEDIUM | INFO
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class PumpSensor(Base):
    """Simulated water pressure sensor. `water` is the demo condition; AUTO derives it from recent readings."""
    __tablename__ = "pump_sensors"
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    water: Mapped[str] = mapped_column(String(8), default="AUTO")  # AUTO | NORMAL | LOW | NONE
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class DeviceMember(Base):
    """Extra phone numbers the owner allows to run a pump over WhatsApp."""
    __tablename__ = "device_members"
    __table_args__ = (UniqueConstraint("product_id", "phone"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    phone: Mapped[str] = mapped_column(String(10))  # last 10 digits


class WaLog(Base):
    """Every WhatsApp message and the reply. `external_id` stops a redelivery running a command twice."""
    __tablename__ = "wa_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(80), unique=True)
    phone: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    reply: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)