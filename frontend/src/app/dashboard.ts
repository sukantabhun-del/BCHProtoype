import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, Session, label, stars } from './api';
import { Icon } from './icon';

interface Ov { tickets: number; open: number; waiting: number; by_status: Record<string, number>; by_source: Record<string, number>; avg_resolution_hours: number; rating: number | null; rated: number; stock_alerts: number; stock_outs: number; devices: number; centers: number; workers: number }
interface St { id: number; name: string; city: string; workers: number; open: number; resolved: number; rating: number | null; response_hours: number; stock_alerts: number }
interface Wk { id: number; name: string; skills: string[]; open: number; done: number }

@Component({
  selector: 'app-dashboard', imports: [RouterLink, Icon],
  template: `
  <h1>{{ admin ? 'Dashboard' : 'Service center dashboard' }}</h1>
  <p class="mut mb">{{ admin ? 'All service centers, tickets and parts at a glance.' : 'Tickets assigned to your center, your workers and your stock.' }}</p>
  @if (o(); as v) {
  <div class="grid g6">
    <div class="card kpi"><small>Open tickets</small><b>{{ v.open }}</b><small>{{ v.tickets }} in total</small></div>
    <div class="card kpi"><small>{{ admin ? 'Awaiting assignment' : 'Awaiting a worker' }}</small><b [class.w]="v.waiting > 0">{{ v.waiting }}</b><small>{{ admin ? 'new tickets' : 'assigned, no worker yet' }}</small></div>
    <div class="card kpi"><small>Avg resolution</small><b>{{ v.avg_resolution_hours || '-' }}<small> h</small></b><small>resolved tickets</small></div>
    <div class="card kpi"><small>Customer rating</small><b>{{ v.rating ?? '-' }}<small> / 5</small></b><small>{{ v.rated }} ratings</small></div>
    <div class="card kpi"><small>Parts alerts</small><b [class.r]="v.stock_alerts > 0">{{ v.stock_alerts }}</b><small>{{ v.stock_outs }} out of stock</small></div>
    <div class="card kpi"><small>{{ admin ? 'Registered devices' : 'Workers' }}</small><b>{{ admin ? v.devices : v.workers }}</b><small>{{ admin ? v.centers + ' service centers' : 'in your center' }}</small></div>
  </div>
  @if (admin) {
    <div class="card pad mt"><div class="row between wrap"><div><h2>IoT health scan</h2><small class="mut">Checks every device's recent readings and opens a ticket when a serious sign is found and no ticket is open. Demo readings.</small></div>
      <button class="btn pri" (click)="scan()" [disabled]="scanning()"><app-icon name="scan" [size]="16" />{{ scanning() ? 'Scanning' : 'Run scan now' }}</button></div>
      @if (found(); as f) { <div class="mt">@for (x of f; track x.ref) { <p style="padding:8px 0;border-bottom:1px solid var(--line)"><b>{{ x.ref }}</b> opened for {{ x.farmer }} ({{ x.serial }}): {{ x.reason }}</p> }
        @empty { <p class="mut">No new tickets. Every device with a serious sign already has an open ticket.</p> }</div> }</div>
  }
  <div class="grid g2 mt">
    <div class="card pad"><h2>Tickets by status</h2><div class="mt">
      @for (s of keys(v.by_status); track s) { <div class="row" style="margin-bottom:11px"><span style="width:150px">{{ lbl(s) }}</span><div class="bar grow"><i [style.width.%]="100 * v.by_status[s] / v.tickets"></i></div><b style="width:28px;text-align:right">{{ v.by_status[s] }}</b></div> }
      @empty { <div class="empty">No tickets yet.</div> }</div></div>
    <div class="card pad"><h2>Where complaints come from</h2><div class="mt">
      @for (s of keys(v.by_source); track s) { <div class="row" style="margin-bottom:11px"><span style="width:150px">{{ lbl(s) }}</span><div class="bar grow"><i [style.width.%]="100 * v.by_source[s] / v.tickets"></i></div><b style="width:28px;text-align:right">{{ v.by_source[s] }}</b></div> }
      @empty { <div class="empty">No channels yet.</div> }</div></div>
  </div>
  <div class="card mt">
    @if (admin) {
      <div class="head"><div><h2>Service centers</h2><small>Workload and customer rating</small></div><a class="btn sm" routerLink="/centers">Manage</a></div>
      <table><thead><tr><th>Center</th><th>Workers</th><th>Open</th><th>Resolved</th><th>Rating</th><th>Response</th><th>Parts</th></tr></thead><tbody>
        @for (s of st(); track s.id) { <tr><td><b>{{ s.name }}</b><br><small class="mut">{{ s.city }}</small></td><td>{{ s.workers }}</td><td>{{ s.open }}</td><td>{{ s.resolved }}</td>
          <td>@if (s.rating) { <span class="stars">{{ stars(Math.round(s.rating)) }}</span> {{ s.rating }} } @else { <span class="mut">No ratings</span> }</td><td>{{ s.response_hours }} h</td>
          <td><span class="chip" [class.warn]="s.stock_alerts > 0" [class.ok]="s.stock_alerts === 0">{{ s.stock_alerts ? s.stock_alerts + (s.stock_alerts === 1 ? ' alert' : ' alerts') : 'OK' }}</span></td></tr> }</tbody></table>
    } @else {
      <div class="head"><div><h2>Your workers</h2><small>Open jobs per worker</small></div><a class="btn sm" routerLink="/workers">Manage</a></div>
      <table><thead><tr><th>Worker</th><th>Skills</th><th>Open jobs</th><th>Completed</th></tr></thead><tbody>
        @for (w of wk(); track w.id) { <tr><td><b>{{ w.name }}</b></td><td><small class="mut">{{ w.skills.join(', ').toLowerCase().replaceAll('_', ' ') }}</small></td><td>{{ w.open }}</td><td>{{ w.done }}</td></tr> }</tbody></table>
    }
  </div>
  } @else { <div class="empty">Loading</div> }`
})
export class Dashboard {
  private api = inject(Api); admin = inject(Session).user()?.role === 'ADMIN';
  scanning = signal(false); found = signal<{ ref: string; serial: string; farmer: string; reason: string }[] | null>(null);
  scan() { this.scanning.set(true); this.api.post<{ created: { ref: string; serial: string; farmer: string; reason: string }[] }>('/iot/scan', {}).subscribe({ next: r => { this.scanning.set(false); this.found.set(r.created); this.api.get<Ov>('/overview').subscribe(v => this.o.set(v)); this.api.notify(r.created.length ? `${r.created.length} ticket(s) opened from IoT signs` : 'No new tickets needed'); }, error: e => { this.scanning.set(false); this.api.fail(e); } }); }
  o = signal<Ov | null>(null); st = signal<St[]>([]); wk = signal<Wk[]>([]); lbl = label; keys = Object.keys; stars = stars; Math = Math;
  constructor() {
    this.api.get<Ov>('/overview').subscribe(v => this.o.set(v));
    if (this.admin) this.api.get<St[]>('/stations').subscribe(v => this.st.set(v)); else this.api.get<Wk[]>('/workers').subscribe(v => this.wk.set(v));
  }
}
