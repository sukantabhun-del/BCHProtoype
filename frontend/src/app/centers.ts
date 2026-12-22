import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api } from './api';

interface St { id: number; name: string; city: string; models: string[]; workers: number; open: number; resolved: number; rating: number | null; response_hours: number; stock_alerts: number }
const CITIES = [{ city: 'Ludhiana', lat: 30.9, lon: 75.85 }, { city: 'Karnal', lat: 29.69, lon: 76.99 }, { city: 'Hisar', lat: 29.15, lon: 75.72 }, { city: 'Rajkot', lat: 22.3, lon: 70.8 },
  { city: 'Nashik', lat: 20.0, lon: 73.79 }, { city: 'Amritsar', lat: 31.63, lon: 74.87 }, { city: 'Morbi', lat: 22.82, lon: 70.84 }, { city: 'Dhule', lat: 20.9, lon: 74.77 }];

@Component({
  selector: 'app-centers', imports: [FormsModule],
  template: `
  <h1>Service centers</h1><p class="mut mb">Register centers and choose which product models each one is authorised to service.</p>
  <div class="grid g32">
    <div class="card"><table><thead><tr><th>Center</th><th>Authorised models</th><th>Workers</th><th>Open</th><th>Rating</th></tr></thead><tbody>
      @for (s of list(); track s.id) { <tr><td><b>{{ s.name }}</b><br><small class="mut">{{ s.city }}, responds in {{ s.response_hours }} h</small></td>
        <td>@for (m of models(); track m) { <button class="pick" style="margin:0 4px 4px 0;font-size:12px" [class.on]="s.models.includes(m)" (click)="toggle(s, m)">{{ m }}</button> }</td>
        <td>{{ s.workers }}</td><td>{{ s.open }}</td><td>{{ s.rating ?? '-' }}</td></tr> }</tbody></table></div>
    <div class="card pad"><h2>Register a service center</h2>
      <label for="n">Name</label><input id="n" [(ngModel)]="name" placeholder="e.g. Hisar Pump Point">
      <label for="c">City</label><select id="c" [(ngModel)]="city">@for (c of cities; track c.city) { <option [value]="c.city">{{ c.city }}</option> }</select>
      <label for="r">Promised response time (hours)</label><input id="r" type="number" min="1" max="168" [(ngModel)]="hours">
      <label>Authorised models</label><div class="row wrap" style="gap:6px">@for (m of models(); track m) { <button class="pick" [class.on]="chosen().includes(m)" (click)="pickModel(m)">{{ m }}</button> }</div>
      <p class="mut" style="margin-top:12px;font-size:13px">A manager login is created for the center. Its stock lines start at zero.</p>
      <button class="btn pri mt" (click)="add()" [disabled]="name.trim().length < 3 || !chosen().length">Register center</button></div>
  </div>`
})
export class Centers {
  private api = inject(Api); cities = CITIES;
  list = signal<St[]>([]); models = signal<string[]>([]); chosen = signal<string[]>([]); name = ''; city = 'Ludhiana'; hours = 24;
  constructor() { this.load(); this.api.get<{ models: string[] }>('/lookups').subscribe(l => this.models.set(l.models)); }
  load() { this.api.get<St[]>('/stations').subscribe(s => this.list.set(s)); }
  pickModel(m: string) { this.chosen.update(c => c.includes(m) ? c.filter(x => x !== m) : [...c, m]); }
  toggle(s: St, m: string) {
    const next = s.models.includes(m) ? s.models.filter(x => x !== m) : [...s.models, m];
    this.api.put(`/stations/${s.id}/models`, { models: next }).subscribe({ next: () => { this.api.notify(`Updated models for ${s.name}`); this.load(); }, error: e => this.api.fail(e) });
  }
  add() {
    const c = this.cities.find(x => x.city === this.city)!;
    this.api.post('/stations', { name: this.name, city: c.city, lat: c.lat, lon: c.lon, models: this.chosen(), response_hours: this.hours }).subscribe({
      next: () => { this.api.notify(`${this.name} registered`); this.name = ''; this.chosen.set([]); this.load(); }, error: e => this.api.fail(e) });
  }
}
