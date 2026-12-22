import { Component, input } from '@angular/core';
import { Spark } from './spark';

export interface Day { day: string; min_v: number; dry_runs: number; starts: number; avg_a: number; temp_max: number; flow_l: number }

/** The same set of line graphs for the ticket page, the worker phone and the farmer phone. */
@Component({
  selector: 'app-readings', imports: [Spark],
  template: `
  <div class="g" [class.one]="narrow()">
    <div><small class="mut">Lowest voltage per day (dashed: 180 V)</small><app-spark [values]="col('min_v')" [labels]="days()" [floor]="120" [limit]="180" [warn]="lowV" unit="V" /></div>
    <div><small class="mut">Water pumped per day</small><app-spark [values]="col('flow_l')" [labels]="days()" unit="L" /></div>
    <div><small class="mut">Motor current</small><app-spark [values]="col('avg_a')" [labels]="days()" [limit]="8.5" [warn]="highA" unit="A" /></div>
    <div><small class="mut">Highest motor temperature (dashed: 85 °C)</small><app-spark [values]="col('temp_max')" [labels]="days()" [floor]="40" [limit]="85" [warn]="hot" unit="°C" /></div>
    <div><small class="mut">Dry runs per day</small><app-spark [values]="col('dry_runs')" [labels]="days()" [warn]="any" /></div>
    <div><small class="mut">Starts per day (dashed: 14)</small><app-spark [values]="col('starts')" [labels]="days()" [limit]="14" [warn]="many" /></div>
  </div>`,
  styles: [`.g{display:grid;grid-template-columns:1fr 1fr;gap:16px}.g>div{min-width:0}.g.one{grid-template-columns:1fr}`]
})
export class Readings {
  daily = input<Day[]>([]); narrow = input(false);
  col(k: keyof Omit<Day, 'day'>) { return this.daily().map(d => d[k]); } days() { return this.daily().map(d => d.day); }
  lowV = (v: number) => v < 180; highA = (v: number) => v > 8.5; hot = (v: number) => v > 85; any = (v: number) => v > 0; many = (v: number) => v > 14;
}
