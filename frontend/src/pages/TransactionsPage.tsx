import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api';
import { PageHeader, ProvenanceBadge, StatusBadge, TruncAddr } from '../components/Badges';

export function TransactionsPage() {
  const [network, setNetwork] = useState('');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<any>(null);

  const { data, isLoading } = useQuery({
    queryKey: ['tx-list', network, search],
    queryFn: async () =>
      (await api.get('/transactions', { params: { network: network || undefined, search: search || undefined, limit: 150 } })).data,
  });

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Tracing"
        title="Transactions"
        subtitle="Search and inspect recorded cryptocurrency transfers across supported networks."
      />

      <div className="flex flex-wrap gap-3">
        <input
          className="input-dark max-w-sm text-xs"
          placeholder="Search hash, sender, or receiver address..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select className="input-dark w-44 text-xs" value={network} onChange={(e) => setNetwork(e.target.value)}>
          <option value="">All Networks</option>
          <option value="sepolia">Sepolia (Testnet)</option>
          <option value="ethereum">Ethereum</option>
          <option value="tron">TRON</option>
          <option value="bitcoin">Bitcoin</option>
          <option value="polygon">Polygon</option>
          <option value="bsc">BNB Smart Chain</option>
          <option value="solana">Solana</option>
        </select>
      </div>

      <div className="panel-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-slate-400">
            <tr>
              <th className="px-3 py-2.5">Chain</th>
              <th className="px-3 py-2.5">Transaction Hash</th>
              <th className="px-3 py-2.5">From</th>
              <th className="px-3 py-2.5">To</th>
              <th className="px-3 py-2.5">Amount</th>
              <th className="px-3 py-2.5">Type</th>
              <th className="px-3 py-2.5">Provider</th>
              <th className="px-3 py-2.5">Provenance</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderline/60">
            {isLoading && (
              <tr><td colSpan={8} className="px-3 py-8 text-center text-slate-500">Loading transactions...</td></tr>
            )}
            {(data?.transactions || []).map((t: any) => (
              <tr
                key={t.id}
                onClick={() => setSelected(t)}
                className="cursor-pointer hover:bg-surface/40"
              >
                <td className="px-3 py-2 font-mono text-[10px] uppercase text-cyan-300">{t.network}</td>
                <td className="px-3 py-2"><TruncAddr addr={t.transaction_hash} chars={7} /></td>
                <td className="px-3 py-2"><TruncAddr addr={t.from_address} chars={5} /></td>
                <td className="px-3 py-2"><TruncAddr addr={t.to_address} chars={5} /></td>
                <td className="px-3 py-2 font-mono font-medium text-white">{t.amount} {t.asset_symbol}</td>
                <td className="px-3 py-2 text-slate-400">{t.transaction_type}</td>
                <td className="px-3 py-2 font-mono text-[11px] text-slate-400">{t.provider}</td>
                <td className="px-3 py-2"><ProvenanceBadge value={t.data_provenance} /></td>
              </tr>
            ))}
            {!isLoading && (data?.transactions || []).length === 0 && (
              <tr><td colSpan={8} className="px-3 py-8 text-center text-slate-500">No matching transactions found.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="panel-card space-y-3 p-4 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-white">Transaction Details</span>
            <StatusBadge status={selected.transaction_status} />
          </div>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
            <div><span className="text-slate-500">Hash:</span> <TruncAddr addr={selected.transaction_hash} chars={12} /></div>
            <div><span className="text-slate-500">Network:</span> <span className="font-mono uppercase text-cyan-300">{selected.network}</span></div>
            <div><span className="text-slate-500">Block:</span> <span className="font-mono text-slate-200">{selected.block_number ?? 'N/A'}</span></div>
            <div><span className="text-slate-500">From:</span> <TruncAddr addr={selected.from_address} chars={8} /></div>
            <div><span className="text-slate-500">To:</span> <TruncAddr addr={selected.to_address} chars={8} /></div>
            <div><span className="text-slate-500">Value:</span> <span className="font-mono font-semibold text-white">{selected.amount} {selected.asset_symbol}</span></div>
          </div>
          {selected.raw_data && (
            <details className="rounded border border-borderline/70 bg-obsidian/60 p-2">
              <summary className="cursor-pointer text-[11px] font-medium text-slate-400 hover:text-slate-200">
                Technical Record
              </summary>
              <pre className="mt-2 overflow-x-auto rounded bg-obsidian p-2.5 font-mono text-[10.5px] text-cyan-200">
                {JSON.stringify(selected.raw_data, null, 2)}
              </pre>
            </details>
          )}
        </div>
      )}
    </div>
  );
}
