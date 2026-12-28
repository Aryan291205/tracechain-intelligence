import React, { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  Bot,
  FolderKanban,
  Lock,
  LogOut,
  Menu,
  Network,
  Settings,
  Shield,
  X,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { Badge } from './Badges';
import { BrandLogo } from './BrandLogo';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: Activity },
  { to: '/investigations', label: 'Investigations', icon: FolderKanban },
  { to: '/tracing', label: 'Tracing', icon: Network },
  { to: '/attribution', label: 'Attribution', icon: Shield },
  { to: '/assistant', label: 'Assistant', icon: Bot },
  { to: '/evidence', label: 'Evidence & Reports', icon: Lock },
  { to: '/system', label: 'System', icon: Settings },
];

export function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);

  const initials = (user?.display_name || 'Officer')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0])
    .join('')
    .toUpperCase();

  return (
    <div className="flex min-h-screen text-slate-100">
      {open && (
        <div className="fixed inset-0 z-30 bg-black/65 backdrop-blur-[2px] lg:hidden" onClick={() => setOpen(false)} />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-borderline/80 bg-[#0A1324]/95 backdrop-blur-xl transition-transform lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-borderline/80 px-4">
          <BrandLogo size="sm" subtitle="Asset Forensics" />
          <button className="rounded-md p-1 text-slate-400 hover:bg-surface hover:text-white lg:hidden" onClick={() => setOpen(false)}>
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="px-4 pt-4 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">
          Workspace
        </div>

        <nav className="flex-1 space-y-1 px-2.5 pb-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] font-medium transition ${
                  isActive
                    ? 'bg-gradient-to-r from-cyan-500/18 via-sky-500/10 to-indigo-500/10 text-white ring-1 ring-cyan-400/30'
                    : 'text-slate-400 hover:bg-surface/65 hover:text-slate-100'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span className="absolute left-0 top-2 bottom-2 w-1 rounded-r-full bg-gradient-to-b from-cyan-300 to-indigo-400" />
                  )}
                  <Icon
                    className={`h-4 w-4 shrink-0 transition ${
                      isActive ? 'text-cyan-300' : 'text-slate-500 group-hover:text-sky-300'
                    }`}
                  />
                  <span className="truncate">{label}</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-borderline/80 bg-[#081020]/70 p-3">
          <div className="mb-2.5 flex items-center gap-2.5 rounded-lg border border-borderline/70 bg-panel/80 p-2">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500/30 to-indigo-500/35 text-[11px] font-bold text-cyan-200 ring-1 ring-cyan-400/30">
              {initials}
            </div>
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-slate-100">{user?.display_name}</div>
              <div className="truncate text-[10px] font-medium text-sky-300/80">{user?.role_label}</div>
            </div>
          </div>
          <button onClick={logout} className="btn-secondary w-full py-1.5 text-xs">
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-borderline/80 bg-[#0B1426]/85 px-4 backdrop-blur-xl md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              className="rounded-lg p-1.5 text-slate-300 hover:bg-surface lg:hidden"
              onClick={() => setOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden h-8 w-1 rounded-full bg-gradient-to-b from-amber-400 via-sky-300 to-emerald-400 sm:block" />
            <div className="min-w-0">
              <div className="truncate font-display text-sm font-bold tracking-tight dept-gradient md:text-[15.5px]">
                Cybercrime Investigation &amp; Asset Tracing Division
              </div>
              <div className="hidden items-center gap-2 text-[11px] font-medium text-slate-400 sm:flex">
                <span className="text-amber-300/90">Digital Financial Forensics Cell</span>
                <span className="text-slate-600">•</span>
                <span className="text-sky-300/80">SAHYOG Notice Workflow</span>
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2.5">
            <span className="hidden items-center gap-1.5 rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-200 md:inline-flex">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
              Portal Active
            </span>
            <Badge label={user?.role_label || 'Officer'} tone="indigo" />
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 md:p-6">
          <div className="mx-auto max-w-[1440px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
