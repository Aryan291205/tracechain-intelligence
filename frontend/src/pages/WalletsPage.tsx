import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CheckCircle2, Play, ShieldAlert, XCircle } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader, ProvenanceBadge, StatusBadge, TruncAddr } from '../components/Badges';

export function WalletsPage() {
  const qc = useQueryClient();
  const [address, setAddress] = useState('');
  const [network, setNetwork] = useState('tron');
  const [preferLive, setPreferLive] = useState(true);
  const [valResult, setValResult] = useState<any>(null);
  const [analysis, setAnalysis] = useState<any>(null);
  const [err, setErr] = useState('');

  const { data: walletsData } = useQuery({
    queryKey: ['wallets-list'],
    queryFn: async () => (await api.get('/wallets')).data,
  });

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
        title="Multi-Chain Wallet Intelligence & ML Analysis"
        subtitle="Validate addresses cryptographically, retrieve live transactions, attribute nearest VASPs, and score with trained XGBoost + exact TreeSHAP."
      />

      {modelReport?.available && (
        <div className="panel-card flex flex-wrap items-center justify-between gap-2 border-emerald-500/30 px-4 py-2.5 text-xs">
          <div className="text-emerald-300">
            <strong>Live Ensemble Active:</strong> XGBoost + PyTorch Residual MLP + TreeSHAP • Kaggle Ethereum (9,841 wallets):{' '}
            <strong>ROC-AUC {modelReport.neural_networks?.ethereum_mlp?.ensemble_with_xgboost?.metrics?.roc_auc ?? modelReport.ethereum?.live_model?.metrics?.roc_auc}</strong> |{' '}
            <strong>PR-AUC {modelReport.neural_networks?.ethereum_mlp?.ensemble_with_xgboost?.metrics?.pr_auc ?? modelReport.ethereum?.live_model?.metrics?.pr_auc}</strong> |{' '}
            <strong>Prec {modelReport.neural_networks?.ethereum_mlp?.ensemble_with_xgboost?.metrics?.precision ?? modelReport.ethereum?.live_model?.metrics?.precision}</strong>
          </div>
          {modelReport.elliptic_plus_plus_trained?.elliptic_pp_actors ? (
            <div className="text-slate-400">
              BTC Elliptic++ Live Actor XGB (disjoint test): <strong>ROC-AUC {modelReport.elliptic_plus_plus_trained.elliptic_pp_actors.live_btc_xgb?.metrics?.roc_auc}</strong> • TX Ensemble (XGB+GNN): <strong>F1 {modelReport.elliptic_plus_plus_trained.elliptic_pp_transactions?.ensemble?.metrics?.f1}</strong>
            </div>
          ) : modelReport.bitcoin_elliptic?.metrics && (
            <div className="text-slate-400">
              Elliptic BTC (203k graph): XGB <strong>PR-AUC {modelReport.bitcoin_elliptic.metrics.pr_auc}</strong>
            </div>
          )}
        </div>
      )}

      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      <div className="panel-card space-y-3 p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
          <div className="md:col-span-3">
            <label className="mb-1 block text-xs text-slate-400">Wallet Address</label>
            <input
              className="input-dark font-mono text-xs"
              placeholder="0x... (EVM) | T... (TRON) | bc1.../1... (BTC) | Solana pubkey"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Blockchain Network</label>
            <select className="input-dark text-xs" value={network} onChange={(e) => setNetwork(e.target.value)}>
              <option value="tron">TRON (TRC-20 / TRX)</option>
              <option value="ethereum">Ethereum (ERC-20 / ETH)</option>
              <option value="bitcoin">Bitcoin (UTXO)</option>
              <option value="bsc">BNB Smart Chain (Phase 2)</option>
              <option value="polygon">Polygon (Phase 2)</option>
              <option value="solana">Solana (Phase 3 Boundary)</option>
            </select>
          </div>
          <div className="flex items-end">
            <label className="flex cursor-pointer items-center gap-2 pb-2 text-xs text-slate-300">
              <input type="checkbox" checked={preferLive} onChange={(e) => setPreferLive(e.target.checked)} />
              Query Live API
            </label>
          </div>
          <div className="flex items-end gap-2">
            <button className="btn-secondary text-xs" onClick={() => validateMut.mutate()} disabled={!address.trim()}>
              Validate
            </button>
            <button className="btn-primary text-xs" onClick={() => analyzeMut.mutate(undefined)} disabled={!address.trim() || analyzeMut.isPending}>
              <Play className="h-3.5 w-3.5" /> {analyzeMut.isPending ? 'Analyzing...' : 'Analyze'}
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
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <div className="panel-card p-3">
              <div className="text-[11px] text-slate-400">Provenance</div>
              <div className="mt-1"><ProvenanceBadge value={analysis.wallet.data_provenance} /></div>
            </div>
            <div className="panel-card p-3">
              <div className="text-[11px] text-slate-400">Observed Incoming*</div>
              <div className="mt-1 font-mono text-base font-bold text-emerald-400">{analysis.wallet.total_incoming}</div>
              <div className="text-[10px] text-slate-500">{analysis.wallet.incoming_tx_count} tx(s)</div>
            </div>
            <div className="panel-card p-3">
              <div className="text-[11px] text-slate-400">Observed Outgoing*</div>
              <div className="mt-1 font-mono text-base font-bold text-amber-400">{analysis.wallet.total_outgoing}</div>
              <div className="text-[10px] text-slate-500">{analysis.wallet.outgoing_tx_count} tx(s)</div>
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
          <p className="text-[11px] text-slate-500">* {analysis.wallet.note}</p>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Explainable ML panel */}
            <div className="panel-card space-y-3 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <ShieldAlert className="h-4 w-4 text-amber-400" />
                  Explainable Anomaly Indicators (ML)
                </div>
                <StatusBadge status={analysis.ml_assessment.risk_tier} />
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-bold text-white">{analysis.ml_assessment.anomaly_score}</span>
                <span className="text-xs text-slate-400">/ 100 analyst priority index</span>
                <span className="ml-auto font-mono text-[10px] text-slate-500">
                  {analysis.ml_assessment.model_name} v{analysis.ml_assessment.model_version}
                </span>
              </div>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analysis.ml_assessment.feature_contributions.slice(0, 6)} layout="vertical">
                    <CartesianGrid stroke="#1e2d4a" strokeDasharray="3 3" />
                    <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis type="category" dataKey="label" width={145} tick={{ fill: '#cbd5e1', fontSize: 10 }} />
                    <Tooltip contentStyle={{ background: '#0d1526', border: '1px solid #1e2d4a', fontSize: 11 }} />
                    <Bar dataKey="deviation_z" fill="#f59e0b" name="Z-Score vs Baseline" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <NoticeBox tone="amber">{analysis.ml_assessment.limitations}</NoticeBox>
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
