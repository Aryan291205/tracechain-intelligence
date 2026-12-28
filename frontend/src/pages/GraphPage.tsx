import React, { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import cytoscape from 'cytoscape';
import { Network, Play } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader, ProvenanceBadge, StatusBadge, TruncAddr } from '../components/Badges';

const NODE_COLORS: Record<string, string> = {
  origin: '#06b6d4',
  victim: '#3b82f6',
  suspect: '#f43f5e',
  intermediary: '#f59e0b',
  vasp: '#10b981',
  bridge: '#8b5cf6',
  unknown: '#64748b',
};

export function GraphPage() {
  const cyRef = useRef<HTMLDivElement | null>(null);
  const cyInst = useRef<cytoscape.Core | null>(null);

  const [address, setAddress] = useState('');
  const [network, setNetwork] = useState('tron');
  const [algorithm, setAlgorithm] = useState<'bfs' | 'dfs'>('bfs');
  const [direction, setDirection] = useState<'outgoing' | 'incoming' | 'both'>('both');
  const [maxDepth, setMaxDepth] = useState(4);
  const [graphData, setGraphData] = useState<any>(null);
  const [crawlResult, setCrawlResult] = useState<any>(null);
  const [selected, setSelected] = useState<any>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [crawling, setCrawling] = useState(false);

  const { data: walletsData } = useQuery({
    queryKey: ['wallets-graph-pick'],
    queryFn: async () => (await api.get('/wallets')).data,
  });

  const runTrace = async (addrOverride?: string, netOverride?: string) => {
    const a = addrOverride ?? address;
    const n = netOverride ?? network;
    if (!a) return;
    setBusy(true);
    setErr('');
    setSelected(null);
    try {
      const { data } = await api.post('/tracing/graph', {
        address: a,
        network: n,
        direction,
        algorithm,
        max_depth: maxDepth,
      });
      setGraphData(data);
    } catch (e) {
      setErr(formatError(e));
    } finally {
      setBusy(false);
    }
  };

  const runLiveCrawl = async () => {
    if (!address) return;
    setCrawling(true);
    setErr('');
    setSelected(null);
    try {
      const { data } = await api.post('/tracing/live-crawl', {
        address,
        network,
        direction,
        max_depth: Math.min(maxDepth, 3),
        max_wallets: 8,
        tx_limit_per_wallet: 20,
        prefer_live: true,
      });
      setCrawlResult(data);
      setGraphData(data.graph);
    } catch (e) {
      setErr(formatError(e));
    } finally {
      setCrawling(false);
    }
  };

  // Auto-load first suspect wallet for immediate interactive visualization
  useEffect(() => {
    if (!graphData && walletsData?.wallets?.length) {
      const s = walletsData.wallets.find((w: any) => w.role_hint === 'suspect' && w.network === 'tron') || walletsData.wallets[0];
      setAddress(s.address);
      setNetwork(s.network);
      runTrace(s.address, s.network);
    }
  }, [walletsData]);

  useEffect(() => {
    if (!cyRef.current || !graphData?.found) return;
    if (cyInst.current) {
      cyInst.current.destroy();
    }
    const cy = cytoscape({
      container: cyRef.current,
      elements: [...graphData.elements.nodes, ...graphData.elements.edges],
      style: [
        {
          selector: 'node',
          style: {
            'background-color': (ele: any) => NODE_COLORS[ele.data('category')] || '#64748b',
            label: 'data(label)',
            color: '#e2e8f0',
            'font-size': '10px',
            'text-valign': 'bottom',
            'text-margin-y': 5,
            width: (ele: any) => (ele.data('category') === 'origin' ? 40 : ele.data('category') === 'vasp' ? 38 : 28),
            height: (ele: any) => (ele.data('category') === 'origin' ? 40 : ele.data('category') === 'vasp' ? 38 : 28),
            'border-width': 2,
            'border-color': '#0f172a',
          },
        },
        {
          selector: 'edge',
          style: {
            width: 2,
            'line-color': (ele: any) => (ele.data('tx_type') === 'cross_chain_bridge' ? '#8b5cf6' : '#334155'),
            'line-style': (ele: any) => (ele.data('tx_type') === 'cross_chain_bridge' ? 'dashed' : 'solid'),
            'target-arrow-color': (ele: any) => (ele.data('tx_type') === 'cross_chain_bridge' ? '#8b5cf6' : '#06b6d4'),
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
            label: 'data(label)',
            color: '#94a3b8',
            'font-size': '9px',
            'text-background-color': '#060b14',
            'text-background-opacity': 0.85,
            'text-background-padding': '2px',
          },
        },
        {
          selector: ':selected',
          style: {
            'border-color': '#06b6d4',
            'border-width': 3,
            'line-color': '#06b6d4',
          },
        },
      ],
      layout: { name: 'breadthfirst', directed: true, padding: 36, spacingFactor: 1.4 },
    });

    cy.on('tap', 'node', (evt) => {
      setSelected({ type: 'node', data: evt.target.data() });
    });
    cy.on('tap', 'edge', (evt) => {
      setSelected({ type: 'edge', data: evt.target.data() });
    });
    cyInst.current = cy;
    return () => {
      cy.destroy();
      cyInst.current = null;
    };
  }, [graphData]);

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Tracing"
        title="Fund Flow Graph"
        subtitle="Trace how funds move between wallets, exchanges, and bridges."
      />

      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      <div className="panel-card grid grid-cols-1 gap-3 p-4 md:grid-cols-6">
        <div className="md:col-span-2">
          <label className="mb-1 block text-[11px] text-slate-400">Start Wallet</label>
          <input className="input-dark font-mono text-xs" value={address} onChange={(e) => setAddress(e.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-[11px] text-slate-400">Network</label>
          <select className="input-dark text-xs" value={network} onChange={(e) => setNetwork(e.target.value)}>
            <option value="sepolia">Sepolia (Testnet)</option>
            <option value="tron">TRON</option>
            <option value="ethereum">Ethereum</option>
            <option value="polygon">Polygon</option>
            <option value="bitcoin">Bitcoin</option>
            <option value="solana">Solana</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-[11px] text-slate-400">Algorithm / Direction</label>
          <div className="flex gap-1.5">
            <select className="input-dark text-xs" value={algorithm} onChange={(e) => setAlgorithm(e.target.value as any)}>
              <option value="bfs">BFS</option>
              <option value="dfs">DFS</option>
            </select>
            <select className="input-dark text-xs" value={direction} onChange={(e) => setDirection(e.target.value as any)}>
              <option value="both">Both</option>
              <option value="outgoing">Out</option>
              <option value="incoming">In</option>
            </select>
          </div>
        </div>
        <div>
          <label className="mb-1 block text-[11px] text-slate-400">Max Hops ({maxDepth})</label>
          <input type="range" min={1} max={6} value={maxDepth} onChange={(e) => setMaxDepth(Number(e.target.value))} className="mt-2 w-full accent-cyan-500" />
        </div>
        <div className="flex items-end gap-1.5">
          <button className="btn-secondary text-xs" onClick={() => runTrace()} disabled={busy || crawling}>
            <Play className="h-3.5 w-3.5" /> {busy ? '...' : 'Trace'}
          </button>
          <button className="btn-primary text-xs" onClick={runLiveCrawl} disabled={crawling || busy}>
            {crawling ? 'Tracing...' : 'Live Trace'}
          </button>
        </div>
      </div>

      {crawlResult && (
        <div className="panel-card space-y-3 border-emerald-500/30 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-emerald-300">
              Live Recursive Multi-Hop Crawl Complete — {crawlResult.crawl_summary.wallets_crawled} wallet(s) crawled, {crawlResult.crawl_summary.total_new_live_txs} new live tx(s) ingested
            </span>
            <span className="text-[11px] text-slate-400">
              Auto-stopped at {crawlResult.crawl_summary.stopped_at_known_entities} known VASP/bridge/mixer endpoint(s)
            </span>
          </div>
          {crawlResult.crawl_summary.errors?.length > 0 && (
            <NoticeBox tone="amber">
              Partial crawl warnings: {crawlResult.crawl_summary.errors.map((e: any) => `${e.address.slice(0, 8)} (${e.status})`).join(', ')}
            </NoticeBox>
          )}
          {crawlResult.freeze_review_candidates?.length > 0 && (
            <div>
              <div className="mb-1.5 font-semibold text-amber-300">Priority Freeze-Review Candidates (Human Officer Approval Required)</div>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {crawlResult.freeze_review_candidates.map((fc: any, idx: number) => (
                  <div key={idx} className="rounded border border-amber-500/30 bg-amber-500/5 p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-white">{fc.entity}</span>
                      <StatusBadge status={fc.priority} />
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-300">{fc.target_type} • Hop {fc.hop_distance}</div>
                    <div className="mt-0.5 text-[11px] text-slate-400">{fc.recommended_action}</div>
                    {fc.lawful_disclosure_contact && (
                      <div className="mt-1 break-all font-mono text-[10px] text-cyan-300">{fc.lawful_disclosure_contact}</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
          {crawlResult.bridge_and_mixer_hits?.length > 0 && (
            <NoticeBox tone="red">
              Detected {crawlResult.bridge_and_mixer_hits.length} on-chain Bridge/Mixer interaction(s):{' '}
              {crawlResult.bridge_and_mixer_hits.slice(0, 4).map((h: any) => `${h.protocol} (${h.amount} ${h.asset})`).join(' • ')}
            </NoticeBox>
          )}
        </div>
      )}

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-300">
        {Object.entries(NODE_COLORS).map(([k, col]) => (
          <span key={k} className="inline-flex items-center gap-1.5 capitalize">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: col }} />
            {k}
          </span>
        ))}
        <span className="ml-auto text-slate-500">Dashed purple edge = Cross-chain bridge correlation</span>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-4">
        <div className="panel-card relative h-[520px] xl:col-span-3">
          {!graphData?.found ? (
            <div className="flex h-full flex-col items-center justify-center gap-2 text-sm text-slate-500">
              <Network className="h-8 w-8 opacity-40" />
              <span>{graphData?.limitations?.[0] || 'Select a wallet and click Trace Flow.'}</span>
            </div>
          ) : (
            <div ref={cyRef} className="h-full w-full" />
          )}
        </div>

        <div className="space-y-3">
          {graphData?.found && (
            <div className="panel-card grid grid-cols-2 gap-2 p-3 text-xs">
              <div><span className="text-slate-500">Nodes:</span> <strong className="text-white">{graphData.metrics.nodes}</strong></div>
              <div><span className="text-slate-500">Edges:</span> <strong className="text-white">{graphData.metrics.edges}</strong></div>
              <div><span className="text-slate-500">VASPs:</span> <strong className="text-emerald-400">{graphData.metrics.vasp_endpoints}</strong></div>
              <div><span className="text-slate-500">Communities:</span> <strong className="text-cyan-400">{graphData.metrics.communities}</strong></div>
            </div>
          )}

          <div className="panel-card p-3 text-xs">
            <div className="mb-2 font-semibold text-white">Selected Node / Edge Evidence</div>
            {!selected ? (
              <p className="text-slate-500">Click any wallet node or transaction edge in the graph to inspect supporting evidence.</p>
            ) : selected.type === 'node' ? (
              <div className="space-y-1.5">
                <div className="font-semibold capitalize text-cyan-300">{selected.data.category} Entity</div>
                <div><TruncAddr addr={selected.data.address} chars={10} /></div>
                <div>Network: <span className="uppercase text-slate-200">{selected.data.network}</span></div>
                <div>Hop Distance: <span className="text-slate-200">{selected.data.hop_distance}</span></div>
                <div>PageRank: <span className="font-mono text-slate-200">{selected.data.pagerank}</span></div>
                <div>Community ID: <span className="text-slate-200">#{selected.data.community_id}</span></div>
                {selected.data.vasp_name && <div>VASP: <strong className="text-emerald-400">{selected.data.vasp_name}</strong></div>}
                <div><ProvenanceBadge value={selected.data.provenance} /></div>
              </div>
            ) : (
              <div className="space-y-1.5">
                <div className="font-semibold text-cyan-300">{selected.data.tx_type}</div>
                <div>Tx Hash: <TruncAddr addr={selected.data.transaction_hash} chars={8} /></div>
                <div>Amount: <strong className="text-white">{selected.data.amount} {selected.data.asset}</strong></div>
                <div>Provider: <span className="font-mono text-slate-300">{selected.data.provider}</span></div>
                {selected.data.timestamp && <div>Time: {new Date(selected.data.timestamp).toLocaleString()}</div>}
                {selected.data.correlation_status && <StatusBadge status={selected.data.correlation_status} />}
                <div><ProvenanceBadge value={selected.data.provenance} /></div>
              </div>
            )}
          </div>

          {graphData?.paths_to_vasp?.length > 0 && (
            <div className="panel-card p-3 text-xs">
              <div className="mb-1.5 font-semibold text-white">Shortest Paths to VASPs (Dijkstra)</div>
              <div className="space-y-1.5">
                {graphData.paths_to_vasp.map((p: any, i: number) => (
                  <div key={i} className="rounded bg-obsidian/70 p-2">
                    <div className="flex justify-between">
                      <span className="font-medium text-emerald-300">{p.vasp_name}</span>
                      <span className="text-slate-400">{p.hop_count} hop(s)</span>
                    </div>
                    <div className="mt-1"><StatusBadge status={p.verification_status} /></div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {graphData?.temporal_patterns?.length > 0 && (
            <div className="panel-card p-3 text-xs">
              <div className="mb-1.5 font-semibold text-amber-300">Typologies Detected</div>
              {graphData.temporal_patterns.map((tp: any, i: number) => (
                <div key={i} className="mb-1.5 rounded bg-amber-500/10 p-2 text-[11px] text-amber-100">
                  <div className="font-semibold">{tp.pattern.replace(/_/g, ' ')}</div>
                  <div>{tp.detail}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <NoticeBox tone="cyan">
        Graph connectivity does NOT establish common real-world ownership. Shared exchange hot wallets can connect unrelated customers.
      </NoticeBox>
    </div>
  );
}
