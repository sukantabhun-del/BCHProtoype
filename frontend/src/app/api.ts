
import { HttpClient, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { environment } from '../environments/environment';

export type Role = 'ADMIN' | 'SERVICE_CENTER' | 'WORKER' | 'FARMER';
export interface User { id: number; name: string; role: Role; subtitle: string }
export const HOME: Record<Role, string> = { ADMIN: '/dashboard', SERVICE_CENTER: '/dashboard', WORKER: '/jobs', FARMER: '/phone' };
export const ROLE_LABEL: Record<Role, string> = { ADMIN: 'BCH admin', SERVICE_CENTER: 'Service center', WORKER: 'Worker', FARMER: 'Farmer' };

@Injectable({ providedIn: 'root' })
export class Session {
  user = signal<User | null>(JSON.parse(localStorage.getItem('bch_user') ?? 'null'));
  set(u: User) { localStorage.setItem('bch_user', JSON.stringify(u)); this.user.set(u); }
  clear() { localStorage.removeItem('bch_user'); this.user.set(null); }
}

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const u = inject(Session).user();
  return next(u ? req.clone({ setHeaders: { 'X-User-Id': String(u.id) } }) : req);
};

@Injectable({ providedIn: 'root' })
export class Api {
  private http = inject(HttpClient); private session = inject(Session); private router = inject(Router);
  toast = signal<{ text: string; err: boolean } | null>(null);
  get<T>(url: string) { return this.http.get<T>(environment.apiUrl + url); }
  post<T>(url: string, body: unknown) { return this.http.post<T>(environment.apiUrl + url, body); }
  put<T>(url: string, body: unknown) { return this.http.put<T>(environment.apiUrl + url, body); }
  delete<T>(url: string) { return this.http.delete<T>(environment.apiUrl + url); }
  notify(text: string, err = false) { this.toast.set({ text, err }); setTimeout(() => this.toast.set(null), 3500); }
  fail(e: { status?: number; error?: { detail?: unknown } }) {
    if (e.status === 401) { this.session.clear(); this.router.navigateByUrl('/login'); return; }
    const d = e.error?.detail;
    this.notify(typeof d === 'string' ? d : 'Please check the form. Some fields are missing or invalid.', true);
  }
}

const SPECIAL: Record<string, string> = { IVR: 'IVR call', SMS: 'SMS', WHATSAPP: 'WhatsApp', VOICE: 'Voice note', APP: 'App', ADMIN: 'Admin desk', IOT: 'IoT alert' };
export const label = (s: string) => SPECIAL[s] ?? s.replace(/_/g, ' ').toLowerCase().replace(/^\w/, c => c.toUpperCase());
export const statusTone = (s: string) => ({ NEW: 'low', ASSIGNED: 'warn', ACCEPTED: 'warn', IN_PROGRESS: 'warn', WAITING_FOR_PARTS: 'high', RESOLVED: 'ok', CLOSED: '', CANCELLED: '' } as Record<string, string>)[s] ?? '';
export const warrantyTone = (w: string) => w === 'LIKELY_COVERED' ? 'ok' : w === 'EXPIRED' ? 'high' : 'warn';
export const stars = (n: number | null) => n ? '★'.repeat(n) + '☆'.repeat(5 - n) : '';
export const healthTone = (l: string) => ({ GOOD: 'ok', WATCH: 'warn', POOR: 'high' } as Record<string, string>)[l] ?? '';
export const healthLabel = (l: string) => ({ GOOD: 'Good', WATCH: 'Needs watching', POOR: 'Needs attention', NO_DATA: 'No readings yet' } as Record<string, string>)[l] ?? l;
