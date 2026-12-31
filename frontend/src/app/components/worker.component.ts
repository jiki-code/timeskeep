import { Component, OnInit, OnDestroy, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../services/api.service';
import { AuthService } from '../services/auth.service';
import { NotificationsService } from '../services/notifications.service';
import { OfflinePunchService } from '../services/offline-punch.service';
import { ToastService } from '../services/toast.service';
import { DatePickerComponent } from './date-picker.component';
import { vietnamDateString, vietnamMonthString } from '../utils/date-utils';

@Component({
  selector: 'app-worker',
  standalone: true,
  imports: [CommonModule, FormsModule, DatePickerComponent],
  template: `
    <div *ngIf="auth.user() && !auth.user()!.consent_accepted" class="card" style="border-color:var(--warning);background:#fffbeb;">
      <h3 style="margin-top:0;">Thông báo quyền riêng tư & dữ liệu chấm công</h3>
      <p style="font-size:14px;color:var(--text);">
        Hệ thống chỉ sử dụng vị trí GPS tại thời điểm bấm chấm công để xác nhận bạn đang ở nơi làm việc.
        Dữ liệu được bảo mật nội bộ công ty.
      </p>
      <button class="btn btn-warning" (click)="acceptConsent()">Tôi đã đọc và đồng ý</button>
    </div>

    <div *ngIf="notifications.latest() as notification" class="review-toast" [class.rejected]="notification.status === 'rejected'">
      <div class="review-toast-icon">{{ notification.status === 'rejected' ? '!' : '✓' }}</div>
      <div class="review-toast-copy">
        <strong>{{ notification.type === 'schedule_changed' ? 'Lịch làm việc thay đổi' : 'Thông báo xử lý đơn' }}</strong>
        <span>{{ notification.message }}</span>
        <small *ngIf="notification.type === 'request_reviewed'">{{ notificationTypeLabel(notification.request_type) }} · {{ notification.target_date }}</small>
        <small *ngIf="notification.type === 'schedule_changed'">{{ notification.work_date }}<span *ngIf="notification.end_date"> – {{ notification.end_date }}</span></small>
        <small *ngIf="notification.review_note">Ghi chú: {{ notification.review_note }}</small>
      </div>
      <button type="button" class="dismiss-toast" aria-label="Đóng thông báo" (click)="notifications.dismiss()">×</button>
    </div>

    <section *ngIf="notifications.history().length" class="notification-history card">
      <div class="notification-history-head"><h3>Thông báo gần đây</h3><span>{{ notifications.history().length }}</span></div>
      <article *ngFor="let item of notifications.history().slice(0, 5)" class="notification-history-item">
        <span class="notification-history-mark" [class.rejected]="item.status === 'rejected'">{{ item.status === 'rejected' ? '!' : '✓' }}</span>
        <div><strong>{{ item.type === 'schedule_changed' ? 'Lịch làm việc thay đổi' : 'Cập nhật đơn yêu cầu' }}</strong><p>{{ item.message }}</p><small>{{ item.created_at || item.target_date || item.work_date }}</small></div>
      </article>
    </section>

    <div *ngIf="pendingPunch() as action" class="confirm-backdrop" (click)="cancelPunch()">
      <section class="confirm-dialog" role="dialog" aria-modal="true" aria-labelledby="punch-confirm-title" (click)="$event.stopPropagation()">
        <div class="confirm-icon">?</div>
        <h2 id="punch-confirm-title">Xác nhận chấm công</h2>
        <p>Bạn có chắc muốn {{ action === 'check_in' ? 'chấm công vào ca' : 'chấm công ra ca' }} không?</p>
        <div class="confirm-actions">
          <button type="button" class="btn btn-outline" (click)="cancelPunch()">Hủy</button>
          <button type="button" class="btn btn-primary" (click)="confirmPunch()">Có, xác nhận</button>
        </div>
      </section>
    </div>

    <div class="tabs">
      <button class="tab-btn" [class.active]="tab() === 'punch'" (click)="tab.set('punch')">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/></svg>
        Chấm công
      </button>
      <button class="tab-btn" [class.active]="tab() === 'timesheet'" (click)="tab.set('timesheet'); loadTimesheet()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        Bảng công & Phép
      </button>
      <button class="tab-btn" [class.active]="tab() === 'payslip'" (click)="tab.set('payslip'); loadPayslip()">
        <span aria-hidden="true">₫</span>
        Phiếu lương
      </button>
      <button class="tab-btn" [class.active]="tab() === 'leave'" (click)="tab.set('leave'); loadLeaveSummary()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="12" y1="18" x2="12" y2="12"/><line x1="9" y1="15" x2="15" y2="15"/></svg>
        Xin nghỉ phép
      </button>
      <button class="tab-btn" [class.active]="tab() === 'schedule'" (click)="tab.set('schedule'); loadSchedule()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>
        Lịch làm việc
      </button>
      <button class="tab-btn" [class.active]="tab() === 'requests'" (click)="tab.set('requests'); loadRequests()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
        Gửi đơn khác
      </button>
    </div>

    <div *ngIf="tab() === 'payslip'" class="card payslip-card">
      <div class="payslip-head">
        <div>
          <span class="payslip-eyebrow">THU NHẬP CÁ NHÂN</span>
          <h2>Phiếu lương tháng</h2>
          <p>Lương công được tính theo giờ thực tế và phép đã duyệt.</p>
        </div>
        <app-date-picker mode="month" [(ngModel)]="month" (ngModelChange)="loadPayslip()" ariaLabel="Tháng phiếu lương" />
      </div>
      <div *ngIf="payslipLoading()" class="payslip-empty">Đang tải phiếu lương…</div>
      <ng-container *ngIf="!payslipLoading() && payslip() as p">
        <div class="payslip-total">
          <span>THÀNH TIỀN</span>
          <strong>{{ money(p.total_salary) }} ₫</strong>
          <small>{{ month }}<ng-container *ngIf="payslipSchedule() as sch"> · Chốt: {{ sch.close_date }} · Trả lương: {{ sch.pay_date }}</ng-container></small>
        </div>
        <div class="stats-grid payslip-stats">
          <div class="stat-card"><div class="stat-label">Ngày đi làm</div><div class="stat-value">{{ p.work_days }} ngày</div></div>
          <div class="stat-card"><div class="stat-label">Giờ làm thực tế</div><div class="stat-value">{{ p.worked_hours }} giờ</div></div>
          <div class="stat-card"><div class="stat-label">Phép được hưởng lương</div><div class="stat-value" style="color:var(--success)">{{ p.paid_leave_days | number:'1.0-2' }} ngày</div></div>
          <div class="stat-card"><div class="stat-label">Nghỉ không phép</div><div class="stat-value" style="color:var(--danger)">{{ p.absence_days }} ngày</div></div>
        </div>
        <div class="table-wrap">
          <table class="payslip-table">
            <tbody>
              <tr><th>Lương tháng</th><td>{{ money(p.monthly_salary) }} ₫</td></tr>
              <tr><th>Giờ công được tính lương</th><td>{{ p.worked_hours }} giờ làm + {{ p.paid_leave_hours }} giờ phép hợp lệ</td></tr>
              <tr><th>Lương công theo giờ</th><td>{{ money(p.monthly_salary / (p.standard_work_days * p.standard_hours_per_day) * (p.worked_hours + p.paid_leave_hours)) }} ₫</td></tr>
              <tr><th>Phụ trội OT / ngày lễ</th><td>+ {{ money(p.premium_pay || 0) }} ₫</td></tr>
              <tr><th>Phụ cấp</th><td>+ {{ money(p.allowance) }} ₫</td></tr>
              <tr><th>Khấu trừ khác</th><td>− {{ money(p.deduction) }} ₫</td></tr>
              <tr class="payslip-final"><th>Thành tiền</th><td>{{ money(p.total_salary) }} ₫</td></tr>
            </tbody>
          </table>
        </div>
        <p class="payslip-note">Ngày nghỉ có đơn được duyệt vẫn tính lương theo số giờ phép. Thời gian không làm và không có phép được duyệt không tính lương; mỗi 8 giờ không hưởng lương tương ứng một ngày công chuẩn.</p>
        <p *ngIf="p.note" class="payslip-note"><strong>Ghi chú quản lý:</strong> {{ p.note }}</p>

        <div class="card" style="margin-top:16px;padding:16px;background:#f8fafc;border-color:#cbd5e1;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <strong>Xác nhận phiếu lương tháng {{ month }}</strong>
            <span class="badge" [ngClass]="payslipPeriodStatus() === 'closed' ? 'badge-success' : 'badge-warning'">
              {{ payslipPeriodStatus() === 'closed' ? 'Kỳ lương đã chốt' : 'Chưa chốt kỳ lương' }}
            </span>
          </div>

          <div *ngIf="p.confirmation_status === 'confirmed'" class="alert alert-success" style="margin-top:10px;">
            Bạn đã xác nhận đúng phiếu lương tháng {{ month }}.
          </div>
          <div *ngIf="p.confirmation_status === 'disputed'" class="alert alert-info" style="margin-top:10px;">
            <strong>Đang chờ Admin xử lý phản hồi:</strong> {{ p.confirmation_note }}
          </div>
          <div *ngIf="p.confirmation_status === 'resolved'" class="alert alert-success" style="margin-top:10px;">
            <strong>Admin đã phản hồi:</strong> {{ p.confirmation_resolution_note }}
            <div style="font-size:12px;color:var(--muted);margin-top:4px;">Nội dung bạn gửi: {{ p.confirmation_note }}</div>
          </div>

          <div *ngIf="payslipPeriodStatus() === 'closed'" style="margin-top:12px;">
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" class="btn btn-success btn-sm" [disabled]="confirmingPayslip()" (click)="confirmPayslipCorrect()">
                Xác nhận đúng
              </button>
              <button type="button" class="btn btn-outline btn-sm" (click)="disputeOpen.set(!disputeOpen())">
                Phản hồi sai lệch
              </button>
            </div>
            <div *ngIf="disputeOpen()" style="margin-top:10px;">
              <div class="field" style="margin-bottom:8px;">
                <label>Mô tả sai lệch (số công, OT, phụ cấp, khấu trừ...)</label>
                <textarea rows="2" [(ngModel)]="disputeNote" placeholder="Nhập chi tiết điểm cần kiểm tra lại..."></textarea>
              </div>
              <button type="button" class="btn btn-danger btn-sm" [disabled]="confirmingPayslip() || disputeNote.trim().length < 2" (click)="submitPayslipDispute()">
                {{ confirmingPayslip() ? 'Đang gửi...' : 'Gửi phản hồi sai lệch' }}
              </button>
            </div>
          </div>
          <div *ngIf="payslipPeriodStatus() !== 'closed'" style="margin-top:8px;font-size:13px;color:var(--muted);">
            Bạn có thể bấm "Xác nhận đúng" hoặc "Phản hồi sai lệch" ngay sau khi Admin chốt kỳ lương tháng {{ month }}.
          </div>
        </div>
      </ng-container>
      <div *ngIf="!payslipLoading() && !payslip()" class="payslip-empty">Chưa có dữ liệu phiếu lương tháng này.</div>
    </div>

    <!-- TAB 1: 1-BUTTON PUNCH -->
    <div *ngIf="tab() === 'punch'" class="card punch-hero">
      <div *ngIf="!offline.online() || offline.pendingItems().length" class="alert" [ngClass]="offline.online() ? 'alert-info' : 'alert-error'" style="text-align:left;margin-bottom:14px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
          <div>
            <strong>{{ offline.online() ? 'Có dữ liệu chấm công chờ đồng bộ' : 'Đang mất kết nối mạng (Chế độ Offline)' }}</strong>
            <div style="font-size:12.5px;margin-top:2px;">
              {{ offline.pendingItems().length ? ('Đang lưu tạm ' + offline.pendingItems().length + ' lượt trong IndexedDB kèm GPS & thời gian.') : 'Bạn vẫn có thể chấm công GPS; hệ thống sẽ lưu tạm và tự đồng bộ khi có mạng.' }}
            </div>
          </div>
          <button *ngIf="offline.online() && offline.pendingItems().length" type="button" class="btn btn-primary btn-sm" [disabled]="offline.syncing()" (click)="syncOfflineNow()">
            {{ offline.syncing() ? 'Đang đồng bộ...' : 'Đồng bộ ngay' }}
          </button>
        </div>
      </div>
      <div class="clock-banner">
        <div class="live-pill" [class.active-shift]="todayData()?.log?.check_in_at && !todayData()?.log?.check_out_at">
          <span class="pulse-dot"></span>
          {{ todayData()?.log?.check_out_at ? 'Đã hoàn thành ca hôm nay' : todayData()?.log?.check_in_at ? 'Đang trong ca làm việc' : 'Chưa chấm công vào ca' }}
        </div>
        <div class="clock-time">{{ nowTime() }}</div>
        <div class="clock-date">{{ todayData()?.work_date }} • {{ todayData()?.shift?.name }} ({{ todayData()?.shift?.start_time }} - {{ todayData()?.shift?.end_time }})</div>
      </div>

      <div class="form-grid" style="margin-top:16px;text-align:left;">
        <div class="field">
          <label>Địa điểm làm việc</label>
          <select [(ngModel)]="selectedLocationId" (ngModelChange)="refreshQr()">
            <option *ngFor="let loc of todayData()?.locations" [ngValue]="loc.id">{{ loc.name }}</option>
          </select>
        </div>
        <div class="field">
          <label>Phương thức chấm công</label>
          <select [(ngModel)]="punchMethod">
            <option value="gps">GPS tại xưởng / công trường</option>
            <option value="qr">Quét mã QR động tại cổng</option>
          </select>
        </div>
      </div>

      <div *ngIf="punchMethod === 'gps'" class="gps-box">
        <div style="font-size:13px;color:var(--muted);">
          Tọa độ: {{ lat ?? 'Chưa lấy' }}, {{ lng ?? 'Chưa lấy' }}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin-top:8px;">
          <button type="button" class="btn btn-outline btn-sm" (click)="getBrowserGps()">Lấy GPS điện thoại</button>
        </div>
      </div>

      <div *ngIf="punchMethod === 'qr'" class="gps-box">
        <div style="font-size:13px;color:var(--muted);margin-bottom:6px;">
          Mã QR cổng hiện tại (đổi mỗi 30s — còn {{ qrInfo()?.expires_in ?? 30 }}s):
          <strong>{{ qrInfo()?.qr_token }}</strong>
        </div>
        <div class="field" style="margin:0;">
          <input [(ngModel)]="qrInput" placeholder="Nhập hoặc dán mã QR tại cổng (vd: TK-...)" />
        </div>
        <button type="button" class="btn btn-outline btn-sm" style="margin-top:8px;" (click)="qrInput = qrInfo()?.qr_token || ''">
          Quét nhanh mã QR cổng
        </button>
      </div>

      <div style="margin-top:20px;">
        <button
          *ngIf="!effectiveCheckedIn()"
          class="btn btn-primary punch-big-btn"
          [disabled]="submitting()"
          (click)="doPunch('check_in')">
          {{ submitting() ? 'Đang xử lý...' : 'CHẤM CÔNG VÀO CA' }}
        </button>

        <button
          *ngIf="effectiveCheckedIn() && !effectiveCheckedOut()"
          class="btn btn-success punch-big-btn"
          [disabled]="submitting()"
          (click)="doPunch('check_out')">
          {{ submitting() ? 'Đang xử lý...' : 'CHẤM CÔNG RA CA' }}
        </button>

        <div *ngIf="effectiveCheckedOut()" class="alert alert-info" style="margin-top:12px;">
          {{ todayData()?.log?.check_out_at ? ('Hôm nay bạn đã hoàn thành ca làm việc (' + todayData()?.log?.worked_hours + ' giờ, OT ' + todayData()?.log?.overtime_hours + ' giờ).') : 'Đã ghi nhận check-out offline, sẽ tự đồng bộ khi có mạng.' }}
        </div>
      </div>

      <div *ngIf="todayData()?.log" class="today-summary">
        <div><strong>Giờ vào:</strong> {{ formatTime(todayData()?.log?.check_in_at) }}</div>
        <div><strong>Giờ ra:</strong> {{ formatTime(todayData()?.log?.check_out_at) }}</div>
        <div>
          <strong>Trạng thái:</strong> {{ statusLabel(todayData()?.log?.status) }}
          <span *ngIf="todayData()?.log?.synced_offline" class="badge badge-info" style="margin-left:6px;">synced_offline</span>
        </div>
      </div>
    </div>

    <!-- TAB 2: MY TIMESHEET -->
    <div *ngIf="tab() === 'timesheet'">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:12px;">
          <h3 style="margin:0;">Bảng công cá nhân</h3>
          <app-date-picker mode="month" [(ngModel)]="month" (ngModelChange)="loadTimesheet()" ariaLabel="Tháng bảng công" />
        </div>
        <div class="stats-grid" *ngIf="timesheet()?.summary as s">
          <div class="stat-card"><div class="stat-label">Ngày công</div><div class="stat-value">{{ s.present_days }}</div></div>
          <div class="stat-card"><div class="stat-label">Tổng giờ làm</div><div class="stat-value">{{ s.total_hours }}h</div></div>
          <div class="stat-card"><div class="stat-label">Tăng ca (OT)</div><div class="stat-value">{{ s.total_overtime }}h</div></div>
          <div class="stat-card"><div class="stat-label">Đi trễ</div><div class="stat-value">{{ s.late_count }} lần</div></div>
          <div class="stat-card"><div class="stat-label">Phép năm còn</div><div class="stat-value">{{ s.annual_leave_balance }} ngày</div></div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ngày</th>
                <th>Giờ vào</th>
                <th>Giờ ra</th>
                <th>Tổng giờ</th>
                <th>OT</th>
                <th>Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              <tr *ngFor="let r of timesheet()?.logs">
                <td>{{ r.work_date }}</td>
                <td>{{ formatTime(r.check_in_at) }}</td>
                <td>{{ formatTime(r.check_out_at) }}</td>
                <td>{{ r.worked_hours }}h</td>
                <td>{{ r.overtime_hours }}h</td>
                <td>
                  <span class="badge" [ngClass]="statusBadge(r.status)">{{ statusLabel(r.status) }}</span>
                  <span *ngIf="r.synced_offline" class="badge badge-info" style="margin-left:4px;">synced_offline</span>
                </td>
              </tr>
              <tr *ngIf="!timesheet()?.logs?.length">
                <td colspan="6" style="text-align:center;color:var(--muted);">Chưa có dữ liệu chấm công tháng này</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- TAB 3: LEAVE REQUEST & OFF DAYS -->
    <div *ngIf="tab() === 'leave'">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px;">
          <div>
            <h3 style="margin:0;">Quỹ ngày Off & Xin nghỉ phép</h3>
            <span style="font-size:13px;color:var(--muted);">Mỗi nhân viên được <strong>1 ngày off / tháng</strong> (tích lũy 12 ngày/năm)</span>
          </div>
          <app-date-picker mode="month" [(ngModel)]="month" (ngModelChange)="loadLeaveSummary()" ariaLabel="Tháng nghỉ phép" />
        </div>

        <div class="stats-grid" *ngIf="leaveSummary() as ls">
          <div class="stat-card">
            <div class="stat-label">Định mức tháng {{ month }}</div>
            <div class="stat-value" style="color:var(--primary)">{{ ls.monthly_quota }} ngày</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Đã nghỉ trong tháng</div>
            <div class="stat-value" style="color:var(--warning)">{{ ls.monthly_used }} ngày</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Ngày off còn lại tháng</div>
            <div class="stat-value" [style.color]="ls.monthly_remaining > 0 ? 'var(--success)' : 'var(--danger)'">{{ ls.monthly_remaining }} ngày</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Tổng phép năm còn</div>
            <div class="stat-value">{{ ls.annual_leave_balance }} ngày</div>
          </div>
        </div>

        <div *ngIf="leaveSummary()?.monthly_remaining === 0" class="alert alert-info">
          Bạn đã dùng hết 1 ngày off định mức của tháng {{ month }}. Nếu nghỉ thêm sẽ trừ vào phép năm còn lại hoặc tính nghỉ không lương.
        </div>

        <div *ngIf="leaveSummary() as ls" style="margin-top:6px;">
          <div style="display:flex;justify-content:space-between;font-size:12.5px;font-weight:600;color:var(--muted);">
            <span>Tiến độ sử dụng ngày off tháng {{ month }}</span>
            <span>{{ ls.monthly_used }} / {{ ls.monthly_quota }} ngày</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" [style.width.%]="Math.min(100, (ls.monthly_used / ls.monthly_quota) * 100)"></div>
          </div>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Tạo đơn xin nghỉ phép</h3>
        <form (ngSubmit)="submitLeaveRequest()">
          <div class="form-grid">
            <div class="field">
              <label>Ngày xin nghỉ</label>
              <app-date-picker [(ngModel)]="leaveForm.target_date" name="leave_date" placeholder="Chọn ngày" required />
            </div>
            <div class="field">
              <label>Thời lượng nghỉ</label>
              <select [(ngModel)]="leaveForm.hours" name="leave_hours">
                <option [ngValue]="8">Nghỉ cả ngày (1.0 ngày off / 8 giờ)</option>
                <option [ngValue]="4">Nghỉ nửa ngày (0.5 ngày off / 4 giờ)</option>
              </select>
            </div>
          </div>
          <div class="field">
            <label>Lý do xin nghỉ</label>
            <textarea rows="2" [(ngModel)]="leaveForm.reason" name="leave_reason" required placeholder="Nhập lý do xin nghỉ phép..."></textarea>
          </div>
          <button class="btn btn-primary" type="submit">Gửi đơn xin nghỉ phép</button>
        </form>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Lịch sử đơn xin nghỉ phép</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Ngày nghỉ</th><th>Số ngày off</th><th>Lý do</th><th>Trạng thái</th><th>Ghi chú duyệt</th></tr>
            </thead>
            <tbody>
              <tr *ngFor="let r of leaveSummary()?.requests">
                <td>{{ r.target_date }}</td>
                <td><strong>{{ (r.hours || 8) / 8 }} ngày</strong></td>
                <td>{{ r.reason }}</td>
                <td><span class="badge" [ngClass]="reqBadge(r.status)">{{ reqStatusLabel(r.status) }}</span></td>
                <td>{{ r.review_note || '-' }}</td>
              </tr>
              <tr *ngIf="!leaveSummary()?.requests?.length">
                <td colspan="5" style="text-align:center;color:var(--muted);">Chưa có đơn xin nghỉ phép nào</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- TAB 4: SCHEDULE -->
    <div *ngIf="tab() === 'schedule'" class="card">
      <div class="schedule-head">
        <div><h3 style="margin:0 0 4px;">Lịch làm việc</h3><span style="color:var(--muted);font-size:13px;">Ca được phân theo ngày trong tháng</span></div>
        <app-date-picker mode="month" [(ngModel)]="month" (ngModelChange)="loadSchedule()" ariaLabel="Tháng xem lịch" />
      </div>
      <div class="calendar-grid">
        <div class="calendar-weekday" *ngFor="let day of weekDays">{{ day }}</div>
        <div *ngFor="let cell of scheduleCalendar()" class="calendar-day" [class.outside]="!cell.inMonth" [class.has-shift]="cell.item">
          <span class="calendar-date">{{ cell.day }}</span>
          <ng-container *ngIf="cell.item as item">
            <strong class="shift-name">{{ item.shift_name }}</strong>
            <span class="shift-time">{{ item.start_time }} – {{ item.end_time }}</span>
            <small *ngIf="item.notes">{{ item.notes }}</small>
          </ng-container>
          <span *ngIf="cell.inMonth && !cell.item" class="off-label">Chưa phân ca</span>
        </div>
      </div>
      <p *ngIf="!schedule().length" class="schedule-empty">Tháng này chưa có lịch phân ca.</p>
    </div>

    <!-- TAB 4: REQUESTS -->
    <div *ngIf="tab() === 'requests'">
      <div class="card">
        <h3 style="margin-top:0;">Gửi đơn / Báo quên chấm công</h3>
        <form (ngSubmit)="submitRequest()">
          <div class="form-grid">
            <div class="field">
              <label>Loại yêu cầu</label>
              <select [(ngModel)]="reqForm.request_type" name="request_type">
                <option value="overtime">Đăng ký tăng ca (OT)</option>
                <option value="missed_punch">Báo quên chấm công</option>
                <option value="device_change">Xin đổi thiết bị</option>
              </select>
            </div>
            <div class="field">
              <label>Ngày áp dụng</label>
              <app-date-picker [(ngModel)]="reqForm.target_date" name="target_date" placeholder="Chọn ngày" required />
            </div>
            <div class="field" *ngIf="reqForm.request_type === 'missed_punch'">
              <label>Giờ vào thực tế</label>
              <input type="time" [(ngModel)]="reqForm.start_time" name="start_time" />
            </div>
            <div class="field" *ngIf="reqForm.request_type === 'missed_punch'">
              <label>Giờ ra thực tế</label>
              <input type="time" [(ngModel)]="reqForm.end_time" name="end_time" />
            </div>
            <div class="field" *ngIf="reqForm.request_type === 'overtime' || reqForm.request_type === 'leave'">
              <label>Số giờ</label>
              <input type="number" step="0.5" [(ngModel)]="reqForm.hours" name="hours" />
            </div>
            <div class="field" *ngIf="reqForm.request_type === 'device_change'">
              <label>Mã thiết bị mới</label>
              <input [(ngModel)]="reqForm.new_device_id" name="new_device_id" />
            </div>
          </div>
          <div class="field">
            <label>Lý do</label>
            <textarea rows="2" [(ngModel)]="reqForm.reason" name="reason" required placeholder="Nhập lý do chi tiết..."></textarea>
          </div>
          <button class="btn btn-primary" type="submit">Gửi đơn</button>
        </form>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Lịch sử đơn đã gửi</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Loại</th><th>Ngày</th><th>Lý do</th><th>Trạng thái</th><th>Ghi chú duyệt</th><th></th></tr>
            </thead>
            <tbody>
              <tr *ngFor="let r of requests()">
                <td>{{ reqTypeLabel(r.request_type) }}</td>
                <td>{{ r.target_date }}</td>
                <td>{{ r.reason }}</td>
                <td><span class="badge" [ngClass]="reqBadge(r.status)">{{ reqStatusLabel(r.status) }}</span></td>
                <td>{{ r.review_note || '-' }}</td>
                <td><button *ngIf="r.status === 'pending' || r.status === 'leader_approved'" class="btn btn-outline btn-sm" (click)="cancelRequest(r.id)">Hủy</button></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .punch-hero { text-align: center; padding: 20px; }
    .clock-banner {
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 52%, #2563eb 100%);
      color: #fff;
      border-radius: 18px;
      padding: 24px 16px;
      box-shadow: 0 14px 28px -8px rgba(30, 58, 138, 0.36);
      position: relative;
      overflow: hidden;
    }
    .clock-banner::after {
      content: '';
      position: absolute;
      width: 180px;
      height: 180px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.08);
      top: -60px;
      right: -50px;
    }
    .live-pill {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 5px 12px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.14);
      font-size: 12px;
      font-weight: 600;
      margin-bottom: 10px;
    }
    .pulse-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #fbbf24;
    }
    .live-pill.active-shift .pulse-dot {
      background: #4ade80;
      animation: pulseRing 1.8s infinite;
    }
    .clock-time { font-size: 46px; font-weight: 800; letter-spacing: -1.5px; color: #fff; font-variant-numeric: tabular-nums; }
    .clock-date { color: rgba(255, 255, 255, 0.86); font-size: 14px; margin-top: 4px; font-weight: 500; }
    .gps-box {
      background: #f8fafc;
      border: 1px dashed #cbd5e1;
      border-radius: 14px;
      padding: 14px;
      margin-top: 8px;
    }
    .punch-big-btn {
      width: 100%;
      max-width: 340px;
      min-height: 64px;
      font-size: 17px;
      letter-spacing: 0.02em;
      border-radius: 16px;
    }
    .today-summary {
      margin-top: 18px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      display: flex;
      justify-content: center;
      gap: 20px;
      flex-wrap: wrap;
      font-size: 14px;
    }
    .review-toast {
      display:flex;
      align-items:flex-start;
      gap:12px;
      padding:14px 16px;
      margin-bottom:14px;
      border:1px solid #86efac;
      border-radius:16px;
      background:linear-gradient(135deg,#f0fdf4,#ecfdf5);
      color:#14532d;
      box-shadow:var(--shadow-sm);
      animation:fadeUp .2s ease-out;
    }
    .review-toast.rejected { border-color:#fca5a5; background:linear-gradient(135deg,#fff1f2,#fef2f2); color:#881337; }
    .review-toast-icon { width:30px;height:30px;display:grid;place-items:center;flex:0 0 30px;border-radius:10px;background:#dcfce7;font-weight:800; }
    .rejected .review-toast-icon { background:#ffe4e6; }
    .review-toast-copy { display:flex;flex:1;flex-direction:column;gap:3px;font-size:13px;line-height:1.45; }
    .review-toast-copy small { opacity:.8; }
    .dismiss-toast { border:0;background:transparent;color:inherit;font-size:22px;line-height:1;cursor:pointer; }
    .notification-history { margin-bottom:16px;padding:14px 18px; }
    .notification-history-head { display:flex;align-items:center;justify-content:space-between;margin-bottom:8px; }
    .notification-history-head h3 { margin:0;font-size:14px; }
    .notification-history-head span { min-width:22px;padding:2px 7px;border-radius:999px;background:#eef2ff;color:#4338ca;text-align:center;font-size:11px;font-weight:750; }
    .notification-history-item { display:flex;gap:10px;padding:10px 0;border-top:1px solid var(--border); }
    .notification-history-mark { width:22px;height:22px;display:grid;place-items:center;flex:0 0 22px;border-radius:50%;background:#dcfce7;color:#15803d;font-size:12px;font-weight:800; }
    .notification-history-mark.rejected { background:#fee2e2;color:#b91c1c; }
    .notification-history-item strong { font-size:12px; }
    .notification-history-item p { margin:2px 0;color:var(--text);font-size:12px; }
    .notification-history-item small { color:var(--muted);font-size:10px; }
    .payslip-card { padding:24px; }
    .payslip-head { display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:20px; }
    .payslip-head h2 { margin:4px 0;font-size:22px; }
    .payslip-head p { margin:0;color:var(--muted);font-size:13px; }
    .payslip-head input { min-height:40px;padding:8px 11px;border:1px solid var(--border);border-radius:10px;background:#fff;font:inherit; }
    .payslip-eyebrow { color:#4f46e5;font-size:10px;font-weight:800;letter-spacing:.12em; }
    .payslip-total { display:flex;flex-direction:column;align-items:center;gap:5px;padding:22px;margin-bottom:16px;border:1px solid #bfdbfe;border-radius:18px;background:linear-gradient(135deg,#eff6ff,#f5f3ff);color:#1e3a8a; }
    .payslip-total span { font-size:11px;font-weight:800;letter-spacing:.1em; }
    .payslip-total strong { font-size:32px;letter-spacing:-.04em; }
    .payslip-total small { color:var(--muted); }
    .payslip-table th { width:55%;color:var(--muted);font-weight:600; }
    .payslip-table td { text-align:right;font-variant-numeric:tabular-nums; }
    .payslip-final th,.payslip-final td { color:#1d4ed8;font-size:16px;font-weight:800;border-top:2px solid var(--border); }
    .payslip-note { margin:14px 0 0;color:var(--muted);font-size:12px;line-height:1.55; }
    .payslip-empty { padding:24px;text-align:center;color:var(--muted); }
    .schedule-head { display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px; }
    .schedule-head input { padding:8px 10px;border:1px solid var(--border);border-radius:9px;font:inherit; }
    .calendar-grid { display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:7px; }
    .calendar-weekday { padding:7px;text-align:center;color:var(--muted);font-size:11px;font-weight:800; }
    .calendar-day { min-height:98px;padding:9px;border:1px solid var(--border);border-radius:10px;background:#fff;display:flex;flex-direction:column;gap:5px; }
    .calendar-day.outside { opacity:.35;background:#f8fafc; }
    .calendar-day.has-shift { border-color:#c7d2fe;background:#f8faff; }
    .calendar-date { font-size:12px;font-weight:800; }
    .shift-name { color:#3730a3;font-size:12px; }
    .shift-time,.calendar-day small { color:var(--muted);font-size:10px; }
    .off-label { margin-top:auto;color:#94a3b8;font-size:10px; }
    .schedule-empty { text-align:center;color:var(--muted);padding:8px; }
    .confirm-backdrop { position:fixed;inset:0;z-index:1000;display:grid;place-items:center;padding:20px;background:rgba(15,23,42,.55);backdrop-filter:blur(3px); }
    .confirm-dialog { width:min(100%,420px);padding:26px;border:1px solid var(--border);border-radius:18px;background:#fff;box-shadow:0 24px 70px rgba(15,23,42,.25);text-align:center; }
    .confirm-icon { width:42px;height:42px;margin:0 auto 12px;display:grid;place-items:center;border-radius:50%;background:#eef2ff;color:#4338ca;font-size:22px;font-weight:800; }
    .confirm-dialog h2 { margin:0;font-size:20px; }
    .confirm-dialog p { margin:10px 0 22px;color:var(--muted); }
    .confirm-actions { display:flex;justify-content:center;gap:10px; }
    @media(max-width:600px) { .payslip-head { align-items:stretch;flex-direction:column; } .payslip-total strong { font-size:27px; } .calendar-grid { gap:3px; } .calendar-day { min-height:78px;padding:5px;border-radius:7px; } .shift-name { font-size:10px; } .shift-time { font-size:9px; } }
  `],
})
export class WorkerComponent implements OnInit, OnDestroy {
  Math = Math;
  tab = signal<'punch' | 'timesheet' | 'payslip' | 'leave' | 'schedule' | 'requests'>('punch');
  todayData = signal<any>(null);
  qrInfo = signal<any>(null);
  timesheet = signal<any>(null);
  leaveSummary = signal<any>(null);
  schedule = signal<any[]>([]);
  scheduleCalendar = signal<any[]>([]);
  weekDays = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
  requests = signal<any[]>([]);
  nowTime = signal(this.getClockStr());
  msg = signal('');
  err = signal('');
  submitting = signal(false);
  pendingPunch = signal<'check_in' | 'check_out' | null>(null);
  payslip = signal<any>(null);
  payslipPeriodStatus = signal<string>('draft');
  payslipSchedule = signal<any>(null);
  payslipLoading = signal(false);
  confirmingPayslip = signal(false);
  disputeOpen = signal(false);
  disputeNote = '';

  selectedLocationId = 1;
  punchMethod: 'gps' | 'qr' = 'gps';
  lat: number | null = null;
  lng: number | null = null;
  qrInput = '';
  month = vietnamMonthString();

  reqForm = {
    request_type: 'overtime',
    target_date: vietnamDateString(),
    start_time: '08:00',
    end_time: '17:00',
    hours: 2,
    reason: '',
    new_device_id: '',
  };

  leaveForm = {
    request_type: 'leave',
    target_date: vietnamDateString(),
    hours: 8,
    reason: '',
  };

  private timer: any;
  private unsubscribeOffline?: () => void;

  constructor(
    private api: ApiService,
    public auth: AuthService,
    public notifications: NotificationsService,
    private toast: ToastService,
    public offline: OfflinePunchService
  ) {}

  ngOnInit() {
    this.reqForm.new_device_id = this.auth.getDeviceId();
    this.loadToday();
    this.unsubscribeOffline = this.offline.onSynced(() => {
      this.loadToday();
      if (this.tab() === 'timesheet') this.loadTimesheet();
    });
    this.timer = setInterval(() => {
      this.nowTime.set(this.getClockStr());
    }, 1000);
  }

  ngOnDestroy() {
    if (this.timer) clearInterval(this.timer);
    if (this.unsubscribeOffline) this.unsubscribeOffline();
  }

  getClockStr() {
    return new Date().toLocaleTimeString('vi-VN', { hour12: false, timeZone: 'Asia/Ho_Chi_Minh' });
  }

  loadPayslip() {
    this.payslipLoading.set(true);
    this.api.getMyPayslip(this.month).subscribe({
      next: (res) => {
        this.payslip.set(res.payslip);
        this.payslipPeriodStatus.set(res.period_status || 'draft');
        this.payslipSchedule.set(res.schedule || null);
        this.payslipLoading.set(false);
      },
      error: (err) => {
        this.payslip.set(null);
        this.payslipLoading.set(false);
        this.err.set(err?.error?.detail || 'Không tải được phiếu lương');
      },
    });
  }

  confirmPayslipCorrect() {
    this.confirmingPayslip.set(true);
    this.api.confirmMyPayslip(this.month, 'confirmed', '').subscribe({
      next: (res) => {
        this.confirmingPayslip.set(false);
        if (res.payslip) this.payslip.set(res.payslip);
        this.disputeOpen.set(false);
        this.toast.show('success', res.message);
      },
      error: (err) => {
        this.confirmingPayslip.set(false);
        this.toast.show('error', err?.error?.detail || 'Không xác nhận được phiếu lương');
      },
    });
  }

  submitPayslipDispute() {
    this.confirmingPayslip.set(true);
    this.api.confirmMyPayslip(this.month, 'disputed', this.disputeNote).subscribe({
      next: (res) => {
        this.confirmingPayslip.set(false);
        if (res.payslip) this.payslip.set(res.payslip);
        this.disputeOpen.set(false);
        this.disputeNote = '';
        this.toast.show('success', res.message);
      },
      error: (err) => {
        this.confirmingPayslip.set(false);
        this.toast.show('error', err?.error?.detail || 'Không gửi được phản hồi');
      },
    });
  }

  money(value: number) {
    return new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(Number(value || 0));
  }

  notificationTypeLabel(type?: string) {
    const labels: Record<string, string> = {
      leave: 'Đơn nghỉ phép',
      overtime: 'Đơn tăng ca',
      missed_punch: 'Đơn bổ sung chấm công',
      device_change: 'Đơn đổi thiết bị',
    };
    return labels[type || ''] || 'Đơn yêu cầu';
  }

  loadToday() {
    this.api.getTodayStatus().subscribe({
      next: (res) => {
        this.todayData.set(res);
        this.offline.cacheTodayData(res);
        if (res.locations?.length) {
          this.selectedLocationId = res.locations[0].id;
        }
      },
      error: () => {
        const cached = this.offline.loadCachedTodayData();
        if (cached) {
          this.todayData.set(cached);
          if (cached.locations?.length) this.selectedLocationId = cached.locations[0].id;
        }
      },
    });
  }

  refreshQr() {
    // QR tokens are displayed at the gate/kiosk for admin/leader; workers enter or scan the token directly.
  }

  effectiveCheckedIn(): boolean {
    return Boolean(this.todayData()?.log?.check_in_at) || this.offline.pendingItems().some((p) => p.action === 'check_in');
  }

  effectiveCheckedOut(): boolean {
    return Boolean(this.todayData()?.log?.check_out_at) || this.offline.pendingItems().some((p) => p.action === 'check_out');
  }

  syncOfflineNow() {
    void this.offline.syncPending();
  }

  getBrowserGps() {
    if (!navigator.geolocation) {
      this.toast.show('error', 'Trình duyệt không hỗ trợ GPS');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        this.lat = Number(pos.coords.latitude.toFixed(6));
        this.lng = Number(pos.coords.longitude.toFixed(6));
        this.toast.show('success', 'Đã lấy tọa độ GPS thành công');
      },
      () => this.toast.show('error', 'Không lấy được GPS. Hãy cấp quyền vị trí hoặc dùng GPS mẫu.')
    );
    console.log('GPS:', this.lat, this.lng);
  }

  doPunch(action: 'check_in' | 'check_out') {
    this.msg.set('');
    this.err.set('');
    this.pendingPunch.set(action);
  }

  cancelPunch() {
    this.pendingPunch.set(null);
  }

  confirmPunch() {
    const action = this.pendingPunch();
    if (!action) return;
    this.pendingPunch.set(null);
    if (this.punchMethod === 'gps') {
      if (!navigator.geolocation) {
        this.toast.show('error', 'Trình duyệt không hỗ trợ GPS');
        return;
      }
      this.submitting.set(true);
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          this.lat = Number(pos.coords.latitude.toFixed(6));
          this.lng = Number(pos.coords.longitude.toFixed(6));
          this.sendPunch(action);
        },
        () => {
          this.submitting.set(false);
          this.toast.show('error', 'Không lấy được GPS. Hãy bật quyền vị trí rồi thử lại.');
        },
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
      );
      return;
    }
    this.sendPunch(action);
  }

  private sendPunch(action: 'check_in' | 'check_out') {
    const clientTimestamp = this.vietnamIsoNow();
    if (!this.offline.online()) {
      void this.queueOfflinePunch(action, clientTimestamp);
      return;
    }
    this.submitting.set(true);
    this.api
      .punch({
        action,
        method: this.punchMethod,
        location_id: this.selectedLocationId,
        latitude: this.lat,
        longitude: this.lng,
        qr_token: this.qrInput,
        device_id: this.auth.getDeviceId(),
      })
      .subscribe({
        next: (res) => {
          this.submitting.set(false);
          this.msg.set(res.message);
          this.loadToday();
        },
        error: (e) => {
          this.submitting.set(false);
          if (e?.status === 0) {
            void this.queueOfflinePunch(action, clientTimestamp);
            return;
          }
          this.err.set(e?.error?.detail || 'Chấm công thất bại');
        },
      });
  }

  private async queueOfflinePunch(action: 'check_in' | 'check_out', clientTimestamp: string) {
    this.submitting.set(false);
    if (this.punchMethod === 'qr') {
      this.err.set('Mã QR động hết hạn sau 30 giây nên không hỗ trợ lưu offline. Vui lòng chọn phương thức GPS khi mất mạng.');
      return;
    }
    await this.offline.enqueue({
      action,
      method: this.punchMethod,
      location_id: this.selectedLocationId,
      latitude: this.lat,
      longitude: this.lng,
      device_id: this.auth.getDeviceId(),
      client_timestamp: clientTimestamp,
    });
    const text = 'Mất sóng/offline: Đã lưu tạm vào IndexedDB kèm GPS & thời gian. Hệ thống sẽ tự đồng bộ khi có mạng.';
    this.msg.set(text);
    this.toast.show('info', text);
  }

  private vietnamIsoNow(): string {
    const parts = new Intl.DateTimeFormat('sv-SE', {
      timeZone: 'Asia/Ho_Chi_Minh',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    }).format(new Date());
    return parts.replace(' ', 'T');
  }

  acceptConsent() {
    this.auth.acceptConsent().subscribe();
  }

  loadTimesheet() {
    this.api.getMyTimesheet(this.month).subscribe((res) => this.timesheet.set(res));
  }

  loadLeaveSummary() {
    this.api.getLeaveSummary(this.month).subscribe((res) => this.leaveSummary.set(res));
  }

  submitLeaveRequest() {
    this.msg.set('');
    this.err.set('');
    this.api.createRequest(this.leaveForm).subscribe({
      next: () => {
        this.msg.set('Đã gửi đơn xin nghỉ phép thành công');
        this.leaveForm.reason = '';
        this.loadLeaveSummary();
      },
      error: (e) => this.err.set(e?.error?.detail || 'Gửi đơn thất bại'),
    });
  }

  loadSchedule() {
    const [year, month] = this.month.split('-').map(Number);
    const start = new Date(year, month - 1, 1);
    const end = new Date(year, month, 0);
    const startDate = this.localDate(start);
    const endDate = this.localDate(end);
    this.api.getMySchedule(startDate, endDate).subscribe((res) => {
      const items = res.items || [];
      this.schedule.set(items);
      const byDate = new Map<string, any>(items.map((item: any) => [item.work_date, item] as [string, any]));
      const offset = (start.getDay() + 6) % 7;
      const days = Math.ceil((offset + end.getDate()) / 7) * 7;
      const cells = Array.from({ length: days }, (_, index) => {
        const date = new Date(year, month - 1, index - offset + 1);
        const key = this.localDate(date);
        return { day: date.getDate(), inMonth: date.getMonth() === month - 1, item: byDate.get(key) || null };
      });
      this.scheduleCalendar.set(cells);
    });
  }

  private localDate(date: Date) {
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  }

  loadRequests() {
    this.api.listRequests().subscribe((res) => this.requests.set(res));
  }

  submitRequest() {
    this.msg.set('');
    this.err.set('');
    this.api.createRequest(this.reqForm).subscribe({
      next: () => {
        this.msg.set('Đã gửi đơn thành công');
        this.reqForm.reason = '';
        this.loadRequests();
      },
      error: (e) => this.err.set(e?.error?.detail || 'Gửi đơn thất bại'),
    });
  }

  cancelRequest(id: number) {
    this.msg.set('');
    this.err.set('');
    this.api.cancelRequest(id).subscribe({
      next: () => {
        this.msg.set('Đã hủy đơn');
        this.loadRequests();
      },
      error: (e) => this.err.set(e?.error?.detail || 'Không hủy được đơn'),
    });
  }

  formatTime(iso: string | null) {
    return iso ? iso.slice(11, 16) : '-';
  }

  statusLabel(s: string) {
    const map: Record<string, string> = {
      present: 'Đúng giờ',
      late: 'Đi trễ',
      early_leave: 'Về sớm',
      on_leave: 'Nghỉ phép',
      absent: 'Vắng',
    };
    return map[s] || s;
  }

  statusBadge(s: string) {
    if (s === 'present') return 'badge-success';
    if (s === 'late' || s === 'early_leave') return 'badge-warning';
    if (s === 'on_leave') return 'badge-info';
    return 'badge-danger';
  }

  reqTypeLabel(t: string) {
    const map: Record<string, string> = {
      leave: 'Xin nghỉ',
      overtime: 'Tăng ca',
      missed_punch: 'Quên chấm công',
      device_change: 'Đổi thiết bị',
    };
    return map[t] || t;
  }

  reqStatusLabel(s: string) {
    const map: Record<string, string> = {
      pending: 'Chờ Nhóm trưởng duyệt',
      leader_approved: 'Chờ Admin duyệt',
      approved: 'Thành công (Đã duyệt)',
      rejected: 'Thất bại (Từ chối)',
    };
    return map[s] || s;
  }

  reqBadge(s: string) {
    if (s === 'approved') return 'badge-success';
    if (s === 'leader_approved') return 'badge-info';
    if (s === 'rejected') return 'badge-danger';
    return 'badge-warning';
  }
}
