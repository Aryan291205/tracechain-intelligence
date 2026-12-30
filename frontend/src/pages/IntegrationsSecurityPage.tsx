import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw, ShieldCheck } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader, StatusBadge } from '../components/Badges';

export function IntegrationsPage() {
  const qc = useQueryClient();
  const [caseId, setCaseId] = useState('');
  const [intermediary, setIntermediary] = useState('Messaging / Online Intermediary');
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
      setErr('');
      setMsg(`Complaint sync completed: ${r.external_reference}`);
      qc.invalidateQueries({ queryKey: ['int-history'] });
    },
    onError: (e) => { setMsg(''); setErr(formatError(e)); },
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
        wallet_address: hookAddr.trim().replace(/^["']+|["']+$/g, ''),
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
      <div className="relative overflow-hidden rounded-2xl border border-amber-400/20 bg-[#0A1428] shadow-card">
        <img
          src="/images/sahyog-network.jpg"
          alt="SAHYOG portal gateway"
          className="absolute inset-0 h-full w-full object-cover opacity-50"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-[#070E1D]/95 via-[#09152B]/82 to-[#09152B]/25" />
        <div className="relative z-10 flex flex-wrap items-end justify-between gap-4 p-5 md:p-6">
          <div>
            <div className="mb-1 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-amber-300">
              <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
              System &amp; Portals
            </div>
            <h1 className="font-display text-2xl font-bold tracking-tight heading-gradient">
              SAHYOG &amp; Portal Integrations
            </h1>
            <p className="mt-1 text-sm text-slate-300">
              Manage external portal connections, notice drafts, and wallet submission workflows.
            </p>
          </div>
          <button className="btn-secondary text-xs" onClick={() => syncMut.mutate()}>
            <RefreshCw className="h-3.5 w-3.5" /> Sync Complaints
          </button>
        </div>
      </div>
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
            <div className="text-sm font-semibold text-white">Submit Reported Wallet for Automated Tracing</div>
            <p className="text-[11px] text-slate-400">
              Automatically analyzes a reported wallet, identifies the nearest exchange, and returns an investigation summary.
            </p>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-5">
          <input className="input-dark font-mono text-xs md:col-span-3" value={hookAddr} onChange={(e) => setHookAddr(e.target.value)} placeholder="Suspect wallet address..." />
          <select className="input-dark text-xs" value={hookNet} onChange={(e) => setHookNet(e.target.value)}>
            <option value="sepolia">Sepolia (Testnet)</option>
            <option value="ethereum">Ethereum</option>
            <option value="polygon">Polygon</option>
            <option value="tron">TRON</option>
            <option value="bitcoin">Bitcoin</option>
          </select>
          <button className="btn-primary text-xs" onClick={() => inboundMut.mutate()} disabled={inboundMut.isPending}>
            {inboundMut.isPending ? 'Processing...' : 'Run Auto-Trace'}
          </button>
        </div>
        {hookResult?.ticket?.tracechain_response && (() => {
          const resp = hookResult.ticket.tracechain_response;
          const r = resp.result || resp;
          const vaspLabel =
            typeof r.nearest_vasp === 'string'
              ? r.nearest_vasp
              : r.nearest_vasp?.vasp_name || r.nearest_vasp?.name || 'None matched';
          const crawled = r.multi_hop_crawl_summary?.wallets_crawled ?? 0;
          const newTxs = r.multi_hop_crawl_summary?.total_new_live_txs ?? r.transactions_ingested ?? 0;
          const freezeCnt = Array.isArray(r.freeze_review_candidates) ? r.freeze_review_candidates.length : 0;
          return (
            <div className="space-y-2.5 rounded-lg border border-emerald-500/25 bg-obsidian/70 p-3 text-xs">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                <div>
                  <div className="text-[10.5px] text-slate-500">Ticket</div>
                  <div className="mt-0.5 font-mono text-cyan-300">{r.sahyog_ticket_id || hookResult.sahyog_ticket_id}</div>
                </div>
                <div>
                  <div className="text-[10.5px] text-slate-500">Nearest VASP</div>
                  <div className={`mt-0.5 font-semibold ${vaspLabel !== 'None matched' ? 'text-emerald-300' : 'text-slate-300'}`}>
                    {vaspLabel}
                  </div>
                </div>
                <div>
                  <div className="text-[10.5px] text-slate-500">Attribution</div>
                  <div className="mt-0.5"><StatusBadge status={r.attribution_status || 'UNKNOWN'} /></div>
                </div>
                <div>
                  <div className="text-[10.5px] text-slate-500">Live Crawl</div>
                  <div className="mt-0.5 font-mono text-slate-200">{crawled} wallet(s) · {newTxs} new tx(s)</div>
                </div>
                <div>
                  <div className="text-[10.5px] text-slate-500">Freeze Candidates</div>
                  <div className="mt-0.5 font-mono text-amber-300">{freezeCnt} flagged</div>
                </div>
              </div>
              <details>
                <summary className="cursor-pointer text-[11px] text-slate-400 hover:text-slate-200">Raw Response</summary>
                <pre className="mt-2 overflow-x-auto rounded bg-obsidian p-2.5 font-mono text-[10.5px] text-emerald-300">
                  {JSON.stringify(resp, null, 2)}
                </pre>
              </details>
            </div>
          );
        })()}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="panel-card space-y-3 p-4 text-xs">
          <div className="text-sm font-semibold text-white">Prepare SAHYOG Draft Notice Package</div>
          <select className="input-dark text-xs" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
            <option value="">Select linked investigation case...</option>
            {(cases?.cases || []).map((c: any) => (
              <option key={c.id} value={c.id}>{c.case_reference} — {c.title}</option>
            ))}
          </select>
          <input className="input-dark text-xs" value={intermediary} onChange={(e) => setIntermediary(e.target.value)} />
          <textarea className="input-dark h-20 text-xs" value={summary} onChange={(e) => setSummary(e.target.value)} />
          <button className="btn-primary text-xs" onClick={() => draftMut.mutate()} disabled={!caseId}>
            Create Draft Package (Requires Approval)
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
  const { data: usersData } = useQuery({
    queryKey: ['admin-users'],
    queryFn: async () => (await api.get('/users')).data,
    retry: false,
  });
  const { data: anchorData, refetch: refetchAnchor, isFetching: checkingAnchor } = useQuery({
    queryKey: ['audit-anchor-status'],
    queryFn: async () => (await api.get('/audit/anchor-status')).data,
    enabled: false,
  });
  const [copiedHash, setCopiedHash] = useState(false);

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
        eyebrow="System & Portals"
        title="Security & Audit Log"
        subtitle="Review activity records, verify log integrity, and protect sensitive documents."
        actions={
          <button className="btn-primary text-xs" onClick={() => verifyMut.mutate()}>
            <ShieldCheck className="h-3.5 w-3.5" /> Verify Log Integrity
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

      <div className="panel-card space-y-3 p-4 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-semibold text-white">On-Chain Audit Checkpoint Anchor (Ethereum Sepolia)</div>
            <div className="text-[11px] text-slate-400">
              Stores only a 32-byte SHA-256 root hash on-chain — zero victim or case data leaves TRACECHAIN.
            </div>
          </div>
          <div className="flex items-center gap-2">
            {anchorData?.status && <StatusBadge status={anchorData.status} />}
            <button
              type="button"
              className="btn-secondary text-xs"
              onClick={() => refetchAnchor()}
              disabled={checkingAnchor}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${checkingAnchor ? 'animate-spin' : ''}`} />
              {checkingAnchor ? 'Checking...' : 'Check On-Chain'}
            </button>
          </div>
        </div>

        {anchorData && (
          <div className="space-y-2 rounded-lg border border-borderline/70 bg-obsidian/70 p-3">
            <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
              <div>
                <span className="text-slate-500">Contract: </span>
                <a
                  href={anchorData.explorer_url}
                  target="_blank"
                  rel="noreferrer"
                  className="font-mono text-cyan-300 hover:underline"
                >
                  {anchorData.contract_address?.slice(0, 10)}...{anchorData.contract_address?.slice(-6)}
                </a>
              </div>
              <div>
                <span className="text-slate-500">Authority: </span>
                <span className="font-mono text-slate-200">
                  {anchorData.authority ? `${anchorData.authority.slice(0, 8)}...${anchorData.authority.slice(-5)}` : 'Unavailable'}
                </span>
              </div>
              <div>
                <span className="text-slate-500">Anchored Checkpoints: </span>
                <span className="font-mono font-semibold text-emerald-300">{anchorData.total_checkpoints ?? 0}</span>
              </div>
            </div>

            {anchorData.local_head_hash && (
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-borderline/60 pt-2">
                <div className="min-w-0">
                  <span className="text-slate-500">Current Local Head Hash (events: {anchorData.local_total_events}): </span>
                  <span className="break-all font-mono text-[10.5px] text-amber-200">{anchorData.local_head_hash}</span>
                </div>
                <button
                  type="button"
                  className="btn-secondary py-1 text-[11px]"
                  onClick={() => {
                    navigator.clipboard.writeText(anchorData.local_head_hash);
                    setCopiedHash(true);
                    setTimeout(() => setCopiedHash(false), 1500);
                  }}
                >
                  {copiedHash ? 'Copied!' : 'Copy Hash'}
                </button>
              </div>
            )}

            {anchorData.anchored && anchorData.anchored_at && (
              <NoticeBox tone="green">
                Verified on Ethereum Sepolia! Anchored at {new Date(anchorData.anchored_at).toLocaleString()}.
              </NoticeBox>
            )}
            {anchorData.status === 'UNAVAILABLE' && (
              <NoticeBox tone="amber">Could not reach Sepolia RPC: {anchorData.error}</NoticeBox>
            )}
          </div>
        )}
      </div>

      {pubKeys && (
        <div className="panel-card space-y-3 p-4 text-xs">
          <div className="text-sm font-semibold text-white">Secure Document Encryption &amp; Verification</div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded bg-obsidian/70 p-2.5">
              <div className="text-slate-400">Signing Key ID: <span className="font-mono text-emerald-400">{pubKeys.signing_keypair.sha256_fingerprint}</span></div>
            </div>
            <div className="rounded bg-obsidian/70 p-2.5">
              <div className="text-slate-400">Encryption Key ID: <span className="font-mono text-emerald-400">{pubKeys.encryption_keypair.sha256_fingerprint}</span></div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <input className="input-dark flex-1 text-xs" value={cryptoInput} onChange={(e) => setCryptoInput(e.target.value)} />
            <button className="btn-primary text-xs" onClick={() => encryptMut.mutate()}>Encrypt</button>
            <button className="btn-secondary text-xs" onClick={() => decryptMut.mutate()} disabled={!envelope}>Decrypt</button>
          </div>
          {cryptoErr && <NoticeBox tone="red">{cryptoErr}</NoticeBox>}
          {envelope && (
            <pre className="max-h-32 overflow-auto rounded bg-obsidian p-2.5 font-mono text-[10px] text-amber-200">
              {JSON.stringify(envelope, null, 2)}
            </pre>
          )}
          {decrypted && (
            <NoticeBox tone="green">
              <strong>Verified &amp; Decrypted:</strong> {decrypted.plaintext}
            </NoticeBox>
          )}
        </div>
      )}

      {error && <NoticeBox tone="amber">{formatError(error)} (Full audit ledger requires Senior Investigator, Auditor, or Admin role.)</NoticeBox>}

      {usersData && (
        <div className="panel-card overflow-x-auto">
          <div className="border-b border-borderline px-4 py-3">
            <div className="text-sm font-semibold text-white">Authorized Officers</div>
            <div className="text-[11px] text-slate-400">Active portal accounts and assigned roles</div>
          </div>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="px-3 py-2">Officer</th>
                <th className="px-3 py-2">Email</th>
                <th className="px-3 py-2">Role</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">MFA</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderline/60">
              {(usersData.users || []).map((u: any) => (
                <tr key={u.id}>
                  <td className="px-3 py-2 font-medium text-white">{u.display_name}</td>
                  <td className="px-3 py-2 font-mono text-[11px] text-slate-300">{u.email}</td>
                  <td className="px-3 py-2 text-cyan-300">{u.role_label}</td>
                  <td className="px-3 py-2"><StatusBadge status={u.status} /></td>
                  <td className="px-3 py-2 text-slate-400">{u.mfa_enabled ? 'Enabled' : 'Off'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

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
