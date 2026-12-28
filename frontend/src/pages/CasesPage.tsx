import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FileDown, FolderPlus, MessageSquarePlus } from 'lucide-react';
import { api, downloadBlob, formatError } from '../api';
import { NoticeBox, PageHeader, ProvenanceBadge, StatusBadge, TruncAddr } from '../components/Badges';

export function CasesPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState('');
  const [fraudCat, setFraudCat] = useState('Investment / Crypto Task Fraud');
  const [loss, setLoss] = useState('');
  const [desc, setDesc] = useState('');
  const [noteText, setNoteText] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const { data } = useQuery({
    queryKey: ['cases', search],
    queryFn: async () => (await api.get('/cases', { params: { search: search || undefined } })).data,
  });

  const { data: detail, error: detailErr } = useQuery({
    queryKey: ['case-detail', selectedId],
    enabled: !!selectedId,
    queryFn: async () => (await api.get(`/cases/${selectedId}`)).data,
  });

  const createMut = useMutation({
    mutationFn: async () =>
      (await api.post('/cases', { title, fraud_category: fraudCat, estimated_loss_display: loss, description: desc })).data,
    onSuccess: (c) => {
      setShowCreate(false);
      setTitle('');
      setDesc('');
      setLoss('');
      setSelectedId(c.id);
      setMsg(`Created case ${c.case_reference}`);
      setErr('');
      qc.invalidateQueries({ queryKey: ['cases'] });
    },
    onError: (e) => { setMsg(''); setErr(formatError(e)); },
  });

  const noteMut = useMutation({
    mutationFn: async () => (await api.post(`/cases/${selectedId}/notes`, { content: noteText })).data,
    onSuccess: () => {
      setNoteText('');
      qc.invalidateQueries({ queryKey: ['case-detail', selectedId] });
    },
    onError: (e) => { setMsg(''); setErr(formatError(e)); },
  });

  const statusMut = useMutation({
    mutationFn: async (status: string) =>
      (await api.patch(`/cases/${selectedId}`, { status })).data,
    onSuccess: () => {
      setErr('');
      setMsg('Case status updated.');
      qc.invalidateQueries({ queryKey: ['case-detail', selectedId] });
      qc.invalidateQueries({ queryKey: ['cases'] });
    },
    onError: (e) => { setMsg(''); setErr(formatError(e)); },
  });

  const genReport = async (caseId: number) => {
    setErr('');
    setMsg('');
    try {
      const { data: rpt } = await api.post('/reports/generate', { case_id: caseId });
      setMsg(`Report ${rpt.report_ref} generated, signed & vaulted (SHA-256: ${rpt.sha256_hash.slice(0, 16)}...)`);
      await downloadBlob(`/reports/${rpt.id}/download`, `${rpt.report_ref}.pdf`);
      qc.invalidateQueries({ queryKey: ['case-detail', caseId] });
    } catch (e) {
      setErr(formatError(e));
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Investigations"
        title="Cases"
        subtitle="Manage your assigned investigations, linked wallets, notes, and reports."
        actions={
          <button className="btn-primary text-xs" onClick={() => setShowCreate((v) => !v)}>
            <FolderPlus className="h-3.5 w-3.5" /> New Case
          </button>
        }
      />

      {msg && <NoticeBox tone="green">{msg}</NoticeBox>}
      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      {showCreate && (
        <div className="panel-card grid grid-cols-1 gap-3 p-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-400">Case Title</label>
            <input className="input-dark" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. TRC-20 Telegram Task Scam" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Fraud Category</label>
            <input className="input-dark" value={fraudCat} onChange={(e) => setFraudCat(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Reported Loss</label>
            <input className="input-dark" value={loss} onChange={(e) => setLoss(e.target.value)} placeholder="e.g. ₹2,50,000 (~3,000 USDT)" />
          </div>
          <div className="md:col-span-2">
            <label className="mb-1 block text-xs text-slate-400">Scope & Description</label>
            <textarea className="input-dark h-20" value={desc} onChange={(e) => setDesc(e.target.value)} />
          </div>
          <div className="flex gap-2 md:col-span-2">
            <button className="btn-primary text-xs" onClick={() => createMut.mutate()} disabled={!title.trim()}>
              Create Case
            </button>
            <button className="btn-secondary text-xs" onClick={() => setShowCreate(false)}>
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
        <div className="panel-card space-y-3 p-4 xl:col-span-2">
          <input
            className="input-dark text-xs"
            placeholder="Search reference, title, category..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="space-y-2">
            {(data?.cases || []).map((c: any) => (
              <button
                key={c.id}
                onClick={() => setSelectedId(c.id)}
                className={`w-full rounded-md border p-3 text-left transition ${
                  selectedId === c.id
                    ? 'border-cyan-500/60 bg-cyan-500/10'
                    : 'border-borderline bg-obsidian/50 hover:border-slate-600'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-cyan-400">{c.case_reference}</span>
                  <StatusBadge status={c.status} />
                </div>
                <div className="mt-1 text-sm font-medium text-white">{c.title}</div>
                <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                  <span>{c.wallet_count} wallets</span>
                  <span>• {c.tx_count} txs</span>
                  <span>• {c.evidence_count} evidence</span>
                  <ProvenanceBadge value={c.data_provenance} />
                </div>
              </button>
            ))}
            {(data?.cases || []).length === 0 && (
              <div className="py-6 text-center text-xs text-slate-500">No cases match your search.</div>
            )}
          </div>
        </div>

        <div className="panel-card p-4 xl:col-span-3">
          {!selectedId && <div className="py-16 text-center text-sm text-slate-500">Select a case to inspect wallets, evidence, attributions, and reports.</div>}
          {detailErr && <NoticeBox tone="red">{formatError(detailErr)}</NoticeBox>}
          {detail && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-borderline pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-cyan-400">{detail.case.case_reference}</span>
                    <StatusBadge status={detail.case.status} />
                    <ProvenanceBadge value={detail.case.data_provenance} />
                  </div>
                  <h2 className="mt-1 text-lg font-semibold text-white">{detail.case.title}</h2>
                  <p className="mt-1 text-xs text-slate-400">{detail.case.description}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    className="input-dark w-40 py-1.5 text-xs"
                    value={detail.case.status}
                    onChange={(e) => statusMut.mutate(e.target.value)}
                    disabled={statusMut.isPending}
                  >
                    <option value="NEW">New</option>
                    <option value="UNDER_INVESTIGATION">Active</option>
                    <option value="PENDING_REVIEW">In Review</option>
                    <option value="COMPLETED">Completed</option>
                    <option value="ARCHIVED">Archived</option>
                  </select>
                  <button className="btn-primary text-xs" onClick={() => genReport(detail.case.id)}>
                    <FileDown className="h-3.5 w-3.5" /> Generate Signed PDF
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs md:grid-cols-4">
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">Category</div>
                  <div className="mt-0.5 text-slate-200">{detail.case.fraud_category || 'N/A'}</div>
                </div>
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">Est. Loss</div>
                  <div className="mt-0.5 text-slate-200">{detail.case.estimated_loss_display || 'N/A'}</div>
                </div>
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">Assigned Officer</div>
                  <div className="mt-0.5 text-slate-200">{detail.case.assigned_to_name}</div>
                </div>
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">Cross-Case Links</div>
                  <div className="mt-0.5 text-cyan-300">{detail.cross_complaint_count}</div>
                </div>
              </div>

              <div>
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Linked Wallets ({detail.wallets.length})</div>
                <div className="space-y-1.5">
                  {detail.wallets.map((w: any) => (
                    <div key={w.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-borderline/60 bg-obsidian/40 px-3 py-2 text-xs">
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] uppercase text-cyan-300">{w.network}</span>
                        <TruncAddr addr={w.address} />
                        <span className="text-slate-500">({w.role_hint})</span>
                      </div>
                      <span className="font-mono text-[11px] text-slate-300">
                        In: {w.total_incoming} / Out: {w.total_outgoing}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">VASP Attributions ({detail.attributions.length})</div>
                <div className="space-y-1.5">
                  {detail.attributions.map((a: any) => (
                    <div key={a.id} className="rounded border border-borderline/60 bg-obsidian/40 p-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <StatusBadge status={a.attribution_status} />
                        <span className="text-[11px] text-slate-400">{a.hop_distance} hop(s)</span>
                      </div>
                      <p className="mt-1 text-slate-300">{a.explanation}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Investigator Notes</div>
                <div className="mb-2 flex gap-2">
                  <input
                    className="input-dark text-xs"
                    placeholder="Add verified observation or review note..."
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                  />
                  <button className="btn-secondary shrink-0 text-xs" onClick={() => noteMut.mutate()} disabled={!noteText.trim()}>
                    <MessageSquarePlus className="h-3.5 w-3.5" /> Add
                  </button>
                </div>
                <div className="space-y-1.5">
                  {detail.notes.map((n: any) => (
                    <div key={n.id} className="rounded border border-borderline/60 bg-obsidian/40 p-2.5 text-xs">
                      <div className="flex justify-between text-[11px] text-slate-500">
                        <span>{n.author_name}</span>
                        <span>{new Date(n.created_at).toLocaleString()}</span>
                      </div>
                      <p className="mt-1 text-slate-200">{n.content}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
