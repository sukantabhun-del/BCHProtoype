import { DatePipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { Api, Session, healthLabel, healthTone, label, statusTone, warrantyTone } from './api';
import { Case, CaseData } from './case';
import { Icon } from './icon';
import { Day, Readings } from './readings';

interface T { id: number; ref: string; category: string; status: string; priority: string; farmer: string; phone: string; village: string; region: string; model: string; serial: string; description: string; station: string | null; created_at: string }
interface Sg { code: string; severity: string; label: string; evidence: string }
interface PS { code: string; part_id: number; part_no: string; name: string; reasons: string[]; available: number | null; status: string | null }
interface Row { part_id: number; part: string; available: number }
interface D extends T { case: CaseData['case']; options: CaseData['options']; warranty_detail: { verdict: string; reason: string }; suspected: string[]; tools: string[]; stock?: Row[]; parts?: PS[]; events: { text: string; at: string }[];
  device?: { health: { score: number | null; level: string }; signs: Sg[]; needs_site_visit: boolean; site_checks: string[]; summary: string; daily: Day[]; pressure: { text: string; state: string };
    history: { ref: string; category: string; status: string; component: string | null; created_at: string }[] } }
const NEXT: Record<string, string[]> = { ASSIGNED: ['ACCEPTED'], ACCEPTED: ['IN_PROGRESS'], IN_PROGRESS: ['WAITING_FOR_PARTS'], WAITING_FOR_PARTS: ['IN_PROGRESS'] };
const BTN: Record<string, string> = { ACCEPTED: 'Accept job', IN_PROGRESS: 'Start work', WAITING_FOR_PARTS: 'Waiting for parts' };
const COMPONENTS = ['CAPACITOR', 'WINDING', 'IMPELLER', 'SEAL', 'BEARING', 'CONTROLLER', 'CABLE'];
const DONE = ['RESOLVED', 'CLOSED', 'CANCELLED'];

@Component({
  selector: 'app-worker-phone', imports: [Icon, FormsModule, DatePipe, Case, Readings],
  template: `
  <div class="stage">
    <div class="side"><h1>Worker view</h1><p class="mut">How a service worker sees jobs on a phone: what is wrong, what IoT shows, what to check on site and which parts to carry.</p>
      <button class="btn" style="margin-top:14px" (click)="out()">Switch user</button></div>
    <div class="phone"><div class="notch"></div>
      <div class="screen"><div class="body">
        @if (!d()) {
          <div style="margin-bottom:12px"><small class="mut">Hello</small><h2 style="font-size:22px">{{ s.user()?.name }}</h2><small class="mut">{{ s.user()?.subtitle }}</small></div>
          <h3 class="sec" style="margin-top:6px">My jobs ({{ openCount() }} open)</h3>
          @for (t of list(); track t.id) { <div class="tile" style="cursor:pointer" (click)="open(t.id)" tabindex="0" (keydown.enter)="open(t.id)">
            <div class="row between"><b>{{ t.ref }}</b><span [class]="'chip ' + st(t.status)">{{ lbl(t.status) }}</span></div>
            <p>{{ lbl(t.category) }}@if (t.priority === 'HIGH') { <span class="chip high" style="margin-left:6px">High</span> }</p><small class="mut">{{ t.farmer }}, {{ t.village }}<br>{{ t.model }}</small></div>
          } @empty { <p class="mut">No jobs assigned to you yet.</p> }
        } @else {
          @let t = d()!;
          <button class="btn sm" (click)="close()"><app-icon name="back" [size]="16" />Jobs</button>
          <div class="row between" style="margin:12px 0 4px"><h2 style="font-size:20px">{{ t.ref }}</h2><span [class]="'chip ' + st(t.status)">{{ lbl(t.status) }}</span></div>
          <p>{{ t.description }}</p>
          <div class="pcard" style="margin-top:12px"><b>{{ t.farmer }}</b><br><small>{{ t.village }}, {{ t.region }}</small><br><small>{{ t.model }}, {{ t.serial }}</small>
            <div style="margin-top:8px"><a class="btn sm" [href]="'tel:' + t.phone"><app-icon name="phone" [size]="14" />Call farmer</a></div></div>
          @if (t.device; as dv) {
            @if (dv.needs_site_visit) { <div class="tile" style="background:var(--warnbg);border-color:#f0d7a4"><b>Site visit advised</b><p style="font-size:13px;margin-top:4px">{{ dv.summary }}</p></div> }
            <h3 class="sec">What IoT shows</h3>
            <div class="row" style="margin-bottom:6px"><span [class]="'chip ' + ht(dv.health.level)">{{ hl(dv.health.level) }}</span>@if (dv.health.score !== null) { <small class="mut">{{ dv.health.score }} / 100, demo readings</small> }</div>
            <div class="tile"><small class="mut">Water pressure now</small><p>{{ dv.pressure.text }}</p></div>
            @for (g of dv.signs; track g.code) { <div class="tile"><span [class]="'chip ' + (g.severity === 'HIGH' ? 'high' : 'warn')">{{ g.severity === 'HIGH' ? 'High' : 'Medium' }}</span>&nbsp;<b>{{ g.label }}</b><br><small class="mut">{{ g.evidence }}</small></div> }
            @empty { <p class="mut">No abnormal signs in the last 14 days.</p> }
            @if (dv.daily.length) { <div class="tile"><app-readings [daily]="dv.daily" [narrow]="true" /></div> }
            @if (dv.site_checks.length) { <h3 class="sec">Check on site</h3>
              @for (c of dv.site_checks; track c; let i = $index) { <label class="chk"><input type="checkbox" [checked]="checked().includes(i)" (change)="tick(i)"> <span>{{ c }}</span></label> } }
          }
          <h3 class="sec">Parts and tools to carry</h3><p class="mut" style="font-size:12px;margin-bottom:6px">Suspected only. Confirm the fault on site before replacing.</p>
          @for (p of t.parts; track p.part_id) { <div class="tile" style="margin-top:6px"><div class="row between"><b>{{ p.name }}</b>
            <span [class]="'chip ' + (p.status === 'OUT' ? 'high' : p.status === 'LOW' ? 'warn' : 'ok')">{{ p.status === 'OUT' ? 'Out of stock' : (p.available ?? 0) + ' in stock' }}</span></div><small class="mut">{{ p.part_no }}. {{ p.reasons.join(', ') }}</small></div> }
          <div class="row wrap" style="gap:6px;margin-top:10px">@for (x of t.tools; track x) { <span class="chip">{{ x }}</span> }</div>
          @if (t.device && t.device.history.length) { <h3 class="sec">Earlier tickets on this pump</h3>
            @for (h of t.device.history.slice(0, 3); track h.ref) { <p style="padding:6px 0;border-bottom:1px solid var(--line)"><b>{{ h.ref }}</b> {{ lbl(h.category) }}<br><small class="mut">{{ lbl(h.status) }}@if (h.component) {, {{ lbl(h.component) }} replaced}</small></p> } }
          <h3 class="sec">Warranty</h3><span [class]="'chip ' + wt(t.warranty_detail.verdict)">{{ lbl(t.warranty_detail.verdict) }}</span><p style="font-size:13px;margin-top:6px">{{ t.warranty_detail.reason }}</p>
          <h3 class="sec">Your actions</h3>
          <div class="row wrap" style="gap:8px">@for (n of next(t.status); track n) { <button class="btn pri" (click)="move(n)">{{ btn(n, t.status) }}</button> }
            @if (!next(t.status).length && t.status !== 'IN_PROGRESS') { <p class="mut">No action needed right now.</p> }</div>
          @if (t.status === 'IN_PROGRESS') {
            <p class="mut" style="margin-top:12px">If a pump part was faulty, record it here.</p><label for="c">Confirmed faulty component</label><select id="c" [(ngModel)]="comp">@for (c of comps; track c) { <option [value]="c">{{ lbl(c) }}</option> }</select>
            <label for="dg">What was wrong and what you did</label><textarea id="dg" [(ngModel)]="diag"></textarea>
            <label for="p">Part used from center stock</label><select id="p" [(ngModel)]="partId"><option [ngValue]="0">No part used</option>@for (x of t.stock; track x.part_id) { <option [ngValue]="x.part_id" [disabled]="x.available < 1">{{ x.part }} ({{ x.available }})</option> }</select>
            <button class="btn pri" style="margin-top:12px;width:100%;justify-content:center" (click)="resolve()" [disabled]="diag.trim().length < 3">Mark resolved</button> }
          <h3 class="sec">Visit and outcome</h3>
          @for (x of [t]; track x.id) { <app-case [data]="x" role="WORKER" [phone]="true" (changed)="changed($event)" /> }
          <h3 class="sec">Timeline</h3>@for (e of t.events; track $index) { <p style="padding:4px 0;font-size:13px">{{ e.text }}<br><small class="mut">{{ e.at | date:'d MMM, HH:mm' }}</small></p> }
        }
      </div>
      @if (msg(); as m) { <div class="sheet" style="bottom:24px">{{ m }}</div> }</div>
    </div>
  </div>`,
  styles: [`.chk{display:flex;gap:10px;align-items:flex-start;margin:8px 0;font-size:13px;color:var(--ink);font-weight:400}.chk input{width:18px;height:18px;margin-top:1px;flex:none}`]
})
export class WorkerPhone {
  private api = inject(Api); private router = inject(Router); s = inject(Session);
  list = signal<T[]>([]); d = signal<D | null>(null); checked = signal<number[]>([]); msg = signal('');
  lbl = label; st = statusTone; wt = warrantyTone; ht = healthTone; hl = healthLabel; comps = COMPONENTS; comp = 'CAPACITOR'; diag = ''; partId = 0;
  constructor() { this.load(); }
  load() { this.api.get<T[]>('/tickets').subscribe({ next: l => this.list.set([...l].sort((a, b) => Number(DONE.includes(a.status)) - Number(DONE.includes(b.status)))), error: e => this.api.fail(e) }); }
  openCount() { return this.list().filter(t => !DONE.includes(t.status)).length; }
  open(id: number) { this.api.get<D>('/tickets/' + id).subscribe({ next: t => { this.d.set(t); this.checked.set([]); this.comp = t.suspected[0] ?? 'CAPACITOR'; this.diag = ''; this.partId = 0; }, error: e => this.api.fail(e) }); }
  close() { this.d.set(null); this.load(); }
  next(s: string) { return NEXT[s] ?? []; } btn(n: string, from: string) { return n === 'IN_PROGRESS' && from === 'WAITING_FOR_PARTS' ? 'Parts received, resume' : BTN[n] ?? n; }
  tick(i: number) { this.checked.update(c => c.includes(i) ? c.filter(x => x !== i) : [...c, i]); }
  changed(m: string) { this.flash(m); this.open(this.d()!.id); }
  private flash(m: string) { this.msg.set(m); setTimeout(() => this.msg.set(''), 3000); }
  move(s: string) { this.api.post(`/tickets/${this.d()!.id}/status`, { status: s }).subscribe({ next: () => { this.flash('Status updated'); this.open(this.d()!.id); }, error: e => this.api.fail(e) }); }
  resolve() {
    const parts = this.partId ? [{ part_id: this.partId, qty: 1 }] : [];
    this.api.post(`/tickets/${this.d()!.id}/resolve`, { diagnosis: this.diag, component: this.comp, parts }).subscribe({ next: () => { this.flash('Resolved. Stock updated.'); this.open(this.d()!.id); }, error: e => this.api.fail(e) });
  }
  out() { this.s.clear(); this.router.navigateByUrl('/login'); }
}
