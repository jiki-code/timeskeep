import { Component, EventEmitter, OnInit, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../services/auth.service';

@Component({
  selector: 'app-register',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="auth-shell">
      <div class="card reg-card">
        <div class="reg-banner">
          <div class="hero-icon">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/>
            </svg>
          </div>
          <div>
            <h1 style="margin:0;font-size:20px;">Đăng Ký Tài Khoản Mới</h1>
            <p style="margin:4px 0 0;opacity:0.85;font-size:13px;">
              Tạo tài khoản công nhân để bắt đầu chấm công ngay
            </p>
          </div>
        </div>

        <div class="reg-content">
          <div class="account-hint">
            <span class="hint-icon">☎</span>
            <span><strong>Số điện thoại là tài khoản đăng nhập của bạn.</strong> Hãy dùng số đang hoạt động.</span>
          </div>
          <div *ngIf="error()" class="alert alert-error">{{ error() }}</div>

          <form (ngSubmit)="submit()">
            <div class="form-grid">
              <div class="field">
                <label>Họ và tên *</label>
                <input [(ngModel)]="form.full_name" name="full_name" placeholder="Nguyễn Văn A" required />
              </div>
              <div class="field">
                <label>Mã nhân viên (để trống tự cấp)</label>
                <input [(ngModel)]="form.employee_code" name="employee_code" placeholder="vd: CN008" />
              </div>
            </div>

            <div class="field">
              <label for="register-phone">Số điện thoại *</label>
              <input id="register-phone" [(ngModel)]="form.phone" name="phone" type="tel" inputmode="tel" autocomplete="tel" placeholder="0912 345 678" required minlength="9" />
              <small class="field-help">Bạn sẽ dùng số này để đăng nhập lần sau.</small>
            </div>

            <div class="form-grid">
              <div class="field">
                <label>Mật khẩu *</label>
                <div class="password-control">
                  <input [(ngModel)]="form.password" name="password" [type]="showPassword ? 'text' : 'password'" placeholder="Tối thiểu 4 ký tự" required />
                  <button type="button" class="password-toggle" (click)="showPassword = !showPassword" [attr.aria-label]="showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" [attr.aria-pressed]="showPassword">
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path *ngIf="showPassword" d="m3 3 18 18"/></svg>
                  </button>
                </div>
              </div>
              <div class="field">
                <label>Nhập lại mật khẩu *</label>
                <div class="password-control">
                  <input [(ngModel)]="confirmPassword" name="confirmPassword" [type]="showConfirmPassword ? 'text' : 'password'" placeholder="Nhập lại mật khẩu" required />
                  <button type="button" class="password-toggle" (click)="showConfirmPassword = !showConfirmPassword" [attr.aria-label]="showConfirmPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" [attr.aria-pressed]="showConfirmPassword">
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path *ngIf="showConfirmPassword" d="m3 3 18 18"/></svg>
                  </button>
                </div>
              </div>
            </div>

            <div class="form-grid">
              <div class="field">
                <label>Tổ / Nhóm</label>
                <select [(ngModel)]="form.team_id" name="team_id">
                  <option *ngFor="let t of teams()" [ngValue]="t.id">{{ t.name }}</option>
                </select>
              </div>
              <div class="field">
                <label>Ca mặc định</label>
                <select [(ngModel)]="form.shift_id" name="shift_id">
                  <option *ngFor="let s of shifts()" [ngValue]="s.id">{{ s.name }} ({{ s.start_time }}-{{ s.end_time }})</option>
                </select>
              </div>
            </div>

            <label class="consent-row">
              <input type="checkbox" [(ngModel)]="form.consent_accepted" name="consent" />
              <span>Tôi đồng ý cho hệ thống ghi nhận vị trí GPS tại thời điểm chấm công.</span>
            </label>

            <button class="btn btn-primary" style="width:100%;height:46px;" [disabled]="loading()">
              {{ loading() ? 'Đang tạo tài khoản...' : 'Đăng ký & Vào ứng dụng' }}
            </button>
          </form>

          <div class="switch-row">
            Đã có tài khoản?
            <button type="button" class="link-btn" (click)="backToLogin.emit()">← Quay lại đăng nhập</button>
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
      padding: 16px;
    }
    .reg-card {
      width: 100%;
      max-width: 600px;
      padding: 0;
      overflow: hidden;
      border-radius: 22px;
      box-shadow: var(--shadow-md);
    }
    .reg-content { padding: 24px; }
    .reg-banner {
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 55%, #2563eb 100%);
      color: #fff;
      padding: 22px 24px;
      display: flex;
      align-items: center;
      gap: 14px;
    }
    .hero-icon {
      width: 46px;
      height: 46px;
      border-radius: 14px;
      background: rgba(255, 255, 255, 0.16);
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .consent-row {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      font-size: 13px;
      color: var(--muted);
      margin-bottom: 16px;
      cursor: pointer;
    }
    .account-hint {
      display: flex;
      align-items: flex-start;
      gap: 10px;
      padding: 12px 14px;
      margin-bottom: 18px;
      border: 1px solid #bfdbfe;
      border-radius: 14px;
      background: linear-gradient(135deg, #eff6ff, #f5f3ff);
      color: #475569;
      font-size: 13px;
      line-height: 1.5;
    }
    .account-hint strong { color: #1e3a8a; }
    .hint-icon {
      display: grid;
      place-items: center;
      width: 28px;
      height: 28px;
      flex: 0 0 28px;
      border-radius: 9px;
      background: #dbeafe;
      color: #1d4ed8;
      font-size: 16px;
    }
    .field-help { color: var(--muted); font-size: 12px; }
    .switch-row {
      margin-top: 16px;
      text-align: center;
      font-size: 14px;
      color: var(--muted);
    }
    .link-btn {
      background: none;
      border: none;
      color: var(--primary);
      font-weight: 700;
      cursor: pointer;
      padding: 0 4px;
      font-size: 14px;
    }
    @media (max-width: 560px) {
      .auth-shell { align-items: flex-start; padding: 12px; }
      .reg-banner { padding: 18px; align-items: flex-start; }
      .reg-content { padding: 18px; }
      .reg-banner h1 { font-size: 18px !important; }
    }
  `],
})
export class RegisterComponent implements OnInit {
  @Output() backToLogin = new EventEmitter<void>();

  teams = signal<{ id: number; name: string }[]>([]);
  shifts = signal<{ id: number; name: string; start_time: string; end_time: string }[]>([]);
  loading = signal(false);
  error = signal('');
  confirmPassword = '';
  showPassword = false;
  showConfirmPassword = false;

  form = {
    full_name: '',
    employee_code: '',
    phone: '',
    password: '',
    role: 'worker' as const,
    team_id: 1 as number | null,
    shift_id: 1 as number | null,
    consent_accepted: true,
  };

  constructor(private auth: AuthService) {}

  ngOnInit() {
    this.auth.getRegisterOptions().subscribe({
      next: (res) => {
        this.teams.set(res.teams);
        this.shifts.set(res.shifts);
        if (res.teams.length) this.form.team_id = res.teams[0].id;
        if (res.shifts.length) this.form.shift_id = res.shifts[0].id;
      },
    });
  }

  submit() {
    this.error.set('');
    const digits = this.form.phone.replace(/\D/g, '');
    if (digits.length < 9 || digits.length > 15) {
      this.error.set('Vui lòng nhập số điện thoại hợp lệ (9–15 chữ số)');
      return;
    }
    if (this.form.password !== this.confirmPassword) {
      this.error.set('Mật khẩu nhập lại không khớp');
      return;
    }
    this.loading.set(true);
    this.auth.register(this.form).subscribe({
      next: () => this.loading.set(false),
      error: () => {
        this.loading.set(false);
      },
    });
  }
}
