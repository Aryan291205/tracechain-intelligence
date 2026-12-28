import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, RefreshCw, X } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader, ProvenanceBadge, StatusBadge, TruncAddr } from '../components/Badges';

export function VaspPage() {
  const { data: labels } = useQuery({
    queryKey: ['vasp-labels'],
    queryFn: async () => (await api.get('/vasp/labels')).data,
  });
  const { data: findings } = useQuery({
    queryKey: ['vasp-findings'],
    queryFn: async () => (await api.get('/vasp/findings')).data,
  });

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Attribution"
        title="Exchanges & Services"
        subtitle="Known exchange and service addresses linked to wallets in your investigations."
      />
      <NoticeBox tone="cyan">
        Matching an exchange wallet identifies the service provider — customer identity requires a formal lawful request.
      </NoticeBox>

      <div className="panel-card overflow-x-auto p-4">
        <div className="mb-3 text-sm font-semibold text-white">Documented VASP Address Registry</div>
        <table className="w-full text-left text-xs">
          <thead className="border-b border-borderline text-[11px] uppercase text-slate-400">
            <tr>
              <th className="py-2 pr-3">VASP / Service</th>
              <th className="py-2 pr-3">Network</th>
              <th className="py-2 pr-3">Address</th>
              <th className="py-2 pr-3">Type</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 pr-3">Source</th>
              <th className="py-2">Provenance</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderline/60">
            {(labels?.labels || []).map((l: any) => (
              <tr key={l.id}>
                <td className="py-2.5 pr-3">
                  <div className="font-medium text-white">{l.vasp_name}</div>
                  <div className="text-[11px] text-slate-500">{l.vasp_category} • {l.fiu_ind_status}</div>
                </td>
                <td className="py-2.5 pr-3 font-mono uppercase text-cyan-300">{l.network}</td>
                <td className="py-2.5 pr-3"><TruncAddr addr={l.wallet_address} chars={7} /></td>
                <td className="py-2.5 pr-3 text-slate-300">{l.address_type.replace(/_/g, ' ')}</td>
                <td className="py-2.5 pr-3"><StatusBadge status={l.verification_status} /></td>
                <td className="py-2.5 pr-3 text-[11px] text-slate-400">{l.source}</td>
                <td className="py-2.5"><ProvenanceBadge value={l.data_provenance} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="space-y-3">
        <div className="text-sm font-semibold text-white">Active Attribution Findings ({findings?.findings?.length || 0})</div>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {(findings?.findings || []).map((f: any) => (
            <div key={f.id} className="panel-card space-y-2 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-semibold text-white">{f.vasp_name}</span>
                  <span className="ml-2 text-slate-500">({f.hop_distance} hop)</span>
                </div>
                <div className="flex gap-1.5">
                  <StatusBadge status={f.attribution_status} />
                  <ProvenanceBadge value={f.data_provenance} />
                </div>
              </div>
              <div className="text-slate-400">Wallet: <TruncAddr addr={f.wallet_address} /> ({f.wallet_network?.toUpperCase()})</div>
              <p className="text-slate-200">{f.explanation}</p>
              <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-slate-400">
                {(f.supporting_evidence || []).map((ev: string, i: number) => <li key={i}>{ev}</li>)}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function CrossChainPage() {
  const qc = useQueryClient();
  const [txHash, setTxHash] = React.useState('');
  const [lookupMsg, setLookupMsg] = React.useState('');
  const [lookupErr, setLookupErr] = React.useState('');

  const { data } = useQuery({
    queryKey: ['cross-chain'],
    queryFn: async () => (await api.get('/cross-chain')).data,
  });

  const liveMut = useMutation({
    mutationFn: async () => (await api.post('/cross-chain/correlate-live', { tx_hash: txHash.trim() })).data,
    onSuccess: (res) => {
      setLookupErr('');
      if (res.found) {
        setLookupMsg(`Found ${res.matches.length} live bridge record(s) across ${res.providers_checked.join(', ')}.`);
        qc.invalidateQueries({ queryKey: ['cross-chain'] });
      } else {
        setLookupMsg(`No matching bridge message found (${res.status}).${res.errors?.length ? ` ${res.errors.join(' ')}` : ''}`);
      }
    },
    onError: (e) => {
      setLookupMsg('');
      setLookupErr(formatError(e));
    },
  });

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Attribution"
        title="Cross-Chain Activity"
        subtitle="Track potential movement of funds across different blockchain networks."
      />

      <div className="panel-card space-y-2.5 p-4">
        <div className="text-xs font-semibold text-white">Live Bridge Transaction Lookup</div>
        <div className="flex flex-wrap gap-2">
          <input
            className="input-dark min-w-[260px] flex-1 font-mono text-xs"
            placeholder="Paste LayerZero / Stargate or Wormhole source tx hash..."
            value={txHash}
            onChange={(e) => setTxHash(e.target.value)}
          />
          <button
            type="button"
            className="btn-primary text-xs"
            disabled={liveMut.isPending || txHash.trim().length < 16}
            onClick={() => liveMut.mutate()}
          >
            {liveMut.isPending ? 'Checking...' : 'Trace Bridge'}
          </button>
        </div>
        {lookupMsg && <NoticeBox tone="cyan">{lookupMsg}</NoticeBox>}
        {lookupErr && <NoticeBox tone="red">{lookupErr}</NoticeBox>}
      </div>

      {data && <NoticeBox tone="amber">{data.methodology_note}</NoticeBox>}
      <div className="grid grid-cols-3 gap-3">
        <div className="panel-card p-3.5"><div className="text-xs text-slate-400">Confirmed</div><div className="text-2xl font-bold text-emerald-400">{data?.confirmed ?? 0}</div></div>
        <div className="panel-card p-3.5"><div className="text-xs text-slate-400">Probable</div><div className="text-2xl font-bold text-amber-400">{data?.probable ?? 0}</div></div>
        <div className="panel-card p-3.5"><div className="text-xs text-slate-400">Unresolved</div><div className="text-2xl font-bold text-slate-300">{data?.unresolved ?? 0}</div></div>
      </div>
      <div className="space-y-3">
        {(data?.correlations || []).map((c: any) => (
          <div key={c.id} className="panel-card space-y-2 p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-white">{c.bridge_protocol}</div>
              <div className="flex gap-1.5">
                <StatusBadge status={c.correlation_status} />
                <ProvenanceBadge value={c.data_provenance} />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="rounded bg-obsidian/70 p-2.5">
                <div className="text-[10px] uppercase text-cyan-400">Source ({c.source_network})</div>
                <div className="mt-1 font-mono text-white">{c.source_amount} {c.source_asset}</div>
                <div>Tx: <TruncAddr addr={c.source_tx_hash} /></div>
                <div>Addr: <TruncAddr addr={c.source_address} /></div>
              </div>
              <div className="rounded bg-obsidian/70 p-2.5">
                <div className="text-[10px] uppercase text-violet-400">Destination ({c.destination_network})</div>
                <div className="mt-1 font-mono text-white">{c.destination_amount} {c.destination_asset}</div>
                <div>Tx: <TruncAddr addr={c.destination_tx_hash} /></div>
                <div>Addr: <TruncAddr addr={c.destination_address} /></div>
              </div>
            </div>
            <div className="text-[11px] text-slate-400">Protocol Message ID: <span className="font-mono text-slate-200">{c.protocol_message_id}</span></div>
            <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-slate-300">
              {(c.signals || []).map((s: string, i: number) => <li key={i}>{s}</li>)}
            </ul>
            <div className="text-[11px] text-amber-300/90">Limitations: {(c.limitations || []).join(' ')}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function CorrelationsPage() {
  const qc = useQueryClient();
  const [err, setErr] = React.useState('');
  const { data } = useQuery({
    queryKey: ['correlations'],
    queryFn: async () => (await api.get('/correlations')).data,
  });

  const scanMut = useMutation({
    mutationFn: async () => (await api.post('/correlations/analyze')).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['correlations'] }),
    onError: (e) => setErr(formatError(e)),
  });

  const reviewMut = useMutation({
    mutationFn: async ({ id, status }: { id: number; status: string }) =>
      (await api.post(`/correlations/${id}/review`, { verification_status: status })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['correlations'] }),
    onError: (e) => setErr(formatError(e)),
  });

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Investigations"
        title="Related Cases"
        subtitle="Discover shared wallets or transactions connecting separate investigations."
        actions={
          <button className="btn-primary text-xs" onClick={() => scanMut.mutate()} disabled={scanMut.isPending}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh Links
          </button>
        }
      />
      {err && <NoticeBox tone="red">{err}</NoticeBox>}
      <NoticeBox tone="cyan">
        Unassigned case details stay hidden until access is granted. Review suggested links before taking action.
      </NoticeBox>
      <div className="space-y-3">
        {(data?.correlations || []).map((l: any) => (
          <div key={l.id} className="panel-card space-y-2 p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-medium text-white">
                <span className="font-mono text-cyan-400">{l.source_case_ref}</span> ↔{' '}
                <span className="font-mono text-cyan-400">{l.target_case_ref}</span>
              </div>
              <div className="flex gap-1.5">
                <StatusBadge status={l.verification_status} />
                <ProvenanceBadge value={l.data_provenance} />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2 text-[11px]">
              <div className="text-slate-300">Source: {l.source_case_title}</div>
              <div className={l.target_access_permitted ? 'text-slate-300' : 'text-amber-300'}>Target: {l.target_case_title}</div>
            </div>
            <div className="text-slate-400">
              Shared {l.relationship_type.replace(/_/g, ' ')}: <TruncAddr addr={l.shared_identifier} chars={10} /> ({l.network?.toUpperCase()})
            </div>
            <p className="text-slate-300">{l.explanation}</p>
            <div className="flex gap-2 pt-1">
              <button className="btn-secondary py-1 text-[11px]" onClick={() => reviewMut.mutate({ id: l.id, status: 'CONFIRMED' })}>
                <Check className="h-3 w-3 text-emerald-400" /> Confirm Link
              </button>
              <button className="btn-secondary py-1 text-[11px]" onClick={() => reviewMut.mutate({ id: l.id, status: 'DISMISSED' })}>
                <X className="h-3 w-3 text-rose-400" /> Dismiss
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
