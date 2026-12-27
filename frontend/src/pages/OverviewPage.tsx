import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api';
import { NoticeBox, PageHeader, ProvenanceBadge, StatusBadge } from '../components/Badges';

const COLORS = ['#06b6d4', '#10b981', '#f59e0b', '#8b5cf6', '#f43f5e'];

export function OverviewPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-overview'],
    queryFn: async () => (await api.get('/dashboard/overview')).data,
  });

  if (isLoading) return <div className="p-8 text-sm text-slate-400">Loading intelligence overview...</div>;
  if (error || !data) return <NoticeBox tone="red">Failed to load dashboard metrics from backend API.</NoticeBox>;

  const k = data.kpis;
  const kpiCards = [
    { label: 'Total Cases', value: k.total_cases, sub: `${k.active_cases} active` },
    { label: 'Wallets Analyzed', value: k.wallets_analyzed, sub: `${k.high_priority_wallets} high priority` },
    { label: 'Transactions Indexed', value: k.transactions_analyzed, sub: 'ETH / TRON / BTC' },
    { label: 'VASP Attributions', value: k.vasp_attributions, sub: 'Evidence-backed' },
    { label: 'Cross-Complaint Links', value: k.cross_complaint_links, sub: `${k.cross_chain_correlations} cross-chain` },
    { label: 'Evidence Vault', value: k.evidence_items, sub: `${k.reports_generated} PDF reports` },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Investigation Intelligence Overview"
        subtitle="Real-time metrics synthesized from persisted blockchain records, case files, and cryptographic evidence."
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge status={k.audit_chain_status} />
            <Link to="/complaints" className="btn-primary text-xs">
              + Intake Complaint
            </Link>
          </div>
        }
      />

      {data.demo_mode && <NoticeBox tone="amber">{data.provenance_banner}</NoticeBox>}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {kpiCards.map((c) => (
          <div key={c.label} className="panel-card p-3.5">
            <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">{c.label}</div>
            <div className="mt-1 text-2xl font-bold text-white">{c.value}</div>
            <div className="mt-0.5 text-[11px] text-cyan-400">{c.sub}</div>
          </div>
        ))}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="panel-card p-4 lg:col-span-2">
          <div className="mb-3 text-sm font-semibold text-white">Transaction Activity Timeline</div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.charts.transaction_timeline}>
                <CartesianGrid stroke="#1e2d4a" strokeDasharray="3 3" />
                <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} allowDecimals={false} />
                <Tooltip contentStyle={{ background: '#0d1526', border: '1px solid #1e2d4a', fontSize: 12 }} />
                <Bar dataKey="transactions" fill="#06b6d4" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel-card p-4">
          <div className="mb-3 text-sm font-semibold text-white">Blockchain Network Share</div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.charts.network_distribution}
                  dataKey="count"
                  nameKey="name"
                  innerRadius={48}
                  outerRadius={76}
                  paddingAngle={4}
                >
                  {data.charts.network_distribution.map((_: any, i: number) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: '#0d1526', border: '1px solid #1e2d4a', fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-1 flex flex-wrap justify-center gap-3 text-[11px] text-slate-300">
            {data.charts.network_distribution.map((n: any, i: number) => (
              <span key={n.name} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
                {n.name} ({n.count})
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom Tables */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="panel-card p-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm font-semibold text-white">Recent Investigation Cases</span>
            <Link to="/cases" className="text-xs text-cyan-400 hover:underline">
              View all
            </Link>
          </div>
          <div className="space-y-2">
            {data.recent_cases.map((c: any) => (
              <Link
                key={c.id}
                to="/cases"
                className="flex items-center justify-between gap-2 rounded-md border border-borderline/70 bg-obsidian/50 p-2.5 hover:border-cyan-500/40"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-cyan-400">{c.case_reference}</span>
                    <ProvenanceBadge value={c.data_provenance} />
                  </div>
                  <div className="mt-0.5 truncate text-xs text-slate-200">{c.title}</div>
                </div>
                <StatusBadge status={c.status} />
              </Link>
            ))}
          </div>
        </div>

        <div className="panel-card p-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm font-semibold text-white">Recent Signed Audit Events</span>
            <Link to="/security" className="text-xs text-cyan-400 hover:underline">
              Verify chain
            </Link>
          </div>
          <div className="space-y-1.5">
            {data.recent_activity.map((a: any) => (
              <div
                key={a.sequence}
                className="flex items-center justify-between gap-2 rounded border border-borderline/60 bg-obsidian/50 px-2.5 py-1.5 text-xs"
              >
                <div className="min-w-0">
                  <span className="mr-2 font-mono text-[10px] text-slate-500">#{a.sequence}</span>
                  <span className="font-medium text-slate-200">{a.action}</span>
                  <div className="truncate text-[11px] text-slate-500">{a.actor_email}</div>
                </div>
                <span className="shrink-0 font-mono text-[10px] text-slate-500">
                  {new Date(a.created_at).toLocaleTimeString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
