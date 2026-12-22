import { Component, inject, signal } from '@angular/core';
import { Api, label, stars } from './api';

interface M { model: string; units: number; tickets: number; avg_rating: number | null; avg_hours: number; repeat_pct: number;
  issues: { category: string; count: number; pct: number }[]; components: { component: string; count: number }[]; insights: string[] }
interface R { outcomes: { name: string; count: number }[]; models: M[]; batches: { batch: string; repairs: number; per_100: number; flag: boolean }[] }

@Component({
  selector: 'app-insights',
  template: `
  <div class="row"><h1>Product insights</h1><span class="tag">Concept view, demonstration data</span></div>
  <p class="mut mb">What goes wrong on each product model. Components count only after a technician confirms the fault.</p>
  @if (r(); as d) {
    <div class="row wrap mb">@for (m of d.models; track m.model) { <button class="pick" [class.on]="sel() === m.model" (click)="sel.set(m.model)">{{ m.model }}</button> }</div>
    @if (cur(); as m) {
    <div class="grid g6" style="grid-template-columns:repeat(4,1fr)">
      <div class="card kpi"><small>Tickets</small><b>{{ m.tickets }}</b><small>{{ m.units }} devices in the fleet</small></div>
      <div class="card kpi"><small>Customer rating</small><b>{{ m.avg_rating ?? '-' }}<small> / 5</small></b><small class="stars">{{ stars(Math.round(m.avg_rating ?? 0)) }}</small></div>
      <div class="card kpi"><small>Avg resolution</small><b>{{ m.avg_hours || '-' }}<small> h</small></b><small>resolved tickets</small></div>
      <div class="card kpi"><small>Repeat complaints</small><b [class.w]="m.repeat_pct >= 30">{{ m.repeat_pct }}%</b><small>same pump again</small></div>
    </div>
    <div class="grid g2 mt">
      <div class="card pad"><h2>Reported issues</h2><div class="mt">@for (i of m.issues; track i.category) { <div class="row" style="margin-bottom:11px"><span style="width:150px">{{ lbl(i.category) }}</span><div class="bar grow"><i [style.width.%]="i.pct"></i></div><b style="width:60px;text-align:right">{{ i.count }} ({{ i.pct }}%)</b></div> }</div></div>
      <div class="card pad"><h2>Confirmed faulty components</h2><div class="mt">@for (c of m.components; track c.component) { <div class="row" style="margin-bottom:11px"><span style="width:110px">{{ lbl(c.component) }}</span><div class="bar grow"><i [style.width.%]="100 * c.count / m.components[0].count"></i></div><b style="width:30px;text-align:right">{{ c.count }}</b></div> }
        @empty { <div class="empty">No verified repairs yet.</div> }</div></div>
    </div>
    <div class="card pad mt"><h2>Common insights</h2><div class="mt">@for (t of m.insights; track t) { <p style="padding:10px 0;border-bottom:1px solid var(--line)">{{ t }}</p> } @empty { <div class="empty">Not enough data.</div> }</div>
      <p class="mut" style="margin-top:12px">Patterns are signals to investigate with engineering, not proof of a design defect.</p></div>
    } @else { <div class="card"><div class="empty">No tickets to analyse yet.</div></div> }
    @if (d.outcomes.length) {
      <div class="card pad mt"><h2>What complaints turned out to be (all models)</h2><small class="mut">A part replaced is a product fault. Fuse, power, water and misuse cases are not counted as product failures.</small>
        <div class="mt">@for (o of d.outcomes; track o.name) { <div class="row" style="margin-bottom:11px"><span style="width:240px">{{ o.name }}</span><div class="bar grow"><i [style.width.%]="100 * o.count / d.outcomes[0].count"></i></div><b style="width:30px;text-align:right">{{ o.count }}</b></div> }</div></div> }
    @if (d.batches.length) {
      <div class="card pad mt"><h2>Feedback loop to manufacturing: failure rate by batch</h2><small class="mut">Verified repairs per 100 units shipped. Shipment counts are demo values.</small>
        <div class="mt">@for (b of d.batches; track b.batch) { <div class="row" style="margin-bottom:11px"><b style="width:70px">{{ b.batch }}</b><div class="bar grow" [class.hot]="b.flag"><i [style.width.%]="100 * b.per_100 / maxB(d)"></i></div><span style="width:100px;text-align:right">{{ b.per_100 }} @if (b.flag) { <span class="chip warn">High</span> }</span></div> }</div></div>
    }
  } @else { <div class="empty">Loading</div> }`
})
export class Insights {
  private api = inject(Api); lbl = label; stars = stars; Math = Math;
  r = signal<R | null>(null); sel = signal('');
  cur() { return this.r()?.models.find(m => m.model === this.sel()); }
  maxB(d: R) { return Math.max(...d.batches.map(b => b.per_100)); }
  constructor() { this.api.get<R>('/insights/products').subscribe(d => { this.r.set(d); this.sel.set(d.models[0]?.model ?? ''); }); }
}
