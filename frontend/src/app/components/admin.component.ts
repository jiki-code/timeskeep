import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../services/api.service';
import { PayrollComponent } from './payroll.component';
import { DatePickerComponent } from './date-picker.component';
import { vietnamDateString, vietnamMonthString } from '../utils/date-utils';
import { ToastService } from '../services/toast.service';

@Component({
  selector: 'app-admin',
  standalone: true,
  imports: [CommonModule, FormsModule, PayrollComponent, DatePickerComponent],
  template: `
    <div class="tabs">
      <button class="tab-btn" [class.active]="tab() === 'on_shift'" (click)="tab.set('on_shift'); loadOnShift()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/></svg>
        Đang lên ca (Live)
      </button>
      <button class="tab-btn" [class.active]="tab() === 'timesheet'" (click)="tab.set('timesheet'); loadTimesheet()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
        Bảng công & Excel
      </button>
      <button class="tab-btn" [class.active]="tab() === 'payroll'" (click)="tab.set('payroll')">
        <span aria-hidden="true">₫</span>
        Bảng lương
      </button>
      <button class="tab-btn" [class.active]="tab() === 'requests'" (click)="tab.set('requests'); loadRequests()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
        Duyệt nghỉ phép
      </button>
      <button class="tab-btn" [class.active]="tab() === 'employees'" (click)="tab.set('employees'); loadEmployees()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>
        Nhân viên
      </button>
      <button class="tab-btn" [class.active]="tab() === 'setup'" (click)="tab.set('setup'); loadSetup()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
        Ca, Địa điểm, Lễ
      </button>
      <button class="tab-btn" [class.active]="tab() === 'rules'" (click)="tab.set('rules'); loadRules()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
        Quy tắc
      </button>
      <button class="tab-btn" [class.active]="tab() === 'audit'" (click)="tab.set('audit'); loadAudit()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
        Lịch sử
      </button>
      <button class="tab-btn" [class.active]="tab() === 'announcements'" (click)="tab.set('announcements'); loadAnnouncements()">
        <span aria-hidden="true">✉</span>
        Thông báo chung
      </button>
    </div>

    <!-- TAB 0: LIVE ON-SHIFT DASHBOARD -->
    <app-payroll *ngIf="tab() === 'payroll'" />

    <div *ngIf="tab() === 'announcements'">
      <section class="card">
        <h3 style="margin-top:0;">Soạn thông báo cho toàn hệ thống</h3>
        <p style="margin-top:-6px;color:var(--muted);font-size:13px;">Leader và nhân viên đăng nhập trong ngày đã chọn sẽ thấy thông báo một lần.</p>
        <div class="form-grid">
          <div class="field"><label>Ngày hiển thị</label><app-date-picker [(ngModel)]="announcementForm.announcement_date" ariaLabel="Ngày hiển thị thông báo" /></div>
          <div class="field"><label>Tiêu đề</label><input [(ngModel)]="announcementForm.title" maxlength="120" placeholder="Ví dụ: Lịch nghỉ lễ" /></div>
          <div class="field" style="grid-column:1/-1;"><label>Nội dung</label><textarea [(ngModel)]="announcementForm.message" maxlength="3000" rows="5" placeholder="Nhập nội dung thông báo cho toàn hệ thống..."></textarea></div>
        </div>
        <button class="btn btn-primary" [disabled]="!announcementForm.title.trim() || !announcementForm.message.trim()" (click)="saveAnnouncement()">Lưu thông báo</button>
      </section>
      <section class="card">
        <h3 style="margin-top:0;">Thông báo đã lên lịch</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Ngày</th><th>Tiêu đề</th><th>Nội dung</th><th>Cập nhật</th><th></th></tr></thead>
            <tbody>
              <tr *ngFor="let item of announcements()">
                <td>{{ item.announcement_date }}</td><td><strong>{{ item.title }}</strong></td><td>{{ item.message }}</td><td>{{ item.updated_at }}</td>
                <td><button class="btn btn-danger btn-sm" (click)="deleteAnnouncement(item.announcement_date)">Xóa</button></td>
              </tr>
              <tr *ngIf="!announcements().length"><td colspan="5" style="text-align:center;color:var(--muted);">Chưa có thông báo</td></tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <div *ngIf="tab() === 'on_shift'">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:16px;">
          <div>
            <h3 style="margin:0;">Dashboard Nhân Viên Đang Lên Ca</h3>
            <span style="font-size:13px;color:var(--muted);">Theo dõi quân số đang làm việc trực tiếp theo từng ca & tổ</span>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <app-date-picker [(ngModel)]="liveDate" (ngModelChange)="loadOnShift()" ariaLabel="Ngày xem nhân sự" />
            <button class="btn btn-outline btn-sm" (click)="loadOnShift()">Làm mới</button>
          </div>
        </div>

        <div class="stats-grid" *ngIf="onShiftData()?.summary as s">
          <div class="stat-card" style="border-top-color:var(--success);">
            <div class="stat-label">Đang lên ca</div>
            <div class="stat-value" style="color:var(--success)">{{ s.on_shift_count }} / {{ s.total_employees }}</div>
          </div>
          <div class="stat-card" style="border-top-color:var(--primary);">
            <div class="stat-label">Đã ra ca</div>
            <div class="stat-value" style="color:var(--primary)">{{ s.completed_count }}</div>
          </div>
          <div class="stat-card" style="border-top-color:var(--warning);">
            <div class="stat-label">Chưa vào ca</div>
            <div class="stat-value" style="color:var(--warning)">{{ s.not_checked_in_count }}</div>
          </div>
          <div class="stat-card" style="border-top-color:#6366f1;">
            <div class="stat-label">Nghỉ phép</div>
            <div class="stat-value" style="color:#6366f1">{{ s.on_leave_count }}</div>
          </div>
          <div class="stat-card" style="border-top-color:var(--danger);">
            <div class="stat-label">Đi trễ</div>
            <div class="stat-value" style="color:var(--danger)">{{ s.late_count }}</div>
          </div>
        </div>

        <div class="stats-grid" *ngIf="onShiftData()?.by_shift?.length">
          <div class="stat-card" *ngFor="let sh of onShiftData()?.by_shift" style="border-top-color:#0ea5e9;background:#f0f9ff;">
            <div class="stat-label">{{ sh.shift_name }} ({{ sh.start_time }} - {{ sh.end_time }})</div>
            <div class="stat-value" style="font-size:18px;color:#0369a1;">{{ sh.on_shift_count }} đang lên ca <span style="font-size:13px;font-weight:500;color:var(--muted);">/ {{ sh.total_assigned }} phân ca</span></div>
          </div>
        </div>

        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
          <button class="btn btn-sm" [ngClass]="shiftFilter === 'all' ? 'btn-primary' : 'btn-outline'" (click)="shiftFilter = 'all'">Tất cả</button>
          <button class="btn btn-sm" [ngClass]="shiftFilter === 'on_shift' ? 'btn-success' : 'btn-outline'" (click)="shiftFilter = 'on_shift'">Đang lên ca</button>
          <button class="btn btn-sm" [ngClass]="shiftFilter === 'not_checked_in' ? 'btn-warning' : 'btn-outline'" (click)="shiftFilter = 'not_checked_in'">Chưa vào ca</button>
          <button class="btn btn-sm" [ngClass]="shiftFilter === 'completed' ? 'btn-primary' : 'btn-outline'" (click)="shiftFilter = 'completed'">Đã ra ca</button>
          <button class="btn btn-sm" [ngClass]="shiftFilter === 'on_leave' ? 'btn-primary' : 'btn-outline'" (click)="shiftFilter = 'on_leave'">Nghỉ phép</button>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Mã NV</th>
                <th>Họ tên</th>
                <th>Tổ / Nhóm</th>
                <th>Ca làm</th>
                <th>Giờ vào</th>
                <th>Giờ ra</th>
                <th>Địa điểm / Cách chấm</th>
                <th>Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              <tr *ngFor="let e of filteredOnShift()">
                <td>{{ e.employee_code }}</td>
                <td>
                  <div class="emp-cell">
                    <span class="avatar-sm">{{ (e.full_name || 'U').slice(0, 2).toUpperCase() }}</span>
                    <div>
                      <strong>{{ e.full_name }}</strong>
                      <span *ngIf="e.late_minutes > 0" class="badge badge-danger" style="margin-left:6px;">Trễ {{ e.late_minutes }}p</span>
                    </div>
                  </div>
                </td>
                <td>{{ e.team_name }}</td>
                <td>{{ e.shift_name }} <span style="font-size:12px;color:var(--muted);">({{ e.shift_time }})</span></td>
                <td>{{ e.check_in_at ? e.check_in_at.slice(11, 16) : '-' }}</td>
                <td>{{ e.check_out_at ? e.check_out_at.slice(11, 16) : '-' }}</td>
                <td>{{ e.location_name || '-' }} <span *ngIf="e.check_in_method">({{ e.check_in_method }})</span></td>
                <td>
                  <span class="badge" [ngClass]="shiftStateBadge(e.shift_state)">{{ shiftStateLabel(e.shift_state) }}</span>
                </td>
              </tr>
              <tr *ngIf="!filteredOnShift().length">
                <td colspan="8" style="text-align:center;color:var(--muted);">Không có nhân viên nào trong mục này</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- TAB 1: TIMESHEET & EXPORT EXCEL -->
    <div *ngIf="tab() === 'timesheet'" class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px;">
        <div>
          <h3 style="margin:0;">Bảng công tổng hợp tháng {{ month }}</h3>
          <span class="badge" [ngClass]="timesheet()?.is_locked ? 'badge-danger' : 'badge-success'">
            {{ timesheet()?.is_locked ? 'Đã khóa bảng công' : 'Đang mở' }}
          </span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <app-date-picker mode="month" [(ngModel)]="month" (ngModelChange)="loadTimesheet()" ariaLabel="Tháng bảng công" />
          <button *ngIf="!timesheet()?.is_locked" class="btn btn-warning btn-sm" (click)="lockMonth()">Khóa bảng công</button>
          <button *ngIf="timesheet()?.is_locked" class="btn btn-outline btn-sm" (click)="unlockMonth()">Mở khóa</button>
          <button class="btn btn-success btn-sm" (click)="downloadExcel()">Xuất Excel (.xlsx)</button>
        </div>
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mã NV</th>
              <th>Họ tên</th>
              <th>Tổ / Nhóm</th>
              <th>Ngày công</th>
              <th>Đi trễ (lần)</th>
              <th>Phút trễ</th>
              <th>Nghỉ phép</th>
              <th>Tổng giờ</th>
              <th>Tăng ca (OT)</th>
              <th>Phép còn</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let r of timesheet()?.rows">
              <td>{{ r.employee_code }}</td>
              <td><strong>{{ r.full_name }}</strong></td>
              <td>{{ r.team_name }}</td>
              <td>{{ r.present_days }}</td>
              <td>{{ r.late_days }}</td>
              <td>{{ r.total_late_minutes }}</td>
              <td>{{ r.leave_days }}</td>
              <td>{{ r.total_worked_hours }}h</td>
              <td>{{ r.total_ot_hours }}h</td>
              <td>{{ r.annual_leave_balance }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- TAB 1.5: ADMIN APPROVE LEAVE REQUESTS -->
    <div *ngIf="tab() === 'requests'" class="card">
      <h3 style="margin-top:0;">Duyệt đơn nghỉ phép và bổ sung công</h3>
      <p style="font-size:13px;color:var(--muted);">Đơn nghỉ phép và bổ sung công cần Nhóm trưởng rà soát trước khi Admin duyệt cuối.</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Nhân viên</th>
              <th>Loại</th>
              <th>Ngày</th>
              <th>Giờ yêu cầu</th>
              <th>Số ngày off</th>
              <th>Lý do</th>
              <th>Trạng thái</th>
              <th>Thao tác</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let r of requests()">
              <td><strong>{{ r.full_name }}</strong> ({{ r.employee_code }})</td>
              <td>{{ r.request_type }}</td>
              <td>{{ r.target_date }}</td>
              <td>{{ r.request_type === 'missed_punch' ? (r.start_time || '08:00') + ' – ' + (r.end_time || '17:00') : '-' }}</td>
              <td>{{ r.request_type === 'leave' ? ((r.hours || 8) / 8) + ' ngày' : '-' }}</td>
              <td>{{ r.reason }}</td>
              <td>
                <span class="badge" [ngClass]="r.status === 'approved' ? 'badge-success' : r.status === 'leader_approved' ? 'badge-info' : r.status === 'rejected' ? 'badge-danger' : 'badge-warning'">
                  {{ reqStatusLabel(r.status) }}
                </span>
              </td>
              <td>
                <div *ngIf="r.status === 'leader_approved' || (r.request_type !== 'leave' && r.request_type !== 'missed_punch' && r.status === 'pending')" style="display:flex;gap:6px;">
                  <button class="btn btn-success btn-sm" (click)="reviewRequest(r.id, 'approved')">Duyệt thành công</button>
                  <button class="btn btn-danger btn-sm" (click)="reviewRequest(r.id, 'rejected')">Từ chối (Fail)</button>
                </div>
                <span *ngIf="(r.request_type === 'leave' || r.request_type === 'missed_punch') && r.status === 'pending'" style="color:var(--muted);font-size:12px;">Đang chờ Nhóm trưởng</span>
                <span *ngIf="r.status === 'approved' || r.status === 'rejected'" style="color:var(--muted);font-size:12px;">{{ r.review_note || 'Đã hoàn tất' }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- TAB 2: EMPLOYEES -->
    <div *ngIf="tab() === 'employees'">
      <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;">
          <div>
            <h3 style="margin:0;">Danh sách nhân viên & Thiết bị</h3>
            <p style="margin:5px 0 0;color:var(--muted);font-size:13px;">Quản lý tài khoản, vai trò và thiết bị chấm công.</p>
          </div>
          <button type="button" class="btn btn-primary" (click)="openEmployeeModal()">+ Thêm nhân viên</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Mã NV</th><th>Họ tên</th><th>Vai trò</th><th>Tổ</th><th>Ca</th><th>Thiết bị</th><th>Thao tác</th></tr>
            </thead>
            <tbody>
              <tr *ngFor="let e of employees()">
                <td>{{ e.employee_code }}</td>
                <td><strong>{{ e.full_name }}</strong></td>
                <td><span class="badge badge-info">{{ e.role }}</span></td>
                <td>{{ e.team_name || '-' }}</td>
                <td>{{ e.shift_name || '-' }}</td>
                <td>{{ e.device_id || 'Chưa gắn' }}</td>
                <td>
                  <button *ngIf="e.device_id" class="btn btn-outline btn-sm" (click)="resetDevice(e.id)">Gỡ thiết bị</button>
                  <button *ngIf="e.role !== 'admin'" class="btn btn-danger btn-sm" style="margin-left:6px;" (click)="deleteEmployee(e)">Xóa</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div *ngIf="showEmployeeModal()" class="employee-modal-backdrop" (click)="closeEmployeeModal()">
        <section class="employee-modal" role="dialog" aria-modal="true" aria-labelledby="employee-modal-title" tabindex="-1" (click)="$event.stopPropagation()" (keydown.escape)="closeEmployeeModal()">
          <div class="employee-modal-head">
            <div>
              <span class="eyebrow">TÀI KHOẢN MỚI</span>
              <h2 id="employee-modal-title">Thêm nhân viên</h2>
              <p>Nhập thông tin tài khoản và phân nhóm cho nhân viên.</p>
            </div>
            <button type="button" class="employee-modal-close" aria-label="Đóng" (click)="closeEmployeeModal()">×</button>
          </div>
          <div *ngIf="employeeFormError()" class="alert alert-error">{{ employeeFormError() }}</div>
          <form (ngSubmit)="createEmployee()">
            <div class="form-grid">
              <div class="field"><label>Mã nhân viên *</label><input [(ngModel)]="empForm.employee_code" name="employeeCode" placeholder="CN005" required minlength="2" /></div>
              <div class="field"><label>Họ và tên *</label><input [(ngModel)]="empForm.full_name" name="employeeName" placeholder="Nguyễn Văn E" required minlength="2" /></div>
              <div class="field"><label>Số điện thoại *</label><input [(ngModel)]="empForm.phone" name="employeePhone" type="tel" inputmode="tel" placeholder="0901234567" required minlength="9" /></div>
              <div class="field"><label>Tên đăng nhập *</label><input [(ngModel)]="empForm.username" name="employeeUsername" placeholder="worker5" required minlength="2" /></div>
              <div class="field"><label>Mật khẩu *</label><div class="password-control"><input [(ngModel)]="empForm.password" name="employeePassword" [type]="showEmployeePassword ? 'text' : 'password'" placeholder="Tối thiểu 4 ký tự" required minlength="4" /><button type="button" class="password-toggle" (click)="showEmployeePassword = !showEmployeePassword" [attr.aria-label]="showEmployeePassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" [attr.aria-pressed]="showEmployeePassword"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path *ngIf="showEmployeePassword" d="m3 3 18 18"/></svg></button></div></div>
              <div class="field">
                <label>Vai trò *</label>
                <select [(ngModel)]="empForm.role" name="employeeRole" required>
                  <option value="" disabled>-- Chọn vai trò --</option>
                  <option value="worker">Công nhân</option>
                  <option value="leader">Nhóm trưởng</option>
                  <option value="admin">Admin</option>
                </select>
              </div>
              <div class="field">
                <label>Tổ / Nhóm *</label>
                <select [(ngModel)]="empForm.team_id" name="employeeTeam" required>
                  <option [ngValue]="null" disabled>-- Chọn tổ / nhóm --</option>
                  <option *ngFor="let t of teams()" [ngValue]="t.id">{{ t.name }}</option>
                </select>
              </div>
              <div class="field">
                <label>Ca làm mặc định *</label>
                <select [(ngModel)]="empForm.shift_id" name="employeeShift" required>
                  <option [ngValue]="null" disabled>-- Chọn ca làm --</option>
                  <option *ngFor="let s of shifts()" [ngValue]="s.id">{{ s.name }} ({{ s.start_time }}-{{ s.end_time }})</option>
                </select>
              </div>
              <div class="field">
                <label>Phép năm ban đầu (ngày) *</label>
                <input type="number" step="0.5" min="0" [(ngModel)]="empForm.annual_leave_balance" name="employeeLeaveBalance" required />
              </div>
            </div>
            <div class="employee-modal-actions">
              <button type="button" class="btn btn-outline" [disabled]="employeeSaving()" (click)="closeEmployeeModal()">Hủy</button>
              <button type="submit" class="btn btn-primary" [disabled]="employeeSaving()">{{ employeeSaving() ? 'Đang tạo…' : 'Tạo nhân viên' }}</button>
            </div>
          </form>
        </section>
      </div>
    </div>

    <!-- TAB 3: SHIFTS, LOCATIONS, HOLIDAYS -->
    <div *ngIf="tab() === 'setup'">
      <div class="card">
        <h3 style="margin-top:0;">Màn hình Mã QR động đặt tại cổng</h3>
        <p style="font-size:13px;color:var(--muted);">Mã tự động đổi mỗi 30 giây để chống chụp ảnh gửi cho người khác.</p>
        <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
          <select [(ngModel)]="qrLocId" (change)="refreshQr()" style="padding:8px 12px;border:1px solid var(--border);border-radius:8px;">
            <option *ngFor="let l of locations()" [ngValue]="l.id">{{ l.name }}</option>
          </select>
          <div style="padding:12px 20px;background:#0f172a;color:#fff;border-radius:12px;font-family:monospace;font-size:20px;font-weight:700;">
            {{ gateQr()?.qr_token }}
          </div>
          <button class="btn btn-outline btn-sm" (click)="refreshQr()">Làm mới mã</button>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Ca làm việc</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Tên ca</th><th>Bắt đầu</th><th>Kết thúc</th><th>Nghỉ giữa ca</th><th>Người tối thiểu / ca</th></tr></thead>
            <tbody>
              <tr *ngFor="let s of shifts()">
                <td><strong>{{ s.name }}</strong></td><td>{{ s.start_time }}</td><td>{{ s.end_time }}</td><td>{{ s.break_minutes }} phút</td>
                <td><input type="number" min="0" [(ngModel)]="s.min_staff" style="width:70px;padding:6px;border:1px solid var(--border);border-radius:7px;" aria-label="Số nhân sự tối thiểu" /> <button class="btn btn-primary btn-sm" (click)="saveShiftStaffing(s)">Lưu</button></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Địa điểm chấm công (GPS Geofence)</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Tên địa điểm</th><th>Địa chỉ</th><th>Tọa độ</th><th>Bán kính</th></tr></thead>
            <tbody>
              <tr *ngFor="let l of locations()">
                <td><strong>{{ l.name }}</strong></td><td>{{ l.address }}</td><td>{{ l.latitude }}, {{ l.longitude }}</td><td>{{ l.radius_meters }}m</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Ngày lễ</h3>
        <div class="form-grid">
          <div class="field"><label>Ngày</label><app-date-picker [(ngModel)]="holidayForm.holiday_date" placeholder="Chọn ngày" /></div>
          <div class="field"><label>Tên ngày lễ</label><input [(ngModel)]="holidayForm.name" placeholder="Giỗ Tổ Hùng Vương" /></div>
          <div class="field"><label>Hệ số lương</label><input type="number" step="0.5" [(ngModel)]="holidayForm.multiplier" /></div>
        </div>
        <button class="btn btn-primary btn-sm" (click)="createHoliday()">Thêm ngày lễ</button>
        <div class="table-wrap" style="margin-top:12px;">
          <table>
            <thead><tr><th>Ngày</th><th>Tên ngày lễ</th><th>Hệ số</th><th></th></tr></thead>
            <tbody>
              <tr *ngFor="let h of holidays()">
                <td>{{ h.holiday_date }}</td><td>{{ h.name }}</td><td>x{{ h.multiplier }}</td>
                <td><button class="btn btn-danger btn-sm" (click)="deleteHoliday(h.id)">Xóa</button></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- TAB 4: RULES -->
    <ng-container *ngIf="tab() === 'rules'">
      <div class="card" *ngIf="rules() as r">
      <h3 style="margin-top:0;">Cấu hình quy tắc chấm công & tăng ca</h3>
      <div class="form-grid">
        <div class="field"><label>Cho phép đi trễ (phút)</label><input type="number" [(ngModel)]="r.late_grace_minutes" /></div>
        <div class="field"><label>Cho phép về sớm (phút)</label><input type="number" [(ngModel)]="r.early_leave_grace_minutes" /></div>
        <div class="field"><label>Làm tròn giờ (phút)</label><input type="number" [(ngModel)]="r.rounding_minutes" /></div>
        <div class="field"><label>Hệ số OT ngày thường</label><input type="number" step="0.1" [(ngModel)]="r.ot_weekday_multiplier" /></div>
        <div class="field"><label>Hệ số OT cuối tuần</label><input type="number" step="0.1" [(ngModel)]="r.ot_weekend_multiplier" /></div>
        <div class="field"><label>Hệ số OT ngày lễ</label><input type="number" step="0.1" [(ngModel)]="r.ot_holiday_multiplier" /></div>
        <div class="field">
          <label>Bắt buộc kiểm tra GPS</label>
          <select [(ngModel)]="r.require_gps"><option [ngValue]="1">Bật</option><option [ngValue]="0">Tắt</option></select>
        </div>
        <div class="field">
          <label>Gắn tài khoản với 1 thiết bị</label>
          <select [(ngModel)]="r.require_device_binding"><option [ngValue]="1">Bật</option><option [ngValue]="0">Tắt</option></select>
        </div>
        <div class="field">
          <label>Ngày chốt lương hằng tháng (tháng sau)</label>
          <input type="number" min="1" max="28" [(ngModel)]="r.payroll_close_day" />
        </div>
        <div class="field">
          <label>Ngày trả lương hằng tháng (tháng sau)</label>
          <input type="number" min="1" max="31" [(ngModel)]="r.payroll_pay_day" />
        </div>
      </div>
      <button class="btn btn-primary" (click)="saveRules()">Lưu quy tắc</button>
      </div>
    </ng-container>

    <!-- TAB 5: AUDIT LOGS -->
    <div *ngIf="tab() === 'audit'" class="card">
      <h3 style="margin-top:0;">Lịch sử chỉnh sửa & thao tác</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Thời gian</th><th>Người thực hiện</th><th>Hành động</th><th>Đối tượng</th><th>Chi tiết</th></tr></thead>
          <tbody>
            <tr *ngFor="let a of auditLogs()">
              <td>{{ a.created_at }}</td>
              <td>{{ a.actor_name || 'System' }}</td>
              <td><span class="badge badge-info">{{ a.action }}</span></td>
              <td>{{ a.target_type }} #{{ a.target_id }}</td>
              <td>{{ a.details }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `,
})
export class AdminComponent implements OnInit {
  showEmployeePassword = false;
  showEmployeeModal = signal(false);
  employeeSaving = signal(false);
  employeeFormError = signal('');
  tab = signal<'on_shift' | 'timesheet' | 'payroll' | 'requests' | 'employees' | 'setup' | 'rules' | 'audit' | 'announcements'>('on_shift');
  liveDate = vietnamDateString();
  onShiftData = signal<any>(null);
  shiftFilter: 'all' | 'on_shift' | 'not_checked_in' | 'completed' | 'on_leave' = 'all';
  month = vietnamMonthString();
  timesheet = signal<any>(null);
  requests = signal<any[]>([]);
  employees = signal<any[]>([]);
  teams = signal<any[]>([]);
  shifts = signal<any[]>([]);
  locations = signal<any[]>([]);
  holidays = signal<any[]>([]);
  rules = signal<any>(null);
  auditLogs = signal<any[]>([]);
  announcements = signal<any[]>([]);
  gateQr = signal<any>(null);
  qrLocId = 1;
  msg = signal('');
  err = signal('');

  empForm = {
    employee_code: '',
    full_name: '',
    phone: '',
    username: '',
    password: '',
    role: 'worker',
    team_id: null as number | null,
    shift_id: null as number | null,
    annual_leave_balance: 12 as number | null,
  };

  holidayForm = { holiday_date: vietnamDateString(), name: '', multiplier: 3.0 };
  announcementForm = { announcement_date: vietnamDateString(), title: '', message: '' };

  constructor(private api: ApiService, private toast: ToastService) {}

  ngOnInit() {
    this.loadOnShift();
    this.api.listTeams().subscribe((res) => {
      this.teams.set(res);
      if (this.empForm.team_id === null && res.length) this.empForm.team_id = res[0].id;
    });
    this.api.listShifts().subscribe((res) => {
      this.shifts.set(res);
      if (this.empForm.shift_id === null && res.length) this.empForm.shift_id = res[0].id;
    });
  }

  loadOnShift() {
    this.api.getOnShiftDashboard(this.liveDate).subscribe((res) => this.onShiftData.set(res));
  }

  loadAnnouncements() {
    this.api.listAnnouncements().subscribe((items) => this.announcements.set(items));
  }

  saveAnnouncement() {
    this.api.saveAnnouncement(this.announcementForm).subscribe({
      next: () => {
        this.announcementForm = { announcement_date: vietnamDateString(), title: '', message: '' };
        this.loadAnnouncements();
      },
    });
  }

  deleteAnnouncement(date: string) {
    this.api.deleteAnnouncement(date).subscribe({
      next: () => {
        this.loadAnnouncements();
      },
    });
  }

  filteredOnShift() {
    const list = this.onShiftData()?.employees || [];
    if (this.shiftFilter === 'all') return list;
    return list.filter((e: any) => e.shift_state === this.shiftFilter);
  }

  shiftStateLabel(state: string) {
    const map: Record<string, string> = {
      on_shift: 'Đang lên ca',
      completed: 'Đã ra ca',
      on_leave: 'Nghỉ phép',
      not_checked_in: 'Chưa vào ca',
    };
    return map[state] || state;
  }

  shiftStateBadge(state: string) {
    if (state === 'on_shift') return 'badge-success';
    if (state === 'completed') return 'badge-info';
    if (state === 'on_leave') return 'badge-muted';
    return 'badge-warning';
  }

  loadTimesheet() {
    this.api.getAdminTimesheet(this.month).subscribe((res) => this.timesheet.set(res));
  }

  lockMonth() {
    this.api.lockMonth(this.month).subscribe((res) => {
      this.msg.set(res.message);
      this.loadTimesheet();
    });
  }

  unlockMonth() {
    this.api.unlockMonth(this.month).subscribe((res) => {
      this.msg.set(res.message);
      this.loadTimesheet();
    });
  }

  downloadExcel() {
    this.api.exportExcel(this.month).subscribe((blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `bang_cong_${this.month}.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
      this.toast.show('success', `Đã xuất file Excel bang_cong_${this.month}.xlsx`);
    });
  }

  loadEmployees() {
    this.api.listEmployees().subscribe((res) => this.employees.set(res));
  }

  openEmployeeModal() {
    this.employeeFormError.set('');
    this.showEmployeePassword = false;
    if (!this.teams().length) {
      this.api.listTeams().subscribe((res) => {
        this.teams.set(res);
        if (this.empForm.team_id === null && res.length) this.empForm.team_id = res[0].id;
      });
    }
    if (!this.shifts().length) {
      this.api.listShifts().subscribe((res) => {
        this.shifts.set(res);
        if (this.empForm.shift_id === null && res.length) this.empForm.shift_id = res[0].id;
      });
    }
    this.showEmployeeModal.set(true);
  }

  closeEmployeeModal() {
    if (this.employeeSaving()) return;
    this.showEmployeeModal.set(false);
    this.showEmployeePassword = false;
  }

  createEmployee() {
    this.msg.set('');
    this.err.set('');
    this.employeeFormError.set('');
    const code = this.empForm.employee_code.trim();
    const name = this.empForm.full_name.trim();
    const phoneDigits = this.empForm.phone.replace(/\D/g, '');
    const username = this.empForm.username.trim();
    const password = this.empForm.password.trim();
    if (
      code.length < 2 ||
      name.length < 2 ||
      phoneDigits.length < 9 ||
      username.length < 2 ||
      password.length < 4 ||
      !this.empForm.role ||
      !this.empForm.team_id ||
      !this.empForm.shift_id ||
      this.empForm.annual_leave_balance === null ||
      this.empForm.annual_leave_balance < 0
    ) {
      this.employeeFormError.set('Vui lòng nhập đầy đủ và hợp lệ tất cả các trường bắt buộc (SĐT >= 9 số, mật khẩu >= 4 ký tự).');
      return;
    }

    this.employeeSaving.set(true);
    this.api.createEmployee({
      ...this.empForm,
      employee_code: code.toUpperCase(),
      full_name: name,
      username,
      phone: this.empForm.phone.trim(),
    }).subscribe({
      next: () => {
        this.employeeSaving.set(false);
        this.empForm.employee_code = '';
        this.empForm.full_name = '';
        this.empForm.phone = '';
        this.empForm.username = '';
        this.empForm.password = '';
        this.empForm.annual_leave_balance = 12;
        this.showEmployeeModal.set(false);
        this.showEmployeePassword = false;
        this.toast.show('success', 'Đã thêm nhân viên mới');
        this.loadEmployees();
      },
      error: (e) => {
        this.employeeSaving.set(false);
        this.employeeFormError.set(e?.error?.detail || 'Lỗi thêm nhân viên');
      },
    });
  }

  resetDevice(id: number) {
    this.api.updateEmployee(id, { reset_device: true }).subscribe(() => {
      this.msg.set('Đã gỡ gắn thiết bị');
      this.loadEmployees();
    });
  }

  deleteEmployee(employee: any) {
    const confirmed = window.confirm(
      `Xóa ${employee.full_name} (${employee.employee_code}) khỏi danh sách hoạt động? Tài khoản sẽ không đăng nhập được nữa; dữ liệu chấm công và lương lịch sử vẫn được giữ.`,
    );
    if (!confirmed) return;
    this.api.deleteEmployee(employee.id).subscribe({
      next: (res) => {
        this.toast.show('success', res.message || 'Đã xóa nhân viên');
        this.loadEmployees();
      },
      error: (err) => this.toast.show('error', err?.error?.detail || 'Không xóa được nhân viên'),
    });
  }

  loadSetup() {
    this.api.listShifts().subscribe((res) => this.shifts.set(res));
    this.api.listLocations().subscribe((res) => {
      this.locations.set(res);
      if (res.length) {
        this.qrLocId = res[0].id;
        this.refreshQr();
      }
    });
    this.api.listHolidays().subscribe((res) => this.holidays.set(res));
  }

  saveShiftStaffing(shift: any) {
    this.api.updateShiftStaffing(shift.id, Number(shift.min_staff || 0)).subscribe({
      next: (res) => this.msg.set(res.message),
      error: (e) => this.err.set(e?.error?.detail || 'Không lưu được định biên ca'),
    });
  }

  refreshQr() {
    this.api.getQrToken(this.qrLocId).subscribe((res) => this.gateQr.set(res));
  }

  createHoliday() {
    this.api.createHoliday(this.holidayForm).subscribe(() => {
      this.msg.set('Đã thêm ngày lễ');
      this.holidayForm.name = '';
      this.api.listHolidays().subscribe((res) => this.holidays.set(res));
    });
  }

  deleteHoliday(id: number) {
    this.api.deleteHoliday(id).subscribe(() => {
      this.api.listHolidays().subscribe((res) => this.holidays.set(res));
    });
  }

  loadRules() {
    this.api.getRules().subscribe((res) => this.rules.set(res));
  }

  saveRules() {
    this.api.updateRules(this.rules()).subscribe((res) => this.msg.set(res.message));
  }

  loadAudit() {
    this.api.getAuditLogs().subscribe((res) => this.auditLogs.set(res));
  }

  loadRequests() {
    this.api.listRequests().subscribe((res) => this.requests.set(res));
  }

  reviewRequest(id: number, status: 'approved' | 'rejected') {
    this.msg.set('');
    this.err.set('');
    const note = status === 'approved' ? 'Admin đã duyệt cuối (Thành công)' : 'Admin từ chối (Fail)';
    this.api.reviewRequest(id, status, note).subscribe({
      next: () => {
        this.msg.set(status === 'approved' ? 'Đã duyệt thành công đơn nghỉ phép' : 'Đã từ chối đơn (Fail)');
        this.loadRequests();
      },
      error: (e) => this.err.set(e?.error?.detail || 'Lỗi xử lý đơn'),
    });
  }

  reqStatusLabel(s: string) {
    const map: Record<string, string> = {
      pending: 'Chờ Nhóm trưởng',
      leader_approved: 'Chờ Admin duyệt',
      approved: 'Thành công (Đã duyệt)',
      rejected: 'Thất bại (Từ chối)',
    };
    return map[s] || s;
  }
}
