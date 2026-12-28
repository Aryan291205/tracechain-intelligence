import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FileUp, Sparkles, XCircle } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader, StatusBadge, TruncAddr } from '../components/Badges';

const SAMPLE_TEXT = `NCRP Ref: NCRP-2026-441920
Date: 2026-12-26
I was added to a Telegram VIP trading group promising 3% daily returns. I transferred ₹2,50,000 converted to 2,980 USDT on the TRON (TRC-20) network to wallet TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t. Another suspect wallet mentioned was 0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed and one invalid typo wallet TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6s. Tx ref: 0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef`;

export function ComplaintsPage() {
  const qc = useQueryClient();
  const [text, setText] = useState(SAMPLE_TEXT);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<any>(null);
  const [confirmedCaseId, setConfirmedCaseId] = useState<number | null>(null);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const extractTextMut = useMutation({
    mutationFn: async () => (await api.post('/complaints/extract-text', { text })).data,
    onSuccess: (d) => {
      setResult(d);
      setConfirmedCaseId(null);
      setErr('');
      setMsg('Extracted & validated wallet candidates. Review networks before confirming.');
    },
    onError: (e) => { setMsg(''); setErr(formatError(e)); },
  });

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error('Select a file first.');
      const fd = new FormData();
      fd.append('file', file);
      return (await api.post('/complaints/upload', fd)).data;
    },
    onSuccess: (d) => {
      setResult(d);
      setConfirmedCaseId(null);
      setErr('');
      setMsg(`Uploaded & vaulted ${d.original_filename} (SHA-256: ${d.sha256_hash.slice(0, 16)}...)`);
    },
    onError: (e) => { setMsg(''); setErr(formatError(e)); },
  });

  const updateWalletNetwork = (idx: number, net: string) => {
    setResult((prev: any) => {
      if (!prev) return prev;
      const wallets = [...(prev.extracted_data.wallets || [])];
      wallets[idx] = { ...wallets[idx], network: net };
      return { ...prev, extracted_data: { ...prev.extracted_data, wallets } };
    });
  };

  const confirmMut = useMutation({
    mutationFn: async () => {
      const validWallets = (result.extracted_data.wallets || []).filter((w: any) => w.valid);
      return (
        await api.post(`/complaints/${result.complaint_id}/confirm-extraction`, {
          create_new_case: true,
          case_title: `${result.extracted_data.fraud_category} — Complaint #${result.complaint_id}`,
          fraud_category: result.extracted_data.fraud_category,
          estimated_loss_display: result.extracted_data.amounts_mentioned?.[0] || undefined,
          confirmed_wallets: validWallets.map((w: any) => ({
            address: w.address,
            network: w.network,
            role_hint: 'suspect',
          })),
        })
      ).data;
    },
    onSuccess: (d) => {
      setErr('');
      setConfirmedCaseId(d.case_id);
      setMsg(`Created Investigation Case #${d.case_id} with ${d.attached_wallets.length} verified wallet(s).`);
      qc.invalidateQueries({ queryKey: ['cases'] });
    },
    onError: (e) => { setMsg(''); setErr(formatError(e)); },
  });

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Investigations"
        title="Complaint Intake"
        subtitle="Upload a complaint document or paste text to automatically identify wallet addresses and references."
      />

      {msg && (
        <NoticeBox tone="green">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>{msg}</span>
            {confirmedCaseId && (
              <div className="flex gap-2">
                <Link to="/investigations?tab=cases" className="rounded bg-emerald-500/20 px-2.5 py-1 text-[11px] font-semibold text-emerald-100 hover:bg-emerald-500/30">
                  Open Cases
                </Link>
                <Link to="/tracing?tab=wallets" className="rounded bg-cyan-500/20 px-2.5 py-1 text-[11px] font-semibold text-cyan-100 hover:bg-cyan-500/30">
                  Trace Wallet
                </Link>
              </div>
            )}
          </div>
        </NoticeBox>
      )}
      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="panel-card space-y-4 p-4">
          <div>
            <div className="mb-1 text-sm font-semibold text-white">Paste Complaint Transcript</div>
            <textarea
              className="input-dark h-48 font-mono text-xs"
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <button
              className="btn-primary mt-2 text-xs"
              onClick={() => extractTextMut.mutate()}
              disabled={extractTextMut.isPending}
            >
              <Sparkles className="h-3.5 w-3.5" />
              {extractTextMut.isPending ? 'Extracting...' : 'Extract & Validate Entities'}
            </button>
          </div>

          <div className="border-t border-borderline pt-4">
            <div className="mb-1 text-sm font-semibold text-white">Or Upload Document</div>
            <p className="mb-2 text-[11px] text-slate-400">
              Supports PDF, DOCX, TXT, or images up to 15 MB.
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="file"
                accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="text-xs text-slate-300 file:mr-3 file:rounded file:border-0 file:bg-surface file:px-3 file:py-1.5 file:text-xs file:text-cyan-300"
              />
              <button
                className="btn-secondary text-xs"
                onClick={() => uploadMut.mutate()}
                disabled={!file || uploadMut.isPending}
              >
                <FileUp className="h-3.5 w-3.5" /> Upload & Extract
              </button>
            </div>
          </div>
        </div>

        <div className="panel-card p-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm font-semibold text-white">Structured Extraction Review</span>
            {result && <StatusBadge status={result.processing_status} />}
          </div>
          {!result ? (
            <div className="py-16 text-center text-sm text-slate-500">
              Run extraction to inspect validated wallet addresses, transaction hashes, amounts, and source spans.
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              {result.extracted_data.extraction_notice && (
                <NoticeBox tone="amber">{result.extracted_data.extraction_notice}</NoticeBox>
              )}
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">Fraud Category</div>
                  <div className="mt-0.5 font-medium text-white">{result.extracted_data.fraud_category}</div>
                </div>
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">SHA-256 Digest</div>
                  <div className="mt-0.5 font-mono text-[11px] text-cyan-300">{result.sha256_hash.slice(0, 20)}...</div>
                </div>
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">Networks / Assets</div>
                  <div className="mt-0.5 text-slate-200">
                    {(result.extracted_data.networks_detected || []).join(', ').toUpperCase() || 'None'} •{' '}
                    {(result.extracted_data.assets_mentioned || []).join(', ') || 'None'}
                  </div>
                </div>
                <div className="rounded bg-obsidian/70 p-2.5">
                  <div className="text-slate-500">Amounts Detected</div>
                  <div className="mt-0.5 text-slate-200">{(result.extracted_data.amounts_mentioned || []).join(', ') || 'None'}</div>
                </div>
              </div>

              <div>
                <div className="mb-1.5 font-semibold text-slate-300">
                  Candidate Wallet Addresses ({result.extracted_data.wallets.length})
                </div>
                <div className="space-y-1.5">
                  {result.extracted_data.wallets.map((w: any, i: number) => (
                    <div key={i} className="rounded border border-borderline bg-obsidian/50 p-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          {w.valid ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 text-rose-400" />
                          )}
                          {w.valid ? (
                            <select
                              className="rounded border border-borderline bg-obsidian px-1.5 py-0.5 font-mono text-[10px] uppercase text-cyan-300"
                              value={w.network}
                              onChange={(e) => updateWalletNetwork(i, e.target.value)}
                            >
                              <option value="ethereum">ETH</option>
                              <option value="sepolia">SEPOLIA</option>
                              <option value="polygon">POLYGON</option>
                              <option value="bsc">BSC</option>
                              <option value="tron">TRON</option>
                              <option value="bitcoin">BTC</option>
                            </select>
                          ) : (
                            <span className="font-mono text-[10px] uppercase text-rose-300">{w.network}</span>
                          )}
                          <TruncAddr addr={w.address} />
                        </div>
                        <span className={w.valid ? 'text-emerald-400' : 'text-rose-400'}>
                          {w.valid ? 'CHECKSUM VALID' : 'INVALID CHECKSUM'}
                        </span>
                      </div>
                      <div className="mt-1 text-[11px] text-slate-400">{w.validation_reason}</div>
                      {w.source_passage && (
                        <div className="mt-1 rounded bg-slate-900/70 px-2 py-1 font-mono text-[10px] text-slate-400">
                          p.{w.page}: {w.source_passage}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <button className="btn-primary w-full py-2 text-xs" onClick={() => confirmMut.mutate()} disabled={confirmMut.isPending}>
                Confirm Valid Wallets &amp; Create Investigation Case
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
