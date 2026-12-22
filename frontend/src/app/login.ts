import { Component, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Api, HOME, ROLE_LABEL, Role, Session, User } from './api';

@Component({
  selector: 'app-login',
  template: `
  <div class="wrap2">
    <div class="top"><span class="mark">BCH</span><div><h1>BCH service and warranty portal</h1><p class="mut">Demo sign in. Pick an account to see the app as that role. There are no passwords in this prototype.</p></div></div>
    @for (g of groups; track g.role) {
      <div class="card pad mt"><div class="row between"><div><h2>{{ g.title }}</h2><small class="mut">{{ g.note }}</small></div></div>
        <div class="acc">@for (u of byRole(g.role); track u.id) {
          <button class="btn" (click)="go(u)"><span class="av">{{ u.name[0] }}</span><span><b>{{ u.name }}</b><small>{{ u.subtitle }}</small></span></button>
        } @empty { <p class="mut">Loading accounts. If this stays empty, check that the backend is running on port 8000.</p> }</div></div>
    }
  </div>`,
  styles: [`.wrap2{max-width:900px;margin:40px auto;padding:0 20px}.top{display:flex;gap:16px;align-items:center}
  .mark{background:var(--brand);color:#fff;font-weight:700;font-size:13px;border-radius:6px;padding:14px 10px}
  .acc{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px;margin-top:14px}
  .acc .btn{justify-content:flex-start;text-align:left;padding:10px 12px}.acc small{display:block;color:var(--mut);font-weight:400}
  .av{width:32px;height:32px;border-radius:50%;background:var(--soft);display:grid;place-items:center;font-weight:600}`]
})
export class Login {
  private api = inject(Api); private s = inject(Session); private router = inject(Router);
  users = signal<User[]>([]);
  groups: { role: Role; title: string; note: string }[] = [
    { role: 'FARMER', title: ROLE_LABEL.FARMER, note: 'Phone view. Can only report problems and see own tickets.' },
    { role: 'ADMIN', title: ROLE_LABEL.ADMIN, note: 'Creates and transfers tickets, registers centers, devices and parts.' },
    { role: 'SERVICE_CENTER', title: ROLE_LABEL.SERVICE_CENTER, note: 'Sees tickets assigned to its center and assigns its workers.' },
    { role: 'WORKER', title: ROLE_LABEL.WORKER, note: 'Sees own jobs and what to bring for each fix.' }];
  constructor() {
    const u = this.s.user(); if (u) this.router.navigateByUrl(HOME[u.role]);
    this.api.get<User[]>('/users').subscribe({ next: x => this.users.set(x), error: () => this.users.set([]) });
  }
  byRole(r: Role) { return this.users().filter(u => u.role === r); }
  go(u: User) { this.s.set(u); this.router.navigateByUrl(HOME[u.role]); }
}
