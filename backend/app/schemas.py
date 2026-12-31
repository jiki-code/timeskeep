from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str
    device_id: Optional[str] = None


class RegisterRequest(BaseModel):
    phone: str = Field(..., min_length=9)
    password: str = Field(..., min_length=4)
    full_name: str = Field(..., min_length=2)
    username: Optional[str] = None
    employee_code: Optional[str] = None
    role: Literal["worker"] = "worker"
    team_id: Optional[int] = 1
    shift_id: Optional[int] = 1
    device_id: Optional[str] = None
    consent_accepted: bool = True


class ConsentRequest(BaseModel):
    accepted: bool = True


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=4)


class AnnouncementPayload(BaseModel):
    announcement_date: str
    title: str = Field(..., min_length=2, max_length=120)
    message: str = Field(..., min_length=2, max_length=3000)


class PunchRequest(BaseModel):
    action: Literal["check_in", "check_out"]
    method: Literal["gps", "qr"] = "gps"
    location_id: int = 1
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    qr_token: Optional[str] = None
    device_id: Optional[str] = None
    notes: str = ""
    client_timestamp: Optional[str] = None
    synced_offline: bool = False
    offline_id: Optional[str] = None


class CreateRequestPayload(BaseModel):
    request_type: Literal["leave", "overtime", "missed_punch", "device_change"]
    target_date: str
    end_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    hours: float = 0.0
    reason: str = Field(..., min_length=2)
    new_device_id: Optional[str] = None


class ReviewRequestPayload(BaseModel):
    status: Literal["approved", "rejected"]
    review_note: str = ""


class ProxyPunchPayload(BaseModel):
    user_id: int
    action: Literal["check_in", "check_out"]
    work_date: Optional[str] = None
    punch_time: Optional[str] = None  # HH:MM
    location_id: int = 1
    reason: str = Field(..., min_length=2)


class ConfirmDayPayload(BaseModel):
    work_date: str
    team_id: Optional[int] = None


class ShiftAssignmentPayload(BaseModel):
    user_id: int
    start_date: str
    end_date: str
    shift_id: int
    notes: str = ""


class EmployeeCreatePayload(BaseModel):
    username: str = Field(..., min_length=2)
    password: str = Field(..., min_length=4)
    full_name: str = Field(..., min_length=2)
    employee_code: str = Field(..., min_length=2)
    phone: str = Field(..., min_length=9)
    role: Literal["worker", "leader", "admin"]
    team_id: int = Field(..., ge=1)
    shift_id: int = Field(..., ge=1)
    annual_leave_balance: float = Field(..., ge=0)


class EmployeeUpdatePayload(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[Literal["worker", "leader", "admin"]] = None
    team_id: Optional[int] = None
    shift_id: Optional[int] = None
    annual_leave_balance: Optional[float] = None
    is_active: Optional[int] = None
    reset_device: bool = False


class TeamPayload(BaseModel):
    name: str
    description: str = ""
    leader_id: Optional[int] = None


class ShiftPayload(BaseModel):
    name: str
    start_time: str
    end_time: str
    break_minutes: int = 60
    is_overnight: int = 0
    min_staff: int = Field(default=0, ge=0)
    description: str = ""


class ShiftStaffingPayload(BaseModel):
    min_staff: int = Field(ge=0)


class LocationPayload(BaseModel):
    name: str
    address: str = ""
    latitude: float
    longitude: float
    radius_meters: int = 200


class HolidayPayload(BaseModel):
    holiday_date: str
    name: str
    multiplier: float = 3.0


class RulesUpdatePayload(BaseModel):
    late_grace_minutes: int
    early_leave_grace_minutes: int
    rounding_minutes: int
    ot_weekday_multiplier: float
    ot_weekend_multiplier: float
    ot_holiday_multiplier: float
    require_gps: int
    require_qr: int
    require_device_binding: int
    payroll_close_day: int = Field(default=1, ge=1, le=28)
    payroll_pay_day: int = Field(default=5, ge=1, le=31)


class MonthLockPayload(BaseModel):
    year_month: str


class PayrollUpdatePayload(BaseModel):
    monthly_salary: float = Field(..., ge=0)
    allowance: float = Field(0, ge=0)
    deduction: float = Field(0, ge=0)
    note: str = ""


class PayrollReopenPayload(BaseModel):
    reason: str = Field(..., min_length=3)


class ResetPasswordPayload(BaseModel):
    new_password: str = Field(..., min_length=6)


class PayslipConfirmPayload(BaseModel):
    status: Literal["confirmed", "disputed"]
    note: str = ""


class PayslipResolvePayload(BaseModel):
    resolution_note: str = Field(..., min_length=2)
