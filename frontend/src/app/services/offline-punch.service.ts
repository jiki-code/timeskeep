import { Injectable, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { ApiService } from './api.service';
import { AuthService } from './auth.service';
import { ToastService } from './toast.service';

export interface OfflinePunchItem {
  offline_id: string;
  user_id: number;
  action: 'check_in' | 'check_out';
  method: 'gps' | 'qr';
  location_id: number;
  latitude: number | null;
  longitude: number | null;
  qr_token?: string;
  device_id: string;
  client_timestamp: string;
  created_at: string;
}

const DB_NAME = 'timekeeping_offline';
const DB_VERSION = 1;
const STORE_NAME = 'pending_punches';
const TODAY_CACHE_KEY = 'tk_today_cache';

@Injectable({ providedIn: 'root' })
export class OfflinePunchService {
  online = signal<boolean>(typeof navigator !== 'undefined' ? navigator.onLine : true);
  pendingItems = signal<OfflinePunchItem[]>([]);
  syncing = signal<boolean>(false);

  private listenersBound = false;
  private onSyncedCallbacks = new Set<() => void>();

  constructor(
    private api: ApiService,
    private auth: AuthService,
    private toast: ToastService
  ) {
    this.bindNetworkListeners();
    void this.refreshQueue();
  }

  onSynced(cb: () => void): () => void {
    this.onSyncedCallbacks.add(cb);
    return () => this.onSyncedCallbacks.delete(cb);
  }

  cacheTodayData(data: any) {
    try {
      const uid = this.auth.user()?.id;
      if (!uid || !data) return;
      localStorage.setItem(`${TODAY_CACHE_KEY}:${uid}`, JSON.stringify(data));
    } catch {
      // Ignore storage quota issues.
    }
  }

  loadCachedTodayData(): any | null {
    try {
      const uid = this.auth.user()?.id;
      if (!uid) return null;
      const raw = localStorage.getItem(`${TODAY_CACHE_KEY}:${uid}`);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  async enqueue(item: Omit<OfflinePunchItem, 'offline_id' | 'created_at' | 'user_id'>): Promise<OfflinePunchItem> {
    const uid = this.auth.user()?.id || 0;
    const record: OfflinePunchItem = {
      ...item,
      user_id: uid,
      offline_id: `off-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      created_at: new Date().toISOString(),
    };
    const db = await this.openDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).put(record);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    await this.refreshQueue();
    return record;
  }

  async refreshQueue(): Promise<OfflinePunchItem[]> {
    const uid = this.auth.user()?.id;
    try {
      const db = await this.openDb();
      const all = await new Promise<OfflinePunchItem[]>((resolve, reject) => {
        const tx = db.transaction(STORE_NAME, 'readonly');
        const req = tx.objectStore(STORE_NAME).getAll();
        req.onsuccess = () => resolve((req.result || []) as OfflinePunchItem[]);
        req.onerror = () => reject(req.error);
      });
      const filtered = uid ? all.filter((x) => x.user_id === uid) : all;
      filtered.sort((a, b) => a.client_timestamp.localeCompare(b.client_timestamp));
      this.pendingItems.set(filtered);
      return filtered;
    } catch {
      this.pendingItems.set([]);
      return [];
    }
  }

  async remove(offlineId: string): Promise<void> {
    const db = await this.openDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).delete(offlineId);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    await this.refreshQueue();
  }

  async syncPending(silent = false): Promise<number> {
    if (this.syncing() || !this.auth.getToken()) return 0;
    if (typeof navigator !== 'undefined' && !navigator.onLine) return 0;

    const queue = await this.refreshQueue();
    if (!queue.length) return 0;

    this.syncing.set(true);
    let syncedCount = 0;
    try {
      for (const item of queue) {
        try {
          await firstValueFrom(
            this.api.punch({
              action: item.action,
              method: item.method,
              location_id: item.location_id,
              latitude: item.latitude,
              longitude: item.longitude,
              qr_token: item.qr_token,
              device_id: item.device_id,
              client_timestamp: item.client_timestamp,
              synced_offline: true,
              offline_id: item.offline_id,
            })
          );
          await this.remove(item.offline_id);
          syncedCount += 1;
        } catch (err: any) {
          if (err?.status === 0) {
            break;
          }
          if (err?.status >= 400 && err?.status < 500) {
            await this.remove(item.offline_id);
            this.toast.show('error', `Đồng bộ offline thất bại: ${err?.error?.detail || 'Dữ liệu không hợp lệ'}`);
          } else {
            break;
          }
        }
      }
      if (syncedCount > 0) {
        this.toast.show('success', `Đã đồng bộ ${syncedCount} lượt chấm công offline`);
        this.onSyncedCallbacks.forEach((cb) => cb());
      } else if (!silent && queue.length > 0 && !this.online()) {
        this.toast.show('info', 'Chưa có mạng, dữ liệu vẫn đang được lưu an toàn trên thiết bị');
      }
      return syncedCount;
    } finally {
      this.syncing.set(false);
    }
  }

  private bindNetworkListeners() {
    if (this.listenersBound || typeof window === 'undefined') return;
    this.listenersBound = true;
    window.addEventListener('online', () => {
      this.online.set(true);
      void this.syncPending();
    });
    window.addEventListener('offline', () => {
      this.online.set(false);
    });
  }

  private openDb(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
      if (typeof indexedDB === 'undefined') {
        reject(new Error('IndexedDB không khả dụng'));
        return;
      }
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: 'offline_id' });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }
}
