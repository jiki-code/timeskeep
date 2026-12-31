import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../services/api.service';
import { DatePickerComponent } from './date-picker.component';
import { vietnamDateString, vietnamMonthString } from '../utils/date-utils';

@Component({
  selector: 'app-leader',
  standalone: true,
  imports: [CommonModule, FormsModule, DatePickerComponent],
  template: `
    <div class="tabs">
      <button class="tab-btn" [class.active]="tab() === 'team'" (click)="tab.set('team'); loadTeam()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
        Nhóm hôm nay
      </button>
      <button class="tab-btn" [class.active]="tab() === 'requests'" (click)="tab.set('requests'); loadRequests()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
        Duyệt đơn
      </button>
      <button class="tab-btn" [class.active]="tab() === 'payroll'" (click)="tab.set('payroll'); loadPayrollReview()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        Rà soát chấm công
      </button>
      <button class="tab-btn" [class.active]="tab() === 'schedule'" (click)="tab.set('schedule'); loadSchedule()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        Phân ca nhóm
      </button>
    </div>

    <section *ngIf="tab() === 'payroll'" class="card">
      <h3 style="margin-top:0;">Lịch sử đi làm của nhóm</h3>
      <p style="color:var(--muted);">Kiểm tra lịch sử chấm công trong tháng và xác nhận để admin lập bảng lương.</p>
      <div class="field" style="max-width:280px;">
        <label>Tháng chấm công</label>
        <app-date-picker mode="month" [(ngModel)]="payrollReviewMonth" (ngModelChange)="loadPayrollReview()" ariaLabel="Tháng chấm công cần rà soát" />
      </div>
      <div *ngIf="payrollReviewStatus() as status" style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
        <span class="badge" [ngClass]="status.reviewed ? 'badge-success' : status.status === 'closed' ? 'badge-muted' : 'badge-warning'">
          {{ status.reviewed ? 'Đã xác nhận chấm công' : status.status === 'closed' ? 'Kỳ lương đã chốt' : 'Chưa xác nhận chấm công' }}
        </span>
        <span *ngIf="status.schedule as sch" class="badge badge-info">
          Hạn chốt: {{ sch.close_date }} · Trả lương: {{ sch.pay_date }}
        </span>
        <span style="color:var(--muted);font-size:13px;">{{ status.employee_count }} nhân viên trong nhóm</span>
        <button *ngIf="!status.reviewed && status.status !== 'closed'" class="btn btn-primary" [disabled]="reviewingPayroll()" (click)="submitPayrollReview()">
          {{ reviewingPayroll() ? 'Đang gửi…' : 'Xác nhận chấm công tháng' }}
        </button>
      </div>
      <div *ngIf="payrollReviewMessage()" class="alert alert-success" style="margin-top:14px;">{{ payrollReviewMessage() }}</div>
      <div *ngIf="payrollReviewError()" class="alert alert-error" style="margin-top:14px;">{{ payrollReviewError() }}</div>
      <div class="table-wrap" style="margin-top:16px;">
        <table>
          <thead><tr><th>Ngày</th><th>Mã NV</th><th>Nhân viên</th><th>Ca</th><th>Giờ vào</th><th>Giờ ra</th><th>Giờ làm</th><th>OT</th><th>Đi trễ</th><th>Trạng thái</th></tr></thead>
          <tbody>
            <tr *ngFor="let row of monthlyAttendance()">
              <td>{{ row.work_date }}</td><td>{{ row.employee_code }}</td><td><strong>{{ row.full_name }}</strong></td>
              <td>{{ row.shift_name || '-' }}</td><td>{{ formatTime(row.check_in_at) }}</td>
              <td>{{ formatTime(row.check_out_at) }}</td><td>{{ row.worked_hours | number:'1.0-2' }}</td>
              <td>{{ row.overtime_hours | number:'1.0-2' }}</td><td>{{ row.late_minutes ? row.late_minutes + ' phút' : '-' }}</td>
              <td><span class="badge" [ngClass]="attendanceBadge(row.status)">{{ attendanceStatus(row.status) }}</span></td>
            </tr>
            <tr *ngIf="!monthlyAttendance().length"><td colspan="10" style="text-align:center;color:var(--muted);padding:22px;">Tháng này chưa có lịch phân ca hoặc dữ liệu chấm công.</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- TAB 1: TEAM STATUS & PROXY PUNCH -->
    <div *ngIf="tab() === 'team'">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px;">
          <div>
            <h3 style="margin:0;">Tình hình chấm công của nhóm</h3>
            <span style="font-size:13px;color:var(--muted);">Xem ai đã đến, đi trễ, nghỉ phép hoặc chấm công hộ</span>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <app-date-picker [(ngModel)]="workDate" (ngModelChange)="loadTeam()" ariaLabel="Ngày xem chấm công" />
            <button class="btn btn-success btn-sm" (click)="confirmDay()">Xác nhận bảng công ngày</button>
          </div>
        </div>

        <div class="stats-grid" *ngIf="teamData()?.counts as c">
          <div class="stat-card"><div class="stat-label">Đúng giờ</div><div class="stat-value" style="color:var(--success)">{{ c.present }}</div></div>
          <div class="stat-card"><div class="stat-label">Đi trễ</div><div class="stat-value" style="color:var(--warning)">{{ c.late }}</div></div>
          <div class="stat-card"><div class="stat-label">Nghỉ phép</div><div class="stat-value" style="color:var(--primary)">{{ c.on_leave }}</div></div>
          <div class="stat-card"><div class="stat-label">Chưa chấm</div><div class="stat-value" style="color:var(--danger)">{{ c.not_checked_in }}</div></div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Mã CN</th>
                <th>Họ tên</th>
                <th>Ca</th>
                <th>Giờ vào</th>
                <th>Giờ ra</th>
                <th>Trạng thái</th>
                <th>Xác nhận</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              <tr *ngFor="let m of teamData()?.members">
                <td>{{ m.employee_code }}</td>
                <td>
                  <div class="emp-cell">
                    <span class="avatar-sm">{{ (m.full_name || 'U').slice(0, 2).toUpperCase() }}</span>
                    <div>
                      <strong>{{ m.full_name }}</strong>
                      <div *ngIf="m.attendance?.proxy_by_name" style="font-size:11px;color:var(--muted);">
                        Chấm hộ bởi: {{ m.attendance.proxy_by_name }} ({{ m.attendance.proxy_reason }})
                      </div>
                    </div>
                  </div>
                </td>
                <td>{{ m.shift_name }}</td>
                <td>{{ formatTime(m.attendance?.check_in_at) }}</td>
                <td>{{ formatTime(m.attendance?.check_out_at) }}</td>
                <td>
                  <span class="badge" [ngClass]="statusBadge(m.display_status)">
                    {{ statusLabel(m.display_status) }}
                  </span>
                  <span *ngIf="m.attendance?.synced_offline" class="badge badge-info" style="margin-left:4px;">synced_offline</span>
                </td>
                <td>
                  <span *ngIf="m.attendance?.is_leader_confirmed" class="badge badge-success">Đã chốt</span>
                  <span *ngIf="!m.attendance?.is_leader_confirmed" class="badge badge-muted">Chưa chốt</span>
                </td>
                <td>
                  <button class="btn btn-outline btn-sm" (click)="openProxy(m)">Chấm hộ</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div *ngIf="proxyTarget()" class="card" style="border-color:var(--primary);">
        <h3 style="margin-top:0;">Chấm công hộ: {{ proxyTarget().full_name }} ({{ proxyTarget().employee_code }})</h3>
        <div class="form-grid">
          <div class="field">
            <label>Loại chấm công</label>
            <select [(ngModel)]="proxyForm.action">
              <option value="check_in">Chấm vào ca</option>
              <option value="check_out">Chấm ra ca</option>
            </select>
          </div>
          <div class="field">
            <label>Giờ thực tế</label>
            <input type="time" [(ngModel)]="proxyForm.punch_time" />
          </div>
          <div class="field">
            <label>Lý do chấm hộ</label>
            <input [(ngModel)]="proxyForm.reason" placeholder="vd: Công nhân không mang điện thoại" />
          </div>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-primary" (click)="submitProxy()">Lưu chấm công hộ</button>
          <button class="btn btn-outline" (click)="proxyTarget.set(null)">Hủy</button>
        </div>
      </div>
    </div>

    <!-- TAB 2: APPROVE REQUESTS -->
    <div *ngIf="tab() === 'requests'" class="card">
      <h3 style="margin-top:0;">Đơn xin nghỉ / tăng ca / báo quên chấm công</h3>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Công nhân</th>
              <th>Loại đơn</th>
              <th>Ngày</th>
              <th>Giờ yêu cầu</th>
              <th>Lý do</th>
              <th>Trạng thái</th>
              <th>Duyệt</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let r of requests()">
              <td><strong>{{ r.full_name }}</strong> ({{ r.employee_code }})</td>
              <td>{{ r.request_type }}</td>
              <td>{{ r.target_date }}</td>
              <td>{{ r.request_type === 'missed_punch' ? (r.start_time || '08:00') + ' – ' + (r.end_time || '17:00') : '-' }}</td>
              <td>{{ r.reason }}</td>
              <td>
                <span class="badge" [ngClass]="r.status === 'approved' ? 'badge-success' : r.status === 'leader_approved' ? 'badge-info' : r.status === 'rejected' ? 'badge-danger' : 'badge-warning'">
                  {{ reqStatusLabel(r.status) }}
                </span>
              </td>
              <td>
                <div *ngIf="r.status === 'pending'" style="display:flex;gap:6px;">
                  <button class="btn btn-success btn-sm" (click)="review(r.id, 'approved')">Duyệt</button>
                  <button class="btn btn-danger btn-sm" (click)="review(r.id, 'rejected')">Từ chối</button>
                </div>
                <span *ngIf="r.status !== 'pending'" style="color:var(--muted);font-size:12px;">
                  {{ r.status === 'leader_approved' ? 'Đã chuyển Admin duyệt cuối' : (r.review_note || 'Đã xử lý') }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- TAB 3: TEAM SCHEDULE -->
    <div *ngIf="tab() === 'schedule'">
      <div class="card">
        <h3 style="margin-top:0;">Xếp ca làm việc cho công nhân</h3>
        <div class="form-grid">
          <div class="field">
            <label>Công nhân</label>
            <select [(ngModel)]="schedForm.user_id">
              <option *ngFor="let m of teamData()?.members" [ngValue]="m.id">{{ m.employee_code }} - {{ m.full_name }}</option>
            </select>
          </div>
          <div class="field">
            <label>Từ ngày</label>
            <app-date-picker [(ngModel)]="schedForm.start_date" placeholder="Chọn ngày bắt đầu" />
          </div>
          <div class="field">
            <label>Đến ngày</label>
            <app-date-picker [(ngModel)]="schedForm.end_date" placeholder="Chọn ngày kết thúc" />
          </div>
          <div class="field">
            <label>Ca làm việc</label>
            <select [(ngModel)]="schedForm.shift_id">
              <option *ngFor="let s of shifts()" [ngValue]="s.id">{{ s.name }} ({{ s.start_time }} - {{ s.end_time }})</option>
            </select>
          </div>
          <div class="field">
            <label>Ghi chú</label>
            <input [(ngModel)]="schedForm.notes" placeholder="Ghi chú ca" />
          </div>
        </div>
        <p style="margin:0 0 12px;color:var(--muted);font-size:12px;">Ca sẽ được áp dụng cho tất cả ngày từ ngày bắt đầu đến ngày kết thúc, bao gồm cả hai ngày.</p>
        <button class="btn btn-primary" (click)="saveSchedule()">Lưu phân ca</button>
      </div>

      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
          <h3 style="margin-top:0;">Lịch phân ca của nhóm</h3>
          <app-date-picker mode="month" [(ngModel)]="scheduleMonth" (ngModelChange)="loadSchedule()" ariaLabel="Tháng xem lịch" />
        </div>
        <div *ngIf="coverage().length" class="alert alert-error">
          <strong>Thiếu nhân sự theo định biên:</strong>
          <span *ngFor="let item of coverage()"> {{ item.work_date }} · {{ item.shift_name }}: {{ item.assigned }}/{{ item.min_staff }} người; </span>
        </div>
        <div *ngIf="!coverage().length && configuredShifts() > 0" class="alert alert-success">Đủ nhân sự theo định biên đã cài đặt.</div>
        <div *ngIf="configuredShifts() === 0" class="alert alert-info">Chưa cài số người tối thiểu cho ca. Admin có thể cấu hình tại Thiết lập → Ca làm việc.</div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Ngày</th><th>Công nhân</th><th>Ca</th><th>Giờ</th><th>Ghi chú</th></tr></thead>
            <tbody>
              <tr *ngFor="let s of schedule()">
                <td>{{ s.work_date }}</td>
                <td>{{ s.employee_code }} - {{ s.full_name }}</td>
                <td>{{ s.shift_name }}</td>
                <td>{{ s.start_time }} - {{ s.end_time }}</td>
                <td>{{ s.notes || '-' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `,
})
export class LeaderComponent implements OnInit {
  tab = signal<'team' | 'requests' | 'payroll' | 'schedule'>('team');
  workDate = vietnamDateString();
  teamData = signal<any>(null);
  requests = signal<any[]>([]);
  schedule = signal<any[]>([]);
  coverage = signal<any[]>([]);
  configuredShifts = signal(0);
  scheduleMonth = vietnamMonthString();
  shifts = signal<any[]>([]);
  proxyTarget = signal<any>(null);
  msg = signal('');
  err = signal('');
  payrollReviewMonth = vietnamMonthString();
  payrollReviewStatus = signal<any>(null);
  monthlyAttendance = signal<any[]>([]);
  reviewingPayroll = signal(false);
  payrollReviewMessage = signal('');
  payrollReviewError = signal('');

  proxyForm = { action: 'check_in', punch_time: '08:00', reason: 'Công nhân không có điện thoại' };
  schedForm = { user_id: 4, start_date: vietnamDateString(), end_date: vietnamDateString(), shift_id: 1, notes: '' };

  constructor(private api: ApiService) {}

  ngOnInit() {
    this.loadTeam();
    this.api.listShifts().subscribe((res) => this.shifts.set(res));
  }

  loadPayrollReview() {
    this.payrollReviewMessage.set('');
    this.payrollReviewError.set('');
    this.payrollReviewStatus.set(null);
    this.monthlyAttendance.set([]);
    this.api.getTeamMonthlyAttendance(this.payrollReviewMonth).subscribe({
      next: (result) => this.monthlyAttendance.set(result.rows || []),
      error: (err) => this.payrollReviewError.set(err?.error?.detail || 'Không tải được lịch sử chấm công'),
    });
    this.api.getPayrollReviewStatus(this.payrollReviewMonth).subscribe({
      next: (status) => this.payrollReviewStatus.set(status),
      error: (err) => this.payrollReviewError.set(err?.error?.detail || 'Không tải được trạng thái rà soát'),
    });
  }

  submitPayrollReview() {
    this.reviewingPayroll.set(true);
    this.payrollReviewMessage.set('');
    this.payrollReviewError.set('');
    this.api.reviewTeamPayroll(this.payrollReviewMonth).subscribe({
      next: (result) => {
        this.reviewingPayroll.set(false);
        this.payrollReviewMessage.set(result.message);
        this.loadPayrollReview();
      },
      error: (err) => {
        this.reviewingPayroll.set(false);
        this.payrollReviewError.set(err?.error?.detail || 'Không gửi được xác nhận rà soát');
      },
    });
  }

  attendanceStatus(status: string) {
    const labels: Record<string, string> = {
      present: 'Đúng giờ', late: 'Đi trễ', early_leave: 'Về sớm', absent: 'Vắng',
      on_leave: 'Nghỉ phép', not_checked_in: 'Chưa chấm công', scheduled: 'Sắp đến ca',
    };
    return labels[status] || status;
  }

  attendanceBadge(status: string) {
    if (status === 'present') return 'badge-success';
    if (status === 'late' || status === 'early_leave') return 'badge-warning';
    if (status === 'on_leave') return 'badge-info';
    if (status === 'scheduled') return 'badge-muted';
    return 'badge-danger';
  }

  loadTeam() {
    this.api.getTeamStatus(this.workDate).subscribe((res) => {
      this.teamData.set(res);
      if (res.members?.length) {
        this.schedForm.user_id = res.members[0].id;
      }
    });
  }

  openProxy(member: any) {
    this.proxyTarget.set(member);
    this.proxyForm.action = member.attendance?.check_in_at ? 'check_out' : 'check_in';
    this.proxyForm.punch_time = this.proxyForm.action === 'check_in' ? '08:00' : '17:00';
  }

  submitProxy() {
    this.msg.set('');
    this.err.set('');
    this.api
      .proxyPunch({
        user_id: this.proxyTarget().id,
        action: this.proxyForm.action,
        work_date: this.workDate,
        punch_time: this.proxyForm.punch_time,
        reason: this.proxyForm.reason,
      })
      .subscribe({
        next: (res) => {
          this.msg.set(res.message);
          this.proxyTarget.set(null);
          this.loadTeam();
        },
        error: (e) => this.err.set(e?.error?.detail || 'Lỗi chấm công hộ'),
      });
  }

  confirmDay() {
    this.api.confirmDay(this.workDate).subscribe((res) => {
      this.msg.set(res.message);
      this.loadTeam();
    });
  }

  loadRequests() {
    this.api.listRequests().subscribe((res) => this.requests.set(res));
  }

  review(id: number, status: 'approved' | 'rejected') {
    const note = status === 'approved' ? 'Nhóm trưởng đã duyệt' : 'Không đủ điều kiện';
    this.api.reviewRequest(id, status, note).subscribe({
      next: () => {
        this.msg.set('Đã xử lý đơn');
        this.loadRequests();
      },
      error: (e) => this.err.set(e?.error?.detail || 'Lỗi duyệt đơn'),
    });
  }

  loadSchedule() {
    const [year, month] = this.scheduleMonth.split('-').map(Number);
    const start = `${year}-${String(month).padStart(2, '0')}-01`;
    const end = `${year}-${String(month).padStart(2, '0')}-${String(new Date(year, month, 0).getDate()).padStart(2, '0')}`;
    this.api.getTeamSchedule(start, end).subscribe((res) => this.schedule.set(res));
    this.api.getScheduleCoverage(start, end).subscribe((res) => {
      const shortages = (res.shortages || []).filter((item: any) => Number(item.assigned) < Number(item.min_staff));
      this.coverage.set(shortages);
      this.configuredShifts.set(Number(res.configured_shifts) || 0);
    });
  }

  saveSchedule() {
    this.msg.set('');
    this.err.set('');
    this.api.upsertSchedule(this.schedForm).subscribe({
      next: (res) => {
        this.msg.set(res.message);
        this.scheduleMonth = this.schedForm.start_date.slice(0, 7);
        this.loadSchedule();
      },
      error: (e) => this.err.set(e?.error?.detail || 'Lỗi lưu phân ca'),
    });
  }

  formatTime(iso: string | null) {
    return iso ? iso.slice(11, 16) : '-';
  }

  statusLabel(s: string) {
    const map: Record<string, string> = {
      present: 'Đã đến',
      late: 'Đi trễ',
      early_leave: 'Về sớm',
      on_leave: 'Nghỉ phép',
      absent: 'Vắng',
      not_checked_in: 'Chưa chấm',
    };
    return map[s] || s;
  }

  statusBadge(s: string) {
    if (s === 'present') return 'badge-success';
    if (s === 'late' || s === 'early_leave') return 'badge-warning';
    if (s === 'on_leave') return 'badge-info';
    return 'badge-danger';
  }

  reqStatusLabel(s: string) {
    const map: Record<string, string> = {
      pending: 'Chờ Nhóm trưởng duyệt',
      leader_approved: 'Chờ Admin duyệt',
      approved: 'Thành công',
      rejected: 'Thất bại (Từ chối)',
    };
    return map[s] || s;
  }
}
