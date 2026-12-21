const INT_FMT = new Intl.NumberFormat('es-CO', {
  maximumFractionDigits: 0,
});

const DEC1_FMT = new Intl.NumberFormat('es-CO', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function toFiniteNumber(value: number | null | undefined): number | null {
  if (value === null || value === undefined || (value as unknown) === '') return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

export function fmtInt(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0';
  return INT_FMT.format(Math.round(n));
}

export function fmtSignedInt(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0';
  const rounded = Math.round(n);
  const formatted = INT_FMT.format(Math.abs(rounded));
  if (rounded > 0) return `+${formatted}`;
  if (rounded < 0) return `-${formatted}`;
  return '0';
}

export function fmtPct(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0,0%';
  return `${DEC1_FMT.format(n)}%`;
}

export function fmtDec1(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0,0';
  return DEC1_FMT.format(n);
}

export function fmtSem(value: unknown): string {
  const raw = String(value ?? '').trim();
  if (!raw || raw === '-') return raw;
  const clean = raw.replace(/^[sS]/, '').replace(/\.0$/, '');
  if (/^\d{6}$/.test(clean)) return clean.slice(-4);
  if (/^\d{4}$/.test(clean)) return clean;
  if (/^\d{1,2}$/.test(clean)) {
    const yy = String(new Date().getFullYear()).slice(-2);
    return `${yy}${clean.padStart(2, '0')}`;
  }
  return clean;
}

export function currentIsoWeek(): string {
  const now = new Date();
  const d = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil((((d.getTime() - yearStart.getTime()) / 86400000) + 1) / 7);
  return `S${d.getUTCFullYear()}${String(weekNo).padStart(2, '0')}`;
}

export function isActualIsoWeek(sem: unknown, referenceWeek?: string): boolean {
  const target = (referenceWeek || currentIsoWeek()).replace(/^s/i, 'S').trim();
  const norm = String(sem || '').trim();
  return norm === target || `S${norm}` === target;
}

export function isNum(v: unknown): boolean {
  return typeof v === 'number' && Number.isFinite(v);
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function downloadCsv(content: string, filename: string, bom = true): void {
  const payload = bom ? '\uFEFF' + content : content;
  downloadBlob(new Blob([payload], { type: 'text/csv;charset=utf-8;' }), filename);
}

export function chartTheme(dark: boolean): { axisClr: string; gridClr: string; labelClr: string; pillBg: string } {
  return {
    axisClr: dark ? '#8b94a3' : '#1e293b',
    gridClr: dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.12)',
    labelClr: dark ? '#e2e8f0' : '#0f172a',
    pillBg: dark ? 'rgba(10, 26, 22, 0.92)' : 'rgba(255, 255, 255, 0.94)',
  };
}

export function crispTooltip(dark: boolean, trigger: 'axis' | 'item' = 'axis'): Record<string, any> {
  return {
    trigger,
    confine: true,
    transitionDuration: 0,
    position: (pos: number[], _p: any, _dom: any, _rect: any, size: any) => {
      const [x, y] = pos;
      const viewW = size?.viewSize?.[0] || 800;
      const viewH = size?.viewSize?.[1] || 300;
      const boxW = size?.contentSize?.[0] || 180;
      const boxH = size?.contentSize?.[1] || 80;
      const rawLeft = x + boxW + 24 > viewW ? x - boxW - 18 : x + 18;
      const left = Math.max(8, Math.min(rawLeft, viewW - boxW - 8));
      const top = y < viewH * 0.55
        ? Math.min(viewH - boxH - 8, Math.max(viewH * 0.55, y + 18))
        : Math.max(8, y - boxH - 18);
      return [left, top];
    },
    backgroundColor: dark ? '#121316' : '#ffffff',
    borderColor: dark ? '#27272a' : '#e2e8f0',
    borderWidth: 1,
    padding: [8, 12],
    textStyle: {
      color: dark ? '#f4f4f5' : '#0f172a',
      fontFamily: 'Geist, Inter, system-ui, -apple-system, sans-serif',
      fontSize: 12,
      fontWeight: 500,
    },
    extraCssText:
      'box-shadow: var(--shadow-popover); border-radius: 10px; -webkit-font-smoothing: subpixel-antialiased; text-rendering: optimizeLegibility; will-change: auto;',
  };
}
