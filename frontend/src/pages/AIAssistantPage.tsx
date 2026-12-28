import React, { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Bot, Send } from 'lucide-react';
import { api, formatError } from '../api';
import { NoticeBox, PageHeader } from '../components/Badges';

const QUICK_PROMPTS = [
  'Summarize the fund movement and VASP attribution for this case.',
  'What are the procedural requirements before preparing a request to a VASP?',
  'What is the official scope of SAHYOG versus NCRP?',
  'Are there any cross-complaint links or ML anomaly indicators?',
];

export function AIAssistantPage() {
  const [question, setQuestion] = useState('');
  const [caseId, setCaseId] = useState<string>('');
  const [mode, setMode] = useState<string>('qa');
  const [showPromptIdx, setShowPromptIdx] = useState<number | null>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [err, setErr] = useState('');

  const { data: modesData } = useQuery({
    queryKey: ['ai-modes'],
    queryFn: async () => (await api.get('/ai/modes')).data,
  });

  const { data: casesData } = useQuery({
    queryKey: ['cases-ai'],
    queryFn: async () => (await api.get('/cases')).data,
  });

  const { data: docsData } = useQuery({
    queryKey: ['ai-docs'],
    queryFn: async () => (await api.get('/ai/documents')).data,
  });

  const askMut = useMutation({
    mutationFn: async (q: string) =>
      (await api.post('/ai/assistant', { question: q, case_id: caseId ? Number(caseId) : undefined, mode, include_prompt_preview: true })).data,
    onSuccess: (res) => {
      setHistory((prev) => [res, ...prev]);
      setQuestion('');
      setErr('');
    },
    onError: (e) => setErr(formatError(e)),
  });

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Investigation Assistant & ABAC-Scoped RAG"
        subtitle="Answers strictly cite authorized database records and policy documents. Prompt-injection defenses active."
      />
      {err && <NoticeBox tone="red">{err}</NoticeBox>}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-4">
        <div className="space-y-3 xl:col-span-3">
          <div className="panel-card space-y-3 p-4">
            <div className="flex flex-wrap gap-2">
              <select className="input-dark w-72 text-xs" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
                <option value="">Global Policy Scope Only (No Case Selected)</option>
                {(casesData?.cases || []).map((c: any) => (
                  <option key={c.id} value={c.id}>
                    {c.case_reference} — {c.title.slice(0, 40)}
                  </option>
                ))}
              </select>
              <select className="input-dark w-60 text-xs" value={mode} onChange={(e) => setMode(e.target.value)}>
                {(modesData?.modes || [
                  { id: 'qa', label: 'Interactive Q&A' },
                  { id: 'investigation_summary', label: 'Executive Case Briefing' },
                  { id: 'alternative_hypotheses', label: "Devil's Advocate / Hypotheses" },
                  { id: 'vasp_disclosure_draft', label: 'VASP Lawful Disclosure Draft' },
                  { id: 'sahyog_notice_draft', label: 'SAHYOG Sec. 79(3)(b) Draft' },
                  { id: 'next_steps_plan', label: 'Actionable Forensic Plan' },
                ]).map((m: any) => (
                  <option key={m.id} value={m.id}>
                    Mode: {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex gap-2">
              <input
                className="input-dark text-sm"
                placeholder="Ask about wallets, VASP evidence, cross-complaint links, or SOP procedures..."
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && question.trim()) askMut.mutate(question);
                }}
              />
              <button
                className="btn-primary shrink-0 text-xs"
                onClick={() => askMut.mutate(question)}
                disabled={!question.trim() || askMut.isPending}
              >
                <Send className="h-3.5 w-3.5" /> {askMut.isPending ? 'Querying...' : 'Ask'}
              </button>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {QUICK_PROMPTS.map((qp) => (
                <button
                  key={qp}
                  onClick={() => askMut.mutate(qp)}
                  className="rounded-full border border-borderline bg-obsidian px-2.5 py-1 text-[11px] text-slate-300 hover:border-cyan-500/50 hover:text-cyan-300"
                >
                  {qp}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            {history.length === 0 && (
              <div className="panel-card flex flex-col items-center gap-2 py-12 text-center text-sm text-slate-500">
                <Bot className="h-8 w-8 opacity-40" />
                <span>Select a case (optional) and submit an investigation query. Every claim cites verified sources.</span>
              </div>
            )}
            {history.map((item, idx) => (
              <div key={idx} className="panel-card space-y-3 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderline pb-2">
                  <span className="font-semibold text-white">Q: {item.question}</span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {item.mode_label && <span className="rounded bg-cyan-500/15 px-2 py-0.5 text-[10px] text-cyan-300">{item.mode_label}</span>}
                    {item.playbook_matched && <span className="rounded bg-violet-500/15 px-2 py-0.5 text-[10px] text-violet-300">{item.playbook_matched}</span>}
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-emerald-300">{item.engine}</span>
                    {item.system_prompt_preview && (
                      <button
                        type="button"
                        onClick={() => setShowPromptIdx(showPromptIdx === idx ? null : idx)}
                        className="rounded border border-borderline px-2 py-0.5 text-[10px] text-slate-300 hover:border-cyan-500/50"
                      >
                        {showPromptIdx === idx ? 'Hide Prompt' : 'Inspect Prompt'}
                      </button>
                    )}
                  </div>
                </div>
                {item.provider_note && <div className="text-[11px] text-amber-300/90">{item.provider_note}</div>}
                {item.privacy_shield?.enabled && (
                  <div className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-[11px] text-emerald-200">
                    <strong>Privacy Shield Active ({item.privacy_shield.scheme}):</strong>{' '}
                    Shielded <strong>{item.privacy_shield.total_entities_shielded}</strong> sensitive identifier(s) before cloud LLM call (
                    {Object.entries(item.privacy_shield.counts_by_type || {}).map(([k, v]) => `${k}: ${v}`).join(', ') || 'none detected'}
                    ) and re-hydrated locally.
                  </div>
                )}
                {showPromptIdx === idx && item.system_prompt_preview && (
                  <pre className="max-h-52 overflow-auto rounded border border-cyan-500/30 bg-obsidian p-2.5 font-mono text-[10px] text-cyan-200">
                    {item.system_prompt_preview}
                  </pre>
                )}
                <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-slate-200">{item.answer}</pre>
                {item.citations?.length > 0 && (
                  <div className="border-t border-borderline pt-2">
                    <div className="mb-1.5 font-semibold text-cyan-400">Retrieved Document Citations ({item.citations.length})</div>
                    <div className="space-y-1.5">
                      {item.citations.map((c: any) => (
                        <div key={c.chunk_id} className="rounded bg-obsidian/70 p-2 text-[11px]">
                          <div className="flex justify-between text-slate-300">
                            <strong>{c.document_title} ({c.page_reference}, {c.section})</strong>
                            <span className="font-mono text-cyan-400">score {c.relevance_score}</span>
                          </div>
                          <p className="mt-0.5 text-slate-400">{c.passage}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="panel-card h-fit space-y-2 p-4 text-xs">
          <div className="font-semibold text-white">Indexed RAG Knowledge Base</div>
          <p className="text-[11px] text-slate-400">
            Vector retrieval enforces ABAC case permissions before similarity scoring.
          </p>
          <div className="space-y-1.5 pt-1">
            {(docsData?.documents || []).map((d: any) => (
              <div key={d.document_id} className="rounded border border-borderline/70 bg-obsidian/60 p-2">
                <div className="font-medium text-slate-200">{d.title}</div>
                <div className="mt-0.5 text-[10px] text-slate-500">
                  Scope: <span className="text-cyan-400">{d.access_scope}</span> • {d.chunks} chunk(s)
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
