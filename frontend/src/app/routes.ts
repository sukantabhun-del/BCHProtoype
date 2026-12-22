import { inject } from '@angular/core';
import { CanMatchFn, Router, Routes } from '@angular/router';
import { HOME, Role, Session } from './api';

const only = (...r: Role[]): CanMatchFn => () => {
  const u = inject(Session).user();
  if (u && r.includes(u.role)) return true;
  return inject(Router).createUrlTree([u ? HOME[u.role] : '/login']);
};
const A: Role[] = ['ADMIN'], C: Role[] = ['SERVICE_CENTER'], AC: Role[] = ['ADMIN', 'SERVICE_CENTER'];

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'login' },
  { path: 'login', loadComponent: () => import('./login').then(m => m.Login) },
  { path: 'phone', canMatch: [only('FARMER')], loadComponent: () => import('./phone').then(m => m.Phone) },
  { path: 'dashboard', canMatch: [only(...AC)], loadComponent: () => import('./dashboard').then(m => m.Dashboard) },
  { path: 'tickets', canMatch: [only(...AC)], loadComponent: () => import('./tickets').then(m => m.Tickets) },
  { path: 'jobs', canMatch: [only('WORKER')], loadComponent: () => import('./worker-phone').then(m => m.WorkerPhone) },
  { path: 'insights', canMatch: [only(...AC)], loadComponent: () => import('./insights').then(m => m.Insights) },
  { path: 'centers', canMatch: [only(...A)], loadComponent: () => import('./centers').then(m => m.Centers) },
  { path: 'devices', canMatch: [only(...A)], loadComponent: () => import('./devices').then(m => m.Devices) },
  { path: 'workers', canMatch: [only(...C)], loadComponent: () => import('./workers').then(m => m.Workers) },
  { path: 'inventory', canMatch: [only(...AC)], loadComponent: () => import('./inventory').then(m => m.Inventory) },
  { path: '**', redirectTo: 'login' },
];
