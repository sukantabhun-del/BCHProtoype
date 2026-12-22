import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, label } from './api';

interface W { id: number; name: string; skills: string[]; open: number; done: number }
const CATS = ['NOT_STARTING', 'STOPS_REPEATEDLY', 'NO_WATER', 'LOW_FLOW', 'NOISE', 'HEATING', 'ELECTRICAL'];

@Component({
  selector: 'app-workers', imports: [FormsModule],
  template: `
  <h1>Workers</h1><p class="mut mb">Technicians in your service center. Assign them to tickets from the Tickets page.</p>
  <div class="grid g32">
    <div class="card"><table><thead><tr><th>Worker</th><th>Skills</th><th>Open jobs</th><th>Completed</th></tr></thead><tbody>
      @for (w of list(); track w.id) { <tr><td><b>{{ w.name }}</b></td><td>@for (s of w.skills; track s) { <span class="chip" style="margin:0 4px 4px 0">{{ lbl(s) }}</span> }</td><td>{{ w.open }}</td><td>{{ w.done }}</td></tr> }
      @empty { <tr><td colspan="4"><div class="empty">No workers yet. Add the first one.</div></td></tr> }</tbody></table></div>
    <div class="card pad"><h2>Add a worker</h2>
      <label for="n">Name</label><input id="n" [(ngModel)]="name" placeholder="Full name">
      <label>Skills (complaint types they can handle)</label><div class="row wrap" style="gap:6px">@for (c of cats; track c) { <button class="pick" [class.on]="skills().includes(c)" (click)="toggle(c)">{{ lbl(c) }}</button> }</div>
      <button class="btn pri mt" (click)="add()" [disabled]="name.trim().length < 3 || !skills().length">Add worker</button></div>
  </div>`
})
export class Workers {
  private api = inject(Api); lbl = label; cats = CATS; list = signal<W[]>([]); skills = signal<string[]>([]); name = '';
  constructor() { this.load(); }
  load() { this.api.get<W[]>('/workers').subscribe(w => this.list.set(w)); }
  toggle(c: string) { this.skills.update(s => s.includes(c) ? s.filter(x => x !== c) : [...s, c]); }
  add() { this.api.post('/workers', { name: this.name, skills: this.skills() }).subscribe({ next: () => { this.api.notify(`${this.name} added`); this.name = ''; this.skills.set([]); this.load(); }, error: e => this.api.fail(e) }); }
}
