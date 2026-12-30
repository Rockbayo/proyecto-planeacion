import { Injectable, OnDestroy, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { getApiBaseUrl } from '../interceptors/api-base.interceptor';
import { SopApiService } from './sop-api.service';

export type OfflineQueueKind =
  | 'piloto'
  | 'poscosecha'
  | 'alerta'
  | 'mipe_aplicada'
  | 'piloto_ciclo_crear'
  | 'piloto_ciclo_editar'
  | 'piloto_ciclo_finalizar'
  | 'piloto_corte'
  | 'piloto_perdida';

export interface OfflineCapturaItem {
  localId: string;
  sedeId: string;
  kind: OfflineQueueKind;
  queuedAt: string;
  payload: Record<string, any>;
}

export interface QrCamaParsed {
  bloque: string;
  nave: string;
  lado: string;
  cama: string;
  variedad: string;
}

export interface OfflineCatalogCache {
  bloques: string[];
  variedades: string[];
  ordenesMipe: any[];
  pilotoCiclos?: any[];
  causales?: string[];
  productos?: string[];
}

const STORAGE_KEY = 'terraplan_offline_campo_queue_v1';
const CACHE_KEY = 'terraplan_offline_catalogos_v1';

@Injectable({ providedIn: 'root' })
export class OfflineCampoQueueService implements OnDestroy {
  private readonly api = inject(SopApiService);

  readonly online = signal<boolean>(typeof navigator !== 'undefined' ? navigator.onLine : true);
  readonly syncing = signal<boolean>(false);
  readonly queue = signal<OfflineCapturaItem[]>(this.readStorage());
  readonly pendingCount = computed(() => this.queue().length);
  readonly lastSyncedAt = signal<number>(0);
  private monitorTimer: any = null;
  private probing = false;

  private readonly onOnline = () => {
    void this.checkServerReachable();
  };

  private readonly onVisibility = () => {
    if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
      void this.checkServerReachable();
    }
  };

  private readonly onOffline = () => {
    this.online.set(false);
  };

  constructor() {
    if (typeof window !== 'undefined') {
      window.addEventListener('online', this.onOnline);
      window.addEventListener('offline', this.onOffline);
      document.addEventListener('visibilitychange', this.onVisibility);
    }
  }

  ngOnDestroy(): void {
    this.stopReachabilityMonitor();
    if (typeof window !== 'undefined') {
      window.removeEventListener('online', this.onOnline);
      window.removeEventListener('offline', this.onOffline);
      document.removeEventListener('visibilitychange', this.onVisibility);
    }
  }

  markOffline(): void {
    this.online.set(false);
  }

  startReachabilityMonitor(): void {
    void this.checkServerReachable();
    if (!this.monitorTimer && typeof window !== 'undefined') {
      this.monitorTimer = setInterval(() => void this.checkServerReachable(), 15000);
    }
  }

  stopReachabilityMonitor(): void {
    if (this.monitorTimer) {
      clearInterval(this.monitorTimer);
      this.monitorTimer = null;
    }
  }

  async checkServerReachable(): Promise<boolean> {
    if (typeof navigator !== 'undefined' && !navigator.onLine) {
      this.online.set(false);
      return false;
    }
    if (this.probing) return this.online();
    this.probing = true;
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const t = ctrl ? setTimeout(() => ctrl.abort(), 2500) : null;
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/health`, {
        method: 'GET',
        cache: 'no-store',
        signal: ctrl?.signal,
      });
      const ok = res.ok;
      this.online.set(ok);
      if (ok && this.queue().length > 0) {
        void this.syncAll();
      }
      return ok;
    } catch {
      this.online.set(false);
      return false;
    } finally {
      if (t) clearTimeout(t);
      this.probing = false;
    }
  }

  enqueue(payload: Record<string, any>, kind: OfflineQueueKind = 'piloto'): OfflineCapturaItem {
    const item: OfflineCapturaItem = {
      localId: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      sedeId: this.api.sedeId(),
      kind,
      queuedAt: new Date().toISOString(),
      payload: { ...payload },
    };
    const next = [item, ...this.queue()];
    this.queue.set(next);
    this.writeStorage(next);
    return item;
  }

  async syncAll(): Promise<{ synced: number; failed: number }> {
    const current = [...this.queue()].reverse();
    if (!current.length || this.syncing() || !this.online()) {
      return { synced: 0, failed: 0 };
    }
    this.syncing.set(true);
    let synced = 0;
    const remaining: OfflineCapturaItem[] = [];
    const idMap = new Map<number, number>();

    for (const item of current) {
      try {
        const k = item.kind || 'piloto';
        const rawCid = Number(item.payload['ciclo_id'] || item.payload['id'] || 0);
        const cid = idMap.get(rawCid) ?? rawCid;
        if (k === 'poscosecha') {
          await firstValueFrom(this.api.registrarPoscosechaDiaria(item.payload));
        } else if (k === 'alerta') {
          await firstValueFrom(this.api.registrarMipeMonitoreo(item.payload));
        } else if (k === 'mipe_aplicada') {
          await firstValueFrom(this.api.actualizarEstadoMipe(Number(item.payload['id']), 'APLICADA'));
        } else if (k === 'piloto_ciclo_crear') {
          const res = await firstValueFrom(this.api.crearPilotoCiclo(item.payload));
          if (item.payload['local_ciclo_id'] && res?.ciclo?.id) {
            idMap.set(Number(item.payload['local_ciclo_id']), Number(res.ciclo.id));
          }
        } else if (k === 'piloto_ciclo_editar') {
          await firstValueFrom(this.api.editarPilotoCiclo(cid, { ...item.payload, ciclo_id: cid, id: cid }));
        } else if (k === 'piloto_ciclo_finalizar') {
          await firstValueFrom(this.api.finalizarPilotoCiclo(cid));
        } else if (k === 'piloto_corte') {
          await firstValueFrom(this.api.registrarPilotoCorte(cid, { ...item.payload, ciclo_id: cid }));
        } else if (k === 'piloto_perdida') {
          await firstValueFrom(this.api.registrarPilotoPerdida(cid, { ...item.payload, ciclo_id: cid }));
        } else {
          await firstValueFrom(this.api.registrarCapturaMovil(item.payload));
        }
        synced += 1;
      } catch {
        remaining.push(item);
      }
    }

    const orderedRemaining = remaining.reverse();
    this.queue.set(orderedRemaining);
    this.writeStorage(orderedRemaining);
    this.syncing.set(false);
    if (synced > 0) {
      this.lastSyncedAt.set(Date.now());
    }
    return { synced, failed: orderedRemaining.length };
  }

  saveCatalogCache(patch: Partial<OfflineCatalogCache>): void {
    try {
      const prev = this.readCatalogCache();
      localStorage.setItem(CACHE_KEY, JSON.stringify({ ...prev, ...patch }));
    } catch {}
  }

  readCatalogCache(): OfflineCatalogCache {
    try {
      const raw = localStorage.getItem(CACHE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        return {
          bloques: Array.isArray(parsed?.bloques) ? parsed.bloques : ['01'],
          variedades: Array.isArray(parsed?.variedades) ? parsed.variedades : [],
          ordenesMipe: Array.isArray(parsed?.ordenesMipe) ? parsed.ordenesMipe : [],
          pilotoCiclos: Array.isArray(parsed?.pilotoCiclos) ? parsed.pilotoCiclos : [],
          causales: Array.isArray(parsed?.causales) ? parsed.causales : [],
          productos: Array.isArray(parsed?.productos) ? parsed.productos : [],
        };
      }
    } catch {}
    return { bloques: ['01'], variedades: [], ordenesMipe: [], pilotoCiclos: [], causales: [], productos: [] };
  }

  clearQueue(): void {
    this.queue.set([]);
    this.writeStorage([]);
  }

  parseQrCama(raw: string): QrCamaParsed | null {
    const txt = String(raw || '').trim();
    if (!txt) return null;
    try {
      const qIdx = txt.indexOf('?');
      const qs = qIdx >= 0 ? txt.slice(qIdx + 1) : txt;
      const params = new URLSearchParams(qs);
      const b = (params.get('b') || params.get('bloque') || '').trim().toUpperCase();
      const n = (params.get('n') || params.get('nave') || '').trim();
      const l = (params.get('l') || params.get('lado') || 'A').trim().toUpperCase().slice(0, 1) || 'A';
      const c = (params.get('c') || params.get('cama') || '').trim();
      const v = (params.get('v') || params.get('variedad') || '').trim();
      if (!b && !c && !v) return null;
      return { bloque: b, nave: n, lado: l, cama: c, variedad: v };
    } catch {
      return null;
    }
  }

  private readStorage(): OfflineCapturaItem[] {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  private writeStorage(items: OfflineCapturaItem[]): void {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch {}
  }
}
