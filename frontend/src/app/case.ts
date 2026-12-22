import { DatePipe } from '@angular/common';
import { Component, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, Role, label } from './api';

interface Opt { code: string; label: string }
export interface CaseData {
  id: number; status: string; station: string | null;
  case: { claim_state: string; claim_reason: string; claim_note: string; visit_state: string; visit_date: string | null; visit_slot: string; visit_note: string;
    finding: string; finding_note: string; close_reason: string; close_note: string; closed_by: string; reopen_count: number; suggestion: { decision: string; reason: string; text: string } };
  options: { reject: Opt[]; findings: Opt[]; close_farmer: Opt[]; close_staff: Opt[]; slots: string[] };
}

/** Warranty claim, site visit, technician finding, close and reopen. Each role sees only its own actions. */
@Component({
  selector: 'app-case', imports: [FormsModule, DatePipe],
  template: `
  @let t = data(); @let c = t.case;

  <section [class]="box()">
    <div class="row between wrap"><h2>Warranty claim</h2>
      <span class="chip" [class.ok]="c.claim_state === 'ACCEPTED'" [class.high]="c.claim_state === 'REJECTED'" [class.warn]="c.claim_state === 'CLAIMED'">{{ claimText(c.claim_state) }}</span></div>
    @if (c.claim_reason) { <p class="line">Reason: {{ c.claim_reason }}</p> }
    @if (c.claim_note) { <p class="line mut">{{ c.claim_note }}</p> }
    @if (role() !== 'FARMER' && (c.claim_state === 'CLAIMED' || !c.claim_state)) { <div class="box line"><small class="mut">Suggestion, a person decides</small><p>{{ c.suggestion.text }}</p></div> }
    @if ((!c.claim_state || c.claim_state === 'WITHDRAWN') && role() !== 'WORKER' && t.status !== 'CLOSED' && t.status !== 'CANCELLED') {
      <button class="btn line" (click)="send('claim', {}, 'Warranty claim raised')">Claim warranty</button> }
    @if (c.claim_state === 'CLAIMED' && role() === 'ADMIN') {
      <label>Note (shown to the farmer)</label><input [(ngModel)]="claimNote" aria-label="Decision note">
      <label>Reason, needed only to reject</label>
      <select [(ngModel)]="reject" aria-label="Rejection reason"><option value="">Choose a reason</option>@for (o of t.options.reject; track o.code) { <option [value]="o.code">{{ o.label }}</option> }</select>
      <div class="row wrap line"><button class="btn pri" (click)="decide('ACCEPTED')">Accept claim</button><button class="btn" (click)="decide('REJECTED')" [disabled]="!reject">Reject claim</button></div> }
  </section>

  <section [class]="box()">
    <div class="row between wrap"><h2>Site visit</h2>
      @if (c.visit_state) { <span class="chip" [class.ok]="c.visit_state === 'DONE'" [class.low]="c.visit_state !== 'DONE'">{{ lbl(c.visit_state) }}</span> } @else { <span class="chip">Not requested</span> }</div>
    @if (c.visit_date) { <p class="line"><b>{{ c.visit_date | date:'EEE, d MMM' }}</b>, {{ lbl(c.visit_slot) }}@if (c.visit_note) { <br><span class="mut">{{ c.visit_note }}</span> }</p> }
    @if (isOpen()) {
      <div class="row wrap line">
        @if (role() === 'WORKER' && c.visit_state !== 'ON_SITE' && (t.status === 'ACCEPTED' || t.status === 'IN_PROGRESS')) { <button class="btn pri" (click)="send('visit/arrived', {}, 'Arrival recorded')">I have reached the site</button> }
        @if (c.visit_state !== 'ON_SITE') { <button class="btn" (click)="show('visit')">{{ visitButton(c.visit_state) }}</button> }</div>
      @if (panel() === 'visit') {
        <div class="two"><div><label>Date</label><input type="date" [(ngModel)]="day" [min]="today" aria-label="Visit date"></div>
          <div><label>Time</label><select [(ngModel)]="slot" aria-label="Time slot">@for (s of t.options.slots; track s) { <option [value]="s">{{ lbl(s) }}</option> }</select></div></div>
        <label>Note</label><input [(ngModel)]="visitNote" placeholder="e.g. Call before coming" aria-label="Visit note">
        <button class="btn pri line" (click)="send('visit', { date: day, slot: slot, note: visitNote }, 'Visit saved')">Save visit</button> }
    } @else if (!c.visit_date) { <p class="line mut">No visit was needed.</p> }
  </section>

  @if ((role() === 'WORKER' || role() === 'SERVICE_CENTER') && (t.status === 'ACCEPTED' || t.status === 'IN_PROGRESS' || t.status === 'WAITING_FOR_PARTS')) {
    <section [class]="box()"><h2>Cause was something else?</h2><p class="mut line">For a blown fuse, power or water problem, misuse and so on. No part is used from stock.</p>
      <label>What did you find?</label><select [(ngModel)]="found" aria-label="Finding"><option value="">Choose</option>@for (o of t.options.findings; track o.code) { <option [value]="o.code">{{ o.label }}</option> }</select>
      <label>Details</label><textarea [(ngModel)]="foundNote" aria-label="Finding details"></textarea>
      <button class="btn pri line" (click)="send('finding', { finding: found, note: foundNote }, 'Job ended with this finding')" [disabled]="!found">End job with this finding</button></section> }

  @if (c.finding || c.close_reason || c.reopen_count) {
    <section [class]="box()"><h2>Outcome</h2>
      @if (c.finding) { <p class="line"><small class="mut">Found</small><br><b>{{ c.finding }}</b>@if (c.finding_note) { <br>{{ c.finding_note }} }</p> }
      @if (c.close_reason) { <p class="line"><small class="mut">Closed by {{ c.closed_by }}</small><br><b>{{ c.close_reason }}</b>@if (c.close_note) { <br>{{ c.close_note }} }</p> }
      @if (c.reopen_count) { <p class="line"><span class="chip warn">Reopened {{ c.reopen_count }} time(s)</span></p> }</section> }

  @if (role() !== 'WORKER') {
    @if (t.status !== 'CLOSED' && t.status !== 'CANCELLED') {
      <section [class]="box()">
        @if (role() === 'FARMER' && t.status === 'RESOLVED') {
          <h2>Is the pump working now?</h2><div class="row wrap line"><button class="btn pri" (click)="send('close', { code: 'CONFIRMED' }, 'Thank you. Ticket closed.')">Yes, close ticket</button><button class="btn" (click)="show('reopen')">No, still a problem</button></div>
        } @else {
          <div class="row between wrap"><h2>Close ticket</h2><button class="btn sm" (click)="show('close')">{{ panel() === 'close' ? 'Cancel' : 'Close…' }}</button></div>
          @if (panel() === 'close') {
            <label>Why are you closing it?</label>
            <select [(ngModel)]="code" aria-label="Closing reason"><option value="">Choose a reason</option>@for (o of role() === 'FARMER' ? t.options.close_farmer : t.options.close_staff; track o.code) { <option [value]="o.code">{{ o.label }}</option> }</select>
            @if (code === 'SELF_FIXED') { <div class="row wrap line" style="gap:6px">@for (f of fixes; track f) { <button class="pick" [class.on]="closeNote === f" (click)="closeNote = f">{{ f }}</button> }</div> }
            <label>{{ code === 'SELF_FIXED' ? 'What fixed it?' : 'Note (optional)' }}</label><input [(ngModel)]="closeNote" aria-label="Closing note">
            <button class="btn pri line" (click)="send('close', { code: code, note: closeNote }, 'Ticket closed')" [disabled]="!code">Close ticket</button> } }
        @if (panel() === 'reopen') { <label>What is still wrong?</label><input [(ngModel)]="why" aria-label="Reopen reason">
          <button class="btn pri line" (click)="send('reopen', { reason: why }, 'Ticket reopened')" [disabled]="why.trim().length < 3">Reopen ticket</button> }
      </section> }
    @if (t.status === 'CLOSED' || t.status === 'CANCELLED') {
      <section [class]="box()"><h2>Reopen ticket</h2>
        <label>Why should it be reopened?</label><input [(ngModel)]="why" placeholder="e.g. Same problem again" aria-label="Reopen reason">
        <button class="btn pri line" (click)="send('reopen', { reason: why }, 'Ticket reopened')" [disabled]="why.trim().length < 3">Reopen ticket</button></section> }
  }`,
  styles: [`:host{display:block}.line{margin-top:10px}.two{display:grid;grid-template-columns:1fr 1fr;gap:8px}.two>div{min-width:0}section h2{font-size:15px}`]
})
export class Case {
  private api = inject(Api);
  data = input.required<CaseData>(); role = input.required<Role>(); phone = input(false); changed = output<string>();
  lbl = label; panel = signal(''); today = new Date().toLocaleDateString('en-CA'); day = this.today; slot = 'MORNING'; visitNote = '';
  reject = ''; claimNote = ''; found = ''; foundNote = ''; code = ''; closeNote = ''; why = ''; fixes = ['Fuse or MCB', 'Loose wire', 'Power came back', 'Water level'];
  box() { return this.phone() ? 'tile' : 'card pad mt'; }
  isOpen() { return !['RESOLVED', 'CLOSED', 'CANCELLED'].includes(this.data().status); }
  show(p: string) { this.panel.set(this.panel() === p ? '' : p); }
  claimText(s: string) { return ({ CLAIMED: 'Waiting for decision', ACCEPTED: 'Accepted', REJECTED: 'Rejected', WITHDRAWN: 'Withdrawn' } as Record<string, string>)[s] ?? 'Not claimed'; }
  visitButton(s: string) {
    const staff = this.role() === 'SERVICE_CENTER' || this.role() === 'WORKER';
    return s ? (staff && s === 'REQUESTED' ? 'Confirm date' : 'Change date') : staff ? 'Schedule a visit' : 'Request a site visit';
  }
  decide(d: string) { this.send('claim/decision', { decision: d, reason: this.reject, note: this.claimNote }, 'Claim ' + d.toLowerCase()); }
  send(path: string, body: unknown, done: string) {
    this.api.post(`/tickets/${this.data().id}/${path}`, body).subscribe({
      next: () => { this.panel.set(''); this.reject = this.claimNote = this.found = this.foundNote = this.code = this.closeNote = this.why = ''; this.changed.emit(done); },
      error: e => this.api.fail(e) });
  }
}
