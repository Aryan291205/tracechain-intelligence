import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, Shield, ShieldCheck } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { formatError } from '../api';
import { NoticeBox } from '../components/Badges';

const DEMO_ACCOUNTS = [
  { label: 'Senior Investigator (Full Access)', email: 'priya.sharma@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Investigator (ABAC Restricted)', email: 'arjun.mehta@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Forensic Analyst', email: 'kavya.nair@i4c.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'Read-Only Auditor', email: 'rohan.verma@audit.gov.in.demo', pass: 'TraceChain@2026!' },
  { label: 'System Administrator', email: 'admin@tracechain.local', pass: 'AdminTrace@2026!' },
];

export function LoginPage() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState(DEMO_ACCOUNTS[0].email);
  const [password, setPassword] = useState(DEMO_ACCOUNTS[0].pass);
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
      if (res.mfaRequired) {
        setMfaNeeded(true);
      } else {
        nav('/');
      }
    } catch (err) {
      setError(formatError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-obsidian px-4">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl border border-cyan-500/40 bg-cyan-500/10 text-cyan-400">
            <Shield className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-bold tracking-wider text-white">TRACECHAIN INTELLIGENCE</h1>
          <p className="mt-1 text-xs tracking-wide text-slate-400">
            From Suspicious Wallet to Financial Crime Intelligence
          </p>
        </div>

        <form onSubmit={onSubmit} className="panel-card space-y-4 p-6">
          <div className="flex items-center gap-2 border-b border-borderline pb-3 text-xs text-slate-400">
            <Lock className="h-3.5 w-3.5 text-cyan-400" />
            <span>Zero Trust Access Control • Argon2id + JWT + RBAC/ABAC</span>
          </div>

          {error && <NoticeBox tone="red">{error}</NoticeBox>}

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Official Email</label>
            <input
              type="email"
              className="input-dark"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
            <input
              type="password"
              className="input-dark"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          {mfaNeeded && (
            <div>
              <label className="mb-1 block text-xs font-medium text-cyan-300">TOTP MFA Code</label>
              <input
                type="text"
                className="input-dark font-mono"
                placeholder="123456"
                value={totp}
                onChange={(e) => setTotp(e.target.value)}
              />
            </div>
          )}

          <button type="submit" disabled={busy} className="btn-primary w-full py-2.5">
            <ShieldCheck className="h-4 w-4" />
            {busy ? 'Authenticating...' : 'Sign In Securely'}
          </button>

          <div className="border-t border-borderline pt-3">
            <div className="mb-2 text-[11px] font-medium text-slate-400">
              Local Dev Demo Accounts (DEMO_MODE only):
            </div>
            <div className="space-y-1">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pass);
                    setMfaNeeded(false);
                  }}
                  className="flex w-full items-center justify-between rounded border border-borderline/70 bg-obsidian/70 px-2.5 py-1.5 text-left text-[11px] text-slate-300 hover:border-cyan-500/40 hover:text-white"
                >
                  <span>{acc.label}</span>
                  <span className="font-mono text-[10px] text-slate-500">fill</span>
                </button>
              ))}
            </div>
          </div>
        </form>

        <p className="text-center text-[11px] text-slate-500">
          Authorized access only. All operations are cryptographically logged in a hash-chained audit ledger.
        </p>
      </div>
    </div>
  );
}
