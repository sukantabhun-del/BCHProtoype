import { DatePipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api } from './api';

interface Row { id: number; phone: string; text: string; reply: string; at: string }

@Component({
  selector: 'app-whatsapp', imports: [FormsModule, DatePipe],
  template: `
  <h1>WhatsApp pump control</h1><p class="mut">Test messages here. No real WhatsApp message is sent.</p>
  <div class="grid g32 mt">
    <div class="card"><table><thead><tr><th>Time</th><th>From</th><th>Message</th><th>Reply</th></tr></thead><tbody>
      @for (r of rows(); track r.id) { <tr><td>{{ r.at | date: 'd MMM, HH:mm' }}</td><td>{{ r.phone }}</td><td>{{ r.text }}</td><td style="white-space:pre-line">{{ r.reply }}</td></tr> }
      @empty { <tr><td colspan="4"><div class="empty">No messages yet.</div></td></tr> }</tbody></table></div>
    <div class="card pad"><h2>Send a test message</h2>
      <label for="wp">Sender mobile</label><input id="wp" [(ngModel)]="phone">
      <label for="wt">Message</label><input id="wt" [(ngModel)]="text" (keyup.enter)="send()" placeholder="HELP">
      <button class="btn pri mt" (click)="send()">Send</button></div>
  </div>`
})
export class Whatsapp {
  private api = inject(Api);
  rows = signal<Row[]>([]);
  phone = '+919000001000';
  text = 'MY DEVICE';
  constructor() { this.load(); }
  load() { this.api.get<Row[]>('/whatsapp/log').subscribe({ next: r => this.rows.set(r), error: e => this.api.fail(e) }); }
  send() { this.api.post('/whatsapp/simulate', { phone: this.phone, text: this.text }).subscribe({ next: () => this.load(), error: e => this.api.fail(e) }); }
}