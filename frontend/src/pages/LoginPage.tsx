import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  FileCheck2,
  KeyRound,
  Lock,
  Mail,
  Network,
  Shield,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { formatError } from '../api';
import { NoticeBox } from '../components/Badges';
import { BrandLogo } from '../components/BrandLogo';

const QUICK_ACCOUNTS = [
  { label: 'Senior Officer', desc: 'Oversight & Approvals', email: 'priya.sharma@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Investigator', desc: 'Case Analysis', email: 'arjun.mehta@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Administrator', desc: 'Portal Settings', email: 'admin@tracechain.local', pass: 'AdminTrace@2026!' },
];

const WORKFLOW_STEPS = [
  { step: '01', title: 'Complaint Intake', desc: 'Extract wallets & references from uploaded documents.' },
  { step: '02', title: 'Multi-Hop Trace', desc: 'Reconstruct fund movement across major networks.' },
  { step: '03', title: 'Exchange Match', desc: 'Surface probable VASP endpoints with evidence.' },
  { step: '04', title: 'Notice Workflow', desc: 'Prepare officer-approved requests via SAHYOG.' },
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
      {/* Top Institutional Portal Bar */}
      <header className="sticky top-0 z-30 border-b border-borderline/70 bg-[#081122]/85 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-4">
            <BrandLogo size="sm" subtitle="Asset Forensics" />
            <div className="hidden h-7 w-px bg-borderline/90 md:block" />
            <div className="hidden min-w-0 md:block">
              <div className="truncate font-display text-[13.5px] font-bold tracking-tight dept-gradient">
                Cybercrime Investigation &amp; Asset Tracing Division
              </div>
              <div className="truncate text-[11px] font-medium text-amber-300/85">
                Digital Financial Forensics Cell · Authorized Portal
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <a href="#sahyog-section" className="hidden rounded-lg px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-surface/70 hover:text-white sm:inline-flex">
              SAHYOG Integration
            </a>
            <a href="#capabilities-section" className="hidden rounded-lg px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-surface/70 hover:text-white sm:inline-flex">
              Capabilities
            </a>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 text-[11px] font-medium text-emerald-200">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
              Secure Gateway
            </span>
          </div>
        </div>
      </header>

      {/* Main Split Hero + Sign-In */}
      <main className="mx-auto max-w-7xl space-y-12 px-4 py-8 sm:px-6 lg:py-10">
        <section className="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-12 lg:gap-8">
          {/* Left Hero Visual & Info Showcase */}
          <div className="relative flex flex-col justify-between overflow-hidden rounded-2xl border border-cyan-400/20 bg-[#0A1529] shadow-card lg:col-span-7">
            <img
              src="/images/login-hero.jpg"
              alt="Digital forensic shield over blockchain transaction network"
              className="absolute inset-0 h-full w-full object-cover object-center opacity-55"
            />
            <div className="absolute inset-0 bg-gradient-to-tr from-[#060D1B] via-[#091428]/82 to-[#091428]/35" />
            <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-amber-400 via-cyan-400 to-emerald-400 opacity-85" />

            <div className="relative z-10 p-6 sm:p-8 lg:p-10">
              <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/12 px-3 py-1 text-[11px] font-semibold tracking-wide text-cyan-200 backdrop-blur">
                <Sparkles className="h-3.5 w-3.5 text-amber-300" />
                Financial Crime &amp; Blockchain Forensics
              </div>

              <h1 className="mt-5 max-w-xl font-display text-3xl font-extrabold leading-[1.12] tracking-tight text-white sm:text-4xl lg:text-[42px]">
                From Suspicious Wallet to{' '}
                <span className="bg-gradient-to-r from-cyan-300 via-sky-300 to-indigo-300 bg-clip-text text-transparent">
                  Verified Intelligence.
                </span>
              </h1>

              <p className="mt-4 max-w-lg text-sm leading-relaxed text-slate-300 sm:text-[15px]">
                Investigate cybercrime complaints, trace cryptocurrency fund flows across multiple chains,
                attribute probable exchange endpoints, and prepare officer-reviewed notice packages — all inside one secure workspace.
              </p>

              <div className="mt-7 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-white/10 bg-[#081224]/75 p-3.5 backdrop-blur-md">
                  <div className="font-display text-lg font-bold text-cyan-300">6+ Chains</div>
                  <div className="mt-0.5 text-[11px] text-slate-300">Ethereum, TRON, Bitcoin, Polygon, BNB &amp; Solana</div>
                </div>
                <div className="rounded-xl border border-white/10 bg-[#081224]/75 p-3.5 backdrop-blur-md">
                  <div className="font-display text-lg font-bold text-indigo-300">Exchange Match</div>
                  <div className="mt-0.5 text-[11px] text-slate-300">Evidence-backed attribution to service endpoints</div>
                </div>
                <div className="rounded-xl border border-white/10 bg-[#081224]/75 p-3.5 backdrop-blur-md">
                  <div className="font-display text-lg font-bold text-emerald-300">Sealed Evidence</div>
                  <div className="mt-0.5 text-[11px] text-slate-300">Tamper-evident reports &amp; verified audit trails</div>
                </div>
              </div>
            </div>

            {/* Bottom Step Strip */}
            <div className="relative z-10 border-t border-white/10 bg-[#060D1A]/80 px-6 py-4 backdrop-blur-md sm:px-8">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {WORKFLOW_STEPS.map((s) => (
                  <div key={s.step}>
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-[10px] font-semibold text-amber-300">{s.step}</span>
                      <span className="text-xs font-semibold text-white">{s.title}</span>
                    </div>
                    <p className="mt-0.5 text-[10.5px] leading-snug text-slate-400">{s.desc}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Right Elevated Sign-In Panel */}
          <div className="glass-panel relative flex flex-col justify-between p-6 sm:p-8 lg:col-span-5">
            <div>
              <div className="flex items-center justify-between">
                <div className="inline-flex h-11 w-11 items-center justify-center rounded-xl border border-cyan-400/30 bg-gradient-to-br from-cyan-500/20 to-indigo-500/25 text-cyan-200">
                  <Shield className="h-5 w-5" />
                </div>
                <span className="rounded-full border border-indigo-400/30 bg-indigo-500/15 px-2.5 py-1 text-[10.5px] font-semibold uppercase tracking-wider text-indigo-200">
                  Role-Based Access
                </span>
              </div>

              <h2 className="mt-5 font-display text-2xl font-bold tracking-tight text-white">
                Officer Sign In
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Enter your authorized credentials to access cases, tracing tools, and notice workflows.
              </p>

              <form onSubmit={onSubmit} className="mt-6 space-y-4">
                {error && <NoticeBox tone="red">{error}</NoticeBox>}

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">Official Email</label>
                  <div className="relative">
                    <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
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
                    <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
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
                      <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-cyan-400" />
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

                <button type="submit" disabled={busy} className="btn-primary w-full py-2.5 text-sm">
                  <ShieldCheck className="h-4 w-4" />
                  <span>{busy ? 'Verifying credentials...' : 'Sign In to Portal'}</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </form>

              <div className="mt-6 border-t border-borderline/80 pt-5">
                <div className="mb-2.5 flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Quick Access Profiles
                  </span>
                  <span className="text-[10.5px] text-slate-500">Select role</span>
                </div>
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
                        className={`rounded-xl border px-2.5 py-2.5 text-left transition ${
                          selected
                            ? 'border-cyan-400/50 bg-cyan-500/15 text-white ring-1 ring-cyan-400/20'
                            : 'border-borderline/80 bg-[#081122]/80 text-slate-300 hover:border-cyan-400/35 hover:text-white'
                        }`}
                      >
                        <div className="text-[11px] font-semibold leading-tight">{acc.label}</div>
                        <div className="mt-0.5 text-[10px] text-slate-400 leading-tight">{acc.desc}</div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="mt-6 rounded-xl border border-amber-400/20 bg-amber-500/8 px-3.5 py-2.5 text-[11px] leading-relaxed text-amber-100/90">
              Authorized cybercrime personnel only. Every sign-in, case access, and notice approval is recorded for compliance auditing.
            </div>
          </div>
        </section>

        {/* SAHYOG Portal Integration Spotlight */}
        <section
          id="sahyog-section"
          className="overflow-hidden rounded-2xl border border-borderline/90 bg-panel/90 shadow-card"
        >
          <div className="grid grid-cols-1 items-center lg:grid-cols-12">
            <div className="relative h-64 overflow-hidden lg:col-span-5 lg:h-full lg:min-h-[300px]">
              <img
                src="/images/sahyog-network.jpg"
                alt="Inter-agency gateway connecting investigation desk and exchange endpoints"
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#0E172A] via-transparent to-transparent lg:bg-gradient-to-r lg:from-transparent lg:to-[#0E172A]" />
              <div className="absolute top-4 left-4 inline-flex items-center gap-1.5 rounded-full border border-amber-400/35 bg-[#081122]/85 px-3 py-1 text-[11px] font-semibold text-amber-200 backdrop-blur">
                <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
                Inter-Agency Gateway
              </div>
            </div>

            <div className="space-y-4 p-6 sm:p-8 lg:col-span-7">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-amber-300/90">
                  Authorized Notice Ecosystem
                </div>
                <h2 className="mt-1 font-display text-2xl font-bold tracking-tight heading-gradient">
                  SAHYOG Portal Integration
                </h2>
                <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-300">
                  Bridge blockchain findings directly into structured inter-agency workflows. Prepare lawful notice
                  drafts linked to verified transaction evidence and track outbound responses from a single officer-controlled queue.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {[
                  { title: 'Wallet Submission', desc: 'Receive flagged wallets from connected reporting workflows for instant tracing.' },
                  { title: 'Human Approval', desc: 'Senior officers review every draft before any external notice is dispatched.' },
                  { title: 'Reference Tracking', desc: 'Maintain full status history, acknowledgments, and linked case records.' },
                ].map((item) => (
                  <div key={item.title} className="rounded-xl border border-borderline/80 bg-[#081122]/70 p-3.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-white">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                      {item.title}
                    </div>
                    <p className="mt-1 text-[11.5px] leading-relaxed text-slate-400">{item.desc}</p>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2.5 pt-1 text-[11.5px] text-slate-400">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/25 bg-cyan-500/10 px-3 py-1 text-cyan-200">
                  Signed Request &amp; Response Channel
                </span>
                <span>Production government portal connectivity requires official onboarding credentials.</span>
              </div>
            </div>
          </div>
        </section>

        {/* Capabilities Visual Cards */}
        <section id="capabilities-section" className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div className="panel-card overflow-hidden">
            <div className="relative h-44 overflow-hidden">
              <img
                src="/images/intel-tracing.jpg"
                alt="Multi-chain tracing graph converging into evidence core"
                className="h-full w-full object-cover transition duration-500 hover:scale-105"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#0E172A] via-[#0E172A]/25 to-transparent" />
              <div className="absolute bottom-3 left-4 inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-[#070E1C]/80 px-2.5 py-1 text-[11px] font-semibold text-cyan-200 backdrop-blur">
                <Network className="h-3.5 w-3.5" />
                Tracing &amp; Attribution
              </div>
            </div>
            <div className="p-5">
              <h3 className="font-display text-lg font-bold text-white">Multi-Chain Graph &amp; Exchange Discovery</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                Explore interactive fund flows across intermediary wallets, identify recurring cross-case links,
                and review explainable evidence for every matched exchange or service endpoint.
              </p>
            </div>
          </div>

          <div className="panel-card overflow-hidden">
            <div className="relative h-44 overflow-hidden">
              <img
                src="/images/overview-banner.jpg"
                alt="Flowing verified digital record pathways"
                className="h-full w-full object-cover object-right transition duration-500 hover:scale-105"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#0E172A] via-[#0E172A]/25 to-transparent" />
              <div className="absolute bottom-3 left-4 inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-[#070E1C]/80 px-2.5 py-1 text-[11px] font-semibold text-emerald-200 backdrop-blur">
                <FileCheck2 className="h-3.5 w-3.5" />
                Evidence &amp; Reporting
              </div>
            </div>
            <div className="p-5">
              <h3 className="font-display text-lg font-bold text-white">Sealed Reports &amp; AI Case Briefing</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                Draft executive case summaries and disclosure requests with privacy safeguards, then export
                signed investigation reports backed by tamper-evident verification records.
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="mt-8 border-t border-borderline/70 bg-[#070E1C]/80 py-5">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <BrandLogo size="sm" showSubtitle={false} />
            <span className="text-slate-600">|</span>
            <span className="text-xs text-slate-400">Cybercrime Investigation &amp; Asset Tracing Division</span>
          </div>
          <span className="text-[11px] text-slate-500">
            Evidence-backed intelligence · Human review required for all legal actions
          </span>
        </div>
      </footer>
    </div>
  );
}
