import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { AuthService } from './auth.service';

@Injectable({ providedIn: 'root' })
export class ApiService {
  constructor(private http: HttpClient, private auth: AuthService) {}

  private opts() {
    return { headers: this.auth.authHeaders() };
  }

  // Worker / Attendance
  getTodayStatus() {
    return this.http.get<any>('/api/attendance/today', this.opts());
  }

  getQrToken(locationId: number) {
    return this.http.get<any>(`/api/attendance/qr/${locationId}`, this.opts());
  }

  punch(payload: any) {
    console.log("🚀 ~ ApiService ~ punch ~ payload:", payload)
    return this.http.post<any>('/api/attendance/punch', payload, this.opts());
  }

  getMyTimesheet(month: string) {
    return this.http.get<any>(`/api/attendance/my-timesheet?month=${month}`, this.opts());
  }

  getLeaveSummary(month: string) {
    return this.http.get<any>(`/api/attendance/leave-summary?month=${month}`, this.opts());
  }

  getMySchedule(startDate: string, endDate: string) {
    return this.http.get<any>(`/api/attendance/my-schedule?start_date=${startDate}&end_date=${endDate}`, this.opts());
  }

  checkReminders() {
    return this.http.post<any>('/api/attendance/reminders/check', {}, this.opts());
  }

  // Requests
  getNotifications() {
    return this.http.get<any[]>('/api/notifications', this.opts());
  }

  markNotificationsRead() {
    return this.http.post<any>('/api/notifications/read', {}, this.opts());
  }

  getTodayAnnouncement() {
    return this.http.get<any | null>('/api/announcements/today', this.opts());
  }

  listAnnouncements() {
    return this.http.get<any[]>('/api/admin/announcements', this.opts());
  }

  saveAnnouncement(payload: { announcement_date: string; title: string; message: string }) {
    return this.http.put<any>('/api/admin/announcements', payload, this.opts());
  }

  deleteAnnouncement(announcementDate: string) {
    return this.http.delete<any>(`/api/admin/announcements/${announcementDate}`, this.opts());
  }

  listRequests() {
    return this.http.get<any[]>('/api/requests', this.opts());
  }

  createRequest(payload: any) {
    return this.http.post<any>('/api/requests', payload, this.opts());
  }

  reviewRequest(id: number, status: 'approved' | 'rejected', review_note: string) {
    return this.http.post<any>(
      `/api/requests/${id}/review`,
      { status, review_note },
      this.opts()
    );
  }

  cancelRequest(id: number) {
    return this.http.post<any>(`/api/requests/${id}/cancel`, {}, this.opts());
  }

  // Leader
  getTeamStatus(workDate: string) {
    return this.http.get<any>(`/api/leader/team-status?work_date=${workDate}`, this.opts());
  }

  proxyPunch(payload: any) {
    return this.http.post<any>('/api/leader/proxy-punch', payload, this.opts());
  }

  confirmDay(work_date: string) {
    return this.http.post<any>('/api/leader/confirm-day', { work_date }, this.opts());
  }

  getPayroll(month: string) {
    return this.http.get<any>(`/api/payroll?month=${month}`, this.opts());
  }

  reviewTeamPayroll(month: string) {
    return this.http.post<any>(`/api/payroll/review-team?month=${month}`, {}, this.opts());
  }

  getPayrollReviewStatus(month: string) {
    return this.http.get<any>(`/api/payroll/review-status?month=${month}`, this.opts());
  }

  getTeamMonthlyAttendance(month: string) {
    return this.http.get<any>(`/api/leader/monthly-attendance?month=${month}`, this.opts());
  }

  closePayroll(month: string) {
    return this.http.post<any>(`/api/payroll/close?month=${month}`, {}, this.opts());
  }

  reopenPayroll(month: string, reason: string) {
    return this.http.post<any>(`/api/payroll/reopen?month=${month}`, { reason }, this.opts());
  }

  updatePayroll(userId: number, month: string, payload: any) {
    return this.http.put<any>(`/api/payroll/${userId}?month=${month}`, payload, this.opts());
  }

  exportPayrollExcel(month: string) {
    return this.http.get(`/api/payroll/export-excel?month=${month}`, {
      ...this.opts(),
      responseType: 'blob',
    });
  }

  getMyPayslip(month: string) {
    return this.http.get<any>(`/api/payroll/me?month=${month}`, this.opts());
  }

  confirmMyPayslip(month: string, status: 'confirmed' | 'disputed', note = '') {
    return this.http.post<any>(`/api/payroll/me/confirm?month=${month}`, { status, note }, this.opts());
  }

  resolvePayslipDispute(userId: number, month: string, resolution_note: string) {
    return this.http.post<any>(
      `/api/payroll/${userId}/resolve-dispute?month=${month}`,
      { resolution_note },
      this.opts()
    );
  }

  getTeamSchedule(startDate?: string, endDate?: string) {
    const range = startDate && endDate ? `?start_date=${startDate}&end_date=${endDate}` : '';
    return this.http.get<any[]>(`/api/leader/schedule${range}`, this.opts());
  }

  upsertSchedule(payload: any) {
    return this.http.post<any>('/api/leader/schedule', payload, this.opts());
  }

  // Admin
  listEmployees() {
    return this.http.get<any[]>('/api/admin/employees', this.opts());
  }

  createEmployee(payload: any) {
    return this.http.post<any>('/api/admin/employees', payload, this.opts());
  }

  updateEmployee(id: number, payload: any) {
    return this.http.put<any>(`/api/admin/employees/${id}`, payload, this.opts());
  }

  deleteEmployee(id: number) {
    return this.http.delete<any>(`/api/admin/employees/${id}`, this.opts());
  }

  resetEmployeePassword(id: number, new_password: string) {
    return this.http.post<any>(`/api/admin/employees/${id}/reset-password`, { new_password }, this.opts());
  }

  updateTeam(id: number, payload: any) {
    return this.http.put<any>(`/api/admin/teams/${id}`, payload, this.opts());
  }

  updateShift(id: number, payload: any) {
    return this.http.put<any>(`/api/admin/shifts/${id}`, payload, this.opts());
  }

  updateLocation(id: number, payload: any) {
    return this.http.put<any>(`/api/admin/locations/${id}`, payload, this.opts());
  }

  listTeams() {
    return this.http.get<any[]>('/api/admin/teams', this.opts());
  }

  listShifts() {
    return this.http.get<any[]>('/api/admin/shifts', this.opts());
  }

  createShift(payload: any) {
    return this.http.post<any>('/api/admin/shifts', payload, this.opts());
  }

  updateShiftStaffing(id: number, min_staff: number) {
    return this.http.put<any>(`/api/admin/shifts/${id}/staffing`, { min_staff }, this.opts());
  }

  getScheduleCoverage(startDate: string, endDate: string) {
    return this.http.get<any>(`/api/leader/schedule/coverage?start_date=${startDate}&end_date=${endDate}`, this.opts());
  }

  listLocations() {
    return this.http.get<any[]>('/api/admin/locations', this.opts());
  }

  createLocation(payload: any) {
    return this.http.post<any>('/api/admin/locations', payload, this.opts());
  }

  listHolidays() {
    return this.http.get<any[]>('/api/admin/holidays', this.opts());
  }

  createHoliday(payload: any) {
    return this.http.post<any>('/api/admin/holidays', payload, this.opts());
  }

  deleteHoliday(id: number) {
    return this.http.delete<any>(`/api/admin/holidays/${id}`, this.opts());
  }

  getRules() {
    return this.http.get<any>('/api/admin/rules', this.opts());
  }

  updateRules(payload: any) {
    return this.http.put<any>('/api/admin/rules', payload, this.opts());
  }

  getAdminTimesheet(month: string) {
    return this.http.get<any>(`/api/admin/timesheet?month=${month}`, this.opts());
  }

  lockMonth(year_month: string) {
    return this.http.post<any>('/api/admin/lock-month', { year_month }, this.opts());
  }

  unlockMonth(year_month: string) {
    return this.http.post<any>('/api/admin/unlock-month', { year_month }, this.opts());
  }

  exportExcel(month: string) {
    return this.http.get(`/api/admin/export-excel?month=${month}`, {
      ...this.opts(),
      responseType: 'blob',
    });
  }

  getAuditLogs() {
    return this.http.get<any[]>('/api/admin/audit-logs', this.opts());
  }

  getOnShiftDashboard(workDate: string) {
    return this.http.get<any>(`/api/admin/on-shift-dashboard?work_date=${workDate}`, this.opts());
  }
}
