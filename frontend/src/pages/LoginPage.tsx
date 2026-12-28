import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  FileCheck2,
  GitBranch,
  KeyRound,
  Lock,
  Mail,
  Scale,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { formatError } from '../api';
import { NoticeBox } from '../components/Badges';
import { BrandLogo } from '../components/BrandLogo';

const QUICK_ACCOUNTS = [
  { label: 'Senior Officer', email: 'priya.sharma@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Investigator', email: 'arjun.mehta@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Administrator', email: 'admin@tracechain.local', pass: 'AdminTrace@2026!' },
];

const CAPABILITIES = [
  {
    icon: GitBranch,
    title: 'Multi-Chain Fund Tracing',
    desc: 'Ethereum, TRON, Bitcoin, Polygon, BNB & Solana.',
  },
  {
    icon: Scale,
    title: 'SAHYOG Notice Workflow',
    desc: 'Structured disclosure drafts with officer approval.',
  },
  {
    icon: FileCheck2,
    title: 'Tamper-Evident Evidence',
    desc: 'Signed case reports and complete audit history.',
  },
];

export function LoginPage() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState(QUICK_ACCOUNTS[0].email);
  const [password, setPassword] = useState(QUICK_ACCOUNTS[0].pass);
  const [totp, setTotp] = useState('');
  const [mfaNeeded, setMfaNeeded] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const res = await login(email, password, totp || undefined);
      if (res.mfaRequired) setMfaNeeded(true);
      else nav('/');
    } catch (err) {
      setError(formatError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#080F1D] text-slate-100">
      {/* Slim Institutional Header */}
      <header className="border-b border-slate-800/90 bg-[#0A1324]/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-4">
            <BrandLogo size="sm" subtitle="Asset Forensics" />
            <div className="hidden h-7 w-px bg-slate-700/80 md:block" />
            <div className="hidden min-w-0 md:block">
              <div className="truncate font-display text-[14px] font-bold tracking-tight dept-gradient">
                Cybercrime Investigation &amp; Asset Tracing Division
              </div>
              <div className="truncate text-[11px] font-medium text-amber-300/85">
                Digital Financial Forensics Cell
              </div>
            </div>
          </div>

          <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-[11px] font-medium text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            Authorized Portal
          </span>
        </div>
      </header>

      {/* Main Centered Split Layout */}
      <main className="relative flex flex-1 items-center justify-center px-4 py-10 sm:px-6">
        {/* Subtle technical grid — calm, restrained, authentic */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-[0.18]"
          style={{
            backgroundImage:
              'linear-gradient(to right, #1e2f4f 1px, transparent 1px), linear-gradient(to bottom, #1e2f4f 1px, transparent 1px)',
            backgroundSize: '40px 40px',
            maskImage: 'radial-gradient(ellipse 75% 65% at 50% 45%, black 35%, transparent 100%)',
          }}
        />

        <div className="relative z-10 grid w-full max-w-5xl grid-cols-1 items-center gap-10 lg:grid-cols-12 lg:gap-12">
          {/* Left Column: Clean Institutional Summary & Real Vector Trace Schematic */}
          <div className="space-y-6 lg:col-span-7">
            <div>
              <div className="mb-3 inline-flex items-center gap-2 rounded border border-slate-700/80 bg-slate-900/70 px-2.5 py-1 text-[11px] font-medium text-slate-300">
                <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
                Law Enforcement Investigation Workspace
              </div>
              <h1 className="font-display text-3xl font-bold tracking-tight text-white sm:text-[34px] sm:leading-[1.18]">
                Cryptocurrency Fraud Investigation &amp; Attribution
              </h1>
              <p className="mt-2.5 max-w-lg text-sm leading-relaxed text-slate-400">
                Analyze reported wallets, reconstruct transaction paths across networks, and manage officer-reviewed SAHYOG notice packages.
              </p>
            </div>

            {/* Clean Vector Investigation Workflow Card (looks like real software UI, zero AI art) */}
            <div className="overflow-hidden rounded-xl border border-slate-700/75 bg-[#0C1629] shadow-lg">
              <div className="flex items-center justify-between border-b border-slate-800 bg-[#0A1222] px-4 py-2.5">
                <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
                  <span className="h-2 w-2 rounded-full bg-sky-400" />
                  Sample Trace Flow
                </div>
                <span className="font-mono text-[10.5px] text-slate-400">ETH · TRC-20 · BTC</span>
              </div>

              <div className="p-4 sm:p-5">
                <svg
                  viewBox="0 0 540 96"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                  className="h-auto w-full"
                  role="img"
                  aria-label="Investigation flow from reported wallet through intermediary to exchange deposit"
                >
                  {/* Connecting arrows */}
                  <line x1="146" y1="48" x2="196" y2="48" stroke="#38BDF8" strokeWidth="1.5" strokeDasharray="4 3" />
                  <polygon points="196,44 204,48 196,52" fill="#38BDF8" />
                  <line x1="336" y1="48" x2="386" y2="48" stroke="#34D399" strokeWidth="1.5" strokeDasharray="4 3" />
                  <polygon points="386,44 394,48 386,52" fill="#34D399" />

                  {/* Node 1: Reported Wallet */}
                  <rect x="4" y="16" width="142" height="64" rx="8" fill="#0F1C34" stroke="#334155" strokeWidth="1.2" />
                  <rect x="4" y="16" width="142" height="3" rx="1.5" fill="#F59E0B" />
                  <text x="16" y="38" fill="#94A3B8" fontSize="9.5" fontFamily="Inter, sans-serif" fontWeight="600">
                    REPORTED WALLET
                  </text>
                  <text x="16" y="55" fill="#F1F5F9" fontSize="11.5" fontFamily="JetBrains Mono, monospace">
                    0x8a3e...f91c
                  </text>
                  <text x="16" y="70" fill="#FBBF24" fontSize="9.5" fontFamily="Inter, sans-serif">
                    From complaint
                  </text>

                  {/* Node 2: Intermediary */}
                  <rect x="204" y="16" width="132" height="64" rx="8" fill="#0F1C34" stroke="#334155" strokeWidth="1.2" />
                  <rect x="204" y="16" width="132" height="3" rx="1.5" fill="#38BDF8" />
                  <text x="216" y="38" fill="#94A3B8" fontSize="9.5" fontFamily="Inter, sans-serif" fontWeight="600">
                    INTERMEDIARY
                  </text>
                  <text x="216" y="55" fill="#F1F5F9" fontSize="11.5" fontFamily="JetBrains Mono, monospace">
                    0x4c1b...b08a
                  </text>
                  <text x="216" y="70" fill="#38BDF8" fontSize="9.5" fontFamily="Inter, sans-serif">
                    Multi-hop transfer
                  </text>

                  {/* Node 3: Exchange Endpoint */}
                  <rect x="394" y="16" width="142" height="64" rx="8" fill="#0F1C34" stroke="#1E5D4E" strokeWidth="1.2" />
                  <rect x="394" y="16" width="142" height="3" rx="1.5" fill="#10B981" />
                  <text x="406" y="38" fill="#94A3B8" fontSize="9.5" fontFamily="Inter, sans-serif" fontWeight="600">
                    EXCHANGE MATCH
                  </text>
                  <text x="406" y="55" fill="#F1F5F9" fontSize="11.5" fontFamily="Inter, sans-serif" fontWeight="600">
                    VASP Endpoint
                  </text>
                  <text x="406" y="70" fill="#34D399" fontSize="9.5" fontFamily="Inter, sans-serif">
                    Ready for notice draft
                  </text>
                </svg>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/90 pt-3 text-[11px] text-slate-400">
                  <span>Evidence-backed attribution</span>
                  <span className="text-slate-500">Officer approval required before notice dispatch</span>
                </div>
              </div>
            </div>

            {/* Concise 3-item capability strip */}
            <div className="grid grid-cols-1 gap-4 pt-1 sm:grid-cols-3">
              {CAPABILITIES.map(({ icon: Icon, title, desc }) => (
                <div key={title} className="space-y-1">
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-100">
                    <Icon className="h-4 w-4 text-sky-400" />
                    <span>{title}</span>
                  </div>
                  <p className="text-[11.5px] leading-relaxed text-slate-400">{desc}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Right Column: Clean, Solid Officer Sign-In Card */}
          <div className="lg:col-span-5">
            <div className="rounded-xl border border-slate-700/80 bg-[#0D1628] p-6 shadow-2xl sm:p-7">
              <div className="mb-5">
                <h2 className="font-display text-xl font-bold tracking-tight text-white">
                  Officer Sign In
                </h2>
                <p className="mt-1 text-xs text-slate-400">
                  Sign in with your assigned department credentials.
                </p>
              </div>

              <form onSubmit={onSubmit} className="space-y-4">
                {error && <NoticeBox tone="red">{error}</NoticeBox>}

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Official Email
                  </label>
                  <div className="relative">
                    <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type="email"
                      className="input-dark pl-10"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type="password"
                      className="input-dark pl-10"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                  </div>
                </div>

                {mfaNeeded && (
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-sky-300">
                      Verification Code
                    </label>
                    <div className="relative">
                      <KeyRound className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-sky-400" />
                      <input
                        type="text"
                        className="input-dark pl-10 font-mono"
                        placeholder="123456"
                        value={totp}
                        onChange={(e) => setTotp(e.target.value)}
                      />
                    </div>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-sky-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-sky-500 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <ShieldCheck className="h-4 w-4" />
                  <span>{busy ? 'Signing in...' : 'Sign In'}</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </form>

              <div className="mt-5 border-t border-slate-800 pt-4">
                <div className="mb-2 text-[11px] font-medium text-slate-400">Role Profile</div>
                <div className="grid grid-cols-3 gap-2">
                  {QUICK_ACCOUNTS.map((acc) => {
                    const selected = email === acc.email;
                    return (
                      <button
                        key={acc.email}
                        type="button"
                        onClick={() => {
                          setEmail(acc.email);
                          setPassword(acc.pass);
                          setMfaNeeded(false);
                          setError('');
                        }}
                        className={`rounded-lg border px-2 py-2 text-[11px] font-medium transition ${
                          selected
                            ? 'border-sky-500/60 bg-sky-500/15 text-sky-100'
                            : 'border-slate-700/80 bg-[#081020] text-slate-300 hover:border-slate-500 hover:text-white'
                        }`}
                      >
                        {acc.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <p className="mt-5 text-center text-[11px] text-slate-500">
                Authorized personnel only. All sessions are audited.
              </p>
            </div>
          </div>
        </div>
      </main>

      {/* Clean Slim Footer */}
      <footer className="border-t border-slate-800/80 bg-[#08101E] py-3.5">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 text-[11px] text-slate-500 sm:px-6">
          <span>TraceChain — Cybercrime Investigation &amp; Asset Tracing Division</span>
          <span>For authorized law enforcement use only</span>
        </div>
      </footer>
    </div>
  );
}
