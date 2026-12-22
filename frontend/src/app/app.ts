import { Component, computed, inject } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { Api, ROLE_LABEL, Session } from './api';
import { Icon } from './icon';

type Nav = { p: string; t: string; i: string };
const NAV: Record<string, Nav[]> = {
  ADMIN: [{ p: '/dashboard', t: 'Dashboard', i: 'dashboard' }, { p: '/tickets', t: 'Tickets', i: 'ticket' }, { p: '/insights', t: 'Product insights', i: 'chart' },
          { p: '/centers', t: 'Service centers', i: 'building' }, { p: '/devices', t: 'Devices and models', i: 'device' }, { p: '/inventory', t: 'Spare parts', i: 'box' }],
  SERVICE_CENTER: [{ p: '/dashboard', t: 'Dashboard', i: 'dashboard' }, { p: '/tickets', t: 'Tickets', i: 'ticket' }, { p: '/workers', t: 'Workers', i: 'users' },
                   { p: '/inventory', t: 'Spare parts', i: 'box' }, { p: '/insights', t: 'Product insights', i: 'chart' }],
  WORKER: [{ p: '/jobs', t: 'My jobs', i: 'wrench' }],
};

@Component({
  selector: 'app-root', imports: [RouterOutlet, RouterLink, RouterLinkActive, Icon],
  template: `
  @if (shell()) {
  <aside>
    <div class="brand"><span class="mark">BCH</span><div><b>BCH<br>ELECTRIC<br>LIMITED</b></div></div>
    <small class="sub">Service and warranty (demo)</small>
    <nav>@for (n of nav(); track n.p) { <a [routerLink]="n.p" routerLinkActive="on"><app-icon [name]="n.i" />{{ n.t }}</a> }</nav>
    <div class="portal">{{ role() }} portal</div>
  </aside>
  <div class="main">
    <header>
      <span class="pill"><i class="dot"></i>Demo data. Channels are simulated</span>
      <span class="grow"></span>
      <span class="seg"><b>{{ role() }}</b><span>{{ s.user()?.subtitle }}</span></span>
      <div class="me"><span class="av">{{ initials() }}</span><div><b>{{ s.user()?.name }}</b><small>{{ role() }}</small></div><button class="btn sm" (click)="out()">Switch user</button></div>
    </header>
    <main><router-outlet /></main>
  </div>
  } @else { <router-outlet /> }
  @if (api.toast(); as t) { <div class="toast" [class.err]="t.err" role="status">{{ t.text }}</div> }`,
  styles: [`
  :host{display:grid;grid-template-columns:auto;min-height:100vh}
  :host:has(aside){grid-template-columns:268px 1fr}
  aside{background:#fff;border-right:1px solid var(--line);padding:22px 16px;display:flex;flex-direction:column;gap:6px;position:sticky;top:0;height:100vh}
  .brand{display:flex;gap:12px;align-items:center;padding:0 6px}.brand b{font-size:11px;letter-spacing:.06em;line-height:1.25}
  .mark{background:var(--brand);color:#fff;font-weight:700;font-size:12px;border-radius:6px;padding:12px 8px}
  .sub{color:var(--blue);padding:4px 6px 18px}
  nav{display:flex;flex-direction:column;gap:3px}nav a{display:flex;gap:12px;align-items:center;color:#2a2d33;text-decoration:none;padding:11px 14px;border-radius:12px;font-weight:500;transition:background .12s}
  nav a:hover{background:var(--soft)}nav a.on{background:#ebebe8}
  .portal{margin-top:auto;font-weight:500;padding:8px 8px 0;color:var(--mut);border-top:1px solid var(--line)}
  .main{min-width:0}header{height:72px;border-bottom:1px solid var(--line);background:#fff;display:flex;align-items:center;gap:16px;padding:0 26px}
  .pill{border:1px solid var(--line);border-radius:99px;padding:9px 16px;font-weight:500;display:inline-flex;gap:8px;align-items:center}.dot{width:8px;height:8px;border-radius:50%;background:#1faa6b}
  .seg{display:inline-flex;border:1px solid var(--line);border-radius:99px;padding:3px;align-items:center}.seg b{background:#111;color:#fff;border-radius:99px;padding:6px 14px;font-weight:500}.seg span{padding:0 14px;color:var(--mut)}
  .me{display:flex;gap:10px;align-items:center;padding-left:16px;border-left:1px solid var(--line)}.me b{display:block;font-weight:600}.me small{color:var(--mut)}
  .av{width:36px;height:36px;border-radius:50%;background:#1e4fa3;color:#fff;display:grid;place-items:center;font-weight:600;font-size:13px}
  main{padding:26px 28px 40px;max-width:1360px}
  @media(max-width:1150px){.pill{display:none}}
  @media(max-width:900px){:host:has(aside){grid-template-columns:1fr}aside{position:static;height:auto}.pill,.seg span,.me div{display:none}main{padding:16px}}`]
})
export class App {
  api = inject(Api); s = inject(Session); private router = inject(Router);
  shell = computed(() => { const u = this.s.user(); return !!u && (u.role === 'ADMIN' || u.role === 'SERVICE_CENTER'); });
  nav = computed(() => NAV[this.s.user()?.role ?? 'WORKER'] ?? []);
  role = computed(() => ROLE_LABEL[this.s.user()?.role ?? 'ADMIN']);
  initials = computed(() => (this.s.user()?.name ?? '?').split(' ').map(w => w[0]).slice(0, 2).join(''));
  out() { this.s.clear(); this.router.navigateByUrl('/login'); }
}
