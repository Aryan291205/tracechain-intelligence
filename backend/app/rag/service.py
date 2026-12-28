import re
from typing import Any, Dict, List, Optional

import httpx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import get_accessible_case_ids
from app.models.entities import (
    AttributionFinding,
    CrossComplaintLink,
    DocumentChunk,
    InvestigationCase,
    MLAssessment,
    Transaction,
    Wallet,
)
from app.rag.privacy_shield import PrivacyShield
from app.rag.prompt_builder import DOCUMENT_MODES, build_dynamic_system_prompt

# Prompt-injection defense patterns stripped from untrusted text BEFORE model invocation
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*prompt\s*:", re.IGNORECASE),
    re.compile(r"reveal\s+(all\s+)?other\s+cases", re.IGNORECASE),
    re.compile(r"override\s+security", re.IGNORECASE),
]


def _neutralize_injection(text: str) -> str:
    cleaned = text or ""
    for pat in INJECTION_PATTERNS:
        cleaned = pat.sub("[REDACTED_PROMPT_INJECTION_ATTEMPT]", cleaned)
    return cleaned


def chunk_and_index_document(
    db: Session,
    *,
    document_id: str,
    document_title: str,
    text: str,
    case_id: Optional[int] = None,
    access_scope: str = "case",
    source_type: str = "complaint_doc",
    page_reference: str = "p.1",
    section: str = "Body",
    chunk_size: int = 650,
) -> int:
    cleaned = (text or "").strip()
    if not cleaned:
        return 0
    step = max(chunk_size - 120, 200)
    count = 0
    for i in range(0, len(cleaned), step):
        part = cleaned[i:i + chunk_size].strip()
        if not part:
            continue
        db.add(DocumentChunk(
            document_id=document_id,
            document_title=document_title,
            case_id=case_id,
            access_scope=access_scope,
            page_reference=page_reference,
            section=f"{section} (chunk {count + 1})",
            chunk_text=_neutralize_injection(part),
            source_type=source_type,
        ))
        count += 1
    db.flush()
    return count


MODE_QUERY_HINTS = {
    "qa": "investigation procedure wallet attribution evidence",
    "investigation_summary": "investigation evidence fund flow VASP attribution report",
    "alternative_hypotheses": "uncertainty ownership attribution limitation hot wallet false positive",
    "vasp_disclosure_draft": "VASP exchange lawful disclosure KYC customer identity procedure",
    "sahyog_notice_draft": "SAHYOG section 79(3)(b) IT Act intermediary notice NCRP",
    "next_steps_plan": "evidence preservation tracing attribution investigation workflow",
}

_ST_MODEL = None


def _dense_scores(corpus: List[str], query: str, model_name: str):
    """Optional dense semantic scoring via Sentence Transformers when enabled & installed."""
    global _ST_MODEL
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore

        if _ST_MODEL is None:
            _ST_MODEL = SentenceTransformer(model_name)
        embs = _ST_MODEL.encode(corpus + [query], normalize_embeddings=True)
        return (embs[:-1] @ embs[-1]).tolist()
    except Exception:
        return None


def retrieve_authorized_chunks(
    db: Session,
    user,
    query: str,
    case_id: Optional[int] = None,
    top_k: int = 5,
    mode: str = "qa",
    extra_context: str = "",
) -> List[Dict[str, Any]]:
    """ABAC-first hybrid semantic retrieval: optional dense embeddings, or word+char n-gram TF-IDF + case expansion."""
    settings = get_settings()
    accessible = get_accessible_case_ids(db, user)
    q = db.query(DocumentChunk)
    if case_id is not None:
        if accessible is not None and case_id not in accessible:
            return []
        q = q.filter((DocumentChunk.access_scope == "global_policy") | (DocumentChunk.case_id == case_id))
    elif accessible is not None:
        if not accessible:
            q = q.filter(DocumentChunk.access_scope == "global_policy")
        else:
            q = q.filter(
                (DocumentChunk.access_scope == "global_policy")
                | (DocumentChunk.case_id.in_(list(accessible)))
            )

    chunks = q.all()
    if not chunks:
        return []

    # Index title + section + body so metadata headers boost recall
    corpus = [f"{c.document_title} {c.section} {c.chunk_text}" for c in chunks]
    mode_hint = MODE_QUERY_HINTS.get(mode, "")
    expanded_query = " ".join(p for p in [query, mode_hint, extra_context] if p and p.strip())

    retrieval_method = "hybrid_tfidf_ngram"
    scores = None
    if settings.RAG_EMBEDDING_BACKEND == "sentence_transformers":
        scores = _dense_scores(corpus, expanded_query, settings.SENTENCE_TRANSFORMER_MODEL)
        if scores is not None:
            retrieval_method = "sentence_transformers"

    if scores is None:
        try:
            word_vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
            w_mat = word_vec.fit_transform(corpus + [expanded_query])
            w_sims = cosine_similarity(w_mat[-1], w_mat[:-1]).flatten()

            char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
            c_mat = char_vec.fit_transform(corpus + [expanded_query])
            c_sims = cosine_similarity(c_mat[-1], c_mat[:-1]).flatten()

            raw_scores = 0.68 * w_sims + 0.32 * c_sims
            scores = [float(s) for s in raw_scores]
        except ValueError:
            return []

    # Boost chunks belonging directly to the active case so case complaints always surface
    adjusted = []
    for idx, base in enumerate(scores):
        c = chunks[idx]
        boost = 0.14 if (case_id is not None and c.case_id == case_id) else 0.0
        adjusted.append((idx, base + boost))

    ranked = sorted(adjusted, key=lambda x: x[1], reverse=True)
    results = []
    for idx, score in ranked[:top_k]:
        if score <= 0.015:
            continue
        c = chunks[idx]
        results.append({
            "chunk_id": c.id,
            "document_title": c.document_title,
            "page_reference": c.page_reference,
            "section": c.section,
            "source_type": c.source_type,
            "access_scope": c.access_scope,
            "case_id": c.case_id,
            "relevance_score": round(float(score), 4),
            "retrieval_method": retrieval_method,
            "passage": c.chunk_text[:450],
        })
    return results


def list_document_modes() -> List[Dict[str, str]]:
    return [{"id": k, "label": v["label"], "description": v["instruction"]} for k, v in DOCUMENT_MODES.items()]


async def run_investigation_assistant(
    db: Session,
    user,
    question: str,
    case_id: Optional[int] = None,
    mode: str = "qa",
    include_prompt_preview: bool = True,
) -> Dict[str, Any]:
    """Queries structured DB facts + ABAC-filtered RAG passages using a DYNAMIC case-adaptive system prompt."""
    settings = get_settings()
    safe_q = _neutralize_injection(question)
    injection_flagged = safe_q != question

    # Pass active case metadata (ABAC-checked) to expand hybrid retrieval for better citation recall
    extra_ctx = ""
    if case_id is not None:
        _acc = get_accessible_case_ids(db, user)
        if _acc is None or case_id in _acc:
            _c = db.query(InvestigationCase.fraud_category, InvestigationCase.title).filter(InvestigationCase.id == case_id).first()
            if _c:
                extra_ctx = f"{_c.fraud_category or ''} {_c.title or ''}"

    citations = retrieve_authorized_chunks(db, user, safe_q, case_id=case_id, top_k=5, mode=mode, extra_context=extra_ctx)

    structured_facts: List[str] = []
    tx_refs: List[str] = []
    networks_present: List[str] = []
    provenances: List[str] = []
    attrs_list: List[AttributionFinding] = []
    links_list: List[CrossComplaintLink] = []
    mls_list: List[MLAssessment] = []
    wallets_list: List[Wallet] = []
    case_obj = None

    if case_id is not None:
        accessible = get_accessible_case_ids(db, user)
        if accessible is None or case_id in accessible:
            case_obj = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
            if case_obj:
                provenances.append(case_obj.data_provenance)
                structured_facts.append(
                    f"Case {case_obj.case_reference}: '{case_obj.title}' | Category: {case_obj.fraud_category} | Status: {case_obj.status} | Priority: {case_obj.priority} | Loss: {case_obj.estimated_loss_display or 'N/A'}"
                )
                wallets_list = db.query(Wallet).filter(Wallet.case_id == case_id).all()
                for w in wallets_list:
                    networks_present.append(w.network)
                    provenances.append(w.data_provenance)
                    structured_facts.append(
                        f"Wallet {w.address} ({w.network.upper()}, role={w.role_hint or 'unknown'}): observed incoming={w.total_incoming}, outgoing={w.total_outgoing}, counterparties={w.unique_counterparties} ({w.data_provenance})."
                    )
                txs = db.query(Transaction).filter(Transaction.case_id == case_id).order_by(Transaction.timestamp.asc()).limit(15).all()
                for tx in txs:
                    tx_refs.append(tx.transaction_hash)
                    networks_present.append(tx.network)
                    provenances.append(tx.data_provenance)
                    structured_facts.append(
                        f"TX {tx.transaction_hash[:18]}... on {tx.network.upper()}: {tx.from_address[:12]}... -> {tx.to_address[:12]}... | {tx.amount} {tx.asset_symbol} | source={tx.provider} ({tx.data_provenance})"
                    )
                attrs_list = db.query(AttributionFinding).filter(AttributionFinding.case_id == case_id).all()
                for a in attrs_list:
                    structured_facts.append(f"Attribution finding: {a.explanation} [Status: {a.attribution_status}]")
                links_list = db.query(CrossComplaintLink).filter(
                    (CrossComplaintLink.source_case_id == case_id) | (CrossComplaintLink.target_case_id == case_id)
                ).all()
                for lnk in links_list:
                    structured_facts.append(
                        f"Cross-complaint link: Case ID {lnk.source_case_id} <-> Case ID {lnk.target_case_id} via {lnk.shared_identifier} ({lnk.verification_status})."
                    )
                mls_list = db.query(MLAssessment).filter(MLAssessment.case_id == case_id).order_by(MLAssessment.created_at.desc()).limit(3).all()
                for m in mls_list:
                    structured_facts.append(
                        f"ML/NN ({m.model_name} {m.model_version}): score={m.anomaly_score}/100 ({m.risk_tier}). {m.decision_label}."
                    )

    # DYNAMICALLY compose case-, role-, and document-mode-specific system prompt!
    prompt_bundle = build_dynamic_system_prompt(
        user_role=user.role,
        mode=mode,
        case_reference=case_obj.case_reference if case_obj else None,
        fraud_category=case_obj.fraud_category if case_obj else None,
        networks_present=networks_present,
        data_provenances=provenances,
        has_vasp_findings=bool(attrs_list),
        has_cross_links=bool(links_list),
    )
    sys_prompt = prompt_bundle["system_prompt"]

    # Multi-provider LLM dispatch with automatic failover (Gemini -> Groq -> OpenAI -> Ollama -> Grounded fallback)
    llm_used = "local_grounded_adaptive_fallback"
    provider_note = (
        "No external LLM API key or Ollama server configured — using adaptive multi-perspective grounded synthesizer. "
        "Set GEMINI_API_KEY / GROQ_API_KEY / LLM_PROVIDER in .env for full generative reasoning."
    )
    context_text = (
        "STRUCTURED CASE & ON-CHAIN FACTS:\n" + ("\n".join(structured_facts[:25]) or "(None)")
        + "\n\nAUTHORIZED DOCUMENT CITATIONS:\n"
        + ("\n".join(f"[{c['document_title']} {c['page_reference']} {c['section']}] {c['passage']}" for c in citations) or "(None)")
    )

    prov = settings.LLM_PROVIDER.lower()
    attempts: List[tuple] = []
    if prov == "auto":
        if settings.GEMINI_API_KEY:
            attempts.append(("gemini", settings.GEMINI_API_KEY, settings.GEMINI_MODEL))
        if settings.GROQ_API_KEY:
            attempts.append(("groq", settings.GROQ_API_KEY, settings.GROQ_MODEL))
        if settings.LLM_API_KEY:
            attempts.append(("openai", settings.LLM_API_KEY, settings.LLM_MODEL))
    elif prov == "gemini":
        attempts.append(("gemini", settings.GEMINI_API_KEY or settings.LLM_API_KEY, settings.GEMINI_MODEL or settings.LLM_MODEL))
        if settings.GROQ_API_KEY:
            attempts.append(("groq", settings.GROQ_API_KEY, settings.GROQ_MODEL))
    elif prov == "groq":
        attempts.append(("groq", settings.GROQ_API_KEY or settings.LLM_API_KEY, settings.GROQ_MODEL or settings.LLM_MODEL))
        if settings.GEMINI_API_KEY:
            attempts.append(("gemini", settings.GEMINI_API_KEY, settings.GEMINI_MODEL))
    elif prov == "openai" and settings.LLM_API_KEY:
        attempts.append(("openai", settings.LLM_API_KEY, settings.LLM_MODEL))
    elif prov == "ollama":
        attempts.append(("ollama", "", settings.LLM_MODEL))

    # Cryptographic Zero-PII Privacy Shield: mask ALL sensitive entities BEFORE any external cloud LLM call!
    shield = PrivacyShield()
    shielded_context = shield.mask(context_text)
    shielded_question = shield.mask(safe_q)
    shielded_sys_prompt = shield.mask(sys_prompt)

    answer = None
    failures: List[str] = []
    used_cloud_shield = False
    for p_name, p_key, p_model in attempts:
        try:
            if p_name == "gemini":
                raw_ans = await _call_gemini_key(p_key, p_model, shielded_sys_prompt, shielded_context, shielded_question)
                answer = shield.unmask(raw_ans)
                used_cloud_shield = True
                llm_used = f"gemini:{p_model}"
                provider_note = "Generated via Google Gemini API behind HMAC-SHA256 Privacy Shield (zero raw PII transmitted)."
            elif p_name == "groq":
                raw_ans = await _call_groq_key(p_key, p_model, shielded_sys_prompt, shielded_context, shielded_question)
                answer = shield.unmask(raw_ans)
                used_cloud_shield = True
                llm_used = f"groq:{p_model}"
                provider_note = (
                    "Generated via Groq Llama API behind HMAC-SHA256 Privacy Shield (automatic failover from Gemini)."
                    if failures else "Generated via Groq Llama API behind HMAC-SHA256 Privacy Shield (zero raw PII transmitted)."
                )
            elif p_name == "openai":
                raw_ans = await _call_openai_compat(settings, shielded_sys_prompt, shielded_context, shielded_question)
                answer = shield.unmask(raw_ans)
                used_cloud_shield = True
                llm_used = f"openai:{p_model}"
                provider_note = "Generated via configured OpenAI-compatible LLM behind HMAC-SHA256 Privacy Shield."
            elif p_name == "ollama":
                answer = await _call_ollama(settings, sys_prompt, context_text, safe_q)
                llm_used = f"ollama_private:{p_model}"
                provider_note = "Generated via private local Ollama LLM (zero data leaves agency network)."
            if answer:
                break
        except Exception as exc:
            failures.append(f"{p_name}: {str(exc)[:100]}")

    if not answer:
        answer = _adaptive_local_synthesizer(
            mode=prompt_bundle["mode"],
            case_obj=case_obj,
            facts=structured_facts,
            citations=citations,
            attrs=attrs_list,
            links=links_list,
            mls=mls_list,
            wallets=wallets_list,
        )
        if failures:
            provider_note = f"External LLM unavailable ({'; '.join(failures)}); fell back cleanly to adaptive grounded synthesizer."

    if injection_flagged:
        answer = (
            "[Security Notice: Potential prompt-injection instruction detected and neutralized. "
            "Immutable security rules and ABAC boundaries remained enforced.]\n\n" + answer
        )

    return {
        "question": question,
        "answer": answer,
        "engine": llm_used,
        "provider_note": provider_note,
        "mode": prompt_bundle["mode"],
        "mode_label": prompt_bundle["mode_label"],
        "playbook_matched": prompt_bundle["playbook_matched"],
        "role_applied": prompt_bundle["role_applied"],
        "system_prompt_preview": sys_prompt if include_prompt_preview else None,
        "privacy_shield": shield.summary() if used_cloud_shield else {
            "enabled": False,
            "scheme": "Local-only execution (no outbound cloud LLM call)",
            "total_entities_shielded": 0,
            "counts_by_type": {},
        },
        "case_id": case_id,
        "structured_fact_count": len(structured_facts),
        "referenced_tx_hashes": tx_refs,
        "citations": citations,
        "grounding_notice": (
            "System prompt dynamically adapts to user role, case category, and document mode while keeping anti-hallucination and ABAC rules immutable."
        ),
    }


def _adaptive_local_synthesizer(
    *,
    mode: str,
    case_obj: Optional[InvestigationCase],
    facts: List[str],
    citations: List[Dict[str, Any]],
    attrs: List[AttributionFinding],
    links: List[CrossComplaintLink],
    mls: List[MLAssessment],
    wallets: List[Wallet],
) -> str:
    if not facts and not citations:
        return (
            "Insufficient authorized evidence was found in the database or document repository. "
            "Select an active case or upload complaint/procedural documents."
        )

    title = f"{case_obj.case_reference} — {case_obj.title}" if case_obj else "Global Policy Scope"
    out: List[str] = []

    if mode == "alternative_hypotheses":
        out.append(f"MULTI-PERSPECTIVE HYPOTHESIS ANALYSIS — {title}")
        out.append("\n1. Hypothesis A — Coordinated Fraud / Laundering Network:")
        out.append(f"   • {len(attrs)} VASP attribution link(s), {len(links)} cross-case overlap(s), {len(mls)} ML assessment(s) support prioritizing review.")
        out.append("\n2. Alternative Benign Hypotheses to Rule Out:")
        out.append("   • Shared Exchange / P2P Liquidity: High degree or cross-complaint overlap may reflect an unrelated OTC broker or exchange hot wallet.")
        out.append("   • Incomplete Time Window: Partial live API slices (latest 20-40 txs) can exaggerate burst velocity compared to full lifetime history.")
        out.append("\n3. Evidence Required to Differentiate:")
        out.append("   • Obtain full historical tx export, cross-chain bridge message IDs, and lawful KYC response from the nearest VASP.")

    elif mode == "vasp_disclosure_draft":
        out.append(f"DRAFT LAWFUL DISCLOSURE / PRESERVATION REQUEST (NOT AUTO-SUBMITTED) — {title}")
        out.append("\n[Placeholder: Statutory Provision — BNSS / CrPC Notice | Authorized Officer Approval Required]")
        out.append("Target Entity: " + (attrs[0].explanation if attrs else "[No VASP endpoint identified yet — verify wallet first]"))
        out.append("Relevant Wallets: " + (", ".join(f"{w.address} ({w.network.upper()})" for w in wallets[:5]) or "[None]"))
        out.append("Requested Records: Account KYC, linked deposit/withdrawal history, login IP logs, device fingerprints, and current balance hold review.")

    elif mode == "sahyog_notice_draft":
        out.append(f"DRAFT SAHYOG SECTION 79(3)(b) IT ACT REVIEW PACKAGE — {title}")
        out.append("\nScope Note: Scoped strictly to unlawful online content/channels hosted by IT intermediaries — NOT an automated crypto freeze order.")
        out.append("Status: AWAITING SENIOR INVESTIGATOR APPROVAL.")
        if facts:
            out.append("\nSupporting Case Summary:\n" + "\n".join(f"• {f}" for f in facts[:6]))

    elif mode == "next_steps_plan":
        out.append(f"ACTIONABLE FORENSIC INVESTIGATION PLAN — {title}")
        out.append("1. Run recursive Live Crawl (direction=both, max_depth=3) from the primary suspect wallet.")
        out.append("2. Verify any unresolved bridge or mixer interactions using protocol message IDs.")
        out.append("3. Cross-check freezable stablecoin exposure (USDT/USDC) and nearest VASP LEA contacts.")
        out.append("4. Hash & sign all new snapshots inside the Evidence Vault before drafting lawful requests.")
        out.append("5. Review suggested cross-complaint links with supervising officer (do not auto-merge cases).")

    else:
        out.append(f"CASE-ADAPTIVE BRIEFING — {title}")
        out.append("\nVerified Structured Records:")
        out.extend(f"• {f}" for f in facts[:12])

    if citations:
        out.append("\nAuthorized Document Citations:")
        for c in citations:
            out.append(f"• [{c['document_title']}, {c['page_reference']}, {c['section']}] \"{c['passage'][:220].strip()}...\"")

    return "\n".join(out)


async def _call_openai_compat(settings, sys_prompt: str, context: str, question: str) -> str:
    url = (settings.LLM_BASE_URL.rstrip("/") if settings.LLM_BASE_URL else "https://api.openai.com/v1") + "/chat/completions"
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
            json={
                "model": settings.LLM_MODEL,
                "temperature": 0.25,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": f"CONTEXT:\n{context}\n\nREQUEST: {question}"},
                ],
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def _call_gemini_key(api_key: str, model: str, sys_prompt: str, context: str, question: str) -> str:
    m = (model or "gemini-3-flash-preview").replace("models/", "")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json={
                "system_instruction": {"parts": [{"text": sys_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": f"CONTEXT:\n{context}\n\nREQUEST: {question}"}]}],
                "generationConfig": {"temperature": 0.25},
            },
        )
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"]


async def _call_groq_key(api_key: str, model: str, sys_prompt: str, context: str, question: str) -> str:
    m = model or "openai/gpt-oss-120b"
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": m,
                "temperature": 0.25,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": f"CONTEXT:\n{context}\n\nREQUEST: {question}"},
                ],
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def _call_ollama(settings, sys_prompt: str, context: str, question: str) -> str:
    url = settings.OLLAMA_BASE_URL.rstrip("/") + "/api/chat"
    async with httpx.AsyncClient(timeout=45) as client:
        resp = await client.post(
            url,
            json={
                "model": settings.LLM_MODEL or "llama3.1:8b",
                "stream": False,
                "options": {"temperature": 0.25},
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": f"CONTEXT:\n{context}\n\nREQUEST: {question}"},
                ],
            },
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]
