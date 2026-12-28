import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, KeyRound, Lock, Mail, ShieldCheck } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { formatError } from '../api';
import { NoticeBox } from '../components/Badges';
import { BrandLogo } from '../components/BrandLogo';

const QUICK_ACCOUNTS = [
  { label: 'Senior Officer', email: 'priya.sharma@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Investigator', email: 'arjun.mehta@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Administrator', email: 'admin@tracechain.local', pass: 'AdminTrace@2026!' },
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
    <div className="min-h-screen text-slate-100">
      {/* Slim Institutional Header */}
      <header className="sticky top-0 z-30 border-b border-borderline/75 bg-[#081122]/90 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-4">
            <BrandLogo size="sm" subtitle="Asset Forensics" />
            <div className="hidden h-7 w-px bg-borderline md:block" />
            <div className="hidden min-w-0 md:block">
              <div className="truncate font-display text-[14px] font-bold tracking-tight dept-gradient">
                Cybercrime Investigation &amp; Asset Tracing Division
              </div>
              <div className="truncate text-[11px] font-medium text-amber-300/85">
                Digital Financial Forensics Cell
              </div>
            </div>
          </div>

          <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 text-[11px] font-medium text-emerald-200">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            Authorized Portal
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:py-8">
        {/* Clean Photo-First Split Portal */}
        <section className="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-12">
          {/* Left: Unobstructed Photorealistic Cybercrime Command Center */}
          <div className="relative min-h-[360px] overflow-hidden rounded-2xl border border-white/10 bg-[#070E1C] shadow-card lg:col-span-7 lg:min-h-[520px]">
            <img
              src="/images/cyber-command.jpg"
              alt="National cybercrime investigation command center"
              className="h-full w-full object-cover object-center"
            />
            {/* Minimal bottom gradient so photo shines cleanly */}
            <div className="absolute inset-0 bg-gradient-to-t from-[#060C18]/95 via-[#060C18]/25 to-transparent" />
            <div className="absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-amber-400 via-cyan-400 to-emerald-400 opacity-85" />

            <div className="absolute inset-x-0 bottom-0 p-6 sm:p-8">
              <div className="mb-2.5 flex flex-wrap items-center gap-2">
                <span className="rounded-full border border-amber-400/35 bg-[#081224]/80 px-2.5 py-0.5 text-[10.5px] font-semibold uppercase tracking-wider text-amber-200 backdrop-blur">
                  SAHYOG Integrated
                </span>
                <span className="rounded-full border border-cyan-400/35 bg-[#081224]/80 px-2.5 py-0.5 text-[10.5px] font-semibold uppercase tracking-wider text-cyan-200 backdrop-blur">
                  Multi-Chain Forensics
                </span>
              </div>
              <h1 className="font-display text-2xl font-bold tracking-tight text-white sm:text-3xl">
                Cybercrime Intelligence Portal
              </h1>
              <p className="mt-1.5 max-w-md text-sm text-slate-300">
                Cryptocurrency tracing, exchange attribution, and SAHYOG notice workflows.
              </p>
            </div>
          </div>

          {/* Right: Crisp, Minimal Sign-In Card */}
          <div className="glass-panel flex flex-col justify-center p-6 sm:p-8 lg:col-span-5">
            <div className="mx-auto w-full max-w-sm">
              <div className="mb-6">
                <h2 className="font-display text-2xl font-bold tracking-tight text-white">
                  Officer Sign In
                </h2>
                <p className="mt-1 text-xs text-slate-400">
                  Enter your official credentials to continue.
                </p>
              </div>

              <form onSubmit={onSubmit} className="space-y-4">
                {error && <NoticeBox tone="red">{error}</NoticeBox>}

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">Official Email</label>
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
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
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
                    <label className="mb-1.5 block text-xs font-medium text-cyan-300">Verification Code</label>
                    <div className="relative">
                      <KeyRound className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-cyan-400" />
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

                <button type="submit" disabled={busy} className="btn-primary mt-1 w-full py-2.5 text-sm">
                  <ShieldCheck className="h-4 w-4" />
                  <span>{busy ? 'Signing in...' : 'Sign In'}</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </form>

              <div className="mt-6 border-t border-borderline/80 pt-4">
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
                        className={`rounded-lg border px-2 py-2 text-[11px] font-semibold transition ${
                          selected
                            ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-100'
                            : 'border-borderline/80 bg-[#081122]/80 text-slate-300 hover:border-cyan-400/35 hover:text-white'
                        }`}
                      >
                        {acc.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <p className="mt-6 text-center text-[11px] text-slate-500">
                Authorized personnel only. All activity is audited.
              </p>
            </div>
          </div>
        </section>

        {/* Clean 2-Card Visual Strip */}
        <section className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div className="group relative h-52 overflow-hidden rounded-2xl border border-white/10 bg-[#0A1324] shadow-card">
            <img
              src="/images/sahyog-network.jpg"
              alt="SAHYOG portal inter-agency gateway"
              className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-[#060C18]/92 via-[#060C18]/35 to-transparent" />
            <div className="absolute inset-x-0 bottom-0 p-5">
              <div className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-amber-300">
                Notice Workflow
              </div>
              <h3 className="mt-0.5 font-display text-lg font-bold text-white">
                SAHYOG Portal Integration
              </h3>
              <p className="mt-0.5 text-xs text-slate-300">
                Officer-approved lawful notice preparation and response tracking.
              </p>
            </div>
          </div>

          <div className="group relative h-52 overflow-hidden rounded-2xl border border-white/10 bg-[#0A1324] shadow-card">
            <img
              src="/images/forensics-lab.jpg"
              alt="Digital forensics workstation displaying network graphs"
              className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-[#060C18]/92 via-[#060C18]/35 to-transparent" />
            <div className="absolute inset-x-0 bottom-0 p-5">
              <div className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-cyan-300">
                Case Intelligence
              </div>
              <h3 className="mt-0.5 font-display text-lg font-bold text-white">
                Digital Forensics &amp; Attribution
              </h3>
              <p className="mt-0.5 text-xs text-slate-300">
                Trace fund flows and identify linked exchange endpoints with evidence.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
