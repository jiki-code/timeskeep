import { Injectable, computed, signal } from '@angular/core';
import { AuthService } from './auth.service';
import { ApiService } from './api.service';

export interface UserNotification {
  id?: number;
  created_at?: string;
  type: string;
  message: string;
  status?: string;
  request_type?: string;
  target_date?: string;
  review_note?: string;
  shift_name?: string;
  previous_shift?: string | null;
  work_date?: string;
  end_date?: string;
  is_read?: boolean;
  title?: string;
  announcement_date?: string;
}

@Injectable({ providedIn: 'root' })
export class NotificationsService {
  latest = signal<UserNotification | null>(null);
  history = signal<UserNotification[]>([]);
  unreadCount = computed(() => this.history().filter((item) => item.is_read === false).length);
  private socket: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reminderTimer: ReturnType<typeof setInterval> | null = null;
  private clearTimer: ReturnType<typeof setTimeout> | null = null;
  private active = false;

  constructor(private auth: AuthService, private api: ApiService) {}

  connect() {
    if (this.active || !this.auth.getToken()) return;
    this.active = true;
    this.openSocket();
    this.triggerReminderCheck();
    this.reminderTimer = setInterval(() => this.triggerReminderCheck(), 60000);
  }

  disconnect() {
    this.active = false;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    if (this.reminderTimer) clearInterval(this.reminderTimer);
    if (this.clearTimer) clearTimeout(this.clearTimer);
    this.reconnectTimer = null;
    this.reminderTimer = null;
    this.clearTimer = null;
    this.latest.set(null);
    this.history.set([]);
    this.socket?.close();
    this.socket = null;
  }

  triggerReminderCheck() {
    if (!this.auth.getToken() || (typeof navigator !== 'undefined' && !navigator.onLine)) return;
    this.api.checkReminders().subscribe({ error: () => {} });
  }

  async requestBrowserPermission(): Promise<NotificationPermission | 'unsupported'> {
    if (typeof window === 'undefined' || !('Notification' in window)) return 'unsupported';
    if (Notification.permission === 'granted') return 'granted';
    return await Notification.requestPermission();
  }

  dismiss() {
    this.latest.set(null);
    if (this.clearTimer) clearTimeout(this.clearTimer);
    this.clearTimer = null;
  }

  setHistory(items: UserNotification[]) {
    const merged = new Map<number, UserNotification>();
    for (const item of [...this.history(), ...items]) {
      if (item.id) merged.set(item.id, item);
    }
    this.history.set([...merged.values()].sort((a, b) => (b.id || 0) - (a.id || 0)).slice(0, 50));
  }

  markAllRead() {
    this.history.update((items) => items.map((item) => ({ ...item, is_read: true })));
    this.api.markNotificationsRead().subscribe({ error: () => this.loadHistory() });
  }

  loadHistory() {
    this.api.getNotifications().subscribe({ next: (items) => this.setHistory(items) });
  }

  private openSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const socket = new WebSocket(`${protocol}//${window.location.host}/ws/notifications`);
    this.socket = socket;

    socket.onopen = () => {
      const token = this.auth.getToken();
      if (token) socket.send(JSON.stringify({ type: 'auth', token }));
    };
    socket.onmessage = (event) => {
      try {
        const notification = JSON.parse(event.data) as UserNotification;
        const supported = new Set([
          'request_reviewed',
          'request_created',
          'schedule_changed',
          'shift_reminder',
          'payslip_disputed',
          'payslip_resolved',
          'payroll_close_due',
          'payroll_payday',
        ]);
        if (!supported.has(notification.type)) return;
        if (notification.id && this.history().some((item) => item.id === notification.id)) return;
        this.history.update((items) => [{ ...notification, is_read: false }, ...items].slice(0, 50));
        this.latest.set(notification);
        if (
          notification.type === 'shift_reminder' &&
          typeof window !== 'undefined' &&
          'Notification' in window &&
          Notification.permission === 'granted'
        ) {
          new Notification('Nhắc chấm công · TimeKeep Pro', { body: notification.message });
        }
        if (this.clearTimer) clearTimeout(this.clearTimer);
        this.clearTimer = setTimeout(() => this.latest.set(null), 12000);
      } catch {
        // Ignore non-JSON or malformed notification frames.
      }
    };
    socket.onclose = () => {
      if (this.socket === socket) this.socket = null;
      if (this.active) this.reconnectTimer = setTimeout(() => this.openSocket(), 3000);
    };
    socket.onerror = () => socket.close();
  }
}
