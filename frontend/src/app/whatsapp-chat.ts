import { Component, ElementRef, HostListener, OnDestroy, OnInit, inject, input, output, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api } from './api';

interface Pump { id: number; serial: string; village: string }
interface State { online: boolean; running: boolean; pressure: { state: string; text: string }; dry_lock: boolean; command: { action: string; state: string; reject_reason: string } | null }
interface Msg { me: boolean; text: string; at: string }
interface Key { d: string; l: string; lo: number; hi: number }

// standard DTMF pairs, so the keypad sounds like a real phone
const KEYS: Key[] = [
  { d: '1', l: '', lo: 697, hi: 1209 }, { d: '2', l: 'ABC', lo: 697, hi: 1336 }, { d: '3', l: 'DEF', lo: 697, hi: 1477 },
  { d: '4', l: 'GHI', lo: 770, hi: 1209 }, { d: '5', l: 'JKL', lo: 770, hi: 1336 }, { d: '6', l: 'MNO', lo: 770, hi: 1477 },
  { d: '7', l: 'PQRS', lo: 852, hi: 1209 }, { d: '8', l: 'TUV', lo: 852, hi: 1336 }, { d: '9', l: 'WXYZ', lo: 852, hi: 1477 },
  { d: '*', l: 'End', lo: 941, hi: 1209 }, { d: '0', l: '+', lo: 941, hi: 1336 }, { d: '#', l: 'Menu', lo: 941, hi: 1477 },
];
const PHONE = 'M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20c0 .55-.45 1-1 1-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z';

@Component({
  selector: 'app-whatsapp-chat', imports: [FormsModule],
  template: `
  <div class="phone"><div class="notch"></div><div class="screen wa">
    <div class="top" [style.background]="colour()">
      <span class="av" [style.color]="colour()">BCH</span>
      <div class="ttl"><b>BCH Pump Service</b><small>@if (channel() === 'IVR' && inCall()) { <i class="dot"></i> } {{ title() }}</small></div>
    </div>
    <div class="log" #log aria-live="polite">
      @for (m of msgs(); track $index) { <div class="b" [class.me]="m.me">{{ m.text }}<small>{{ m.at }}</small></div> }
    </div>
    @if (channel() === 'IVR') {
    <div class="dialer">
      <div class="readout" aria-live="off">
        <span class="digits">{{ typed() || (inCall() ? 'Press a key' : 'Ready to call') }}</span>
        @if (typed()) { <button class="clr" (click)="typed.set('')" aria-label="Clear digits">Clear</button> }
      </div>
      <div class="keys" [class.off]="!inCall()">
        @for (k of keys; track k.d) {
          <button class="k" [disabled]="!inCall()" (click)="press(k.d)" [attr.aria-label]="'Key ' + k.d">
            <span class="n">{{ k.d }}</span><span class="s">{{ k.l }}</span>
          </button>
        }
      </div>
      <div class="callrow">
        @if (!inCall()) {
          <button class="cb go" (click)="startCall()" aria-label="Call"><svg viewBox="0 0 24 24" width="26" height="26" fill="#fff"><path [attr.d]="phone"/></svg></button>
        } @else {
          <button class="cb end" (click)="endCall()" aria-label="End call"><svg viewBox="0 0 24 24" width="26" height="26" fill="#fff" style="transform:rotate(135deg)"><path [attr.d]="phone"/></svg></button>
        }
      </div>
      <p class="hint">{{ inCall() ? 'You can also type 0-9, * and # on your keyboard.' : 'Tap the green button to call the pump helpline.' }}</p>
    </div>
    } @else {
    <div class="quick">@for (s of suggestions(); track s) { <button (click)="tap(s)">{{ s }}</button> }</div>
    <div class="bar2"><input [(ngModel)]="draft" (keyup.enter)="send(draft)" (keydown.tab)="complete($event)" placeholder="Type a message" aria-label="Message">
      <button (click)="send(draft)" [disabled]="!draft.trim()" aria-label="Send">➤</button></div>
    }
  </div></div>`,
  styles: [`
  .wa{background:#efeae2}
  .top{background:#075e54;color:#fff;display:flex;gap:10px;align-items:center;padding:40px 14px 10px;transition:background .2s}
  .ttl small{display:flex;align-items:center;gap:6px;opacity:.85}
  .dot{width:8px;height:8px;border-radius:50%;background:#3ddc84;animation:pulse 1.4s infinite}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
  .av{width:36px;height:36px;border-radius:50%;background:#fff;color:#075e54;display:grid;place-items:center;font-weight:700;font-size:11px}
  .log{flex:1;min-height:60px;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:6px}
  .b{align-self:flex-start;max-width:85%;background:#fff;border-radius:10px;padding:7px 10px;white-space:pre-line;box-shadow:0 1px 1px #0002}
  .b.me{align-self:flex-end;background:#d9fdd3}.b small{display:block;text-align:right;color:#667781;font-size:10px}
  .quick{display:flex;flex-wrap:wrap;gap:6px;max-height:76px;overflow-y:auto;padding:6px 10px;flex-shrink:0}
  .quick button{white-space:nowrap;border:1px solid #075e54;color:#075e54;background:#fff;border-radius:99px;padding:5px 11px;font:inherit;font-size:12px;cursor:pointer}
  .bar2{display:flex;gap:8px;padding:6px 10px 14px}.bar2 input{border-radius:99px}
  .bar2 button{width:40px;height:40px;flex-shrink:0;border:0;border-radius:50%;background:#075e54;color:#fff;cursor:pointer}.bar2 button:disabled{opacity:.4}

  /* IVR dialer */
  .dialer{flex-shrink:0;background:#f7f6f3;border-top:1px solid #e3e1db;border-radius:22px 22px 0 0;padding:10px 22px 14px;display:flex;flex-direction:column;gap:8px}
  .readout{display:flex;align-items:center;justify-content:center;gap:10px;min-height:30px}
  .digits{font:600 20px/1.2 ui-monospace,Menlo,Consolas,monospace;letter-spacing:.14em;color:#16181d;max-width:230px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .digits:empty{display:none}
  .readout .clr{border:0;background:none;color:#6b7078;font:inherit;font-size:11px;cursor:pointer;text-decoration:underline;padding:2px 4px}
  .keys{display:grid;grid-template-columns:repeat(3,1fr);gap:8px 10px;justify-items:center}
  .k{width:100%;max-width:92px;height:48px;border:1px solid #e3e1db;border-radius:24px;background:#fff;color:#16181d;font-family:inherit;cursor:pointer;
     display:flex;flex-direction:column;align-items:center;justify-content:center;gap:0;line-height:1;box-shadow:0 1px 0 #0000000d;transition:background .1s,transform .08s,box-shadow .1s}
  .k .n{font-size:20px;font-weight:600}.k .s{font-size:8px;letter-spacing:.14em;color:#8a8f98;margin-top:2px;min-height:8px;text-transform:uppercase}
  .k:hover:not(:disabled){background:#f1f1ee}
  .k:active:not(:disabled){transform:scale(.94);background:#e4e4e0;box-shadow:none}
  .k:focus-visible,.cb:focus-visible{outline:2px solid #2c57c9;outline-offset:2px}
  .keys.off .k{opacity:.5;cursor:not-allowed}
  .callrow{display:flex;justify-content:center}
  .cb{width:64px;height:48px;border:0;border-radius:24px;display:grid;place-items:center;cursor:pointer;transition:transform .08s,filter .12s;box-shadow:0 4px 10px -4px #0004}
  .cb.go{background:#1a9d5c}.cb.end{background:#d92d20}
  .cb:hover{filter:brightness(1.08)}.cb:active{transform:scale(.94)}
  .hint{margin:0;text-align:center;font-size:11px;color:#8a8f98}
  @media (max-height:760px){.k{height:42px}.k .n{font-size:18px}.cb{height:42px}.dialer{gap:6px;padding-bottom:10px}}`]
})
export class WhatsappChat implements OnInit, OnDestroy {
  private api = inject(Api);
  private host = inject(ElementRef<HTMLElement>);
  pumps = input.required<Pump[]>();
  selected = input(0);
  changed = output<void>();
  channel = input<'WHATSAPP' | 'SMS' | 'IVR'>('WHATSAPP');

  keys = KEYS;
  phone = PHONE;
  inCall = signal(false);
  secs = signal(0);
  typed = signal('');
  private ivrPump: Pump | null = null;
  private ivrComplaint = false;
  private tick: ReturnType<typeof setInterval> | null = null;
  private audio: AudioContext | null = null;

  private complaint = '';
  private log = viewChild<ElementRef<HTMLElement>>('log');
  private timers: ReturnType<typeof setTimeout>[] = [];
  msgs = signal<Msg[]>([{ me: false, text: 'Namaste! Tap a suggestion or type HELP.', at: this.now() }]);
  draft = '';

  title() {
    if (this.channel() === 'IVR') {
      if (this.inCall()) { const s = this.secs(); return `Connected · ${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; }
      return 'IVR call (demo)';
    }
    return this.channel() === 'SMS' ? 'SMS (demo)' : 'WhatsApp (demo)';
  }
  colour() { return { WHATSAPP: '#075e54', SMS: '#2c57c9', IVR: '#16181d' }[this.channel()]; }

  ngOnInit() {
    if (this.channel() === 'IVR') this.msgs.set([{ me: false, text: 'Tap the green button to call.', at: this.now() }]);
  }
  ngOnDestroy() { this.timers.forEach(clearTimeout); this.stopTimer(); this.audio?.close().catch(() => {}); }

  // ---------- IVR call ----------
  startCall() {
    if (this.inCall()) return;
    this.inCall.set(true); this.secs.set(0); this.typed.set('');
    this.ivrComplaint = false;
    this.ivrPump = this.pumps().length === 1 ? this.pumps()[0] : null;
    this.stopTimer();
    this.tick = setInterval(() => this.secs.update(s => s + 1), 1000);
    this.add('Calling BCH Pump Service...');
    this.timers.push(setTimeout(() => { this.add('Namaste! Welcome to BCH Pump Service.'); this.menu(); }, 600));
  }

  endCall() {
    if (!this.inCall()) return;
    this.inCall.set(false); this.typed.set('');
    this.ivrPump = null; this.ivrComplaint = false;
    this.stopTimer();
    this.add('Call ended. Thank you.');
  }

  private stopTimer() { if (this.tick) { clearInterval(this.tick); this.tick = null; } }

  // physical keyboard works as a dial pad too, but only for the visible IVR phone and never while typing in a field
  @HostListener('document:keydown', ['$event'])
  onKey(e: KeyboardEvent) {
    if (this.channel() !== 'IVR' || !this.inCall() || e.ctrlKey || e.metaKey || e.altKey) return;
    if ((this.host.nativeElement as HTMLElement).offsetParent === null) return;
    const t = e.target as HTMLElement | null;
    if (t && /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
    if (/^[0-9*#]$/.test(e.key)) { e.preventDefault(); this.press(e.key); }
  }

  // keypad menu; every choice becomes the same command the text channels use
  press(k: string) {
    if (!this.inCall()) return;
    this.beep(k);
    this.typed.update(t => (t + k).slice(-14));
    this.add(k, true);
    if (k === '*') { this.endCall(); return; }
    if (k === '#') { this.ivrPump = this.pumps().length === 1 ? this.pumps()[0] : null; this.ivrComplaint = false; this.typed.set(''); this.menu(); return; }
    if (!this.ivrPump) {
      const pick = this.pumps()[Number(k) - 1];
      if (!pick) { this.add('Invalid choice. Please try again.'); this.menu(); return; }
      this.ivrPump = pick;
      this.menu();
      return;
    }
    const s = this.ivrPump.serial;
    if (this.ivrComplaint) {
      const words = ({ '1': 'pump start nahi ho raha', '2': 'pani nahi aa raha', '3': 'pump se awaaz aa rahi hai', '4': 'motor garam ho rahi hai' } as Record<string, string>)[k];
      if (!words) { this.add('Press 1 to 4.'); return; }
      this.ivrComplaint = false;
      this.ask(`${words} (${s})`);
      return;
    }
    if (k === '5') { this.ivrComplaint = true; this.add('Complaint:\n1 Not starting\n2 No water\n3 Noise\n4 Heating'); return; }
    const verb = ({ '1': 'ON', '2': 'OFF', '3': 'STATUS', '4': 'UNLOCK' } as Record<string, string>)[k];
    if (verb) this.ask(`${verb}@${s}`); else { this.add('Invalid choice. Please try again.'); this.menu(); }
  }

  private menu() {
    if (!this.pumps().length) { this.add('No pump is registered on this number.'); return; }
    this.add(this.ivrPump
      ? `Pump ${this.ivrPump.serial}:\n1 Start\n2 Stop\n3 Status\n4 Unlock\n5 Complaint\n# Main menu, * End call`
      : 'Choose a pump:\n' + this.pumps().map((p, i) => `${i + 1} ${p.serial} (${p.village})`).join('\n'));
  }

  private beep(k: string) {
    const key = KEYS.find(x => x.d === k);
    if (!key) return;
    try {
      this.audio ??= new AudioContext();
      const ctx = this.audio, now = ctx.currentTime, g = ctx.createGain();
      g.gain.setValueAtTime(0.0001, now); g.gain.exponentialRampToValueAtTime(0.06, now + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, now + 0.12);
      g.connect(ctx.destination);
      for (const f of [key.lo, key.hi]) { const o = ctx.createOscillator(); o.frequency.value = f; o.connect(g); o.start(now); o.stop(now + 0.13); }
    } catch { /* sound is optional */ }
  }

  // ---------- WhatsApp / SMS ----------
  suggestions(): string[] {
    if (this.complaint) return this.pumps().length > 1 ? [...this.pumps().map(p => p.serial), 'NO'] : ['YES', 'NO'];
    const many = this.pumps().length > 1;
    const all = [...this.pumps().flatMap(p => {
      // village is friendlier, but only when it points to one pump
      const n = many && this.pumps().filter(x => x.village === p.village).length > 1 ? p.serial : p.village;
      return [`STATUS@${n}`, `ON@${n}`, `OFF@${n}`, `UNLOCK@${n}`, `USERS@${n}`, `ADD@${n} `, `REMOVE@${n} `];
    }), 'MY DEVICE', 'TICKETS', 'HELP'];
    const q = this.draft.replace(/\s/g, '').toLowerCase();
    return q ? all.filter(s => s.replace(/\s/g, '').toLowerCase().includes(q)) : all;
  }

  complete(e: Event) {
    const first = this.suggestions()[0];
    if (this.draft && first && first !== this.draft) { e.preventDefault(); this.draft = first; }
  }

  // ADD and REMOVE still need a mobile number, so they only fill the box
  tap(s: string) { if (s.endsWith(' ')) this.draft = s; else this.send(s); }

  send(raw: string) {
    const text = raw.trim();
    if (!text) return;
    this.draft = '';
    this.add(text, true);
    const cmd = text.toUpperCase().replace(/\s+/g, ' ');
    if (this.complaint) {
      const pick = cmd === 'YES' && this.pumps().length === 1 ? this.pumps()[0] : this.pumps().find(p => p.serial === cmd);
      const words = this.complaint;
      this.complaint = '';
      if (pick) { this.ask(`${words} (${pick.serial})`); return; }
      if (cmd === 'NO') { this.add('Okay, not registered.'); return; }
    }
    const command = text.includes('@') || /^(help|hi|my devices?|(my )?tickets)$/i.test(text);
    if (command) { this.ask(text); return; }
    if (text.split(/\s+/).length < 3) { this.ask('HELP'); return; }
    this.complaint = text;
    this.add(this.pumps().length > 1 ? 'Register this as a complaint? Tap the pump it is about, or NO.' : 'Register this as a complaint? YES or NO');
  }

  // ---------- shared ----------
  private ask(text: string) {
    this.api.post<{ reply: string }>('/farmer/whatsapp', { text, channel: this.channel() }).subscribe({
      next: r => {
        this.add(r.reply);
        this.changed.emit();
        const sent = r.reply.match(/^(?:START|STOP) sent to (\S+)\./);
        const p = sent && this.pumps().find(x => x.serial === sent[1]);
        if (p) this.confirm(p, 0);
      },
      error: e => this.error(e),
    });
  }

  private confirm(p: Pump, tries: number) {
    this.timers.push(setTimeout(() => this.api.get<State>('/farmer/devices/' + p.id).subscribe({
      next: s => {
        const state = s.command?.state;
        if (state === 'CONFIRMED' || state === 'REJECTED') {
          this.add(this.describe(p, s)); this.changed.emit();
          if (state === 'CONFIRMED' && s.command?.action === 'START') this.watchWater(p, 0);
        }
        else if (tries < 5) this.confirm(p, tries + 1);
        else this.add(`No confirmation yet. ${this.channel() === 'IVR' ? 'Press 3 for status.' : `Send STATUS@${p.serial}.`}`);
      },
      error: e => this.error(e),
    }), 1500));
  }

  // the motor is cut off some seconds after starting if there is no water, so keep watching
  private watchWater(p: Pump, tries: number) {
    this.timers.push(setTimeout(() => this.api.get<State>('/farmer/devices/' + p.id).subscribe({
      next: s => {
        if (s.dry_lock) { this.add(`⚠️ ${p.serial} stopped: no water. Check the water level and foot valve, then ${this.channel() === 'IVR' ? 'press 4 to unlock' : `send UNLOCK@${p.serial}`}.`); this.changed.emit(); }
        else if (!s.running) return;
        else if (s.pressure.state === 'DETECTED' || s.pressure.state === 'LOW') this.add(`${p.serial}: ${s.pressure.text}`);
        else if (tries < 12) this.watchWater(p, tries + 1);
        else this.add(`Could not check water for ${p.serial}. ${this.channel() === 'IVR' ? 'Press 3 for status.' : `Send STATUS@${p.serial}.`}`);
      },
      error: e => this.error(e),
    }), 2000));
  }

  private describe(p: Pump, s: State) {
    const c = s.command;
    const unlock = this.channel() === 'IVR' ? 'press 4' : `send UNLOCK@${p.serial}`;
    return (s.dry_lock ? `🔒 Locked (no water). ${unlock[0].toUpperCase() + unlock.slice(1)} once water is back.\n` : '') + `${p.serial} (${p.village}): ${s.online ? 'online' : 'OFFLINE'}, ${s.running ? 'running' : 'stopped'}\n${s.pressure.text}` +
      (c ? `\nLast command ${c.action}: ${c.state.toLowerCase()}${c.state === 'REJECTED' ? '. ' + c.reject_reason : ''}` : '');
  }

  private error(e: { status?: number; error?: { detail?: unknown } }) {
    const d = e.error?.detail;
    if (e.status === 404 && d === 'Not Found') this.add('The server does not know this feature. Restart the backend with the latest code and try again.');
    else if (e.status === 401) this.add('Session expired. Please sign in again.');
    else this.add(typeof d === 'string' ? d : 'Something went wrong. Try again.');
  }
  private now() { return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }
  private add(text: string, me = false) {
    this.msgs.update(x => [...x, { me, text, at: this.now() }]);
    this.timers.push(setTimeout(() => { const el = this.log()?.nativeElement; if (el) el.scrollTop = el.scrollHeight; }));
  }
}