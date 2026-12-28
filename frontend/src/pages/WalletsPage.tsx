import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CheckCircle2, Play, ShieldAlert, XCircle } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader, ProvenanceBadge, StatusBadge, TruncAddr } from '../components/Badges';

export function WalletsPage() {
  const qc = useQueryClient();
  const [address, setAddress] = useState('');
  const [network, setNetwork] = useState('ethereum');
  const [caseId, setCaseId] = useState<string>('');
  const [preferLive, setPreferLive] = useState(true);
  const [valResult, setValResult] = useState<any>(null);
  const [analysis, setAnalysis] = useState<any>(null);
  const [err, setErr] = useState('');

  const { data: walletsData } = useQuery({
    queryKey: ['wallets-list'],
    queryFn: async () => (await api.get('/wallets')).data,
  });

  const { data: casesData } = useQuery({
    queryKey: ['cases-wallet-link'],
    queryFn: async () => (await api.get('/cases')).data,
  });

  const handleAddressChange = (val: string) => {
    setAddress(val);
    const trimmed = val.trim();
    if (/^0x[a-fA-F0-9]{40}$/.test(trimmed) && !['ethereum', 'sepolia', 'polygon', 'bsc'].includes(network)) {
      setNetwork('ethereum');
    } else if (/^T[1-9A-HJ-NP-Za-km-z]{33}$/.test(trimmed) && network !== 'tron') {
      setNetwork('tron');
    } else if (/^(bc1|[13])[a-zA-HJ-NP-Z0-9]{25,62}$/i.test(trimmed) && network !== 'bitcoin') {
      setNetwork('bitcoin');
    }
  };

  const { data: modelReport } = useQuery({
    queryKey: ['ai-model-report'],
    queryFn: async () => (await api.get('/ai/model-report')).data,
  });

  const validateMut = useMutation({
    mutationFn: async () => (await api.post('/wallets/validate', { address, network })).data,
    onSuccess: (d) => {
      setValResult(d);
      setErr('');
    },
    onError: (e) => setErr(formatError(e)),
  });

  const analyzeMut = useMutation({
    mutationFn: async (opts?: { addr: string; net: string; live: boolean }) =>
      (
        await api.post('/wallets/analyze', {
          address: opts?.addr ?? address,
          network: opts?.net ?? network,
          case_id: caseId ? Number(caseId) : undefined,
          prefer_live: opts?.live ?? preferLive,
        })
      ).data,
    onSuccess: (d) => {
      setAnalysis(d);
      setErr('');
      qc.invalidateQueries({ queryKey: ['wallets-list'] });
    },
    onError: (e) => setErr(formatError(e)),
  });

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Tracing"
        title="Wallet Analysis"
        subtitle="Check wallet history, identify linked exchanges, and review risk indicators."
      />

      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      <div className="panel-card space-y-3 p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="md:col-span-4">
            <label className="mb-1 block text-xs text-slate-400">Wallet Address (auto-detects network)</label>
            <input
              className="input-dark font-mono text-xs"
              placeholder="0x... (EVM) | T... (TRON) | bc1.../1... (BTC) | Solana"
              value={address}
              onChange={(e) => handleAddressChange(e.target.value)}
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-1 block text-xs text-slate-400">Network</label>
            <select className="input-dark text-xs" value={network} onChange={(e) => setNetwork(e.target.value)}>
              <option value="sepolia">Sepolia (Testnet)</option>
              <option value="ethereum">Ethereum</option>
              <option value="tron">TRON</option>
              <option value="bitcoin">Bitcoin</option>
              <option value="polygon">Polygon</option>
              <option value="bsc">BNB Smart Chain</option>
              <option value="solana">Solana</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <label className="mb-1 block text-xs text-slate-400">Link to Case (optional)</label>
            <select className="input-dark text-xs" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
              <option value="">No case selected</option>
              {(casesData?.cases || []).map((c: any) => (
                <option key={c.id} value={c.id}>{c.case_reference} — {c.title.slice(0, 24)}</option>
              ))}
            </select>
          </div>
          <div className="flex items-end md:col-span-1">
            <label className="flex cursor-pointer items-center gap-1.5 pb-2.5 text-xs text-slate-300">
              <input type="checkbox" checked={preferLive} onChange={(e) => setPreferLive(e.target.checked)} />
              Live
            </label>
          </div>
          <div className="flex items-end gap-2 md:col-span-2">
            <button className="btn-secondary text-xs" onClick={() => validateMut.mutate()} disabled={!address.trim()}>
              Validate
            </button>
            <button className="btn-primary text-xs" onClick={() => analyzeMut.mutate(undefined)} disabled={!address.trim() || analyzeMut.isPending}>
              <Play className="h-3.5 w-3.5" /> {analyzeMut.isPending ? 'Checking...' : 'Analyze'}
            </button>
          </div>
        </div>

        {valResult && (
          <div className={`flex items-center gap-2 rounded border px-3 py-2 text-xs ${valResult.valid ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' : 'border-rose-500/30 bg-rose-500/10 text-rose-300'}`}>
            {valResult.valid ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
            <span>
              <strong>{valResult.valid ? 'VALID' : 'INVALID'}</strong> ({valResult.network.toUpperCase()} — {valResult.format_type}): {valResult.reason}
            </span>
          </div>
        )}
      </div>

      {/* Quick pick from seeded wallets */}
      <div className="panel-card p-4">
        <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Indexed Wallets (click to inspect)</div>
        <div className="flex flex-wrap gap-2">
          {(walletsData?.wallets || []).map((w: any) => (
            <button
              key={w.id}
              onClick={() => {
                setAddress(w.address);
                setNetwork(w.network);
                analyzeMut.mutate({ addr: w.address, net: w.network, live: false });
              }}
              className="rounded border border-borderline bg-obsidian/70 px-2.5 py-1.5 text-left text-[11px] hover:border-cyan-500/50"
            >
              <span className="mr-1.5 font-mono text-[10px] uppercase text-cyan-400">{w.network}</span>
              <span className="font-mono text-slate-200">{w.address.slice(0, 8)}...{w.address.slice(-6)}</span>
              <span className="ml-1.5 text-slate-500">({w.role_hint})</span>
            </button>
          ))}
        </div>
      </div>

      {analysis && (
        <div className="space-y-4">
          {/* Retrieval status honesty banner */}
          <NoticeBox tone={analysis.retrieval.status === 'OK' || analysis.retrieval.status === 'LOCAL_DATABASE' ? 'cyan' : 'amber'}>
            <strong>Data Retrieval Status:</strong> {analysis.retrieval.status} • Provider: <code>{analysis.retrieval.provider}</code> • New live txs ingested: {analysis.retrieval.inserted_new_transactions}
            {analysis.retrieval.error_message && <div className="mt-1">Provider message: {analysis.retrieval.error_message}</div>}
          </NoticeBox>

          {/* Profile summary */}
          {(() => {
            const addrLower = (analysis.wallet.address || '').toLowerCase();
            const byAsset: Record<string, { inVal: number; outVal: number }> = {};
            for (const tx of analysis.transactions || []) {
              const sym = tx.asset_symbol || 'TOKEN';
              if (!byAsset[sym]) byAsset[sym] = { inVal: 0, outVal: 0 };
              if ((tx.to_address || '').toLowerCase() === addrLower) byAsset[sym].inVal += Number(tx.amount || 0);
              if ((tx.from_address || '').toLowerCase() === addrLower) byAsset[sym].outVal += Number(tx.amount || 0);
            }
            const assetEntries = Object.entries(byAsset).slice(0, 4);
            return (
              <>
                <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
                  <div className="panel-card p-3">
                    <div className="text-[11px] text-slate-400">Source</div>
                    <div className="mt-1"><ProvenanceBadge value={analysis.wallet.data_provenance} /></div>
                  </div>
                  <div className="panel-card p-3">
                    <div className="text-[11px] text-slate-400">Incoming Transfers</div>
                    <div className="mt-1 font-mono text-base font-bold text-emerald-400">{analysis.wallet.incoming_tx_count}</div>
                    <div className="text-[10px] text-slate-500">Observed count</div>
                  </div>
                  <div className="panel-card p-3">
                    <div className="text-[11px] text-slate-400">Outgoing Transfers</div>
                    <div className="mt-1 font-mono text-base font-bold text-amber-400">{analysis.wallet.outgoing_tx_count}</div>
                    <div className="text-[10px] text-slate-500">Observed count</div>
                  </div>
                  <div className="panel-card p-3">
                    <div className="text-[11px] text-slate-400">Counterparties</div>
                    <div className="mt-1 font-mono text-base font-bold text-white">{analysis.wallet.unique_counterparties}</div>
                  </div>
                  <div className="panel-card p-3">
                    <div className="text-[11px] text-slate-400">Nearest VASP Status</div>
                    <div className="mt-1"><StatusBadge status={analysis.attribution.overall_status} /></div>
                    <div className="mt-0.5 truncate text-[10px] text-slate-400">{analysis.attribution.nearest_vasp || 'None matched'}</div>
                  </div>
                </div>
                {assetEntries.length > 0 && (
                  <div className="panel-card flex flex-wrap gap-3 px-4 py-2.5 text-xs">
                    <span className="font-medium text-slate-400">By Asset:</span>
                    {assetEntries.map(([sym, v]) => (
                      <span key={sym} className="inline-flex items-center gap-1.5 rounded bg-obsidian/70 px-2.5 py-1 font-mono text-[11px]">
                        <span className="font-semibold text-cyan-300">{sym}</span>
                        <span className="text-emerald-400">+{v.inVal.toLocaleString(undefined, { maximumFractionDigits: 4 })}</span>
                        <span className="text-slate-600">/</span>
                        <span className="text-amber-400">-{v.outVal.toLocaleString(undefined, { maximumFractionDigits: 4 })}</span>
                      </span>
                    ))}
                  </div>
                )}
              </>
            );
          })()}
          <p className="text-[11px] text-slate-500">* {analysis.wallet.note}</p>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Explainable ML panel */}
            <div className="panel-card space-y-3 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <ShieldAlert className="h-4 w-4 text-amber-400" />
                  Risk Priority Score
                </div>
                <StatusBadge status={analysis.ml_assessment.risk_tier} />
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-bold text-white">{analysis.ml_assessment.anomaly_score}</span>
                <span className="text-xs text-slate-400">/ 100</span>
              </div>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analysis.ml_assessment.feature_contributions.slice(0, 6)} layout="vertical">
                    <CartesianGrid stroke="#1e2d4a" strokeDasharray="3 3" />
                    <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis type="category" dataKey="label" width={145} tick={{ fill: '#cbd5e1', fontSize: 10 }} />
                    <Tooltip contentStyle={{ background: '#0d1526', border: '1px solid #1e2d4a', fontSize: 11 }} />
                    <Bar dataKey="deviation_z" fill="#f59e0b" name="Factor Weight" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="text-[11px] text-slate-400">
                Use this score to prioritize officer review. Always verify transaction context before taking action.
              </p>
            </div>

            {/* VASP Attribution evidence */}
            <div className="panel-card space-y-3 p-4">
              <div className="text-sm font-semibold text-white">Evidence-Backed VASP Attribution</div>
              {analysis.attribution.findings.length === 0 ? (
                <div className="text-xs text-slate-400">{analysis.attribution.explanation}</div>
              ) : (
                <div className="space-y-2">
                  {analysis.attribution.findings.map((f: any, i: number) => (
                    <div key={i} className="rounded border border-borderline bg-obsidian/50 p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-white">{f.vasp_name}</span>
                        <StatusBadge status={f.attribution_status} />
                      </div>
                      <p className="mt-1 text-slate-300">{f.explanation}</p>
                      <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[11px] text-slate-400">
                        {f.supporting_evidence.map((ev: string, j: number) => (
                          <li key={j}>{ev}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
              <NoticeBox tone="cyan">
                Identifying an exchange wallet does NOT establish customer identity or imply the exchange committed fraud.
              </NoticeBox>
            </div>
          </div>

          {/* Transaction table */}
          <div className="panel-card overflow-x-auto p-4">
            <div className="mb-2 text-sm font-semibold text-white">Observed Transactions ({analysis.transactions.length})</div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderline text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Tx Hash</th>
                  <th className="py-2 pr-3">From</th>
                  <th className="py-2 pr-3">To</th>
                  <th className="py-2 pr-3">Amount</th>
                  <th className="py-2 pr-3">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderline/60">
                {analysis.transactions.map((t: any) => (
                  <tr key={`${t.transaction_hash}-${t.id}`}>
                    <td className="py-2 pr-3"><TruncAddr addr={t.transaction_hash} chars={7} /></td>
                    <td className="py-2 pr-3"><TruncAddr addr={t.from_address} chars={6} /></td>
                    <td className="py-2 pr-3"><TruncAddr addr={t.to_address} chars={6} /></td>
                    <td className="py-2 pr-3 font-mono text-white">{t.amount} {t.asset_symbol}</td>
                    <td className="py-2 pr-3"><ProvenanceBadge value={t.data_provenance} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
