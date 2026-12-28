import io
import re
from typing import Any, Dict, List, Tuple

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.blockchain.registry import get_adapter_registry

ETH_ADDR_CAND = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
ETH_TX_CAND = re.compile(r"\b0x[a-fA-F0-9]{64}\b")
TRON_ADDR_CAND = re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b")
BTC_BECH32_CAND = re.compile(r"\bbc1[ac-hj-np-z02-9]{25,87}\b", re.IGNORECASE)
BTC_B58_CAND = re.compile(r"\b[13][1-9A-HJ-NP-Za-km-z]{25,34}\b")
HEX64_TX_CAND = re.compile(r"\b[a-fA-F0-9]{64}\b")
AMOUNT_RE = re.compile(
    r"(?:₹|Rs\.?|INR|USD|\$)\s*[\d,]+(?:\.\d+)?(?:\s*(?:lakh|lakhs|crore|cr|k|million))?"
    r"|[\d,]+(?:\.\d+)?\s*(?:USDT|USDC|SepoliaETH|ETH|TRX|BTC|BNB|POL|MATIC|INR|Rs\.?|lakh|lakhs|crore)",
    re.IGNORECASE,
)
REF_RE = re.compile(r"\b(?:NCRP|ACK|FIR|CMP|REF)[-/:\s]*([A-Z0-9-]{6,24})\b", re.IGNORECASE)
DATE_RE = re.compile(r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b")

FRAUD_KEYWORDS = {
    "Investment / Crypto Task Fraud": ["invest", "trading", "profit", "task", "usdt", "return", "roi", "telegram group", "vip group"],
    "Impersonation / Digital Arrest": ["police", "cbi", "ed", "digital arrest", "customs", "parcel", "arrest", "officer"],
    "Romance / Pig Butchering": ["dating", "matrimonial", "romance", "friend", "relationship", "sha zhu pan"],
    "Phishing / Wallet Drainer": ["seed phrase", "private key", "airdrop", "phishing", "metamask", "wallet drain", "connect wallet"],
    "Ransomware / Extortion": ["ransom", "decrypt", "locked files", "extort", "bitcoin demand"],
}


def extract_text_from_file(data: bytes, ext: str) -> Tuple[str, List[Dict[str, Any]], bool, str]:
    """Extracts text preserving page references. Returns (full_text, pages, ocr_used, notice)."""
    pages: List[Dict[str, Any]] = []
    if ext == ".txt" or ext == ".json":
        text = data.decode("utf-8", errors="replace")
        pages.append({"page": 1, "text": text})
        return text, pages, False, ""

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        parts = []
        for idx, page in enumerate(reader.pages, start=1):
            t = (page.extract_text() or "").strip()
            pages.append({"page": idx, "text": t})
            parts.append(t)
        full = "\n\n".join(parts)
        notice = ""
        if not full.strip():
            notice = "PDF contains no selectable text (likely scanned). Configure Tesseract/PaddleOCR for automatic OCR."
        return full, pages, False, notice

    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        pages.append({"page": 1, "text": text})
        return text, pages, False, ""

    if ext in (".png", ".jpg", ".jpeg"):
        return (
            "",
            [],
            False,
            "Image OCR requires local Tesseract or PaddleOCR binary (not installed on this host). Enter or paste transcript text for extraction.",
        )

    return "", [], False, f"Unsupported extension '{ext}' for text extraction."


def _find_snippet(text: str, needle: str, window: int = 70) -> str:
    idx = text.find(needle)
    if idx < 0:
        return ""
    start = max(0, idx - window)
    end = min(len(text), idx + len(needle) + window)
    return ("..." if start > 0 else "") + text[start:end].replace("\n", " ").strip() + ("..." if end < len(text) else "")


def extract_complaint_intelligence(text: str, pages: List[Dict[str, Any]] | None = None) -> Dict[str, Any]:
    """Extracts & cryptographically validates wallets, tx hashes, assets, amounts, fraud category, and source spans."""
    registry = get_adapter_registry()
    text = text or ""
    lower = text.lower()

    # Detect fraud category
    best_cat = "Unclassified Cyber Financial Fraud"
    best_hits = 0
    matched_terms: List[str] = []
    for cat, kws in FRAUD_KEYWORDS.items():
        hits = [kw for kw in kws if kw in lower]
        if len(hits) > best_hits:
            best_hits = len(hits)
            best_cat = cat
            matched_terms = hits

    # Candidate wallets (validated strictly by chain-specific checksums/validators!)
    seen_wallets = set()
    validated_wallets: List[Dict[str, Any]] = []
    candidates: List[Tuple[str, str]] = []
    for m in ETH_ADDR_CAND.findall(text):
        candidates.append((m, "ethereum"))
    for m in TRON_ADDR_CAND.findall(text):
        candidates.append((m, "tron"))
    for m in BTC_BECH32_CAND.findall(text):
        candidates.append((m, "bitcoin"))
    for m in BTC_B58_CAND.findall(text):
        if not m.startswith("T"):
            candidates.append((m, "bitcoin"))

    for cand, hint_net in candidates:
        if cand in seen_wallets:
            continue
        seen_wallets.add(cand)
        vres = registry.get(hint_net).validate_address(cand)
        page_num = 1
        if pages:
            for p in pages:
                if cand in p["text"]:
                    page_num = p["page"]
                    break
        validated_wallets.append({
            "address": vres.address if vres.valid else cand,
            "network": hint_net,
            "valid": vres.valid,
            "checksum_valid": vres.checksum_valid,
            "validation_reason": vres.reason,
            "page": page_num,
            "source_passage": _find_snippet(text, cand),
        })

    # Transaction hashes (exclude addresses)
    eth_txs = list(dict.fromkeys(ETH_TX_CAND.findall(text)))
    eth_tx_set = {t.lower().replace("0x", "") for t in eth_txs}
    other_txs = [
        h for h in dict.fromkeys(HEX64_TX_CAND.findall(text))
        if h.lower() not in eth_tx_set and f"0x{h}" not in eth_txs
    ]
    tx_hashes = [
        {"hash": h, "network_hint": "ethereum", "source_passage": _find_snippet(text, h)}
        for h in eth_txs
    ] + [
        {"hash": h, "network_hint": "tron_or_bitcoin", "source_passage": _find_snippet(text, h)}
        for h in other_txs
    ]

    # Networks & assets mentioned (use word-boundary matching so 'sepolia' never matches 'pol'!)
    networks_mentioned = []
    for net, kws in [
        ("sepolia", ["sepolia", "sepoliaeth", "testnet"]),
        ("tron", ["tron", "trc-20", "trc20", "trx"]),
        ("ethereum", ["ethereum", "erc-20", "erc20", "eth"]),
        ("bitcoin", ["bitcoin", "btc"]),
        ("bsc", ["bnb", "bsc", "bep-20", "bep20", "binance smart chain"]),
        ("polygon", ["polygon", "matic", "pol"]),
    ]:
        kw_hit = any(re.search(rf"\b{re.escape(k)}\b", lower) for k in kws)
        if kw_hit or any(w["network"] == net and w["valid"] for w in validated_wallets):
            networks_mentioned.append(net)
    # If Sepolia is explicitly mentioned without mainnet keyword, prioritize sepolia on extracted EVM wallets
    if "sepolia" in networks_mentioned:
        for w in validated_wallets:
            if w["network"] == "ethereum":
                w["network"] = "sepolia"

    assets = [a for a in ("USDT", "USDC", "ETH", "TRX", "BTC", "BNB", "POL") if a.lower() in lower]
    amounts = list(dict.fromkeys(m.strip() for m in AMOUNT_RE.findall(text)))[:10]
    refs = list(dict.fromkeys(m.group(0).strip() for m in REF_RE.finditer(text)))[:5]
    dates = list(dict.fromkeys(DATE_RE.findall(text)))[:8]

    return {
        "fraud_category": best_cat,
        "matched_keywords": matched_terms,
        "networks_detected": list(dict.fromkeys(networks_mentioned)),
        "assets_mentioned": assets,
        "amounts_mentioned": amounts,
        "complaint_references": refs,
        "dates_mentioned": dates,
        "wallets": validated_wallets,
        "transaction_hashes": tx_hashes,
        "validation_method": "Regex candidate discovery + chain-specific cryptographic checksum validation (no LLM address validation).",
        "requires_investigator_confirmation": True,
    }
