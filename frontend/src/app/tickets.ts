import { DatePipe } from '@angular/common';
import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, Session, healthLabel, healthTone, label, stars, statusTone, warrantyTone } from './api';
import { Case, CaseData } from './case';
import { Day, Readings } from './readings';

interface T { id: number; ref: string; category: string; source: string; priority: string; status: string; warranty: string; created_at: string; farmer: string; model: string; serial: string; batch: string; village: string; region: string;
  station: string | null; station_id: number | null; technician: string | null; technician_id: number | null; description: string; resolution: string; language: string; rating: number | null; feedback: string; overdue: boolean; claim: string }
interface Rec { station_id: number; station: string; city: string; distance_km: number; technician: string | null; parts_available: string; response_hours: number; score: number; breakdown: Record<string, number> }
interface Row { part_id: number; part_no: string; part: string; code: string; available: number; status: string }
interface Wk { id: number; name: string; skills: string; open: number }
interface D extends T { case: CaseData['case']; options: CaseData['options']; warranty_detail: { verdict: string; reason: string; start?: string; end?: string; covered?: string[] }; events: { text: string; at: string }[]; messages: { channel: string; text: string }[];
  suspected: string[]; tools: string[]; recommendations?: Rec[]; device?: Dv; parts?: PS[]; stock?: Row[]; workers?: Wk[] }
interface Sg { code: string; severity: string; label: string; evidence: string }
interface Dv { health: { score: number | null; level: string; label: string }; signs: Sg[]; needs_site_visit: boolean; site_checks: string[]; summary: string;
  pressure: { state: string; bar: number | null; text: string }; daily: Day[]; history: { ref: string; category: string; status: string; created_at: string; station: string | null; component: string | null; resolution: string }[] }
interface PS { code: string; part_id: number; part_no: string; name: string; reasons: string[]; available: number | null; status: string | null; centers_with_stock: number; centers_total: number }
interface Prod { id: number; serial: string; model: string; farmer: string; village: string }

const NEXT: Record<string, string[]> = { ASSIGNED: ['ACCEPTED'], ACCEPTED: ['IN_PROGRESS'], IN_PROGRESS: ['WAITING_FOR_PARTS'], WAITING_FOR_PARTS: ['IN_PROGRESS'] };
const DONE = ['RESOLVED', 'CLOSED', 'CANCELLED'];
const COMPONENTS = ['CAPACITOR', 'WINDING', 'IMPELLER', 'SEAL', 'BEARING', 'CONTROLLER', 'CABLE'];
const CATS = ['NOT_STARTING', 'STOPS_REPEATEDLY', 'NO_WATER', 'LOW_FLOW', 'NOISE', 'HEATING', 'ELECTRICAL'];

@Component({
  selector: 'app-tickets', imports: [FormsModule, DatePipe, Case, Readings],
  template: `
  <div class="row between wrap"><div><h1>{{ role === 'WORKER' ? 'My jobs' : 'Tickets' }}</h1>
    <p class="mut">{{ role === 'ADMIN' ? 'Create tickets, assign or transfer them between service centers.' : role === 'SERVICE_CENTER' ? 'Tickets assigned to your center. Pick a worker for each.' : 'Jobs assigned to you, with the parts and tools to bring.' }}</p></div>
    <div class="row wrap"><input style="width:230px" [ngModel]="query()" (ngModelChange)="query.set($event)" placeholder="Search ticket, farmer, serial" aria-label="Search tickets">
      @if (role === 'ADMIN') { <button class="btn pri" (click)="showNew.set(!showNew())">New ticket</button> }</div></div>
  <div class="row wrap mt" style="gap:6px">@for (v of views; track v.k) { <button class="pick" [class.on]="filter() === v.k" (click)="filter.set(v.k)">{{ v.t }} · {{ count(v.k) }}</button> }</div>
  @if (showNew()) {
    <div class="card pad mt"><h2>New ticket</h2><div class="grid g2" style="gap:12px">
      <div><label for="np">Device</label><select id="np" [(ngModel)]="nf.product_id">@for (p of products(); track p.id) { <option [ngValue]="p.id">{{ p.serial }}, {{ p.farmer }} ({{ p.village }})</option> }</select></div>
      <div><label for="nc">Complaint type</label><select id="nc" [(ngModel)]="nf.category">@for (c of cats; track c) { <option [value]="c">{{ lbl(c) }}</option> }</select></div></div>
      <label for="nd">Description</label><textarea id="nd" [(ngModel)]="nf.description" placeholder="What did the customer report?"></textarea>
      <div class="row mt"><button class="btn pri" (click)="create()" [disabled]="nf.description.trim().length < 3 || !nf.product_id">Create ticket</button><button class="btn" (click)="showNew.set(false)">Cancel</button></div></div> }
  <div class="split mt">
    <div class="card scroll"><table><thead><tr><th>Ticket</th><th>Farmer and device</th><th>Issue</th><th>Status</th></tr></thead><tbody>
      @for (t of shown(); track t.id) { <tr class="click" [class.sel]="d()?.id === t.id" (click)="open(t.id)">
        <td style="white-space:nowrap"><b>{{ t.ref }}</b><br><small class="mut">{{ lbl(t.source) }}</small></td>
        <td>{{ t.farmer }}<br><small class="mut">{{ t.model }}<br>{{ t.serial }}</small></td>
        <td>{{ lbl(t.category) }}@if (t.priority === 'HIGH') { <br><span class="chip high">High</span> }</td>
        <td><div class="chips"><span [class]="'chip ' + st(t.status)">{{ lbl(t.status) }}</span>
          <span [class]="'chip ' + wt(t.warranty)">{{ lbl(t.warranty) }}</span>
          @if (t.claim === 'CLAIMED') { <span class="chip warn">Claim pending</span> } @if (t.claim === 'ACCEPTED') { <span class="chip ok">Claim accepted</span> } @if (t.claim === 'REJECTED') { <span class="chip high">Claim rejected</span> }
          @if (t.overdue) { <span class="chip crit">Overdue</span> }</div>@if (t.station && role === 'ADMIN') { <small class="mut">{{ t.station }}</small> }</td></tr>
      } @empty { <tr><td colspan="4"><div class="empty">No tickets in this view.</div></td></tr> }</tbody></table></div>
    <div class="scroll">@if (d(); as t) {
      <div class="card pad"><div class="row between"><h2>{{ t.ref }}</h2><span [class]="'chip ' + st(t.status)">{{ lbl(t.status) }}</span></div>
        <p style="margin:10px 0">{{ t.description }}</p>
        <p class="mut">{{ t.farmer }} ({{ t.language }}), {{ t.village }}, {{ t.region }}<br>{{ t.model }}, serial {{ t.serial }}, batch {{ t.batch }}</p>
        @if (t.station) { <p style="margin-top:8px"><small class="mut">Center&nbsp;</small><b>{{ t.station }}</b><span style="margin-left:16px"><small class="mut">Worker&nbsp;</small><b>{{ t.technician ?? 'Not assigned' }}</b></span></p> }
        <div class="box mt"><h3>Warranty check</h3><span [class]="'chip ' + wt(t.warranty_detail.verdict)">{{ lbl(t.warranty_detail.verdict) }}</span><p style="margin-top:6px">{{ t.warranty_detail.reason }}</p>
          @if (t.warranty_detail.end) { <small class="mut">{{ t.warranty_detail.start }} to {{ t.warranty_detail.end }}. Covers {{ t.warranty_detail.covered!.join(', ').toLowerCase() }}.</small> }</div>
        @if (t.rating) { <div class="box mt"><h3>Customer feedback</h3><span class="stars">{{ stars(t.rating) }}</span>&nbsp;{{ t.feedback }}</div> }
      </div>

      @for (x of [t]; track x.id) { <app-case [data]="x" [role]="role" (changed)="done($event)" /> }

      @if (t.device; as dv) {
        @if (dv.needs_site_visit) { <div class="box mt" style="background:var(--warnbg);border-color:#f0d7a4"><b>Site visit recommended</b><p style="margin-top:4px">{{ dv.summary }}</p></div> }
        <div class="card pad mt"><div class="row between"><h2>Device history and IoT signs</h2><span [class]="'chip ' + ht(dv.health.level)">{{ hl(dv.health.level) }}@if (dv.health.score !== null) {, {{ dv.health.score }}/100}</span></div>
          <small class="mut">Simulated demo readings, last 14 days. Signs are evidence for inspection, not a warranty decision.</small>
          <div class="box mt row between wrap"><span><small class="mut">Water pressure now</small><br>{{ dv.pressure.text }}</span>
            <span class="chip" [class.ok]="dv.pressure.state === 'DETECTED'" [class.high]="dv.pressure.state === 'NOT_DETECTED'" [class.warn]="dv.pressure.state === 'LOW'">{{ dv.pressure.bar !== null ? dv.pressure.bar + ' bar' : lbl(dv.pressure.state) }}</span></div>
          @for (g of dv.signs; track g.code) { <div style="padding:10px 0;border-bottom:1px solid var(--line)"><span [class]="'chip ' + (g.severity === 'HIGH' ? 'high' : 'warn')">{{ g.severity === 'HIGH' ? 'High' : 'Medium' }}</span>&nbsp;<b>{{ g.label }}</b><br><small class="mut">{{ g.evidence }}</small></div> }
          @empty { <p class="mut" style="padding:10px 0">No abnormal signs in the last 14 days.</p> }
          @if (dv.daily.length) { <app-readings class="mt" style="display:block" [daily]="dv.daily" /> }
          @if (dv.site_checks.length) { <h3 class="mt">Checks to do on site</h3><ul style="margin:0;padding-left:18px">@for (c of dv.site_checks; track c) { <li style="margin-bottom:4px">{{ c }}</li> }</ul> }
          <h3 class="mt">Previous tickets on this device</h3>
          @for (h of dv.history; track h.ref) { <div style="padding:8px 0;border-bottom:1px solid var(--line)"><b>{{ h.ref }}</b> {{ lbl(h.category) }} <span [class]="'chip ' + st(h.status)">{{ lbl(h.status) }}</span><br><small class="mut">{{ h.created_at | date:'d MMM y' }}@if (h.station) {, {{ h.station }}}@if (h.component) {, {{ lbl(h.component) }} replaced}</small></div> }
          @empty { <p class="mut">No earlier tickets. This is the first complaint on this device.</p> }</div>
        <div class="card pad mt"><h2>Parts and tools to carry</h2><small class="mut">Suspected from the complaint and IoT signs. Not confirmed until the technician finds the fault.</small>
          <div class="mt">@for (p of t.parts; track p.part_id) { <div class="row between" style="padding:9px 0;border-bottom:1px solid var(--line)"><span>{{ p.name }}<br><small class="mut">{{ p.part_no }}. {{ p.reasons.join(', ') }}</small></span>
            @if (p.available !== null) { <span [class]="'chip ' + (p.status === 'OUT' ? 'high' : p.status === 'LOW' ? 'warn' : 'ok')">{{ p.status === 'OUT' ? 'Out of stock' : p.available + ' in stock' }}</span> }
            @else { <span class="chip">{{ p.centers_with_stock }} of {{ p.centers_total }} centers have it</span> }</div> }</div>
          <h3 style="margin-top:14px">Tools</h3><div class="row wrap" style="gap:6px">@for (x of t.tools; track x) { <span class="chip">{{ x }}</span> }</div></div>
      }

      @if (role === 'ADMIN' && t.recommendations) {
        <div class="card pad mt"><h2>{{ t.station ? 'Transfer to another center' : 'Recommended service centers' }}</h2>
          <small class="mut">Ranked on distance, workload, skills, parts in stock and response time. Authorisation for the model is required.</small>
          @if (t.station) { <label for="rs">Reason for transfer</label><input id="rs" [(ngModel)]="reason" placeholder="e.g. Parts not available at current center"> }
          @for (r of t.recommendations; track r.station_id; let i = $index) {
            <div style="padding:12px 0;border-bottom:1px solid var(--line)"><div class="row between"><div><b>{{ r.station }}</b> @if (i === 0) { <span class="chip ok">Best fit</span> }<br><small class="mut">{{ r.city }}, {{ r.distance_km }} km, parts {{ r.parts_available }} in stock</small></div><b style="font-size:20px">{{ r.score }}</b></div>
              <div class="bar" style="margin:7px 0"><i [style.width.%]="r.score"></i></div>
              <small class="mut">Distance {{ r.breakdown['distance'] }}/25, workload {{ r.breakdown['workload'] }}/20, skills {{ r.breakdown['skills'] }}/15, parts {{ r.breakdown['parts'] }}/30, response {{ r.breakdown['response'] }}/10</small>
              <div style="margin-top:8px"><button class="btn sm" [class.pri]="i === 0" (click)="t.station ? transfer(r) : assign(r)" [disabled]="!!t.station && reason.trim().length < 3">{{ t.station ? 'Transfer here' : 'Assign to this center' }}</button></div></div>
          } @empty { <div class="empty">No other authorised center for this model.</div> }</div> }

      @if (role === 'ADMIN' && (t.status === 'RESOLVED' || t.status === 'CLOSED') && !t.rating) {
        <div class="card pad mt"><h2>Customer feedback</h2><small class="mut">The customer app will send this later. Use this to simulate a rating.</small>
          <div class="row mt"><select style="width:150px" [(ngModel)]="fr" aria-label="Rating">@for (n of [5,4,3,2,1]; track n) { <option [ngValue]="n">{{ n }} stars</option> }</select><input [(ngModel)]="fc" placeholder="Comment (optional)" aria-label="Comment"><button class="btn pri" (click)="feedback()">Save</button></div></div> }

      @if (role === 'SERVICE_CENTER' && t.status === 'ASSIGNED' && t.workers) {
        <div class="card pad mt"><h2>Assign a worker</h2>
          @for (w of t.workers; track w.id) { <div class="row between" style="padding:10px 0;border-bottom:1px solid var(--line)"><div><b>{{ w.name }}</b>@if (w.id === t.technician_id) { <span class="chip ok" style="margin-left:6px">Current</span> }<br><small class="mut">{{ w.open }} open jobs, {{ w.skills.toLowerCase().replaceAll('_', ' ').replaceAll(',', ', ') }}</small></div>
            <button class="btn sm" (click)="pick(w.id)" [disabled]="w.id === t.technician_id">Assign</button></div> } </div> }

      @if ((role === 'WORKER' || role === 'SERVICE_CENTER') && t.station && !finished(t.status)) {
        <div class="card pad mt"><h2>Work on this ticket</h2>
          <div class="row wrap">@for (n of next(t.status); track n) { <button class="btn pri" (click)="move(n)">{{ n === 'ACCEPTED' ? 'Accept job' : n === 'IN_PROGRESS' ? (t.status === 'WAITING_FOR_PARTS' ? 'Parts received, resume' : 'Start work') : n === 'WAITING_FOR_PARTS' ? 'Waiting for parts' : 'Mark ' + lbl(n) }}</button> }
            @if (!next(t.status).length && t.status !== 'RESOLVED') { <p class="mut">No action needed right now.</p> }</div>
          @if (t.status === 'IN_PROGRESS') {
            <p class="mut" style="margin-top:12px">If a pump part was faulty, record it here.</p><label for="c">Confirmed faulty component</label><select id="c" [(ngModel)]="comp">@for (c of comps; track c) { <option [value]="c">{{ lbl(c) }}</option> }</select>
            <label for="dg">Diagnosis and repair done</label><textarea id="dg" [(ngModel)]="diag" placeholder="What was wrong and what you did"></textarea>
            <label for="p">Part used from center stock</label><select id="p" [(ngModel)]="partId"><option [ngValue]="0">No part used</option>@for (s of t.stock; track s.part_id) { <option [ngValue]="s.part_id" [disabled]="s.available < 1">{{ s.part }} ({{ s.available }} available)</option> }</select>
            <button class="btn pri mt" (click)="resolve()" [disabled]="diag.trim().length < 3">Mark resolved</button> }
          @if (t.resolution) { <p style="margin-top:10px"><b>Resolution:</b> {{ t.resolution }}</p> }</div> }

      <div class="card pad mt"><h2>Timeline</h2><div class="tl mt">@for (e of t.events; track $index) { <p>{{ e.text }}<br><small class="mut">{{ e.at | date:'d MMM, HH:mm' }}</small></p> }</div></div>
    } @else { <div class="card"><div class="empty">Select a ticket to see details.</div></div> }</div>
  </div>`
})
export class Tickets {
  private api = inject(Api); role = inject(Session).user()!.role;
  lbl = label; st = statusTone; wt = warrantyTone; stars = stars; ht = healthTone; hl = healthLabel; comps = COMPONENTS; cats = CATS;
  views = [{ k: 'all', t: 'All' }, { k: 'open', t: 'Open' }, { k: 'claims', t: 'Claims pending' }, { k: 'overdue', t: 'Overdue' }, { k: 'resolved', t: 'Resolved' }, { k: 'closed', t: 'Closed' }];
  list = signal<T[]>([]); d = signal<D | null>(null); filter = signal('all'); query = signal(''); products = signal<Prod[]>([]); showNew = signal(false);
  shown = computed(() => { const q = this.query().trim().toLowerCase(); return this.list().filter(t => this.match(t, this.filter()) && (!q || `${t.ref} ${t.farmer} ${t.serial} ${t.village}`.toLowerCase().includes(q))); });
  match(t: T, v: string) { return v === 'open' ? !DONE.includes(t.status) : v === 'claims' ? t.claim === 'CLAIMED' : v === 'overdue' ? t.overdue : v === 'resolved' ? t.status === 'RESOLVED' : v === 'closed' ? t.status === 'CLOSED' || t.status === 'CANCELLED' : true; }
  count(v: string) { return this.list().filter(t => this.match(t, v)).length; }
  finished(s: string) { return DONE.includes(s); }
  comp = 'CAPACITOR'; diag = ''; partId = 0; reason = ''; fr = 5; fc = ''; nf = { product_id: 0, category: 'NOT_STARTING', description: '' };
  constructor() { this.load(); if (this.role === 'ADMIN') this.api.get<{ products: Prod[] }>('/lookups').subscribe(l => { this.products.set(l.products); this.nf.product_id = l.products[0]?.id ?? 0; }); }
  next(s: string) { return NEXT[s] ?? []; }
  load(openId?: number) { this.api.get<T[]>('/tickets').subscribe(l0 => { const l = [...l0].sort((x, y) => Number(DONE.includes(x.status)) - Number(DONE.includes(y.status))); this.list.set(l); const id = openId ?? this.d()?.id ?? l[0]?.id; if (id) this.open(id); }); }
  open(id: number) {
    this.api.get<D>('/tickets/' + id).subscribe({ next: t => { this.d.set(t); this.comp = t.suspected[0] ?? 'CAPACITOR'; this.diag = ''; this.partId = 0; this.reason = ''; }, error: e => this.api.fail(e) });
  }
  done(msg: string) { this.api.notify(msg); this.load(this.d()?.id); }
  private err = (e: { error?: { detail?: unknown } }) => this.api.fail(e);
  create() { this.api.post<{ created: boolean; ref: string; ticket_id: number }>('/tickets', this.nf).subscribe({ next: r => { this.api.notify(r.created ? `Ticket ${r.ref} created` : `Added to open ticket ${r.ref}`); this.nf.description = ''; this.showNew.set(false); this.load(r.ticket_id); }, error: this.err }); }
  assign(r: Rec) { this.api.post(`/tickets/${this.d()!.id}/assign`, { station_id: r.station_id }).subscribe({ next: () => this.done('Assigned to ' + r.station), error: this.err }); }
  transfer(r: Rec) { this.api.post(`/tickets/${this.d()!.id}/transfer`, { station_id: r.station_id, reason: this.reason }).subscribe({ next: () => this.done('Transferred to ' + r.station), error: this.err }); }
  pick(id: number) { this.api.post(`/tickets/${this.d()!.id}/worker`, { technician_id: id }).subscribe({ next: () => this.done('Worker assigned'), error: this.err }); }
  move(s: string) { this.api.post(`/tickets/${this.d()!.id}/status`, { status: s }).subscribe({ next: () => this.done('Status updated'), error: this.err }); }
  feedback() { this.api.post(`/tickets/${this.d()!.id}/feedback`, { rating: this.fr, comment: this.fc }).subscribe({ next: () => { this.fc = ''; this.done('Feedback saved'); }, error: this.err }); }
  resolve() {
    const parts = this.partId ? [{ part_id: this.partId, qty: 1 }] : [];
    this.api.post(`/tickets/${this.d()!.id}/resolve`, { diagnosis: this.diag, component: this.comp, parts }).subscribe({ next: () => this.done('Ticket resolved. Stock and product insights updated.'), error: this.err });
  }
}
