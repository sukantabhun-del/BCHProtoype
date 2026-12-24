import { DatePipe } from '@angular/common';
import { Component, OnDestroy, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { Api, Session, healthLabel, healthTone, label, statusTone } from './api';
import { Case, CaseData } from './case';
import { Icon } from './icon';
import { Spark } from './spark';
import { WhatsappChat } from './whatsapp-chat';

interface Warr { verdict: string; start?: string; end?: string }
interface Dev { id: number; serial: string; model: string; village: string; region: string; running: boolean; online: boolean; health: string; warranty: Warr }
interface Tk { id: number; ref: string; category: string; status: string; created_at: string; station: string | null; technician: string | null; source: string; phone: string }
interface Al { id: number; serial: string; ticket_id: number | null; severity: string; title: string; body: string; at: string; read: boolean }
interface Pressure { state: string; bar: number | null; text: string }
interface Tkd extends CaseData { ref: string; category: string; description: string; events: { text: string; at: string }[] }
interface Home { alerts: Al[]; name: string; language: string; devices: Dev[]; tickets: Tk[]; demo_serials: string[]; locations: { region: string; village: string }[] }
interface Cmd { id: number; action: string; state: string; reject_reason: string; at: string }
interface Sch { id: number; days: string[]; start: string; minutes: number; enabled: boolean }
interface View { pressure: Pressure; dry_lock: boolean; water: string; daily: { day: string; min_v: number }[]; id: number; serial: string; model: string; village: string; online: boolean; running: boolean; voltage: number; last_seen: string | null; today_hours: number;
  health: { score: number | null; level: string; label: string; reasons: string[] }; weekly: { day: string; litres: number }[]; weekly_total: number; schedules: Sch[]; command: Cmd | null; warranty: Warr }
type Tab = 'pump' | 'plan' | 'alerts' | 'help' | 'devices';
const FRIENDLY: Record<string, string> = { NEW: 'Received', ASSIGNED: 'Service center assigned', ACCEPTED: 'Technician accepted', IN_PROGRESS: 'Repair in progress', WAITING_FOR_PARTS: 'Waiting for parts', RESOLVED: 'Fixed', CLOSED: 'Closed', CANCELLED: 'Cancelled' };
const DAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];

@Component({
  selector: 'app-phone', imports: [Icon, FormsModule, Spark, Case, DatePipe, WhatsappChat],
  template: `
  <div class="stage">
    <div class="mediums">@for (m of mediums; track m.k) { <button class="pick" [class.on]="medium() === m.k" (click)="medium.set(m.k)">{{ m.t }}</button> }</div>
    <div class="side"><h1>Farmer view</h1><p class="mut">How a farmer uses the app on a phone: control the pump, set schedules, check health, report problems and register a new pump. Pump readings and commands are simulated.</p>
      @if (v(); as v) { <label>Demo only: water at this pump</label>
        <select [ngModel]="v.water" (ngModelChange)="setWater($event)" aria-label="Simulated water condition"><option value="AUTO">From recent readings</option><option value="NORMAL">Normal water</option><option value="LOW">Low pressure</option><option value="NONE">No water (dry run)</option></select> }
      <button class="btn" style="margin-top:14px" (click)="out()">Switch user</button></div>
    <div class="phone" [hidden]="medium() !== 'APP'"><div class="notch"></div>
      <div class="screen">
        <div class="body">
        @if (home(); as h) {
          <div style="margin-bottom:10px"><small class="mut">Namaste</small><h2 style="font-size:22px">{{ h.name }}</h2></div>
          @if (tab() !== 'devices' && tab() !== 'alerts' && h.devices.length > 1) {
            <div class="hscroll">@for (d of h.devices; track d.id) { <button class="pick" [class.on]="sel() === d.id" (click)="choose(d.id)">{{ d.serial }}</button> }</div> }

          @switch (tab()) {
          @case ('pump') {
            @if (topAlert(); as a) { <div class="tile warnbox" [class.bad]="a.severity === 'HIGH'" (click)="openAlerts()" tabindex="0" (keydown.enter)="openAlerts()">
              <div class="row" style="align-items:flex-start;gap:8px"><app-icon name="alert" /><div class="grow"><b>{{ a.title }}</b><br><small>{{ a.serial }} · Tap to see all alerts</small></div></div></div> }
            @if (v(); as v) {
              <div class="pcard" style="margin-top:10px"><div class="row between"><b>{{ v.model }}</b>
                <span class="chip" [class.ok]="v.online && v.running" [class.high]="!v.online">{{ !v.online ? 'Offline' : v.running ? 'Running' : 'Stopped' }}</span></div>
                <small>{{ v.serial }}, {{ v.village }}</small>
                <div class="row" style="margin-top:10px;gap:0"><div class="grow"><small>Voltage</small><br><b>{{ v.voltage }} V</b></div><div class="grow"><small>Run today</small><br><b>{{ hh(v.today_hours) }}</b></div><div class="grow"><small>Updated</small><br><b>{{ time(v.last_seen) }}</b></div></div></div>
              @if (recent(v.command); as c) {
                <div class="tile" [style.border-color]="c.state === 'REJECTED' ? 'var(--bad)' : 'var(--line)'"><b>{{ c.action === 'START' ? 'Start' : 'Stop' }} request</b>
                  <div class="steps"><span [class.on]="true">Sent</span><span [class.on]="c.state !== 'SUBMITTED'" [class.bad]="c.state === 'REJECTED'">{{ c.state === 'REJECTED' ? 'Pump refused' : 'Pump received' }}</span><span [class.on]="c.state === 'CONFIRMED'">Motor confirmed</span></div>
                  @if (c.state === 'CONFIRMED') { <small class="mut">{{ c.action === 'START' && !v.running ? 'Pump started, then stopped.' : 'Pump is now ' + (c.action === 'START' ? 'running.' : 'stopped.') }}</small> }
                  @else if (c.state === 'REJECTED') { <p style="color:var(--bad)">{{ c.reject_reason }}</p> }
                  @else { <small class="mut">Waiting for the pump to confirm. It shows as running only after confirmation.</small> } </div> }
              <div class="row" style="margin-top:12px;gap:10px">
                <button class="big go" (click)="send('START')" [disabled]="busy() || pend(v) || !v.online || v.running"><app-icon name="power" [size]="20" />Start</button>
                <button class="big" (click)="send('STOP')" [disabled]="busy() || pend(v) || !v.online || v.running === false">Stop</button></div>
              <div class="tile warnbox" [class.bad]="v.pressure.state === 'NOT_DETECTED'" [class.good]="v.pressure.state === 'DETECTED'" [class.plain]="v.pressure.state === 'OFF' || v.pressure.state === 'OFFLINE' || v.pressure.state === 'CHECKING'" role="status">
                <div class="row between"><small>Water pressure</small>@if (v.pressure.bar !== null) { <b>{{ v.pressure.bar }} bar</b> }</div><p><b>{{ v.pressure.text }}</b></p></div>
              @if (v.dry_lock) { <div class="tile"><b>Pump is locked after dry running</b><p class="mut" style="margin:4px 0 8px">Check the water level and foot valve first.</p><button class="btn sm" (click)="resetLock()">Water is back, unlock pump</button></div> }
              <h3 class="sec">Pump health</h3>
              <div class="tile" style="margin-top:0"><div class="row between"><span class="hnum">{{ v.health.score ?? '-' }}<small class="mut" style="font-size:14px;font-weight:400"> / 100</small></span><span [class]="'chip ' + ht(v.health.level)">{{ hl(v.health.level) }}</span></div>
                @for (r of v.health.reasons; track r) { <p style="padding-top:8px">{{ r }}</p> }
                @if (v.health.level === 'GOOD') { <p class="mut" style="padding-top:6px">No problems seen in the last 14 days.</p> }
                @if (v.health.level === 'NO_DATA') { <p class="mut" style="padding-top:6px">Health will appear after the pump has reported for a few days.</p> }
                @if (v.health.level === 'WATCH' || v.health.level === 'POOR') { <button class="btn sm" style="margin-top:10px" (click)="tab.set('help')">Report a problem</button> }</div>
              <h3 class="sec">Water this week</h3>
              <div class="tile" style="margin-top:0"><b>{{ litres(v.weekly_total) }}</b>&nbsp;<small class="mut">litres in 7 days</small>
                <div style="margin-top:8px"><app-spark [values]="flow(v)" [labels]="days(v)" unit="litres" /></div></div>
              @if (v.daily.length) { <h3 class="sec">Power supply, 14 days</h3>
                <div class="tile" style="margin-top:0"><small class="mut">Lowest voltage per day. Dashed line is the 180 V limit.</small><app-spark [values]="volts(v)" [labels]="voltDays(v)" [floor]="120" [limit]="180" [warn]="lowV" unit="V" /></div> }
            } @else { <p class="mut">Loading pump</p> }
          }
          @case ('plan') {
            <h3 class="sec" style="margin-top:0">Pump schedule</h3>
            @if (v(); as v) {
              @for (s of v.schedules; track s.id) { <div class="tile"><div class="row between"><div><b>{{ s.start }} for {{ s.minutes }} min</b><br><small class="mut">{{ s.days.join(', ') }}</small></div>
                <span class="row" style="gap:6px"><button class="btn sm" (click)="toggle(s)">{{ s.enabled ? 'On' : 'Off' }}</button><button class="btn sm" (click)="remove(s)" aria-label="Delete schedule">Delete</button></span></div></div> }
              @empty { <p class="mut">No schedules yet.</p> }
              <h3 class="sec">New schedule</h3>
              <div class="row wrap" style="gap:6px">@for (d of dayList; track d) { <button class="pick" [class.on]="pickDays().includes(d)" (click)="toggleDay(d)">{{ d.slice(0, 1) + d.slice(1).toLowerCase() }}</button> }</div>
              <div class="row" style="margin-top:10px"><div class="grow"><label for="st">Start time</label><input id="st" type="time" [(ngModel)]="start"></div>
                <div class="grow"><label for="mn">Run for</label><select id="mn" [(ngModel)]="minutes">@for (m of mins; track m) { <option [ngValue]="m">{{ m }} min</option> }</select></div></div>
              <button class="btn pri" style="margin-top:12px;width:100%;justify-content:center" (click)="addSchedule()" [disabled]="!pickDays().length || !start">Save schedule</button>
              <p class="mut" style="margin-top:10px;font-size:12px">Schedules are saved. Running them on the pump is simulated in this demo.</p>
            }
          }
          @case ('alerts') {
            <h3 class="sec" style="margin-top:0">Warnings and updates</h3>
            @for (a of h.alerts; track a.id) { <div class="tile warnbox" [class.bad]="a.severity === 'HIGH'" [class.plain]="a.severity === 'INFO'" (click)="openAlert(a)">
              <div class="row between"><b>{{ a.title }}</b></div><p style="font-size:13px;margin:4px 0">{{ a.body }}</p>
              <small class="mut">{{ a.serial }}, {{ a.at | date:'d MMM, HH:mm' }}@if (a.ticket_id) { · Tap to open ticket }</small></div> }
            @empty { <p class="mut">No warnings. Your pumps look fine.</p> }
          }
          @case ('help') {
            @if (tk(); as t) {
              <button class="btn sm" (click)="tk.set(null)"><app-icon name="back" [size]="16" />Back</button>
              <div class="row between" style="margin-top:12px"><h2 style="font-size:20px">{{ t.ref }}</h2><span [class]="'chip ' + tone(t.status)">{{ fr(t.status) }}</span></div>
              <p>{{ lbl(t.category) }}</p><p class="mut" style="font-size:13px">{{ t.description }}</p>
              @for (x of [t]; track x.id) { <app-case [data]="x" role="FARMER" [phone]="true" (changed)="changed($event)" /> }
              <h3 class="sec">Updates</h3>@for (e of t.events; track $index) { <p style="padding:4px 0;font-size:13px">{{ e.text }}<br><small class="mut">{{ e.at | date:'d MMM, HH:mm' }}</small></p> }
            } @else {
            <h3 class="sec" style="margin-top:0">Report a problem</h3><p class="mut" style="font-size:13px;margin-bottom:10px">For {{ v()?.serial }}. Write it in your own words.</p>
            <textarea [(ngModel)]="problem" placeholder="Describe the problem, for example: pani nahi aa raha" aria-label="Problem"></textarea>
            <button class="btn pri" style="margin-top:8px;width:100%;justify-content:center" (click)="report()" [disabled]="busy() || problem.trim().length < 3">Submit complaint</button>
            <h3 class="sec">My tickets</h3>
            @for (t of h.tickets; track t.id) { <div class="tile" style="cursor:pointer" tabindex="0" (click)="openTicket(t.id)" (keydown.enter)="openTicket(t.id)"><div class="row between"><b>{{ t.ref }}</b><span [class]="'chip ' + tone(t.status)">{{ fr(t.status) }}</span></div>
              <p>{{ lbl(t.category) }}</p><small class="mut">{{ lbl(t.source) }}@if (t.station) {, {{ t.station }}}@if (t.technician) {, {{ t.technician }}}</small></div> }
            @empty { <p class="mut">No tickets yet.</p> }
            }
          }
          @case ('devices') {
            <h3 class="sec" style="margin-top:0">My pumps</h3>
            @for (d of h.devices; track d.id) { <div class="tile"><div class="row between"><b>{{ d.model }}</b><span [class]="'chip ' + ht(d.health)">{{ hl(d.health) }}</span></div>
              <small class="mut">{{ d.serial }}, {{ d.village }}, {{ d.region }}</small>
              <p style="margin-top:6px"><span class="chip" [class.ok]="d.warranty.verdict !== 'EXPIRED'" [class.high]="d.warranty.verdict === 'EXPIRED'">{{ d.warranty.verdict === 'EXPIRED' ? 'Warranty over' : 'In warranty' }}</span>
                @if (d.warranty.end) { <small class="mut"> till {{ d.warranty.end }}</small> }</p></div> }
            <h3 class="sec">Register a new pump</h3>
            <label for="sn">Serial number (printed under the QR code)</label><input id="sn" [(ngModel)]="serial" placeholder="BCH-3001">
            @if (h.demo_serials.length) { <div class="row wrap" style="gap:6px;margin-top:6px"><small class="mut">Demo serials</small>@for (x of h.demo_serials; track x) { <button class="pick" (click)="serial = x">{{ x }}</button> }</div> }
            <label for="pd">Purchase date</label><input id="pd" type="date" [(ngModel)]="purchase">
            <label for="vl">Installed at</label><select id="vl" [(ngModel)]="village">@for (l of h.locations; track l.village) { <option [value]="l.village">{{ l.village }}, {{ l.region }}</option> }</select>
            <button class="btn pri" style="margin-top:14px;width:100%;justify-content:center" (click)="register()" [disabled]="serial.trim().length < 3">Register and start warranty</button>
            <p class="mut" style="margin-top:10px;font-size:12px">Camera scanning of the QR code is planned. For now type the serial from the label.</p>
          }
          }
        } @else { <p class="mut" style="padding:40px 0;text-align:center">Loading</p> }
        </div>
        <nav class="tabs">@for (t of tabs; track t.k) { <button [class.on]="tab() === t.k" (click)="go(t.k)"><span class="ic"><app-icon [name]="t.i" [size]="20" />@if (t.k === 'alerts' && unread()) { <em>{{ unread() }}</em> }</span>{{ t.t }}</button> }</nav>
        @if (msg(); as m) { <div class="sheet">{{ m }}</div> }
      </div>
    </div>
    @if (home(); as h) { @for (c of textChannels; track c) { <div [hidden]="medium() !== c"><app-whatsapp-chat [channel]="c" [pumps]="h.devices" (changed)="load()" /></div> } }
  </div>`
})
export class Phone implements OnDestroy {
  private api = inject(Api); private s = inject(Session); private router = inject(Router);
  home = signal<Home | null>(null); v = signal<View | null>(null); sel = signal(0); tab = signal<Tab>('pump'); busy = signal(false); msg = signal('');
  pickDays = signal<string[]>(['MON', 'WED', 'FRI']); start = '06:00'; minutes = 45; mins = [15, 30, 45, 60, 90, 120]; dayList = DAYS;
  serial = ''; purchase = new Date().toISOString().slice(0, 10); village = ''; private timer: ReturnType<typeof setInterval> | null = null;
  lbl = label; tone = statusTone; ht = healthTone; hl = healthLabel; fr = (s: string) => FRIENDLY[s] ?? s;
  problem = ''; medium = signal('APP');
  mediums = [{ k: 'APP', t: 'App' }, { k: 'WHATSAPP', t: 'WhatsApp' }, { k: 'SMS', t: 'SMS' }, { k: 'IVR', t: 'IVR call' }];
  textChannels = ['WHATSAPP', 'SMS', 'IVR'] as const;
  tabs: { k: Tab; t: string; i: string }[] = [{ k: 'pump', t: 'Pump', i: 'power' }, { k: 'plan', t: 'Schedule', i: 'clock' }, { k: 'alerts', t: 'Alerts', i: 'alert' }, { k: 'help', t: 'Help', i: 'help' }, { k: 'devices', t: 'My pumps', i: 'device' }];
  constructor() { this.load(); }
  ngOnDestroy() { clearInterval(this.poll); this.stop(); }
  private flash(m: string) { this.msg.set(m); setTimeout(() => this.msg.set(''), 3200); }
  private stop() { if (this.timer) { clearInterval(this.timer); this.timer = null; } }
  load() {
    this.api.get<Home>('/farmer/home').subscribe({ next: h => { this.home.set(h); if (!this.village) this.village = h.locations[0]?.village ?? '';
      if (!h.devices.find(d => d.id === this.sel())) this.sel.set(h.devices[0]?.id ?? 0); if (this.sel()) this.loadView(); }, error: e => this.api.fail(e) });
  }
  tk = signal<Tkd | null>(null); private poll = setInterval(() => this.refreshAlerts(), 5000);
  lowV = (v: number) => v < 180; volts(v: View) { return v.daily.map(d => d.min_v); } voltDays(v: View) { return v.daily.map(d => d.day); }
  unread() { return this.home()?.alerts.filter(a => !a.read).length ?? 0; }
  topAlert() { return this.home()?.alerts.find(a => !a.read && a.severity !== 'INFO'); }
  refreshAlerts() { if (!this.home()) return; this.api.get<Al[]>('/farmer/alerts').subscribe(alerts => this.home.update(h => h && { ...h, alerts })); }
  go(k: Tab) { if (this.tab() === 'alerts' && k !== 'alerts') this.markRead(); if (k === 'help') this.tk.set(null); this.tab.set(k); }
  openAlerts() { this.tab.set('alerts'); }
  openAlert(a: Al) { if (!a.ticket_id) return; this.markRead(); this.tab.set('help'); this.openTicket(a.ticket_id); }
  markRead() { this.api.post<Al[]>('/farmer/alerts/read', {}).subscribe(alerts => this.home.update(h => h && { ...h, alerts })); }
  openTicket(id: number) { this.api.get<Tkd>('/tickets/' + id).subscribe({ next: t => this.tk.set(t), error: e => this.api.fail(e) }); }
  changed(m: string) { this.flash(m); this.openTicket(this.tk()!.id); this.load(); }
  setWater(water: string) { this.api.post<View>(`/farmer/devices/${this.sel()}/simulate-water`, { water }).subscribe({ next: x => this.apply(x), error: e => this.api.fail(e) }); }
  resetLock() { this.api.post<View>(`/farmer/devices/${this.sel()}/reset-lock`, {}).subscribe({ next: x => { this.apply(x); this.flash('Pump unlocked'); }, error: e => this.api.fail(e) }); }
  choose(id: number) { this.sel.set(id); this.v.set(null); this.loadView(); }
  loadView() { this.api.get<View>('/farmer/devices/' + this.sel()).subscribe({ next: x => this.apply(x), error: e => this.api.fail(e) }); }
  private apply(x: View) {
    this.v.set(x);
    const pending = (x.command && (x.command.state === 'SUBMITTED' || x.command.state === 'ACKNOWLEDGED')) || x.pressure.state === 'CHECKING' || x.pressure.state === 'NOT_DETECTED';
    if (pending && !this.timer) this.timer = setInterval(() => this.loadView(), 1000);
    if (!pending && this.timer) { this.stop(); this.load(); }
  }
  pend(v: View) { return !!v.command && (v.command.state === 'SUBMITTED' || v.command.state === 'ACKNOWLEDGED'); }
  recent(c: Cmd | null) { return c && Date.now() - new Date(c.at).getTime() < 20000 ? c : null; }
  send(a: 'START' | 'STOP') { this.busy.set(true); this.api.post<View>(`/farmer/devices/${this.sel()}/command`, { action: a }).subscribe({ next: x => { this.busy.set(false); this.apply(x); }, error: e => { this.busy.set(false); this.api.fail(e); } }); }
  toggleDay(d: string) { this.pickDays.update(x => x.includes(d) ? x.filter(y => y !== d) : [...x, d]); }
  addSchedule() { this.api.post<View>(`/farmer/devices/${this.sel()}/schedules`, { days: this.pickDays(), start: this.start, minutes: this.minutes }).subscribe({ next: x => { this.v.set(x); this.flash('Schedule saved'); }, error: e => this.api.fail(e) }); }
  toggle(s: Sch) { this.api.post<View>(`/farmer/devices/${this.sel()}/schedules/${s.id}/toggle`, {}).subscribe({ next: x => this.v.set(x), error: e => this.api.fail(e) }); }
  remove(s: Sch) { this.api.delete<View>(`/farmer/devices/${this.sel()}/schedules/${s.id}`).subscribe({ next: x => { this.v.set(x); this.flash('Schedule deleted'); }, error: e => this.api.fail(e) }); }
  report() {
    this.busy.set(true);
    this.api.post<{ reply: string }>('/farmer/whatsapp', { text: `${this.problem.trim()} (${this.v()?.serial})`, channel: 'APP' }).subscribe({
      next: r => { this.busy.set(false); this.problem = ''; this.flash(r.reply); this.load(); }, error: e => { this.busy.set(false); this.api.fail(e); } });
  }
  register() {
    this.api.post<{ id: number; serial: string; model: string }>('/farmer/devices', { serial: this.serial, purchase_date: this.purchase, village: this.village }).subscribe({
      next: r => { this.flash(`${r.model} registered. Warranty has started.`); this.serial = ''; this.sel.set(r.id); this.v.set(null); this.load(); }, error: e => this.api.fail(e) });
  }
  out() { this.stop(); this.s.clear(); this.router.navigateByUrl('/login'); }
  hh(h: number) { return `${Math.floor(h)} h ${Math.round((h % 1) * 60)} min`; }
  time(t: string | null) { return t ? new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '-'; }
  litres(n: number) { return n.toLocaleString('en-IN'); }
  flow(v: View) { return v.weekly.map(w => w.litres); } days(v: View) { return v.weekly.map(w => w.day); }
}