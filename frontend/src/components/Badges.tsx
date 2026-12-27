import React, { useState } from 'react';
import { Check, Copy } from 'lucide-react';

export function Badge({
  label,
  tone = 'slate',
}: {
  label: string;
  tone?: 'cyan' | 'green' | 'amber' | 'red' | 'slate' | 'purple';
}) {
  const map: Record<string, string> = {
    cyan: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
    green: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    red: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    purple: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
    slate: 'bg-slate-700/40 text-slate-300 border-slate-600/40',
  };
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium tracking-wide ${map[tone]}`}>
      {label}
    </span>
  );
}

export function ProvenanceBadge({ value }: { value?: string }) {
  const v = (value || '').toUpperCase();
  if (v === 'LIVE_BLOCKCHAIN') return <Badge label="LIVE BLOCKCHAIN" tone="green" />;
  if (v === 'INVESTIGATOR_VERIFIED') return <Badge label="VERIFIED INPUT" tone="cyan" />;
  if (v === 'PUBLIC_INTELLIGENCE') return <Badge label="PUBLIC INTEL" tone="purple" />;
  return <Badge label="DEMO DATA" tone="amber" />;
}

export function StatusBadge({ status }: { status?: string }) {
  const s = (status || '').toUpperCase();
  if (
    ['VERIFIED', 'INTEGRITY VERIFIED', 'SIGNATURE VALID', 'AUDIT CHAIN VALID', 'CONFIRMED', 'COMPLETED', 'CONNECTED', 'APPROVED_SIMULATED'].includes(s)
  ) {
    return <Badge label={s.replace(/_/g, ' ')} tone="green" />;
  }
  if (
    ['STRONGLY_SUPPORTED', 'UNDER_INVESTIGATION', 'ACTIVE', 'OK', 'SYNCED_DEMO', 'LIVE HTTP SANDBOX', 'CALLBACK_SENT', 'DISPATCHED_SANDBOX', 'DISPATCHED_LIVE'].includes(s)
  ) {
    return <Badge label={s.replace(/_/g, ' ')} tone="cyan" />;
  }
  if (
    ['PROBABLE', 'PENDING_REVIEW', 'PENDING_APPROVAL', 'DEMO MODE', 'ELEVATED', 'HIGH', 'DRAFT', 'EXTRACTED_PENDING_CONFIRMATION', 'CONFIGURATION REQUIRED'].includes(s)
  ) {
    return <Badge label={s.replace(/_/g, ' ')} tone="amber" />;
  }
  if (
    ['CRITICAL', 'HIGH_REVIEW_PRIORITY', 'INTEGRITY CHECK FAILED', 'SIGNATURE INVALID', 'FAILED', 'DISMISSED', 'PROVIDER_UNAVAILABLE', 'INVALID_ADDRESS'].includes(s)
  ) {
    return <Badge label={s.replace(/_/g, ' ')} tone="red" />;
  }
  return <Badge label={s.replace(/_/g, ' ') || 'UNKNOWN'} tone="slate" />;
}

export function TruncAddr({ addr, chars = 8 }: { addr?: string | null; chars?: number }) {
  const [copied, setCopied] = useState(false);
  if (!addr) return <span className="text-slate-500">—</span>;
  const short = addr.length > chars * 2 + 3 ? `${addr.slice(0, chars)}...${addr.slice(-chars)}` : addr;
  return (
    <button
      type="button"
      title={addr}
      onClick={() => {
        navigator.clipboard.writeText(addr);
        setCopied(true);
        setTimeout(() => setCopied(false), 1200);
      }}
      className="inline-flex items-center gap-1 font-mono text-xs text-cyan-300 hover:text-cyan-200"
    >
      {short}
      {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3 opacity-60" />}
    </button>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3 border-b border-borderline pb-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white">{title}</h1>
        <p className="mt-0.5 text-sm text-slate-400">{subtitle}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function NoticeBox({
  children,
  tone = 'amber',
}: {
  children: React.ReactNode;
  tone?: 'amber' | 'cyan' | 'red' | 'green';
}) {
  const cls = {
    amber: 'border-amber-500/30 bg-amber-500/10 text-amber-200',
    cyan: 'border-cyan-500/30 bg-cyan-500/10 text-cyan-200',
    red: 'border-rose-500/30 bg-rose-500/10 text-rose-200',
    green: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200',
  }[tone];
  return <div className={`rounded-md border px-3.5 py-2.5 text-xs leading-relaxed ${cls}`}>{children}</div>;
}
