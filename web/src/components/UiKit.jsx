import React from 'react';
import { ArrowDownRight, ArrowUpRight, ExternalLink, Info, ShieldAlert } from 'lucide-react';

export const CHART_COLORS = ['#2563EB', '#0D9488', '#D97706', '#7C3AED', '#DC2626', '#64748B', '#0F2D59'];

export function Card({ children, className = '' }) {
  return (
    <div className={`bg-white border border-slate-200 rounded-xl shadow-[0_1px_2px_rgba(15,23,42,0.04)] ${className}`}>
      {children}
    </div>
  );
}

export function KpiCard({ title, value, delta, positive = true, icon: Icon, subtitle }) {
  return (
    <Card className="p-4 flex flex-col justify-between gap-2">
      <div className="flex items-center justify-between text-xs font-medium text-slate-500">
        <span>{title}</span>
        {Icon && (
          <span className="w-7 h-7 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center">
            <Icon className="w-4 h-4" />
          </span>
        )}
      </div>
      <div className="flex items-baseline gap-2.5">
        <span className="text-2xl font-bold tracking-tight text-slate-900">{value}</span>
        {delta !== undefined && delta !== null && (
          <span
            className={`inline-flex items-center gap-0.5 text-xs font-semibold px-1.5 py-0.5 rounded-md ${
              positive ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
            }`}
          >
            {positive ? <ArrowUpRight className="w-3 h-3" /> : <ArrowDownRight className="w-3 h-3" />}
            {delta}
          </span>
        )}
      </div>
      {subtitle && <div className="text-[11px] text-slate-400">{subtitle}</div>}
    </Card>
  );
}

export function Badge({ children, color = 'slate' }) {
  const styles = {
    blue: 'bg-blue-50 text-blue-700 border-blue-200',
    teal: 'bg-teal-50 text-teal-700 border-teal-200',
    green: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    amber: 'bg-amber-50 text-amber-800 border-amber-200',
    violet: 'bg-violet-50 text-violet-700 border-violet-200',
    red: 'bg-rose-50 text-rose-700 border-rose-200',
    slate: 'bg-slate-100 text-slate-700 border-slate-200',
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold border ${styles[color] || styles.slate}`}>
      {children}
    </span>
  );
}

export function CompanyAvatar({ domain, name, size = 26 }) {
  const cleanDomain = String(domain || '').replace(/^www\./, '').trim();
  const faviconUrl = cleanDomain
    ? `https://www.google.com/s2/favicons?domain=${encodeURIComponent(cleanDomain)}&sz=64`
    : null;
  const initials = String(name || 'M')
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || '')
    .join('');

  if (!faviconUrl) {
    return (
      <span
        style={{ width: size, height: size }}
        className="rounded-lg bg-slate-100 text-slate-700 font-bold text-xs flex items-center justify-center shrink-0"
      >
        {initials}
      </span>
    );
  }
  return (
    <img
      src={faviconUrl}
      alt={`${name} logo`}
      width={size}
      height={size}
      className="rounded-md bg-white border border-slate-200 object-contain shrink-0"
      onError={(e) => {
        e.currentTarget.style.display = 'none';
      }}
    />
  );
}

export function Sparkline({ points = [10, 14, 12, 18, 22, 25], positive = true }) {
  const max = Math.max(...points, 1);
  const min = Math.min(...points, 0);
  const span = Math.max(1, max - min);
  const coords = points
    .map((val, idx) => {
      const x = (idx / Math.max(1, points.length - 1)) * 68;
      const y = 20 - ((val - min) / span) * 16;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
  return (
    <svg width="72" height="24" viewBox="0 0 72 24" className="overflow-visible">
      <polyline
        fill="none"
        stroke={positive ? '#16A34A' : '#DC2626'}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={coords}
      />
    </svg>
  );
}

export function GuardrailBanner({ type = 'info', title, children }) {
  const isWarn = type === 'warn';
  return (
    <div
      className={`flex items-start gap-2.5 px-3.5 py-2.5 rounded-xl border text-xs ${
        isWarn
          ? 'bg-amber-50 border-amber-200 text-amber-900'
          : 'bg-blue-50/70 border-blue-200 text-slate-700'
      }`}
    >
      {isWarn ? (
        <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
      ) : (
        <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
      )}
      <div>
        {title && <span className="font-semibold mr-1">{title}:</span>}
        {children}
      </div>
    </div>
  );
}

export function EmptyState({ title, description }) {
  return (
    <Card className="p-8 text-center">
      <div className="text-sm font-semibold text-slate-800">{title}</div>
      <div className="text-xs text-slate-500 mt-1 max-w-md mx-auto">{description}</div>
    </Card>
  );
}

export function ExternalLinkPill({ href, label = 'Open' }) {
  if (!href) return <span className="text-slate-400 text-xs">-</span>;
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-800"
    >
      {label}
      <ExternalLink className="w-3 h-3" />
    </a>
  );
}
