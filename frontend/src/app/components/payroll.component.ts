import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../services/api.service';
import { AuthService } from '../services/auth.service';
import { DatePickerComponent } from './date-picker.component';
import { vietnamMonthString } from '../utils/date-utils';

@Component({
  selector: 'app-payroll',
  standalone: true,
  imports: [CommonModule, FormsModule, DatePickerComponent],
  template: `
    <div class="card payroll-card">
      <div class="payroll-head">
        <div>
          <span class="eyebrow">TỔNG HỢP THU NHẬP</span>
          <h2>Bảng lương nhân viên</h2>
          <p>Lương công = lương tháng ÷ 26 ngày ÷ 8 giờ × giờ đã làm. Cộng phụ cấp, trừ khấu trừ.</p>
        </div>
        <div class="month-picker field">
          <label for="payroll-month">Tháng tính lương</label>
          <app-date-picker mode="month" [(ngModel)]="month" (ngModelChange)="load()" ariaLabel="Tháng tính lương" />
        </div>
      </div>

      <div class="period-bar">
        <span class="period-status" [class.closed]="period().status === 'closed'">{{ periodLabel() }}</span>
        <span *ngIf="schedule() as sch" class="badge badge-info">
          Chốt lương: {{ sch.close_date }} (ngày {{ sch.close_day }}) · Trả lương: {{ sch.pay_date }} (ngày {{ sch.pay_day }})
        </span>
        <span *ngIf="auth.user()?.role === 'leader' && teamReviewed()" class="employee-meta">Nhóm đã xác nhận chấm công</span>
        <button *ngIf="auth.user()?.role === 'leader' && period().status !== 'closed' && !teamReviewed()" class="btn btn-primary btn-sm" (click)="reviewTeam()">Gửi admin duyệt</button>
        <button *ngIf="auth.user()?.role === 'admin' && period().status === 'pending_admin'" class="btn btn-success btn-sm" (click)="closePeriod()">Duyệt và chốt kỳ lương</button>
        <div *ngIf="auth.user()?.role === 'admin' && period().status === 'closed'" class="reopen-box">
          <input [(ngModel)]="reopenReason" placeholder="Lý do mở lại kỳ" aria-label="Lý do mở lại kỳ lương" />
          <button class="btn btn-danger btn-sm" [disabled]="reopenReason.trim().length < 3" (click)="reopenPeriod()">Mở lại kỳ</button>
        </div>
        <button *ngIf="auth.user()?.role === 'admin'" class="btn btn-outline btn-sm" (click)="exportExcel()">Xuất Excel lương</button>
      </div>
      <div *ngIf="auth.user()?.role === 'admin' && teamReviews().length" class="review-list">
        Nhóm đã xác nhận chấm công: <span *ngFor="let review of teamReviews()">{{ review.team_name }} ({{ review.reviewer_name }}) · </span>
      </div>
      <div *ngIf="loading()" class="loading">Đang tải bảng lương…</div>

      <div class="table-wrap" *ngIf="!loading()">
        <table>
          <thead>
            <tr>
              <th>Nhân viên</th>
              <th>Ngày công</th>
              <th>Phép hưởng lương</th>
              <th>Nghỉ không phép</th>
              <th>Lương tháng (₫)</th>
              <th>Phụ cấp (₫)</th>
              <th>Khấu trừ (₫)</th>
              <th>Thành tiền (₫)</th>
              <th>Xác nhận NV</th>
              <th>Ghi chú</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let row of rows()">
              <td>
                <strong>{{ row.full_name }}</strong>
                <div class="employee-meta">{{ row.employee_code }} · {{ row.team_name || 'Chưa phân nhóm' }}</div>
              </td>
              <td><strong>{{ row.work_days }}</strong><span class="employee-meta"> ngày · {{ row.worked_hours }} giờ</span></td>
              <td>{{ row.paid_leave_days | number:'1.0-2' }} ngày</td>
              <td>{{ row.absence_days }} ngày</td>
              <td><input class="money-input" type="text" inputmode="numeric" [(ngModel)]="row.monthly_salary_input" (focus)="unformatInput(row, 'monthly_salary_input')" (blur)="formatInput(row, 'monthly_salary_input')" [name]="'salary-' + row.user_id" aria-label="Lương tháng" [disabled]="period().status === 'closed' || (auth.user()?.role === 'leader' && teamReviewed())" /></td>
              <td><input class="money-input" type="text" inputmode="numeric" [(ngModel)]="row.allowance_input" (focus)="unformatInput(row, 'allowance_input')" (blur)="formatInput(row, 'allowance_input')" [name]="'allowance-' + row.user_id" aria-label="Phụ cấp" [disabled]="period().status === 'closed' || (auth.user()?.role === 'leader' && teamReviewed())" /></td>
              <td><input class="money-input" type="text" inputmode="numeric" [(ngModel)]="row.deduction_input" (focus)="unformatInput(row, 'deduction_input')" (blur)="formatInput(row, 'deduction_input')" [name]="'deduction-' + row.user_id" aria-label="Khấu trừ" [disabled]="period().status === 'closed' || (auth.user()?.role === 'leader' && teamReviewed())" /></td>
              <td class="total">{{ formatMoney(total(row)) }} ₫</td>
              <td>
                <span *ngIf="!row.confirmation_status" class="employee-meta">Chưa xác nhận</span>
                <span *ngIf="row.confirmation_status === 'confirmed'" class="badge badge-success">Đã xác nhận</span>
                <div *ngIf="row.confirmation_status === 'disputed'">
                  <span class="badge badge-danger">Sai lệch</span>
                  <div class="employee-meta">{{ row.confirmation_note }}</div>
                  <div *ngIf="auth.user()?.role === 'admin'" style="display:flex;gap:4px;margin-top:4px;">
                    <input class="note-input" style="width:120px;min-height:30px;" [(ngModel)]="row.resolution_input" [name]="'res-' + row.user_id" placeholder="Hướng xử lý" />
                    <button type="button" class="btn btn-primary btn-sm" (click)="resolveDispute(row)">Xử lý</button>
                  </div>
                </div>
                <div *ngIf="row.confirmation_status === 'resolved'">
                  <span class="badge badge-info">Đã xử lý</span>
                  <div class="employee-meta">{{ row.confirmation_resolution_note }}</div>
                </div>
              </td>
              <td><input class="note-input" [(ngModel)]="row.note" [name]="'note-' + row.user_id" placeholder="Ghi chú" [disabled]="period().status === 'closed' || (auth.user()?.role === 'leader' && teamReviewed())" /></td>
              <td><button *ngIf="period().status !== 'closed' && !(auth.user()?.role === 'leader' && teamReviewed())" class="btn btn-primary btn-sm" [disabled]="savingId() === row.user_id" (click)="save(row)">{{ savingId() === row.user_id ? 'Đang lưu…' : 'Lưu' }}</button></td>
            </tr>
            <tr *ngIf="!rows().length"><td colspan="11" class="empty">Chưa có nhân viên trong phạm vi quản lý.</td></tr>
          </tbody>
        </table>
      </div>
      <div class="payroll-foot">Ngày công được tổng hợp từ các ngày có chấm công vào ca. Lương tháng là khoản cơ bản cố định của tháng; phụ cấp và khấu trừ được tính riêng.</div>
    </div>
  `,
  styles: [`
    .payroll-card { padding: 24px; }
    .payroll-head { display:flex; align-items:flex-end; justify-content:space-between; gap:18px; margin-bottom:20px; }
    .payroll-head h2 { margin:4px 0; font-size:22px; letter-spacing:-.03em; }
    .payroll-head p { margin:0; color:var(--muted); font-size:13px; }
    .eyebrow { color:#4f46e5; font-size:10px; font-weight:800; letter-spacing:.12em; }
    .month-picker { min-width:190px; margin:0; }
    .month-picker input, .money-input, .note-input { min-height:38px; padding:7px 9px; border:1px solid var(--border); border-radius:9px; font:inherit; color:var(--text); background:#fff; }
    .money-input { width:160px; }
    .note-input { width:145px; }
    .employee-meta { color:var(--muted); font-size:11px; margin-top:3px; }
    .period-bar { display:flex; align-items:center; gap:12px; flex-wrap:wrap; margin:0 0 12px; }
    .period-status { padding:6px 10px; border-radius:999px; background:#eef2ff; color:#3730a3; font-size:12px; font-weight:750; }
    .period-status.closed { background:#dcfce7; color:#166534; }
    .review-list { margin:0 0 12px; color:var(--muted); font-size:12px; }
    .reopen-box { display:flex; gap:8px; }
    .reopen-box input { min-height:34px; padding:6px 9px; border:1px solid var(--border); border-radius:8px; font:inherit; }
    .total { white-space:nowrap; color:#1d4ed8; font-weight:800; }
    .payroll-foot { margin-top:14px; color:var(--muted); font-size:12px; }
    .loading, .empty { text-align:center; color:var(--muted); padding:22px; }
    @media(max-width:760px) { .payroll-card { padding:16px; } .payroll-head { align-items:stretch; flex-direction:column; } .table-wrap { overflow-x:auto; } }
  `],
})
export class PayrollComponent implements OnInit {
  month = vietnamMonthString();
  rows = signal<any[]>([]);
  loading = signal(false);
  savingId = signal<number | null>(null);
  message = signal('');
  error = signal('');
  period = signal<any>({ status: 'draft' });
  schedule = signal<any>(null);
  teamReviews = signal<any[]>([]);
  reopenReason = '';

  constructor(private api: ApiService, public auth: AuthService) {}

  teamReviewed() { return this.teamReviews().some((r) => r.team_id === this.auth.user()?.team_id); }
  periodLabel() { return ({ draft: 'Đang lập bảng', pending_admin: 'Chờ admin chốt', closed: 'Đã chốt kỳ lương' } as any)[this.period().status] || 'Đang lập bảng'; }

  ngOnInit() { this.load(); }

  load() {
    this.loading.set(true);
    this.message.set('');
    this.error.set('');
    this.api.getPayroll(this.month).subscribe({
      next: (res) => {
        this.rows.set(res.rows.map((row: any) => this.withInputs(row)));
        this.period.set(res.period || { status: 'draft' });
        this.schedule.set(res.schedule || null);
        this.teamReviews.set(res.team_reviews || []);
        this.loading.set(false);
      },
      error: (err) => { this.loading.set(false); this.error.set(err?.error?.detail || 'Không tải được bảng lương'); },
    });
  }

  total(row: any) {
    const standardHours = Number(row.standard_work_days || 26) * Number(row.standard_hours_per_day || 8);
    const workedHours = Number(row.worked_hours || 0);
    const proratedSalary = standardHours ? this.parseMoney(row.monthly_salary_input) / standardHours * workedHours : 0;
    return Math.max(0, proratedSalary + this.parseMoney(row.allowance_input) - this.parseMoney(row.deduction_input));
  }

  formatMoney(value: number) {
    return new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(Number(value || 0));
  }

  private parseMoney(value: string | number) {
    const parsed = Number(String(value ?? '').replace(/[^\d-]/g, ''));
    return Number.isFinite(parsed) ? Math.max(0, parsed) : 0;
  }

  unformatInput(row: any, field: string) {
    row[field] = String(row[field] ?? '').replace(/[^\d-]/g, '');
  }

  formatInput(row: any, field: string) {
    row[field] = this.formatMoney(this.parseMoney(row[field]));
  }

  private withInputs(row: any) {
    return {
      ...row,
      monthly_salary_input: this.formatMoney(row.monthly_salary),
      allowance_input: this.formatMoney(row.allowance),
      deduction_input: this.formatMoney(row.deduction),
    };
  }

  save(row: any) {
    this.message.set('');
    this.error.set('');
    this.savingId.set(row.user_id);
    this.api.updatePayroll(row.user_id, this.month, {
      monthly_salary: this.parseMoney(row.monthly_salary_input),
      allowance: this.parseMoney(row.allowance_input),
      deduction: this.parseMoney(row.deduction_input),
      note: row.note || '',
    }).subscribe({
      next: (res) => {
        this.rows.update((rows) => rows.map((item) => item.user_id === row.user_id ? this.withInputs(res.row) : item));
        this.savingId.set(null);
        this.message.set(res.message);
      },
      error: (err) => {
        this.savingId.set(null);
        this.error.set(err?.error?.detail || 'Không lưu được bảng lương');
      },
    });
  }

  reviewTeam() { this.api.reviewTeamPayroll(this.month).subscribe({ next: (res) => { this.load(); this.message.set(res.message); }, error: (err) => this.error.set(err?.error?.detail || 'Không gửi được rà soát') }); }
  closePeriod() { this.api.closePayroll(this.month).subscribe({ next: (res) => { this.load(); this.message.set(res.message); }, error: (err) => this.error.set(err?.error?.detail || 'Không chốt được kỳ lương') }); }
  reopenPeriod() { this.api.reopenPayroll(this.month, this.reopenReason).subscribe({ next: (res) => { this.reopenReason = ''; this.load(); this.message.set(res.message); }, error: (err) => this.error.set(err?.error?.detail || 'Không mở lại được kỳ lương') }); }
  exportExcel() {
    this.api.exportPayrollExcel(this.month).subscribe({
      next: (blob) => {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `bang_luong_${this.month}.xlsx`;
        a.click();
        window.URL.revokeObjectURL(url);
      },
      error: (err) => this.error.set(err?.error?.detail || 'Không xuất được Excel bảng lương'),
    });
  }

  resolveDispute(row: any) {
    const note = (row.resolution_input || '').trim();
    if (note.length < 2) {
      this.error.set('Vui lòng nhập nội dung xử lý phản hồi');
      return;
    }
    this.api.resolvePayslipDispute(row.user_id, this.month, note).subscribe({
      next: (res) => {
        this.rows.update((rows) => rows.map((item) => item.user_id === row.user_id ? this.withInputs(res.row) : item));
        this.message.set(res.message);
      },
      error: (err) => this.error.set(err?.error?.detail || 'Không xử lý được phản hồi'),
    });
  }
}
