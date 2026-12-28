import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw, ShieldCheck } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader, StatusBadge } from '../components/Badges';

export function IntegrationsPage() {
  const qc = useQueryClient();
  const [caseId, setCaseId] = useState('');
  const [intermediary, setIntermediary] = useState('Telegram / Messaging Intermediary (Demo)');
  const [summary, setSummary] = useState('Request review of suspected unlawful crypto-investment solicitation channel under Section 79(3)(b) IT Act, 2000.');
  const [hookAddr, setHookAddr] = useState('0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045');
  const [hookNet, setHookNet] = useState('ethereum');
  const [hookResult, setHookResult] = useState<any>(null);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const { data: statusData } = useQuery({ queryKey: ['int-status'], queryFn: async () => (await api.get('/integrations/status')).data });
  const { data: histData } = useQuery({ queryKey: ['int-history'], queryFn: async () => (await api.get('/integrations/history')).data });
  const { data: cases } = useQuery({ queryKey: ['cases-int'], queryFn: async () => (await api.get('/cases')).data });

  const syncMut = useMutation({
    mutationFn: async () => (await api.post('/integrations/ncrp/sync')).data,
    onSuccess: (r) => {
      setMsg(`Simulated NCRP sync completed: ${r.external_reference} (${r.mode})`);
      qc.invalidateQueries({ queryKey: ['int-history'] });
    },
    onError: (e) => setErr(formatError(e)),
  });

  const draftMut = useMutation({
    mutationFn: async () =>
      (await api.post('/integrations/sahyog/draft', {
        case_id: Number(caseId),
        intermediary_name: intermediary,
        notice_summary: summary,
        content_urls: ['https://t.me/demo-fraud-channel-placeholder'],
      })).data,
    onSuccess: (r) => {
      setMsg(`Draft SAHYOG package created (${r.external_reference}) — awaiting human officer approval.`);
      setErr('');
      qc.invalidateQueries({ queryKey: ['int-history'] });
    },
    onError: (e) => setErr(formatError(e)),
  });

  const approveMut = useMutation({
    mutationFn: async (id: number) => (await api.post(`/integrations/sahyog/${id}/approve`)).data,
    onSuccess: (r) => {
      setMsg(
        r.http_dispatched
          ? `Approved & dispatched over HMAC-SHA256 HTTP! SAHYOG Ticket: ${r.sahyog_ticket_id}`
          : `Approved locally (Gateway unreachable): ${r.response_metadata?.notice || ''}`
      );
      setErr('');
      qc.invalidateQueries({ queryKey: ['int-history'] });
    },
    onError: (e) => setErr(formatError(e)),
  });

  const inboundMut = useMutation({
    mutationFn: async () =>
      (await api.post('/integrations/sahyog/trigger-sandbox-inbound', {
        wallet_address: hookAddr,
        network: hookNet,
        prefer_live_blockchain: true,
      })).data,
    onSuccess: (r) => {
      setHookResult(r);
      setErr('');
      setMsg(`Real HMAC-SHA256 webhook roundtrip completed! Ticket: ${r.sahyog_ticket_id}`);
      qc.invalidateQueries({ queryKey: ['int-history'] });
      qc.invalidateQueries({ queryKey: ['cases-int'] });
    },
    onError: (e) => setErr(formatError(e)),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Government Portal & Blockchain API Integrations"
        subtitle="Strict architectural boundaries: SAHYOG is scoped to Section 79(3)(b) IT Act notice workflows — never a general complaint DB."
        actions={
          <button className="btn-secondary text-xs" onClick={() => syncMut.mutate()}>
            <RefreshCw className="h-3.5 w-3.5" /> Simulate NCRP Sync (Demo)
          </button>
        }
      />
      {msg && <NoticeBox tone="green">{msg}</NoticeBox>}
      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {(statusData?.connectors || []).map((c: any) => (
          <div key={c.id} className="panel-card space-y-2 p-4 text-xs">
            <div className="flex items-start justify-between gap-2">
              <div className="font-semibold text-white">{c.name}</div>
              <StatusBadge status={c.status} />
            </div>
            <p className="text-slate-300">{c.purpose}</p>
            <p className="text-[11px] text-amber-300/90">{c.boundary_note}</p>
            <div className="border-t border-borderline pt-2 text-[11px] text-slate-400">
              <strong>Manual Setup:</strong> {c.requires_manual_setup}
            </div>
          </div>
        ))}
      </div>

      <div className="panel-card space-y-3 border-cyan-500/30 p-4 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-semibold text-white">Live Bidirectional SAHYOG Webhook (PS 26182 Automated Pipeline)</div>
            <p className="text-[11px] text-slate-400">
              Dispatches a real HMAC-SHA256 signed HTTP webhook from the standalone SAHYOG Sandbox (<code>:8100</code>) → TRACECHAIN (<code>:8000</code>) → fetches live blockchain txs → attributes nearest VASP → posts signed callback back to SAHYOG.
            </p>
          </div>
          <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono text-[10px] text-cyan-300">HMAC-SHA256</span>
        </div>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-5">
          <input className="input-dark font-mono text-xs md:col-span-3" value={hookAddr} onChange={(e) => setHookAddr(e.target.value)} placeholder="Suspect wallet address..." />
          <select className="input-dark text-xs" value={hookNet} onChange={(e) => setHookNet(e.target.value)}>
            <option value="ethereum">Ethereum (Live Etherscan V2)</option>
            <option value="polygon">Polygon (Live Etherscan V2)</option>
            <option value="tron">TRON (Live TronGrid)</option>
            <option value="bitcoin">Bitcoin (Live Mempool)</option>
          </select>
          <button className="btn-primary text-xs" onClick={() => inboundMut.mutate()} disabled={inboundMut.isPending}>
            {inboundMut.isPending ? 'Running HTTP Roundtrip...' : 'Trigger SAHYOG Webhook'}
          </button>
        </div>
        {hookResult?.ticket?.tracechain_response && (
          <pre className="overflow-x-auto rounded bg-obsidian p-3 font-mono text-[11px] text-emerald-300">
            {JSON.stringify(hookResult.ticket.tracechain_response, null, 2)}
          </pre>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="panel-card space-y-3 p-4 text-xs">
          <div className="text-sm font-semibold text-white">Prepare SAHYOG Draft Notice Package (Human Review Required)</div>
          <select className="input-dark text-xs" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
            <option value="">Select linked investigation case...</option>
            {(cases?.cases || []).map((c: any) => (
              <option key={c.id} value={c.id}>{c.case_reference} — {c.title}</option>
            ))}
          </select>
          <input className="input-dark text-xs" value={intermediary} onChange={(e) => setIntermediary(e.target.value)} />
          <textarea className="input-dark h-20 text-xs" value={summary} onChange={(e) => setSummary(e.target.value)} />
          <button className="btn-primary text-xs" onClick={() => draftMut.mutate()} disabled={!caseId}>
            Create Draft Package (Never Auto-Submits)
          </button>
        </div>

        <div className="panel-card space-y-2 p-4 text-xs">
          <div className="text-sm font-semibold text-white">Integration &amp; Approval History</div>
          <div className="space-y-2">
            {(histData?.records || []).map((r: any) => (
              <div key={r.id} className="rounded border border-borderline bg-obsidian/50 p-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-cyan-400">{r.external_reference}</span>
                  <StatusBadge status={r.status} />
                </div>
                <div className="mt-1 text-[11px] text-slate-400">
                  {r.integration_type.toUpperCase()} • {r.mode} • {r.response_metadata?.notice}
                </div>
                {r.integration_type === 'sahyog' && r.status === 'PENDING_APPROVAL' && (
                  <button className="btn-secondary mt-2 py-1 text-[11px]" onClick={() => approveMut.mutate(r.id)}>
                    Approve Draft (Senior Investigator Only)
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export function SecurityAuditPage() {
  const [chainRes, setChainRes] = useState<any>(null);
  const [cryptoInput, setCryptoInput] = useState('Confidential LEA disclosure package ref TRC-2026-INV001');
  const [envelope, setEnvelope] = useState<any>(null);
  const [decrypted, setDecrypted] = useState<any>(null);
  const [cryptoErr, setCryptoErr] = useState('');
  const { data: events, error } = useQuery({
    queryKey: ['audit-events'],
    queryFn: async () => (await api.get('/audit/events', { params: { limit: 60 } })).data,
  });
  const { data: sysStatus } = useQuery({
    queryKey: ['sys-status'],
    queryFn: async () => (await api.get('/admin/system-status')).data,
  });
  const { data: pubKeys } = useQuery({
    queryKey: ['security-pub-keys'],
    queryFn: async () => (await api.get('/security/public-keys')).data,
  });

  const verifyMut = useMutation({
    mutationFn: async () => (await api.post('/audit/verify')).data,
    onSuccess: (d) => setChainRes(d),
  });

  const encryptMut = useMutation({
    mutationFn: async () => (await api.post('/security/envelope/encrypt', { plaintext: cryptoInput })).data,
    onSuccess: (d) => { setEnvelope(d.envelope); setDecrypted(null); setCryptoErr(''); },
    onError: (e) => setCryptoErr(formatError(e)),
  });

  const decryptMut = useMutation({
    mutationFn: async () => (await api.post('/security/envelope/decrypt', { envelope })).data,
    onSuccess: (d) => { setDecrypted(d); setCryptoErr(''); },
    onError: (e) => setCryptoErr(formatError(e)),
  });

  return (
    <div className="space-y-4">
      <PageHeader
        title="Security, Audit Ledger & System Health"
        subtitle="Append-only Ed25519-signed SHA-256 hash-chained audit trail verifying every sensitive operation."
        actions={
          <button className="btn-primary text-xs" onClick={() => verifyMut.mutate()}>
            <ShieldCheck className="h-3.5 w-3.5" /> Verify Entire Audit Chain
          </button>
        }
      />

      {chainRes && (
        <NoticeBox tone={chainRes.valid ? 'green' : 'red'}>
          <strong>{chainRes.status}</strong> — {chainRes.total_events} sequential events verified • Key Fingerprint: <code>{chainRes.signing_key_fingerprint}</code>
          <div className="mt-1 text-[11px] opacity-85">{chainRes.limitation}</div>
        </NoticeBox>
      )}

      {sysStatus && (
        <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-4">
          <div className="panel-card p-3"><div className="text-slate-500">Auth Mode</div><div className="mt-0.5 font-mono text-white">{sysStatus.auth_mode}</div></div>
          <div className="panel-card p-3"><div className="text-slate-500">DB Engine</div><div className="mt-0.5 font-mono text-white">{sysStatus.database_url_scheme}</div></div>
          <div className="panel-card p-3"><div className="text-slate-500">Storage Vault</div><div className="mt-0.5 font-mono text-white">{sysStatus.storage_backend}</div></div>
          <div className="panel-card p-3"><div className="text-slate-500">Graph Engine</div><div className="mt-0.5 font-mono text-cyan-300">{sysStatus.graph_engine.engine}</div></div>
        </div>
      )}

      {pubKeys && (
        <div className="panel-card space-y-3 border-cyan-500/30 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-semibold text-white">Asymmetric Keys &amp; Hybrid Encryption (X25519 + HKDF-SHA256 + AES-256-GCM + Ed25519)</span>
            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-emerald-300">Key source: {pubKeys.key_source}</span>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded bg-obsidian/70 p-2.5">
              <div className="text-slate-400">Ed25519 Signing Public Key • SHA-256 FP: <span className="font-mono text-emerald-400">{pubKeys.signing_keypair.sha256_fingerprint}</span></div>
              <div className="mt-1 break-all font-mono text-[10px] text-cyan-300">{pubKeys.signing_keypair.public_key_hex}</div>
            </div>
            <div className="rounded bg-obsidian/70 p-2.5">
              <div className="text-slate-400">X25519 Encryption Public Key • SHA-256 FP: <span className="font-mono text-emerald-400">{pubKeys.encryption_keypair.sha256_fingerprint}</span></div>
              <div className="mt-1 break-all font-mono text-[10px] text-cyan-300">{pubKeys.encryption_keypair.public_key_hex}</div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <input className="input-dark flex-1 text-xs" value={cryptoInput} onChange={(e) => setCryptoInput(e.target.value)} />
            <button className="btn-primary text-xs" onClick={() => encryptMut.mutate()}>Encrypt (Public Key)</button>
            <button className="btn-secondary text-xs" onClick={() => decryptMut.mutate()} disabled={!envelope}>Decrypt (Private Key)</button>
          </div>
          {cryptoErr && <NoticeBox tone="red">{cryptoErr}</NoticeBox>}
          {envelope && (
            <pre className="max-h-36 overflow-auto rounded bg-obsidian p-2.5 font-mono text-[10px] text-amber-200">
              {JSON.stringify(envelope, null, 2)}
            </pre>
          )}
          {decrypted && (
            <NoticeBox tone="green">
              <strong>Decrypted &amp; Verified ({decrypted.signature_status} | SHA-256 Verified):</strong> {decrypted.plaintext}
            </NoticeBox>
          )}
        </div>
      )}

      {error && <NoticeBox tone="amber">{formatError(error)} (Full audit ledger requires Senior Investigator, Auditor, or Admin role.)</NoticeBox>}

      {events && (
        <div className="panel-card overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="px-3 py-2">Seq</th>
                <th className="px-3 py-2">Action</th>
                <th className="px-3 py-2">Actor</th>
                <th className="px-3 py-2">Previous Hash</th>
                <th className="px-3 py-2">Current Hash</th>
                <th className="px-3 py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderline/60">
              {(events.events || []).map((a: any) => (
                <tr key={a.id}>
                  <td className="px-3 py-2 font-mono text-slate-400">#{a.sequence}</td>
                  <td className="px-3 py-2 font-medium text-cyan-300">{a.action}</td>
                  <td className="px-3 py-2 text-slate-300">{a.actor_email}</td>
                  <td className="px-3 py-2 font-mono text-[10px] text-slate-500">{a.previous_hash.slice(0, 14)}...</td>
                  <td className="px-3 py-2 font-mono text-[10px] text-emerald-400">{a.current_hash.slice(0, 14)}...</td>
                  <td className="px-3 py-2 text-[11px] text-slate-500">{new Date(a.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
