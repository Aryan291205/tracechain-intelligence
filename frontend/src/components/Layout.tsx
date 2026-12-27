import React, { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  Bot,
  FileText,
  FolderKanban,
  GitBranch,
  Link2,
  Lock,
  LogOut,
  Menu,
  Network,
  Search,
  Server,
  Shield,
  ShieldAlert,
  Wallet,
  X,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { Badge } from './Badges';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: Activity },
  { to: '/cases', label: 'Investigations', icon: FolderKanban },
  { to: '/complaints', label: 'Complaint Intake', icon: FileText },
  { to: '/wallets', label: 'Wallet Analysis', icon: Wallet },
  { to: '/transactions', label: 'Tx Explorer', icon: Search },
  { to: '/graph', label: 'Fund Flow Graph', icon: Network },
  { to: '/vasp', label: 'VASP Intelligence', icon: Shield },
  { to: '/cross-chain', label: 'Cross-Chain', icon: GitBranch },
  { to: '/correlations', label: 'Cross-Complaint', icon: Link2 },
  { to: '/assistant', label: 'AI Assistant (RAG)', icon: Bot },
  { to: '/evidence', label: 'Evidence Vault', icon: Lock },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/integrations', label: 'Gov Integrations', icon: Server },
  { to: '/security', label: 'Security & Audit', icon: ShieldAlert },
];

export function Layout() {
  const { user, demoMode, logout } = useAuth();
  const [open, setOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-obsidian text-slate-100">
      {/* Mobile overlay */}
      {open && (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-borderline bg-panel transition-transform lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between border-b border-borderline px-4 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md border border-cyan-500/40 bg-cyan-500/10 text-cyan-400">
              <Shield className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-wider text-white">TRACECHAIN</div>
              <div className="text-[10px] font-medium tracking-widest text-cyan-400">INTELLIGENCE</div>
            </div>
          </div>
          <button className="text-slate-400 lg:hidden" onClick={() => setOpen(false)}>
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition ${
                  isActive
                    ? 'border border-cyan-500/30 bg-cyan-500/15 text-cyan-300'
                    : 'border border-transparent text-slate-400 hover:bg-surface hover:text-slate-200'
                }`
              }
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-borderline p-3">
          <div className="mb-2 text-xs">
            <div className="truncate font-medium text-slate-200">{user?.display_name}</div>
            <div className="truncate text-[11px] text-slate-400">{user?.role_label}</div>
          </div>
          <button onClick={logout} className="btn-secondary w-full py-1.5 text-xs">
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-12 items-center justify-between border-b border-borderline bg-panel/90 px-4 backdrop-blur">
          <div className="flex items-center gap-3">
            <button className="text-slate-300 lg:hidden" onClick={() => setOpen(true)}>
              <Menu className="h-5 w-5" />
            </button>
            <span className="hidden text-xs font-medium text-slate-400 sm:inline">
              MHA / I4C Cybercrime Forensics Platform • PS 26182 &amp; PS 26183
            </span>
          </div>
          <div className="flex items-center gap-2">
            {demoMode && <Badge label="DEMO MODE ACTIVE" tone="amber" />}
            <Badge label={user?.role_label || 'USER'} tone="cyan" />
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
