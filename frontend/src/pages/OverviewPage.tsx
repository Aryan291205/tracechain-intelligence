import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  FileCheck2,
  FolderKanban,
  GitCompareArrows,
  Landmark,
  Network,
  Plus,
  Search,
  Wallet,
} from 'lucide-react';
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
import { NoticeBox, StatusBadge } from '../components/Badges';

const COLORS = ['#22D3EE', '#6366F1', '#10B981', '#F59E0B', '#A78BFA'];

export function OverviewPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-overview'],
    queryFn: async () => (await api.get('/dashboard/overview')).data,
  });

  if (isLoading) return <div className="p-8 text-sm text-slate-400">Loading command overview...</div>;
  if (error || !data) return <NoticeBox tone="red">Unable to load dashboard data.</NoticeBox>;

  const k = data.kpis;
  const kpiCards = [
    {
      label: 'Active Cases',
      value: k.active_cases,
      sub: `${k.total_cases} total cases`,
      to: '/cases',
      icon: FolderKanban,
      accent: 'from-cyan-400 to-sky-400',
      iconCls: 'bg-cyan-500/15 text-cyan-300 border-cyan-400/25',
      subCls: 'text-cyan-300',
    },
    {
      label: 'Wallets Tracked',
      value: k.wallets_analyzed,
      sub: `${k.high_priority_wallets} high priority`,
      to: '/wallets',
      icon: Wallet,
      accent: 'from-indigo-400 to-violet-400',
      iconCls: 'bg-indigo-500/15 text-indigo-300 border-indigo-400/25',
      subCls: 'text-indigo-300',
    },
    {
      label: 'Transactions',
      value: k.transactions_analyzed,
      sub: 'Normalized transfers',
      to: '/transactions',
      icon: Search,
      accent: 'from-sky-400 to-blue-400',
      iconCls: 'bg-sky-500/15 text-sky-300 border-sky-400/25',
      subCls: 'text-sky-300',
    },
    {
      label: 'Exchanges Found',
      value: k.vasp_attributions,
      sub: 'Matched service leads',
      to: '/vasp',
      icon: Landmark,
      accent: 'from-emerald-400 to-teal-400',
      iconCls: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/25',
      subCls: 'text-emerald-300',
    },
    {
      label: 'Related Cases',
      value: k.cross_complaint_links,
      sub: `${k.cross_chain_correlations} cross-chain`,
      to: '/correlations',
      icon: GitCompareArrows,
      accent: 'from-amber-400 to-orange-400',
      iconCls: 'bg-amber-500/15 text-amber-300 border-amber-400/25',
      subCls: 'text-amber-300',
    },
    {
      label: 'Evidence Files',
      value: k.evidence_items,
      sub: `${k.reports_generated} signed reports`,
      to: '/evidence',
      icon: FileCheck2,
      accent: 'from-violet-400 to-fuchsia-400',
      iconCls: 'bg-violet-500/15 text-violet-300 border-violet-400/25',
      subCls: 'text-violet-300',
    },
  ];

  return (
    <div className="space-y-5">
      {/* Panoramic Command Banner */}
      <section className="relative overflow-hidden rounded-2xl border border-cyan-400/20 bg-[#0A1428] shadow-card">
        <img
          src="/images/overview-banner.jpg"
          alt="Abstract flowing ledger streams"
          className="absolute inset-0 h-full w-full object-cover object-center opacity-70"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-[#070E1D]/95 via-[#09152B]/80 to-[#09152B]/25" />
        <div className="absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-amber-400 via-cyan-400 to-indigo-400 opacity-80" />

        <div className="relative z-10 flex flex-wrap items-end justify-between gap-4 p-6 md:p-7">
          <div className="max-w-xl">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-500/12 px-2.5 py-0.5 text-[10.5px] font-semibold uppercase tracking-[0.14em] text-cyan-200">
                <span className="h-1.5 w-1.5 rounded-full bg-cyan-400" />
                Command Overview
              </span>
              <StatusBadge status={k.audit_chain_status} />
            </div>
            <h1 className="font-display text-2xl font-extrabold tracking-tight heading-gradient md:text-3xl">
              Investigation Command Center
            </h1>
            <p className="mt-1.5 text-sm text-slate-300">
              Monitor active cybercrime cases, reconstructed fund flows, exchange leads, and evidence readiness.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Link to="/graph" className="btn-secondary text-xs">
              <Network className="h-3.5 w-3.5 text-cyan-300" />
              Fund Flow Graph
            </Link>
            <Link to="/complaints" className="btn-primary text-xs">
              <Plus className="h-3.5 w-3.5" />
              New Complaint
            </Link>
          </div>
        </div>
      </section>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-3.5 md:grid-cols-3 xl:grid-cols-6">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <Link key={c.label} to={c.to} className="panel-card-interactive group relative overflow-hidden p-4">
              <div className={`absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r ${c.accent} opacity-75`} />
              <div className="flex items-start justify-between gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  {c.label}
                </span>
                <span className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border ${c.iconCls}`}>
                  <Icon className="h-3.5 w-3.5" />
                </span>
              </div>
              <div className="mt-2 font-display text-2xl font-extrabold tabular-nums text-white">
                {c.value}
              </div>
              <div className={`mt-1 flex items-center justify-between text-[11px] font-medium ${c.subCls}`}>
                <span className="truncate">{c.sub}</span>
                <ArrowUpRight className="h-3 w-3 opacity-0 transition group-hover:opacity-100" />
              </div>
            </Link>
          );
        })}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="panel-card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="font-display text-sm font-bold text-white">Transaction Activity</h2>
              <p className="text-[11px] text-slate-400">Volume of indexed transfers across active cases</p>
            </div>
            <Link to="/transactions" className="text-xs font-medium text-cyan-300 hover:underline">
              Explore all
            </Link>
          </div>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.charts.transaction_timeline}>
                <defs>
                  <linearGradient id="txBarGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#22D3EE" stopOpacity={0.95} />
                    <stop offset="100%" stopColor="#6366F1" stopOpacity={0.75} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#223557" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} axisLine={{ stroke: '#223557' }} tickLine={false} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} allowDecimals={false} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={{ fill: 'rgba(34,211,238,0.06)' }}
                  contentStyle={{
                    background: '#0B1426',
                    border: '1px solid #223557',
                    borderRadius: '10px',
                    fontSize: 12,
                    color: '#e2e8f0',
                  }}
                />
                <Bar dataKey="transactions" fill="url(#txBarGrad)" radius={[6, 6, 0, 0]} maxBarSize={42} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel-card p-5">
          <div className="mb-2">
            <h2 className="font-display text-sm font-bold text-white">Network Distribution</h2>
            <p className="text-[11px] text-slate-400">Tracked wallets &amp; transfers by chain</p>
          </div>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.charts.network_distribution}
                  dataKey="count"
                  nameKey="name"
                  innerRadius={50}
                  outerRadius={78}
                  paddingAngle={4}
                  stroke="none"
                >
                  {data.charts.network_distribution.map((_: any, i: number) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    background: '#0B1426',
                    border: '1px solid #223557',
                    borderRadius: '10px',
                    fontSize: 12,
                    color: '#e2e8f0',
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex flex-wrap justify-center gap-x-3.5 gap-y-1.5 text-[11px] text-slate-300">
            {data.charts.network_distribution.map((n: any, i: number) => (
              <span key={n.name} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
                {n.name} ({n.count})
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Recent Cases + Recent Activity */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="panel-card p-5">
          <div className="mb-3.5 flex items-center justify-between">
            <div>
              <h2 className="font-display text-sm font-bold text-white">Recent Cases</h2>
              <p className="text-[11px] text-slate-400">Latest active investigations</p>
            </div>
            <Link to="/cases" className="text-xs font-medium text-cyan-300 hover:underline">
              View all
            </Link>
          </div>
          <div className="space-y-2">
            {data.recent_cases.map((c: any) => (
              <Link
                key={c.id}
                to="/cases"
                className="flex items-center justify-between gap-3 rounded-xl border border-borderline/75 bg-[#081122]/65 p-3 transition hover:border-cyan-400/45 hover:bg-surface/60"
              >
                <div className="min-w-0">
                  <span className="font-mono text-xs font-medium text-cyan-300">{c.case_reference}</span>
                  <div className="mt-0.5 truncate text-xs font-medium text-slate-100">{c.title}</div>
                </div>
                <StatusBadge status={c.status} />
              </Link>
            ))}
          </div>
        </div>

        <div className="panel-card p-5">
          <div className="mb-3.5 flex items-center justify-between">
            <div>
              <h2 className="font-display text-sm font-bold text-white">Recent Activity</h2>
              <p className="text-[11px] text-slate-400">Latest recorded operator actions</p>
            </div>
            <Link to="/security" className="text-xs font-medium text-cyan-300 hover:underline">
              Audit log
            </Link>
          </div>
          <div className="space-y-2">
            {data.recent_activity.map((a: any) => (
              <div
                key={a.sequence}
                className="flex items-center justify-between gap-3 rounded-xl border border-borderline/65 bg-[#081122]/60 px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <span className="font-medium text-slate-200">
                    {a.action.replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, (c: string) => c.toUpperCase())}
                  </span>
                  <div className="truncate text-[11px] text-slate-500">{a.actor_email}</div>
                </div>
                <span className="shrink-0 rounded-md bg-surface/70 px-2 py-0.5 font-mono text-[10px] text-slate-400">
                  {new Date(a.created_at).toLocaleTimeString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Visual Quick-Access Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Link
          to="/integrations"
          className="group relative flex min-h-[120px] items-end overflow-hidden rounded-2xl border border-borderline/90 bg-panel p-5 shadow-card transition hover:border-amber-400/45"
        >
          <img
            src="/images/sahyog-network.jpg"
            alt="SAHYOG notice gateway visual"
            className="absolute inset-0 h-full w-full object-cover opacity-45 transition duration-500 group-hover:scale-105 group-hover:opacity-60"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#070E1D]/95 via-[#091428]/78 to-transparent" />
          <div className="relative z-10 flex w-full items-end justify-between gap-3">
            <div>
              <span className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-amber-300">
                External Portals
              </span>
              <h3 className="mt-0.5 font-display text-base font-bold text-white">SAHYOG Notice Workflow</h3>
              <p className="mt-0.5 text-xs text-slate-300">Draft, approve, and track lawful notice packages.</p>
            </div>
            <ArrowUpRight className="h-5 w-5 shrink-0 text-amber-300 transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
          </div>
        </Link>

        <Link
          to="/evidence"
          className="group relative flex min-h-[120px] items-end overflow-hidden rounded-2xl border border-borderline/90 bg-panel p-5 shadow-card transition hover:border-emerald-400/45"
        >
          <img
            src="/images/intel-tracing.jpg"
            alt="Evidence vault integrity visual"
            className="absolute inset-0 h-full w-full object-cover opacity-45 transition duration-500 group-hover:scale-105 group-hover:opacity-60"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#070E1D]/95 via-[#091428]/78 to-transparent" />
          <div className="relative z-10 flex w-full items-end justify-between gap-3">
            <div>
              <span className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-emerald-300">
                Integrity &amp; Reporting
              </span>
              <h3 className="mt-0.5 font-display text-base font-bold text-white">Evidence Vault &amp; Signed Reports</h3>
              <p className="mt-0.5 text-xs text-slate-300">Verify record integrity and download case reports.</p>
            </div>
            <ArrowUpRight className="h-5 w-5 shrink-0 text-emerald-300 transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
          </div>
        </Link>
      </div>
    </div>
  );
}
