import { Injectable, signal } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { tap } from 'rxjs';

export interface UserProfile {
  id: number;
  username: string;
  full_name: string;
  employee_code: string;
  phone: string;
  role: 'worker' | 'leader' | 'admin';
  team_id: number | null;
  team_name?: string;
  shift_id: number | null;
  shift_name?: string;
  shift_start?: string;
  shift_end?: string;
  annual_leave_balance: number;
  device_id: string | null;
  consent_accepted: number;
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly tokenKey = 'tk_token';
  private readonly userKey = 'tk_user';
  private readonly deviceKey = 'tk_device_id';

  user = signal<UserProfile | null>(this.loadUser());
  deviceMismatch = signal<boolean>(false);

  constructor(private http: HttpClient) {}

  getDeviceId(): string {
    let id = localStorage.getItem(this.deviceKey);
    if (!id) {
      id = 'web-' + Math.random().toString(36).slice(2, 10);
      localStorage.setItem(this.deviceKey, id);
    }
    return id;
  }

  getToken(): string | null {
    return localStorage.getItem(this.tokenKey);
  }

  authHeaders(): HttpHeaders {
    const token = this.getToken();
    return new HttpHeaders(token ? { Authorization: `Bearer ${token}` } : {});
  }

  login(username: string, password: string, overrideDeviceId?: string) {
    const deviceId = overrideDeviceId ?? this.getDeviceId();
    return this.http
      .post<{
        access_token: string;
        user: UserProfile;
        device_mismatch: boolean;
      }>('/api/auth/login', { username, password, device_id: deviceId })
      .pipe(
        tap((res) => {
          localStorage.setItem(this.tokenKey, res.access_token);
          localStorage.setItem(this.userKey, JSON.stringify(res.user));
          if (overrideDeviceId) {
            localStorage.setItem(this.deviceKey, overrideDeviceId);
          }
          this.user.set(res.user);
          this.deviceMismatch.set(res.device_mismatch);
        })
      );
  }

  getRegisterOptions() {
    return this.http.get<{
      teams: { id: number; name: string }[];
      shifts: { id: number; name: string; start_time: string; end_time: string }[];
    }>('/api/auth/register-options');
  }

  register(payload: {
    password: string;
    full_name: string;
    employee_code?: string;
    phone?: string;
    role: 'worker';
    team_id: number | null;
    shift_id: number | null;
    consent_accepted: boolean;
  }) {
    const device_id = this.getDeviceId();
    return this.http
      .post<{
        access_token: string;
        user: UserProfile;
        device_mismatch: boolean;
      }>('/api/auth/register', { ...payload, device_id })
      .pipe(
        tap((res) => {
          localStorage.setItem(this.tokenKey, res.access_token);
          localStorage.setItem(this.userKey, JSON.stringify(res.user));
          this.user.set(res.user);
          this.deviceMismatch.set(res.device_mismatch);
        })
      );
  }

  acceptConsent() {
    return this.http
      .post<{ consent_accepted: boolean }>(
        '/api/auth/consent',
        { accepted: true },
        { headers: this.authHeaders() }
      )
      .pipe(
        tap(() => {
          const cur = this.user();
          if (cur) {
            const updated = { ...cur, consent_accepted: 1 };
            localStorage.setItem(this.userKey, JSON.stringify(updated));
            this.user.set(updated);
          }
        })
      );
  }

  changePassword(current_password: string, new_password: string) {
    return this.http.post<{ message: string }>(
      '/api/auth/change-password',
      { current_password, new_password },
      { headers: this.authHeaders() }
    );
  }

  logout() {
    localStorage.removeItem(this.tokenKey);
    localStorage.removeItem(this.userKey);
    this.user.set(null);
    this.deviceMismatch.set(false);
  }

  private loadUser(): UserProfile | null {
    const raw = localStorage.getItem(this.userKey);
    if (!raw) return null;
    try {
      return JSON.parse(raw) as UserProfile;
    } catch {
      return null;
    }
  }
}
