import { HttpErrorResponse, HttpInterceptorFn, HttpResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, tap, throwError } from 'rxjs';
import { ToastService } from './toast.service';

export const apiToastInterceptor: HttpInterceptorFn = (request, next) => {
  const toast = inject(ToastService);
  const isApiRequest = request.url.startsWith('/api/');
  const isAuthFormRequest = /^\/api\/auth\/(login|register)$/.test(request.url);

  return next(request).pipe(
    tap((event) => {
      if (!isApiRequest || !(event instanceof HttpResponse) || request.method === 'GET') return;
      if (request.url.endsWith('/api/notifications/read')) return;
      if (isAuthFormRequest) {
        toast.show('success', request.url.endsWith('/login') ? 'Đăng nhập thành công' : 'Tạo tài khoản thành công');
        return;
      }
      const message = responseMessage(event.body);
      toast.show('success', message || successFallback(request.method));
    }),
    catchError((error: unknown) => {
      if (isApiRequest) toast.show('error', errorMessage(error));
      return throwError(() => error);
    })
  );
};

function responseMessage(body: unknown): string | null {
  if (!body || typeof body !== 'object' || !('message' in body)) return null;
  const message = (body as { message?: unknown }).message;
  return typeof message === 'string' && message.trim() ? message : null;
}

function successFallback(method: string): string {
  if (method === 'DELETE') return 'Đã xóa thành công';
  if (method === 'PUT' || method === 'PATCH') return 'Đã cập nhật thành công';
  return 'Thao tác thành công';
}

function errorMessage(error: unknown): string {
  if (error instanceof HttpErrorResponse) {
    const body = error.error;
    if (body && typeof body === 'object') {
      const detail = (body as { detail?: unknown; message?: unknown }).detail ?? (body as { message?: unknown }).message;
      if (typeof detail === 'string' && detail.trim()) return detail;
      if (Array.isArray(detail)) {
        const messages = detail.map((item) => typeof item?.msg === 'string' ? item.msg : '').filter(Boolean);
        if (messages.length) return messages.join(' · ');
      }
    }
    if (error.status === 0) return 'Không thể kết nối máy chủ. Vui lòng thử lại.';
    return error.status >= 500 ? 'Máy chủ đang gặp sự cố. Vui lòng thử lại sau.' : 'Yêu cầu chưa thực hiện được.';
  }
  return 'Đã xảy ra lỗi. Vui lòng thử lại.';
}
