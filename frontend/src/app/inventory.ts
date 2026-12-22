import { Component, inject, signal, computed } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DatePipe } from '@angular/common';
import { Api, Session } from './api';

interface Row { id: number; station_id: number; station: string; part_id: number; part_no: string; part: string; supplier: string; lead_days: number; available: number; consumed: number; reorder_level: number; status: string }
interface Txn { kind: string; qty: number; station: string; part: string; ticket_id: number | null; at: string }
const ORD = (s: string) => s === 'OUT' ? 0 : s === 'LOW' ? 1 : 2;

@Component({
  selector: 'app-inventory', imports: [FormsModule, DatePipe],
  template: `
  <div class="row between wrap"><div><h1>Spare parts</h1><p class="mut">{{ admin ? 'Station-wise stock, consumption from resolved tickets and reorder alerts.' : 'Your stock, what was consumed and what needs reordering.' }}</p></div>
    @if (admin) { <select style="width:220px" [ngModel]="station()" (ngModelChange)="station.set($event)"><option [ngValue]="0">All service centers</option>@for (s of stations(); track s.id) { <option [ngValue]="s.id">{{ s.name }}</option> }</select> }</div>
  @if (alerts().length) { <div class="box mt" style="background:var(--warnbg);border-color:#f0d7a4"><b>{{ alerts().length }} reorder alerts.</b> {{ alertText() }}</div> }
  <div class="grid g32 mt">
    <div class="card"><table><thead><tr>@if (admin) { <th>Center</th> }<th>Part</th><th>Available</th><th>Used</th><th>Status</th><th></th></tr></thead><tbody>
      @for (r of shown(); track r.id) { <tr>
        @if (admin) { <td>{{ r.station }}</td> }
        <td>{{ r.part }}<br><small class="mut">{{ r.part_no }}, {{ r.supplier }}, {{ r.lead_days }} day lead</small></td>
        <td style="min-width:120px"><b>{{ r.available }}</b>&nbsp;<small class="mut">reorder at {{ r.reorder_level }}</small><div class="bar" [class.hot]="r.status !== 'OK'" style="margin-top:5px"><i [style.width.%]="Math.min(100, 100 * r.available / 12)"></i></div></td>
        <td>{{ r.consumed }}</td>
        <td><span class="chip" [class.warn]="r.status === 'LOW'" [class.high]="r.status === 'OUT'" [class.ok]="r.status === 'OK'">{{ r.status === 'OK' ? 'In stock' : r.status === 'LOW' ? 'Low' : 'Out' }}</span></td>
        <td><button class="btn sm" (click)="restock(r)">Restock +5</button></td></tr>
      } @empty { <tr><td colspan="6"><div class="empty">No stock lines yet.</div></td></tr> }</tbody></table></div>
    <div class="card pad"><h2>Recent movements</h2><div class="mt">
      @for (t of txns(); track $index) { <div style="padding:9px 0;border-bottom:1px solid var(--line)"><span class="chip" [class.low]="t.kind === 'CONSUME'" [class.ok]="t.kind !== 'CONSUME'">{{ t.kind === 'CONSUME' ? 'Used' : 'Restock' }}</span>&nbsp;<b>{{ t.qty }}</b>&nbsp;{{ t.part }}
        <br><small class="mut">{{ t.station }}@if (t.ticket_id) { , ticket #{{ t.ticket_id }} }, {{ t.at | date:'d MMM, HH:mm' }}</small></div>
      } @empty { <div class="empty">Movements appear when parts are used on a ticket or restocked.</div> }</div></div>
  </div>`
})
export class Inventory {
  private api = inject(Api); admin = inject(Session).user()?.role === 'ADMIN'; Math = Math;
  rows = signal<Row[]>([]); txns = signal<Txn[]>([]); station = signal(0);
  stations = computed(() => { const m = new Map<number, string>(); this.rows().forEach(r => m.set(r.station_id, r.station)); return [...m].map(([id, name]) => ({ id, name })); });
  shown = computed(() => this.rows().filter(r => !this.station() || r.station_id === this.station()).sort((a, b) => ORD(a.status) - ORD(b.status)));
  alerts = computed(() => this.shown().filter(r => r.status !== 'OK'));
  alertText = computed(() => this.alerts().slice(0, 3).map(r => `${r.part}${this.admin ? ' at ' + r.station : ''}`).join('; '));
  constructor() { this.load(); }
  load() { this.api.get<Row[]>('/inventory').subscribe(r => this.rows.set(r)); this.api.get<Txn[]>('/inventory/transactions').subscribe(t => this.txns.set(t)); }
  restock(r: Row) { this.api.post('/inventory/restock', { station_id: r.station_id, part_id: r.part_id, qty: 5 }).subscribe({ next: () => { this.api.notify(`Added 5 x ${r.part} at ${r.station}`); this.load(); }, error: e => this.api.fail(e) }); }
}
