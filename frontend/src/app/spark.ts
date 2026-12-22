import { Component, computed, input, signal } from '@angular/core';

/** Line graph for daily readings. Amber points are the days that need attention. */
@Component({
  selector: 'app-spark',
  template: `
  <div class="plot" (mouseleave)="at.set(-1)">
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      @if (limit() !== null) { <line class="lim" x1="0" x2="100" [attr.y1]="y(limit()!)" [attr.y2]="y(limit()!)" /> }
      <polyline [attr.points]="line()" />
    </svg>
    @for (v of values(); track $index) {
      @if (warn()(v) || at() === $index) { <i [class.hot]="warn()(v)" [style.left.%]="x($index)" [style.top.%]="y(v)"></i> }
      <span class="hit" [style.left.%]="x($index)" [style.width.%]="100 / values().length" (mouseenter)="at.set($index)" (click)="at.set($index)"></span>
    }
    @if (at() >= 0 && at() < values().length) { <b class="tip" [style.left.%]="clamp(x(at()))">{{ labels()[at()] }} · {{ fmt(values()[at()]) }} {{ unit() }}</b> }
  </div>
  <div class="ax"><small>{{ labels()[0] }}</small><small>{{ range() }}</small><small>{{ labels()[labels().length - 1] }}</small></div>`,
  styles: [`:host{display:block}
  .plot{position:relative;height:64px;margin:6px 4px 0;border-bottom:1px solid var(--line)}
  svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
  polyline{fill:none;stroke:#111;stroke-width:2;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke}
  .lim{stroke:var(--warn);stroke-width:1;stroke-dasharray:4 4;vector-effect:non-scaling-stroke}
  i{position:absolute;width:8px;height:8px;border-radius:50%;background:#111;box-shadow:0 0 0 2px #fff;transform:translate(-50%,-50%);pointer-events:none}
  i.hot{background:var(--warn)}
  .hit{position:absolute;top:0;bottom:0;transform:translateX(-50%);cursor:crosshair}
  .tip{position:absolute;bottom:100%;transform:translateX(-50%);background:#111;color:#fff;border-radius:8px;padding:3px 8px;font-size:11px;font-weight:500;white-space:nowrap;pointer-events:none;z-index:2}
  .ax{display:flex;justify-content:space-between;gap:6px;color:var(--mut);margin-top:3px;white-space:nowrap}`]
})
export class Spark {
  values = input<number[]>([]); labels = input<string[]>([]); unit = input(''); floor = input(0);
  limit = input<number | null>(null);
  warn = input<(v: number) => boolean>(() => false);
  at = signal(-1);
  private top = computed(() => Math.max(...this.values(), this.limit() ?? 0, this.floor() + 1));
  line = computed(() => this.values().map((v, i) => `${this.x(i)},${this.y(v)}`).join(' '));
  x(i: number) { const n = this.values().length; return n < 2 ? 50 : (100 * i) / (n - 1); }
  y(v: number) { const lo = this.floor(); return 96 - 90 * Math.max(0, v - lo) / (this.top() - lo); }
  clamp(p: number) { return Math.min(80, Math.max(20, p)); }
  fmt(v: number) { return v.toLocaleString('en-IN', { maximumFractionDigits: 1 }); }
  range() { const v = this.values(); return v.length ? `${this.fmt(Math.min(...v))} to ${this.fmt(Math.max(...v))} ${this.unit()}` : ''; }
}
