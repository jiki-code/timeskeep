import { Component, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../services/auth.service';
import { RegisterComponent } from './register.component';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [CommonModule, FormsModule, RegisterComponent],
  template: `
    <app-register *ngIf="showRegister()" (backToLogin)="showRegister.set(false)" />

    <div *ngIf="!showRegister()" class="auth-shell">
      <div class="auth-container">
        <div class="auth-hero">
          <div class="hero-top">
            <div class="hero-icon">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/>
              </svg>
            </div>
            <span class="hero-badge">TimeKeep Pro</span>
          </div>
          <h1>Chấm công 1 chạm,<br>quản lý ca minh bạch</h1>
          <p>Dành cho nhà máy & công trường: công nhân chấm nhanh trên điện thoại, nhóm trưởng duyệt tại chỗ, admin xuất bảng công Excel.</p>
          <div class="feature-pills">
            <span>GPS & QR động 30s</span>
            <span>Duyệt phép 2 cấp</span>
            <span>Xuất Excel tính lương</span>
          </div>
        </div>

        <div class="card auth-card">
          <div class="login-heading">
            <div class="heading-mark">✦</div>
            <div>
              <h2 style="margin:0 0 4px;font-size:20px;">Chào mừng trở lại</h2>
              <p style="margin:0;font-size:13.5px;color:var(--muted);">Đăng nhập để tiếp tục ca làm việc của bạn</p>
            </div>
          </div>

          <div *ngIf="error()" class="alert alert-error">{{ error() }}</div>

          <form (ngSubmit)="submit()">
            <div class="field">
              <label>Số điện thoại hoặc tài khoản</label>
              <input [(ngModel)]="username" name="username" type="tel" inputmode="tel" autocomplete="username" placeholder="Nhập số điện thoại đã đăng ký" required />
            </div>
            <div class="field">
              <label>Mật khẩu</label>
              <div class="password-control">
                <input [(ngModel)]="password" name="password" [type]="showPassword ? 'text' : 'password'" placeholder="••••••" required />
                <button type="button" class="password-toggle" (click)="showPassword = !showPassword" [attr.aria-label]="showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" [attr.aria-pressed]="showPassword">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path *ngIf="showPassword" d="m3 3 18 18"/></svg>
                </button>
              </div>
            </div>
            <button class="btn btn-primary" style="width:100%;height:46px;" [disabled]="loading()">
              {{ loading() ? 'Đang đăng nhập...' : 'Đăng nhập ngay' }}
            </button>
          </form>

          <div class="switch-row">
          
          </div>

          <div class="demo-box">
            <div class="demo-title">Dùng thử nhanh 1 chạm (Mật khẩu: 123456)</div>
            <div class="demo-cards">
              <button type="button" class="demo-role-btn" (click)="quickLogin('worker1', 'dev-worker-01')">
                <span class="role-dot" style="background:#2563eb;"></span>
                <div>
                  <div class="role-name">Công nhân</div>
                  <div class="role-user">worker1</div>
                </div>
              </button>
              <button type="button" class="demo-role-btn" (click)="quickLogin('leader1', 'dev-leader-01')">
                <span class="role-dot" style="background:#d97706;"></span>
                <div>
                  <div class="role-name">Nhóm trưởng</div>
                  <div class="role-user">leader1</div>
                </div>
              </button>
              <button type="button" class="demo-role-btn" (click)="quickLogin('admin', 'dev-admin-01')">
                <span class="role-dot" style="background:#16a34a;"></span>
                <div>
                  <div class="role-name">Admin</div>
                  <div class="role-user">admin</div>
                </div>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .auth-shell {
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }
    .auth-container {
      width: 100%;
      max-width: 920px;
      display: grid;
      grid-template-columns: 1fr 1.05fr;
      gap: 20px;
      align-items: stretch;
    }
    .auth-hero {
      background: linear-gradient(145deg, #0f172a 0%, #1e3a8a 52%, #2563eb 100%);
      color: #fff;
      border-radius: 22px;
      padding: 32px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      box-shadow: 0 20px 40px -15px rgba(30, 58, 138, 0.45);
      position: relative;
      overflow: hidden;
    }
    .auth-hero::after {
      content: '';
      position: absolute;
      width: 240px;
      height: 240px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.08);
      bottom: -80px;
      right: -70px;
    }
    .hero-top {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .hero-icon {
      width: 44px;
      height: 44px;
      border-radius: 13px;
      background: rgba(255, 255, 255, 0.16);
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .hero-badge {
      font-weight: 700;
      font-size: 15px;
      letter-spacing: -0.01em;
    }
    .auth-hero h1 {
      font-size: 28px;
      line-height: 1.25;
      margin: 24px 0 12px;
      letter-spacing: -0.02em;
    }
    .auth-hero p {
      font-size: 14px;
      line-height: 1.6;
      color: rgba(255, 255, 255, 0.82);
      margin: 0 0 24px;
    }
    .feature-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      position: relative;
      z-index: 1;
    }
    .feature-pills span {
      font-size: 12px;
      font-weight: 600;
      padding: 6px 12px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.14);
      border: 1px solid rgba(255, 255, 255, 0.18);
    }
    .auth-card {
      margin-bottom: 0;
      padding: 30px;
      border-radius: 22px;
      box-shadow: var(--shadow-md);
    }
    .login-heading {
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 20px;
    }
    .heading-mark {
      display: grid;
      place-items: center;
      width: 42px;
      height: 42px;
      flex: 0 0 42px;
      border-radius: 14px;
      color: #fff;
      font-size: 20px;
      background: linear-gradient(135deg, #2563eb, #6366f1);
      box-shadow: 0 8px 18px rgba(37, 99, 235, .22);
    }
    .switch-row {
      margin-top: 14px;
      text-align: center;
      font-size: 13.5px;
      color: var(--muted);
    }
    .link-btn {
      background: none;
      border: none;
      color: var(--primary);
      font-weight: 700;
      cursor: pointer;
      font-size: 13.5px;
      padding: 0 4px;
    }
    .demo-box {
      margin-top: 20px;
      padding-top: 16px;
      border-top: 1px dashed var(--border);
    }
    .demo-title {
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 10px;
      font-weight: 600;
    }
    .demo-cards {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
    }
    .demo-role-btn {
      display: flex;
      align-items: center;
      gap: 8px;
      text-align: left;
      padding: 10px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: #f8fafc;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    .demo-role-btn:hover {
      background: #fff;
      border-color: var(--primary);
      box-shadow: var(--shadow-sm);
    }
    .role-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      flex-shrink: 0;
    }
    .role-name { font-size: 12.5px; font-weight: 700; color: var(--text); }
    .role-user { font-size: 11px; color: var(--muted); }
    @media (max-width: 820px) {
      .auth-container { grid-template-columns: 1fr; max-width: 480px; }
      .auth-hero { padding: 22px; }
      .auth-hero h1 { font-size: 22px; margin: 14px 0 8px; }
      .demo-cards { grid-template-columns: 1fr; }
    }
  `],
})
export class LoginComponent {
  username = '';
  password = '';
  showPassword = false;
  loading = signal(false);
  error = signal('');
  showRegister = signal(false);

  constructor(private auth: AuthService) {}

  submit(overrideDeviceId?: string) {
    this.error.set('');
    this.loading.set(true);
    this.auth.login(this.username, this.password, overrideDeviceId).subscribe({
      next: () => this.loading.set(false),
      error: () => {
        this.loading.set(false);
      },
    });
  }

  quickLogin(user: string, devId: string) {
    this.username = user;
    this.password = '123456';
    this.submit(devId);
  }
}
