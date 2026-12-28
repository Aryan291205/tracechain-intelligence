import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileDown, ShieldCheck } from 'lucide-react';
import { api, downloadBlob, formatError } from '../api';
import { NoticeBox, PageHeader, ProvenanceBadge, StatusBadge } from '../components/Badges';

export function EvidencePage() {
  const qc = useQueryClient();
  const [verifyResult, setVerifyResult] = useState<any>(null);
  const [err, setErr] = useState('');

  const { data } = useQuery({
    queryKey: ['evidence-list'],
    queryFn: async () => (await api.get('/evidence')).data,
  });

  const verifyMut = useMutation({
    mutationFn: async (id: number) => (await api.post(`/evidence/${id}/verify`)).data,
    onSuccess: (d) => {
      setVerifyResult(d);
      setErr('');
      qc.invalidateQueries({ queryKey: ['evidence-list'] });
    },
    onError: (e) => setErr(formatError(e)),
  });

  return (
    <div className="space-y-4">
      <div className="relative overflow-hidden rounded-2xl border border-emerald-400/20 bg-[#0A1428] shadow-card">
        <img
          src="/images/intel-tracing.jpg"
          alt="Evidence vault security visual"
          className="absolute inset-0 h-full w-full object-cover opacity-45"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-[#070E1D]/95 via-[#09152B]/80 to-[#09152B]/30" />
        <div className="relative z-10 p-5 md:p-6">
          <div className="mb-1 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            Evidence &amp; Reports
          </div>
          <h1 className="font-display text-2xl font-bold tracking-tight heading-gradient">Evidence Vault</h1>
          <p className="mt-1 text-sm text-slate-300">
            Securely stored case records with tamper detection and integrity verification.
          </p>
        </div>
      </div>
      {err && <NoticeBox tone="red">{err}</NoticeBox>}
      {verifyResult && (
        <NoticeBox tone={verifyResult.status === 'INTEGRITY VERIFIED' ? 'green' : 'red'}>
          <strong>{verifyResult.evidence_ref}: {verifyResult.status}</strong> • File: {verifyResult.file_integrity} • Signature: {verifyResult.signature_status} • Audit Chain: {verifyResult.audit_chain_status}
          <div className="mt-1 font-mono text-[10px]">SHA-256: {verifyResult.recomputed_sha256}</div>
        </NoticeBox>
      )}

      {data && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div className="panel-card p-3.5 text-xs">
            <div className="text-slate-400">Evidence Batch Merkle Root (SHA-256)</div>
            <div className="mt-1 break-all font-mono text-[11px] text-cyan-300">{data.merkle_root || 'No evidence vaulted'}</div>
          </div>
          <div className="panel-card p-3.5 text-xs">
            <div className="text-slate-400">Ed25519 Signing Key Fingerprint</div>
            <div className="mt-1 font-mono text-sm font-bold text-emerald-400">{data.signing_key_fingerprint}</div>
          </div>
        </div>
      )}

      <div className="panel-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-slate-400">
            <tr>
              <th className="px-3 py-2.5">Ref / Title</th>
              <th className="px-3 py-2.5">Case</th>
              <th className="px-3 py-2.5">SHA-256 Digest</th>
              <th className="px-3 py-2.5">Status</th>
              <th className="px-3 py-2.5">Provenance</th>
              <th className="px-3 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderline/60">
            {(data?.evidence || []).map((e: any) => (
              <tr key={e.id}>
                <td className="px-3 py-2.5">
                  <div className="font-mono text-cyan-400">{e.evidence_ref}</div>
                  <div className="text-slate-200">{e.title}</div>
                </td>
                <td className="px-3 py-2.5 font-mono text-slate-300">{e.case_ref}</td>
                <td className="px-3 py-2.5 font-mono text-[11px] text-slate-400">{e.sha256_hash.slice(0, 18)}...</td>
                <td className="px-3 py-2.5"><StatusBadge status={e.verification_status} /></td>
                <td className="px-3 py-2.5"><ProvenanceBadge value={e.data_provenance} /></td>
                <td className="px-3 py-2.5 text-right">
                  <div className="inline-flex gap-1.5">
                    <button className="btn-secondary py-1 text-[11px]" onClick={() => verifyMut.mutate(e.id)}>
                      <ShieldCheck className="h-3 w-3 text-emerald-400" /> Verify
                    </button>
                    <button className="btn-secondary py-1 text-[11px]" onClick={() => downloadBlob(`/evidence/${e.id}/download`, e.original_filename || e.evidence_ref)}>
                      <Download className="h-3 w-3" />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {(data?.evidence || []).length === 0 && (
              <tr><td colSpan={6} className="px-3 py-8 text-center text-slate-500">No evidence files vaulted yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ReportsPage() {
  const qc = useQueryClient();
  const [caseId, setCaseId] = useState<string>('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const { data: cases } = useQuery({ queryKey: ['cases-rpt'], queryFn: async () => (await api.get('/cases')).data });
  const { data: reports } = useQuery({ queryKey: ['reports-list'], queryFn: async () => (await api.get('/reports')).data });

  const genMut = useMutation({
    mutationFn: async () => (await api.post('/reports/generate', { case_id: Number(caseId) })).data,
    onSuccess: (r) => {
      setMsg(`Generated & cryptographically signed ${r.report_ref} (Vault ref: ${r.evidence_ref}).`);
      setErr('');
      qc.invalidateQueries({ queryKey: ['reports-list'] });
      qc.invalidateQueries({ queryKey: ['evidence-list'] });
    },
    onError: (e) => setErr(formatError(e)),
  });

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Evidence & Reports"
        title="Reports"
        subtitle="Generate and download formal investigation reports from case records."
      />
      {msg && <NoticeBox tone="green">{msg}</NoticeBox>}
      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      <div className="panel-card flex flex-wrap items-center gap-3 p-4">
        <select className="input-dark max-w-md text-xs" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
          <option value="">Select investigation case...</option>
          {(cases?.cases || []).map((c: any) => (
            <option key={c.id} value={c.id}>{c.case_reference} — {c.title}</option>
          ))}
        </select>
        <button className="btn-primary text-xs" onClick={() => genMut.mutate()} disabled={!caseId || genMut.isPending}>
          <FileDown className="h-3.5 w-3.5" /> {genMut.isPending ? 'Generating PDF...' : 'Generate Signed PDF Report'}
        </button>
      </div>

      <div className="panel-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-slate-400">
            <tr>
              <th className="px-3 py-2.5">Report Ref</th>
              <th className="px-3 py-2.5">Case</th>
              <th className="px-3 py-2.5">SHA-256</th>
              <th className="px-3 py-2.5">Generated By</th>
              <th className="px-3 py-2.5">Status</th>
              <th className="px-3 py-2.5 text-right">PDF</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderline/60">
            {(reports?.reports || []).map((r: any) => (
              <tr key={r.id}>
                <td className="px-3 py-2.5 font-mono text-cyan-400">{r.report_ref}</td>
                <td className="px-3 py-2.5 font-mono text-slate-300">{r.case_ref}</td>
                <td className="px-3 py-2.5 font-mono text-[11px] text-slate-400">{r.sha256_hash.slice(0, 18)}...</td>
                <td className="px-3 py-2.5 text-slate-300">{r.generated_by_name}</td>
                <td className="px-3 py-2.5"><StatusBadge status={r.status} /></td>
                <td className="px-3 py-2.5 text-right">
                  <button className="btn-secondary py-1 text-[11px]" onClick={() => downloadBlob(`/reports/${r.id}/download`, `${r.report_ref}.pdf`)}>
                    <Download className="h-3 w-3" /> Download
                  </button>
                </td>
              </tr>
            ))}
            {reports?.reports?.length === 0 && (
              <tr><td colSpan={6} className="px-3 py-8 text-center text-slate-500">No reports generated yet. Select a case above.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
