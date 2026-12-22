import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, healthLabel, healthTone, label, warrantyTone } from './api';

interface Dev { id: number; serial: string; model: string; batch: string; farmer: string; phone: string; village: string; region: string; warranty: string; health: string }
interface Mdl { name: string; months: number; covered: string[]; units: number; parts: { part_no: string; name: string; code: string; supplier: string; lead_days: number }[] }
interface Look { models: string[]; locations: { region: string; village: string }[]; components: string[] }
interface PartRow { code: string; part_no: string; name: string; supplier: string; lead_days: number }
const blank = (): PartRow => ({ code: 'CAPACITOR', part_no: '', name: '', supplier: '', lead_days: 7 });

@Component({
  selector: 'app-devices', imports: [FormsModule],
  template: `
  <div class="row between wrap"><div><h1>Devices and models</h1><p class="mut">Register product models with their spare parts, then register the devices installed with farmers.</p></div>
    <div class="row"><button class="pick" [class.on]="tab() === 'dev'" (click)="tab.set('dev')">Devices</button><button class="pick" [class.on]="tab() === 'mod'" (click)="tab.set('mod')">Models and spare parts</button></div></div>
  @if (tab() === 'dev') {
  <div class="grid g32 mt">
    <div class="card"><table><thead><tr><th>Serial</th><th>Model</th><th>Farmer</th><th>Location</th><th>Warranty</th><th>IoT health</th></tr></thead><tbody>
      @for (d of devs(); track d.id) { <tr><td><b>{{ d.serial }}</b><br><small class="mut">Batch {{ d.batch }}</small></td><td>{{ d.model }}</td><td>{{ d.farmer }}<br><small class="mut">{{ d.phone }}</small></td><td>{{ d.village }}, {{ d.region }}</td>
        <td><span [class]="'chip ' + (d.warranty === 'EXPIRED' ? 'high' : 'ok')">{{ d.warranty === 'EXPIRED' ? 'Expired' : 'Active' }}</span></td><td><span [class]="'chip ' + ht(d.health)">{{ hl(d.health) }}</span></td></tr> }</tbody></table></div>
    <div class="card pad"><h2>Register a device</h2>
      <label for="s">Serial number</label><input id="s" [(ngModel)]="f.serial" placeholder="BCH-2500">
      <div class="grid g2" style="gap:10px"><div><label for="m">Model</label><select id="m" [(ngModel)]="f.model">@for (m of look().models; track m) { <option [value]="m">{{ m }}</option> }</select></div>
        <div><label for="b">Batch</label><input id="b" [(ngModel)]="f.batch" placeholder="B2601"></div></div>
      <label for="fn">Farmer name</label><input id="fn" [(ngModel)]="f.farmer_name">
      <div class="grid g2" style="gap:10px"><div><label for="ph">Phone</label><input id="ph" [(ngModel)]="f.phone" placeholder="+919800000000"></div>
        <div><label for="lg">Language</label><select id="lg" [(ngModel)]="f.language">@for (l of langs; track l) { <option>{{ l }}</option> }</select></div></div>
      <div class="grid g2" style="gap:10px"><div><label for="lc">Installed at</label><select id="lc" [(ngModel)]="f.village">@for (l of look().locations; track l.village) { <option [value]="l.village">{{ l.village }}, {{ l.region }}</option> }</select></div>
        <div><label for="w">Warranty starts</label><input id="w" type="date" [(ngModel)]="f.warranty_start"></div></div>
      <button class="btn pri mt" (click)="addDevice()">Register device</button></div>
  </div>
  } @else {
  <div class="grid g32 mt">
    <div>@for (m of mods(); track m.name) { <div class="card mb"><div class="head"><div><h2>{{ m.name }}</h2><small>{{ m.units }} devices. Warranty {{ m.months }} months, covers {{ m.covered.join(', ').toLowerCase() }}</small></div></div>
      <table><thead><tr><th>Part no.</th><th>Spare part</th><th>Component</th><th>Supplier</th><th>Lead time</th></tr></thead><tbody>
        @for (p of m.parts; track p.part_no) { <tr><td class="code">{{ p.part_no }}</td><td>{{ p.name }}</td><td>{{ lbl(p.code) }}</td><td>{{ p.supplier }}</td><td>{{ p.lead_days }} days</td></tr> }
        @empty { <tr><td colspan="5"><div class="empty">No spare parts registered for this model.</div></td></tr> }</tbody></table></div> }</div>
    <div class="card pad"><h2>Register a model</h2>
      <label for="mn">Model name</label><input id="mn" [(ngModel)]="m.name" placeholder="FlowPro 10HP Monoblock">
      <label for="mw">Warranty (months)</label><input id="mw" type="number" min="1" [(ngModel)]="m.months">
      <label>Covered components</label><div class="row wrap" style="gap:6px">@for (c of look().components; track c) { <button class="pick" [class.on]="m.covered.includes(c)" (click)="cov(c)">{{ lbl(c) }}</button> }</div>
      <label>Spare parts for this model</label>
      @for (p of m.parts; track $index) { <div class="box" style="margin-bottom:8px"><div class="grid g2" style="gap:8px">
        <input [(ngModel)]="p.part_no" placeholder="Part no." aria-label="Part number"><select [(ngModel)]="p.code" aria-label="Component">@for (c of look().components; track c) { <option [value]="c">{{ lbl(c) }}</option> }</select>
        <input [(ngModel)]="p.name" placeholder="Part name" aria-label="Part name"><input [(ngModel)]="p.supplier" placeholder="Supplier" aria-label="Supplier"></div>
        <div class="row between" style="margin-top:8px"><span class="row"><small class="mut">Lead days</small><input type="number" min="1" style="width:80px" [(ngModel)]="p.lead_days" aria-label="Lead days"></span><button class="btn sm" (click)="rm($index)">Remove</button></div></div> }
      <button class="btn sm" (click)="m.parts.push(blank())">Add spare part</button>
      <div><button class="btn pri mt" (click)="addModel()">Register model</button></div></div>
  </div> }`
})
export class Devices {
  private api = inject(Api); lbl = label; wt = warrantyTone; ht = healthTone; hl = healthLabel; blank = blank; langs = ['Hindi', 'Punjabi', 'Haryanvi', 'Marathi', 'Gujarati', 'Bengali', 'Odia', 'Assamese', 'Telugu', 'Tamil', 'Kannada', 'Malayalam', 'English'];
  tab = signal<'dev' | 'mod'>('dev'); devs = signal<Dev[]>([]); mods = signal<Mdl[]>([]); look = signal<Look>({ models: [], locations: [], components: [] });
  f = { serial: '', model: '', batch: '', farmer_name: '', phone: '', language: 'Hindi', village: '', warranty_start: new Date().toISOString().slice(0, 10) };
  m: { name: string; months: number; covered: string[]; parts: PartRow[] } = { name: '', months: 24, covered: ['WINDING'], parts: [blank()] };
  constructor() {
    this.api.get<Look>('/lookups').subscribe(l => { this.look.set(l); this.f.model = l.models[0] ?? ''; this.f.village = l.locations[0]?.village ?? ''; });
    this.load();
  }
  load() { this.api.get<Dev[]>('/devices').subscribe(d => this.devs.set(d)); this.api.get<Mdl[]>('/models').subscribe(m => this.mods.set(m)); }
  cov(c: string) { this.m.covered = this.m.covered.includes(c) ? this.m.covered.filter(x => x !== c) : [...this.m.covered, c]; }
  rm(i: number) { this.m.parts.splice(i, 1); }
  addDevice() {
    this.api.post('/devices', this.f).subscribe({ next: () => { this.api.notify(`Device ${this.f.serial} registered`); this.f.serial = ''; this.f.farmer_name = ''; this.f.phone = ''; this.load(); }, error: e => this.api.fail(e) });
  }
  addModel() {
    this.api.post('/models', { name: this.m.name, warranty_months: this.m.months, covered: this.m.covered, parts: this.m.parts.filter(p => p.part_no) }).subscribe({
      next: () => { this.api.notify(`${this.m.name} registered. Authorise it for a service center to receive tickets.`); this.m = { name: '', months: 24, covered: ['WINDING'], parts: [blank()] };
        this.api.get<Look>('/lookups').subscribe(l => this.look.set(l)); this.load(); }, error: e => this.api.fail(e) });
  }
}
