import { Injectable, signal } from '@angular/core';

export type ToastKind = 'success' | 'error' | 'info';

export interface AppToast {
  id: number;
  kind: ToastKind;
  message: string;
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  items = signal<AppToast[]>([]);
  private nextId = 1;
  private timers = new Map<number, ReturnType<typeof setTimeout>>();

  show(kind: ToastKind, message: string, duration = 4500) {
    const cleanMessage = message.trim();
    if (!cleanMessage) return;

    const id = this.nextId++;
    this.items.update((items) => [...items.slice(-3), { id, kind, message: cleanMessage }]);
    const timer = setTimeout(() => this.dismiss(id), duration);
    this.timers.set(id, timer);
  }

  dismiss(id: number) {
    const timer = this.timers.get(id);
    if (timer) clearTimeout(timer);
    this.timers.delete(id);
    this.items.update((items) => items.filter((item) => item.id !== id));
  }
}
