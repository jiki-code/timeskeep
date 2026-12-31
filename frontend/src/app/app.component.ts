import { Component, computed, effect, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { provideFlatpickrDefaults } from 'angularx-flatpickr';
import { Vietnamese } from 'flatpickr/dist/l10n/vn';
import { AuthService } from './services/auth.service';
import { LoginComponent } from './components/login.component';
import { WorkerComponent } from './components/worker.component';
import { LeaderComponent } from './components/leader.component';
import { AdminComponent } from './components/admin.component';
import { ToastService } from './services/toast.service';
import { ApiService } from './services/api.service';
import { vietnamDateString } from './utils/date-utils';
import { NotificationsService } from './services/notifications.service';
import { OfflinePunchService } from './services/offline-punch.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule, LoginComponent, WorkerComponent, LeaderComponent, AdminComponent],
  providers: [provideFlatpickrDefaults({ locale: Vietnamese, disableMobile: true })],
  template: `
    <app-login *ngIf="!auth.user()" />

    <div *ngIf="auth.user() as u">
      <header class="topbar">
        <div class="container topbar-inner">
          <div class="topbar-left">
            <div class="brand-mark">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/>
              </svg>
            </div>
            <div>
              <div class="topbar-title">TimeKeep Pro <span class="ver-pill">v1.0</span></div>
              <div class="topbar-sub">Chấm công thông minh & Lịch làm việc</div>
            </div>
          </div>

          <div class="topbar-right">
            <div class="notification-wrap">
              <button class="notification-button" type="button" (click)="toggleNotifications()" [attr.aria-expanded]="notificationPanelOpen" aria-label="Thông báo">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>
                </svg>
                <span *ngIf="notificationCount() > 0" class="notification-badge">{{ notificationCount() > 99 ? '99+' : notificationCount() }}</span>
              </button>
              <section *ngIf="notificationPanelOpen" class="notification-panel" aria-label="Danh sách thông báo">
                <div class="notification-panel-head">
                  <strong>Thông báo</strong>
                  <div style="display:flex;align-items:center;gap:6px;">
                    <button *ngIf="canAskBrowserNotif()" type="button" class="btn btn-outline btn-sm" style="font-size:11px;padding:4px 8px;" (click)="enableBrowserNotifications()">Bật nhắc nhở</button>
                    <button type="button" (click)="notificationPanelOpen = false" aria-label="Đóng">×</button>
                  </div>
                </div>
                <article *ngIf="announcement() as item" class="notification-panel-item announcement-item">
                  <span class="notification-item-dot"></span><div><strong>Thông báo chung · {{ item.announcement_date }}</strong><b>{{ item.title }}</b><p>{{ item.message }}</p></div>
                </article>
                <article *ngFor="let item of notifications.history().slice(0, 10)" class="notification-panel-item">
                  <span class="notification-item-dot" [class.read-dot]="item.is_read"></span><div><strong>{{ notificationTitle(item.type) }}</strong><p>{{ item.message }}</p><small>{{ item.created_at || item.work_date || item.target_date }}</small></div>
                </article>
                <div *ngIf="!announcement() && !notifications.history().length" class="notification-empty">Chưa có thông báo mới.</div>
              </section>
            </div>
            <div class="user-chip">
              <div class="avatar">{{ initials(u.full_name) }}</div>
              <div class="user-meta">
                <div class="user-name">{{ u.full_name }}</div>
                <div class="user-role">
                  {{ u.employee_code }} • {{ roleLabel(u.role) }}
                  <span *ngIf="u.team_name">• {{ u.team_name }}</span>
                </div>
              </div>
            </div>
            <button class="btn btn-outline btn-sm" (click)="openPasswordDialog()" title="Đổi mật khẩu">Đổi mật khẩu</button>
            <button class="btn btn-outline btn-sm" (click)="auth.logout()" title="Đăng xuất">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>
              </svg>
              <span class="hide-xs">Đăng xuất</span>
            </button>
          </div>
        </div>
      </header>

      <div *ngIf="passwordDialogOpen" class="password-backdrop" (click)="closePasswordDialog()">
        <section class="password-dialog" role="dialog" aria-modal="true" aria-labelledby="password-title" (click)="$event.stopPropagation()">
          <h2 id="password-title">Đổi mật khẩu</h2>
          <p>Nhập mật khẩu hiện tại và mật khẩu mới của bạn.</p>
          <div *ngIf="passwordError" class="alert alert-error">{{ passwordError }}</div>
          <div *ngIf="passwordMessage" class="alert alert-success">{{ passwordMessage }}</div>
          <form (ngSubmit)="changePassword()">
            <label>Mật khẩu hiện tại<div class="password-control"><input [(ngModel)]="passwordForm.current" name="currentPassword" [type]="showCurrentPassword ? 'text' : 'password'" autocomplete="current-password" required /><button type="button" class="password-toggle" (click)="showCurrentPassword = !showCurrentPassword" [attr.aria-label]="showCurrentPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" [attr.aria-pressed]="showCurrentPassword"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path *ngIf="showCurrentPassword" d="m3 3 18 18"/></svg></button></div></label>
            <label>Mật khẩu mới<div class="password-control"><input [(ngModel)]="passwordForm.next" name="newPassword" [type]="showNewPassword ? 'text' : 'password'" minlength="4" autocomplete="new-password" required /><button type="button" class="password-toggle" (click)="showNewPassword = !showNewPassword" [attr.aria-label]="showNewPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" [attr.aria-pressed]="showNewPassword"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path *ngIf="showNewPassword" d="m3 3 18 18"/></svg></button></div></label>
            <label>Nhập lại mật khẩu mới<div class="password-control"><input [(ngModel)]="passwordForm.confirm" name="confirmPassword" [type]="showConfirmPassword ? 'text' : 'password'" minlength="4" autocomplete="new-password" required /><button type="button" class="password-toggle" (click)="showConfirmPassword = !showConfirmPassword" [attr.aria-label]="showConfirmPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" [attr.aria-pressed]="showConfirmPassword"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path *ngIf="showConfirmPassword" d="m3 3 18 18"/></svg></button></div></label>
            <div class="password-actions">
              <button type="button" class="btn btn-outline" (click)="closePasswordDialog()">Hủy</button>
              <button type="submit" class="btn btn-primary" [disabled]="passwordSaving">{{ passwordSaving ? 'Đang lưu…' : 'Lưu mật khẩu mới' }}</button>
            </div>
          </form>
        </section>
      </div>

      <main class="container" style="padding-top:20px;padding-bottom:44px;">
        <app-worker *ngIf="u.role === 'worker'" />
        <app-leader *ngIf="u.role === 'leader'" />
        <app-admin *ngIf="u.role === 'admin'" />
      </main>
    </div>

    <div *ngIf="announcementPopup() as item" class="announcement-backdrop" role="presentation">
      <section class="announcement-dialog" role="dialog" aria-modal="true" aria-labelledby="announcement-title">
        <div class="announcement-kicker">THÔNG BÁO CHUNG · {{ item.announcement_date }}</div>
        <h2 id="announcement-title">{{ item.title }}</h2>
        <p>{{ item.message }}</p>
        <button class="btn btn-primary" (click)="dismissAnnouncement()">Đã hiểu</button>
      </section>
    </div>

    <div class="toast-stack" aria-live="polite" aria-relevant="additions text">
      <article *ngFor="let item of toast.items(); trackBy: trackToast" class="app-toast" [class.toast-error]="item.kind === 'error'" [class.toast-info]="item.kind === 'info'" [attr.role]="item.kind === 'error' ? 'alert' : 'status'">
        <span class="toast-mark" aria-hidden="true">{{ item.kind === 'error' ? '!' : item.kind === 'success' ? '✓' : 'i' }}</span>
        <span class="toast-message">{{ item.message }}</span>
        <button type="button" class="toast-close" aria-label="Đóng thông báo" (click)="toast.dismiss(item.id)">×</button>
      </article>
    </div>
  `,
  styles: [`
    .topbar {
      background: rgba(255, 255, 255, 0.85);
      backdrop-filter: blur(14px);
      border-bottom: 1px solid rgba(226, 232, 240, 0.9);
      position: sticky;
      top: 0;
      z-index: 30;
    }
    .topbar-inner {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding-top: 10px;
      padding-bottom: 10px;
    }
    .topbar-left {
      display: flex;
      align-items: center;
      gap: 11px;
    }
    .brand-mark {
      width: 40px;
      height: 40px;
      border-radius: 12px;
      background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
      color: #fff;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 4px 12px rgba(37, 99, 235, 0.28);
      flex-shrink: 0;
    }
    .topbar-title {
      font-weight: 800;
      font-size: 16px;
      color: var(--text);
      letter-spacing: -0.02em;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .ver-pill {
      font-size: 10.5px;
      font-weight: 700;
      background: #eff6ff;
      color: #2563eb;
      padding: 2px 7px;
      border-radius: 999px;
    }
    .topbar-sub {
      font-size: 12px;
      color: var(--muted);
    }
    .topbar-right {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .notification-wrap { position:relative; }
    .notification-button { position:relative;width:40px;height:40px;display:grid;place-items:center;border:1px solid var(--border);border-radius:12px;background:#fff;color:#475569;cursor:pointer; }
    .notification-button:hover { background:#f8fafc;color:#1d4ed8; }
    .notification-badge { position:absolute;top:-5px;right:-5px;min-width:18px;height:18px;padding:0 4px;display:grid;place-items:center;border:2px solid #fff;border-radius:999px;background:#dc2626;color:#fff;font-size:10px;font-weight:800;line-height:1; }
    .notification-panel { position:absolute;top:calc(100% + 10px);right:0;z-index:80;width:min(360px,calc(100vw - 28px));max-height:min(70vh,520px);overflow:auto;border:1px solid var(--border);border-radius:15px;background:#fff;box-shadow:0 18px 48px rgba(15,23,42,.18); }
    .notification-panel-head { position:sticky;top:0;display:flex;align-items:center;justify-content:space-between;padding:12px 14px;border-bottom:1px solid var(--border);background:#fff; }
    .notification-panel-head button { border:0;background:transparent;color:var(--muted);font-size:22px;cursor:pointer; }
    .notification-panel-item { display:flex;gap:10px;padding:12px 14px;border-bottom:1px solid #eef2f7; }
    .notification-item-dot { flex:0 0 8px;width:8px;height:8px;margin-top:6px;border-radius:50%;background:#ef4444; }
    .notification-item-dot.read-dot { background:#cbd5e1; }
    .notification-panel-item div { min-width:0;display:grid;gap:3px; }
    .notification-panel-item strong { color:#475569;font-size:11px; }
    .notification-panel-item b { font-size:13px; }
    .notification-panel-item p { margin:0;color:#334155;font-size:12px;line-height:1.45;white-space:pre-wrap; }
    .notification-panel-item small { color:var(--muted);font-size:10px; }
    .announcement-item { background:#f8fbff; }
    .notification-empty { padding:24px 14px;color:var(--muted);text-align:center;font-size:13px; }
    .user-chip {
      display: flex;
      align-items: center;
      gap: 9px;
      padding: 4px 10px 4px 4px;
      background: #f8fafc;
      border: 1px solid var(--border);
      border-radius: 12px;
    }
    .avatar {
      width: 32px;
      height: 32px;
      border-radius: 9px;
      background: linear-gradient(135deg, #0ea5e9 0%, #2563eb 100%);
      color: #fff;
      font-weight: 800;
      font-size: 12px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .user-name {
      font-size: 13px;
      font-weight: 700;
      line-height: 1.2;
    }
    .user-role {
      font-size: 11.5px;
      color: var(--muted);
    }
    .password-backdrop { position:fixed;inset:0;z-index:100;display:grid;place-items:center;padding:18px;background:rgba(15,23,42,.55);backdrop-filter:blur(3px); }
    .password-dialog { width:min(100%,440px);padding:24px;border:1px solid var(--border);border-radius:18px;background:#fff;box-shadow:0 24px 70px rgba(15,23,42,.25); }
    .password-dialog h2 { margin:0;font-size:21px; }
    .password-dialog p { margin:7px 0 18px;color:var(--muted);font-size:13px; }
    .password-dialog form { display:grid;gap:12px; }
    .password-dialog label { display:grid;gap:6px;color:var(--text);font-size:12px;font-weight:700; }
    .password-dialog input { min-height:40px;padding:8px 10px;border:1px solid var(--border);border-radius:9px;font:inherit; }
    .password-dialog .password-control { width:100%; }
    .password-dialog .password-control input { padding-right:42px; }
    .password-actions { display:flex;justify-content:flex-end;gap:8px;margin-top:8px; }
    .toast-stack { position:fixed;top:14px;right:16px;z-index:3000;display:grid;gap:10px;width:min(390px,calc(100vw - 28px));pointer-events:none; }
    .announcement-backdrop { position:fixed;inset:0;z-index:2500;display:grid;place-items:center;padding:18px;background:rgba(15,23,42,.52);backdrop-filter:blur(3px); }
    .announcement-dialog { width:min(100%,520px);padding:26px;border:1px solid #bfdbfe;border-radius:20px;background:#fff;box-shadow:0 24px 72px rgba(15,23,42,.28); }
    .announcement-kicker { margin-bottom:9px;color:#2563eb;font-size:11px;font-weight:800;letter-spacing:.08em; }
    .announcement-dialog h2 { margin:0;font-size:22px;line-height:1.3; }
    .announcement-dialog p { margin:14px 0 22px;color:#334155;white-space:pre-wrap;line-height:1.65; }
    .app-toast { display:flex;align-items:flex-start;gap:10px;padding:13px 12px;border:1px solid #bbf7d0;border-radius:13px;background:rgba(255,255,255,.98);box-shadow:0 12px 34px rgba(15,23,42,.18);color:#166534;font-size:13px;font-weight:650;line-height:1.45;pointer-events:auto;animation:toast-enter .2s ease-out; }
    .app-toast.toast-error { border-color:#fecaca;color:#b91c1c; }
    .app-toast.toast-info { border-color:#bfdbfe;color:#1d4ed8; }
    .toast-mark { flex:0 0 21px;width:21px;height:21px;display:grid;place-items:center;border-radius:50%;background:#dcfce7;font-size:12px;font-weight:850; }
    .toast-error .toast-mark { background:#fee2e2; }
    .toast-info .toast-mark { background:#dbeafe; }
    .toast-message { flex:1; }
    .toast-close { width:22px;height:22px;flex:0 0 22px;padding:0;border:0;border-radius:7px;background:transparent;color:currentColor;font-size:20px;line-height:1;cursor:pointer;opacity:.65; }
    .toast-close:hover { background:rgba(15,23,42,.06);opacity:1; }
    @keyframes toast-enter { from { opacity:0;transform:translateY(-8px); } to { opacity:1;transform:translateY(0); } }
    @media (max-width: 640px) {
      .user-meta, .topbar-sub, .hide-xs { display: none; }
      .user-chip { padding: 3px; }
    }
  `],
})
export class AppComponent {
  announcement = signal<any | null>(null);
  announcementSeen = signal(true);
  announcementPopup = computed(() => this.announcementSeen() ? null : this.announcement());
  notificationPanelOpen = false;
  notificationCount = computed(() => this.notifications.unreadCount() + (this.announcementPopup() ? 1 : 0));
  passwordDialogOpen = false;
  passwordSaving = false;
  passwordError = '';
  passwordMessage = '';
  passwordForm = { current: '', next: '', confirm: '' };
  showCurrentPassword = false;
  showNewPassword = false;
  showConfirmPassword = false;

  constructor(
    public auth: AuthService,
    public toast: ToastService,
    private api: ApiService,
    public notifications: NotificationsService,
    private offline: OfflinePunchService
  ) {
    effect(() => {
      const user = this.auth.user();
      this.notificationPanelOpen = false;
      if (!user || user.role === 'admin') {
        this.announcement.set(null);
        this.announcementSeen.set(true);
      } else {
        const userId = user.id;
        this.announcement.set(null);
        this.api.getTodayAnnouncement().subscribe({
          next: (item) => {
            if (!item) {
              this.announcement.set(null);
              this.announcementSeen.set(true);
              return;
            }
            const seenKey = this.announcementSeenKey(userId, item.announcement_date);
            this.announcementSeen.set(localStorage.getItem(seenKey) === '1');
            this.announcement.set(item);
          },
        });
      }
      if (user) {
        this.notifications.connect();
        this.notifications.loadHistory();
        void this.offline.refreshQueue().then(() => this.offline.syncPending(true));
      } else {
        this.notifications.disconnect();
      }
    }, { allowSignalWrites: true });
  }

  private announcementSeenKey(userId: number, date: string) {
    return `tk_announcement_seen:${userId}:${date}`;
  }

  dismissAnnouncement() {
    const user = this.auth.user();
    const item = this.announcement();
    if (user && item) localStorage.setItem(this.announcementSeenKey(user.id, item.announcement_date), '1');
    this.announcementSeen.set(true);
  }

  toggleNotifications() {
    this.notificationPanelOpen = !this.notificationPanelOpen;
    if (!this.notificationPanelOpen) return;
    this.notifications.markAllRead();
    const user = this.auth.user();
    const item = this.announcement();
    if (user && item) localStorage.setItem(this.announcementSeenKey(user.id, item.announcement_date), '1');
    this.announcementSeen.set(true);
  }

  notificationTitle(type: string) {
    const map: Record<string, string> = {
      schedule_changed: 'Lịch làm việc thay đổi',
      request_reviewed: 'Đơn yêu cầu được cập nhật',
      request_created: 'Có đơn mới cần duyệt',
      shift_reminder: 'Nhắc chấm công ca làm',
      payslip_disputed: 'Phản hồi sai lệch phiếu lương',
      payslip_resolved: 'Admin đã xử lý phản hồi lương',
      payroll_close_due: 'Đến hạn chốt lương tháng',
      payroll_payday: 'Lịch trả lương tháng',
    };
    return map[type] || 'Thông báo';
  }

  canAskBrowserNotif() {
    return typeof window !== 'undefined' && 'Notification' in window && Notification.permission === 'default';
  }

  async enableBrowserNotifications() {
    const result = await this.notifications.requestBrowserPermission();
    if (result === 'granted') {
      this.toast.show('success', 'Đã bật thông báo nhắc chấm công trên trình duyệt');
    } else if (result === 'denied') {
      this.toast.show('error', 'Trình duyệt đã chặn quyền thông báo');
    }
  }

  trackToast(_index: number, item: { id: number }) { return item.id; }

  openPasswordDialog() {
    this.passwordError = '';
    this.passwordMessage = '';
    this.passwordDialogOpen = true;
  }

  closePasswordDialog() {
    if (this.passwordSaving) return;
    this.passwordDialogOpen = false;
    this.passwordForm = { current: '', next: '', confirm: '' };
    this.showCurrentPassword = false;
    this.showNewPassword = false;
    this.showConfirmPassword = false;
  }

  changePassword() {
    this.passwordError = '';
    this.passwordMessage = '';
    if (this.passwordForm.next !== this.passwordForm.confirm) {
      this.passwordError = 'Mật khẩu mới nhập lại chưa khớp';
      return;
    }
    if (this.passwordForm.next.length < 4) {
      this.passwordError = 'Mật khẩu mới cần ít nhất 4 ký tự';
      return;
    }
    this.passwordSaving = true;
    this.auth.changePassword(this.passwordForm.current, this.passwordForm.next).subscribe({
      next: () => {
        this.passwordSaving = false;
        this.passwordMessage = '';
        this.passwordForm = { current: '', next: '', confirm: '' };
        this.closePasswordDialog();
      },
      error: () => {
        this.passwordSaving = false;
        this.passwordError = '';
      },
    });
  }

  roleLabel(role: string) {
    if (role === 'admin') return 'Admin';
    if (role === 'leader') return 'Nhóm trưởng';
    return 'Công nhân';
  }

  initials(name: string) {
    const parts = (name || '').trim().split(/\s+/);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }
    return (name || 'U').slice(0, 2).toUpperCase();
  }
}
