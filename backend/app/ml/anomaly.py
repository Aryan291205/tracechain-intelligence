"""Hybrid Explainable ML Engine: Trained XGBoost (+ native exact TreeSHAP) + Isolation Forest.

When real trained model artifacts exist in data/models/eth_live_xgb.json (trained on Kaggle's
Ethereum Fraud Detection Dataset with ZERO train/serve skew), TRACECHAIN scores wallets using
the REAL trained XGBoost classifier and computes EXACT TreeSHAP contributions (pred_contribs=True).
Falls back gracefully to Isolation Forest if model artifacts are absent (e.g., fresh CI checkout).
"""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from app.models.entities import (
    CrossChainCorrelation,
    MLAssessment,
    Transaction,
    VASPAddressLabel,
    Wallet,
)

ROOT_DIR = Path(__file__).resolve().parents[3]
MODELS_DIR = ROOT_DIR / "data" / "models"
ETH_LIVE_MODEL_PATH = MODELS_DIR / "eth_live_xgb.json"
ETH_LIVE_MLP_PATH = MODELS_DIR / "eth_live_mlp.pt"
BTC_LIVE_MODEL_PATH = MODELS_DIR / "btc_live_xgb.json"
REPORT_PATH = MODELS_DIR / "training_report.json"
NEURAL_REPORT_PATH = MODELS_DIR / "neural_training_report.json"
ELLIPTIC_PP_REPORT_PATH = MODELS_DIR / "elliptic_pp_report.json"

MODEL_NAME_IF = "IsolationForest"
MODEL_VERSION_IF = "1.0.0-baseline"

FEATURE_LABELS = {
    "tx_count": "Total Observed Transactions",
    "in_out_ratio": "Incoming/Outgoing Value Ratio",
    "unique_counterparties": "Unique Counterparties",
    "max_fan_out": "Rapid Fan-Out Destinations",
    "burst_tx_per_hour": "Transaction Velocity (tx/hr)",
    "vasp_interactions": "Interactions with Labeled Services/VASPs",
    "bridge_interactions": "Cross-Chain Bridge Interactions",
    "amount_cv": "Amount Volatility (Coeff. of Variation)",
}

_XGB_CACHE: Dict[str, Any] = {"loaded": False, "booster": None, "features": None, "threshold": 0.47, "metrics": None}
_BTC_XGB_CACHE: Dict[str, Any] = {"loaded": False, "booster": None, "features": None, "threshold": 0.5, "metrics": None}
_MLP_CACHE: Dict[str, Any] = {"loaded": False, "model": None, "meta": None}


def _load_btc_xgb_live():
    if _BTC_XGB_CACHE["loaded"]:
        return _BTC_XGB_CACHE
    _BTC_XGB_CACHE["loaded"] = True
    try:
        if BTC_LIVE_MODEL_PATH.exists() and ELLIPTIC_PP_REPORT_PATH.exists():
            import xgboost as xgb
            booster = xgb.Booster()
            booster.load_model(str(BTC_LIVE_MODEL_PATH))
            rep = json.loads(ELLIPTIC_PP_REPORT_PATH.read_text(encoding="utf-8"))
            meta = ((rep.get("elliptic_pp_actors") or {}).get("live_btc_xgb")) or {}
            _BTC_XGB_CACHE.update({
                "booster": booster,
                "features": meta.get("features", []),
                "threshold": float(meta.get("threshold", 0.5)),
                "metrics": meta.get("metrics", {}),
            })
    except Exception:
        _BTC_XGB_CACHE["booster"] = None
    return _BTC_XGB_CACHE


def _load_mlp_live():
    if _MLP_CACHE["loaded"]:
        return _MLP_CACHE
    _MLP_CACHE["loaded"] = True
    try:
        if ETH_LIVE_MLP_PATH.exists():
            import torch
            import torch.nn as nn

            class _ResBlock(nn.Module):
                def __init__(self, dim: int, dropout: float = 0.25):
                    super().__init__()
                    self.block = nn.Sequential(
                        nn.LayerNorm(dim), nn.SiLU(), nn.Dropout(dropout), nn.Linear(dim, dim),
                        nn.LayerNorm(dim), nn.SiLU(), nn.Dropout(dropout), nn.Linear(dim, dim),
                    )
                def forward(self, x):
                    return x + self.block(x)

            class _ResMLP(nn.Module):
                def __init__(self, in_dim: int, hidden_dim: int = 128, dropout: float = 0.25):
                    super().__init__()
                    self.in_proj = nn.Sequential(nn.Linear(in_dim, hidden_dim), nn.LayerNorm(hidden_dim), nn.SiLU())
                    self.res1 = _ResBlock(hidden_dim, dropout)
                    self.res2 = _ResBlock(hidden_dim, dropout)
                    self.out = nn.Sequential(nn.LayerNorm(hidden_dim), nn.SiLU(), nn.Linear(hidden_dim, 1))
                def forward(self, x):
                    return self.out(self.res2(self.res1(self.in_proj(x)))).squeeze(-1)

            ckpt = torch.load(str(ETH_LIVE_MLP_PATH), map_location="cpu", weights_only=True)
            m = _ResMLP(in_dim=ckpt["in_dim"], hidden_dim=ckpt["hidden_dim"])
            m.load_state_dict(ckpt["state_dict"])
            m.eval()
            _MLP_CACHE.update({"model": m, "meta": ckpt})
    except Exception:
        _MLP_CACHE["model"] = None
    return _MLP_CACHE


def _load_xgb_live():
    if _XGB_CACHE["loaded"]:
        return _XGB_CACHE
    _XGB_CACHE["loaded"] = True
    try:
        if ETH_LIVE_MODEL_PATH.exists() and REPORT_PATH.exists():
            import xgboost as xgb
            booster = xgb.Booster()
            booster.load_model(str(ETH_LIVE_MODEL_PATH))
            report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
            live_meta = ((report.get("ethereum") or {}).get("live_model")) or {}
            _XGB_CACHE.update({
                "booster": booster,
                "features": live_meta.get("features", []),
                "threshold": float(live_meta.get("threshold", 0.47)),
                "metrics": live_meta.get("metrics", {}),
            })
    except Exception:
        _XGB_CACHE["booster"] = None
    return _XGB_CACHE


def get_training_report() -> Dict[str, Any]:
    if not REPORT_PATH.exists():
        return {"available": False, "message": "No local trained model report found. Run python -m app.ml.train_models after placing datasets in data/datasets/."}
    data = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    if NEURAL_REPORT_PATH.exists():
        data["neural_networks"] = json.loads(NEURAL_REPORT_PATH.read_text(encoding="utf-8"))
    if ELLIPTIC_PP_REPORT_PATH.exists():
        data["elliptic_plus_plus_trained"] = json.loads(ELLIPTIC_PP_REPORT_PATH.read_text(encoding="utf-8"))
    data["available"] = True
    return data


def _extract_live_btc_vector(txs: List[Transaction], addr: str) -> Dict[str, float]:
    """Computes exact Elliptic++ Actor features computable LIVE from Mempool.space UTXO transfers."""
    sent_txs = [t for t in txs if t.from_address == addr]
    recv_txs = [t for t in txs if t.to_address == addr]
    all_vals = [float(t.amount or 0.0) for t in txs]
    sent_vals = [float(t.amount or 0.0) for t in sent_txs]
    recv_vals = [float(t.amount or 0.0) for t in recv_txs]
    fees = [float(t.fee or 0.0) for t in txs if t.fee is not None]
    return {
        "num_txs_as_sender": float(len(sent_txs)),
        "num_txs_as receiver": float(len(recv_txs)),
        "total_txs": float(len(txs)),
        "btc_transacted_total": round(sum(all_vals), 8),
        "btc_transacted_min": round(min(all_vals), 8) if all_vals else 0.0,
        "btc_transacted_max": round(max(all_vals), 8) if all_vals else 0.0,
        "btc_transacted_mean": round(float(np.mean(all_vals)), 8) if all_vals else 0.0,
        "btc_sent_total": round(sum(sent_vals), 8),
        "btc_sent_min": round(min(sent_vals), 8) if sent_vals else 0.0,
        "btc_sent_max": round(max(sent_vals), 8) if sent_vals else 0.0,
        "btc_sent_mean": round(float(np.mean(sent_vals)), 8) if sent_vals else 0.0,
        "btc_received_total": round(sum(recv_vals), 8),
        "btc_received_min": round(min(recv_vals), 8) if recv_vals else 0.0,
        "btc_received_max": round(max(recv_vals), 8) if recv_vals else 0.0,
        "btc_received_mean": round(float(np.mean(recv_vals)), 8) if recv_vals else 0.0,
        "fees_total": round(sum(fees), 8),
        "fees_mean": round(float(np.mean(fees)), 8) if fees else 0.0,
    }


def _extract_live_xgb_vector(txs: List[Transaction], addr: str) -> Dict[str, float]:
    """Computes exact Kaggle Ethereum Fraud live-compatible behavioral features from normalized txs."""
    sent_txs = [t for t in txs if t.from_address == addr]
    recv_txs = [t for t in txs if t.to_address == addr]

    def avg_gap_mins(rows: List[Transaction]) -> float:
        ts = sorted(t.timestamp.timestamp() for t in rows if t.timestamp)
        if len(ts) < 2:
            return 0.0
        gaps = [(ts[i] - ts[i - 1]) / 60.0 for i in range(1, len(ts))]
        return float(np.mean(gaps))

    all_ts = sorted(t.timestamp.timestamp() for t in txs if t.timestamp)
    time_diff_mins = (all_ts[-1] - all_ts[0]) / 60.0 if len(all_ts) >= 2 else 0.0

    sent_vals = [float(t.amount or 0.0) for t in sent_txs]
    recv_vals = [float(t.amount or 0.0) for t in recv_txs]
    erc20_cnt = sum(1 for t in txs if t.transaction_type in ("erc20_transfer", "trc20_transfer"))

    return {
        "Avg min between sent tnx": round(avg_gap_mins(sent_txs), 4),
        "Avg min between received tnx": round(avg_gap_mins(recv_txs), 4),
        "Time Diff between first and last (Mins)": round(time_diff_mins, 4),
        "Sent tnx": float(len(sent_txs)),
        "Received Tnx": float(len(recv_txs)),
        "Unique Received From Addresses": float(len({t.from_address for t in recv_txs})),
        "Unique Sent To Addresses": float(len({t.to_address for t in sent_txs})),
        "min value received": round(min(recv_vals), 6) if recv_vals else 0.0,
        "max value received ": round(max(recv_vals), 6) if recv_vals else 0.0,
        "avg val received": round(float(np.mean(recv_vals)), 6) if recv_vals else 0.0,
        "min val sent": round(min(sent_vals), 6) if sent_vals else 0.0,
        "max val sent": round(max(sent_vals), 6) if sent_vals else 0.0,
        "avg val sent": round(float(np.mean(sent_vals)), 6) if sent_vals else 0.0,
        "total transactions (including tnx to create contract": float(len(txs)),
        "total Ether sent": round(sum(sent_vals), 6),
        "total ether received": round(sum(recv_vals), 6),
        " Total ERC20 tnxs": float(erc20_cnt),
    }


def extract_wallet_features(db: Session, wallet: Wallet) -> Dict[str, float]:
    addr = wallet.canonical_address
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.network == wallet.network,
            (Transaction.from_address == addr) | (Transaction.to_address == addr),
        )
        .order_by(Transaction.timestamp.asc())
        .all()
    )
    if not txs:
        return {k: 0.0 for k in FEATURE_LABELS.keys()}

    inc_sum = 0.0
    out_sum = 0.0
    amounts: List[float] = []
    counterparties = set()
    out_dsts = set()
    timestamps = []

    labeled_addrs = {
        lbl.canonical_address
        for lbl in db.query(VASPAddressLabel).filter(VASPAddressLabel.network == wallet.network).all()
    }
    vasp_hits = 0

    for tx in txs:
        amt = float(tx.amount or 0.0)
        amounts.append(amt)
        if tx.timestamp:
            timestamps.append(tx.timestamp.timestamp())
        if tx.to_address == addr:
            inc_sum += amt
            counterparties.add(tx.from_address)
            if tx.from_address in labeled_addrs:
                vasp_hits += 1
        if tx.from_address == addr:
            out_sum += amt
            counterparties.add(tx.to_address)
            out_dsts.add(tx.to_address)
            if tx.to_address in labeled_addrs:
                vasp_hits += 1

    span_hours = max((max(timestamps) - min(timestamps)) / 3600.0, 0.25) if len(timestamps) >= 2 else 1.0
    bridge_hits = (
        db.query(CrossChainCorrelation)
        .filter(
            (CrossChainCorrelation.source_address == addr)
            | (CrossChainCorrelation.destination_address == addr)
        )
        .count()
    )

    arr = np.array(amounts, dtype=float)
    cv = float(np.std(arr) / np.mean(arr)) if len(arr) > 1 and np.mean(arr) > 0 else 0.0
    in_out_ratio = inc_sum / (out_sum + 1e-6) if out_sum > 0 else (inc_sum if inc_sum > 0 else 0.0)

    return {
        "tx_count": float(len(txs)),
        "in_out_ratio": round(min(in_out_ratio, 20.0), 4),
        "unique_counterparties": float(len(counterparties - {addr})),
        "max_fan_out": float(len(out_dsts)),
        "burst_tx_per_hour": round(min(len(txs) / span_hours, 100.0), 4),
        "vasp_interactions": float(vasp_hits),
        "bridge_interactions": float(bridge_hits),
        "amount_cv": round(min(cv, 10.0), 4),
    }


def _baseline_reference_matrix() -> np.ndarray:
    rng = np.random.default_rng(42)
    return np.column_stack([
        rng.integers(1, 5, size=80),
        rng.uniform(0.6, 1.8, size=80),
        rng.integers(1, 4, size=80),
        rng.integers(0, 3, size=80),
        rng.uniform(0.02, 0.4, size=80),
        rng.integers(0, 1, size=80),
        np.zeros(80),
        rng.uniform(0.1, 0.6, size=80),
    ]).astype(float)


def score_wallet_anomaly(
    db: Session,
    wallet: Wallet,
    case_id: Optional[int] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """Scores wallet using trained XGBoost + exact TreeSHAP (when available) alongside Isolation Forest."""
    feats = extract_wallet_features(db, wallet)
    addr = wallet.canonical_address
    txs = (
        db.query(Transaction)
        .filter(Transaction.network == wallet.network, (Transaction.from_address == addr) | (Transaction.to_address == addr))
        .order_by(Transaction.timestamp.asc())
        .all()
    )

    typologies = []
    if feats["max_fan_out"] >= 3:
        typologies.append("Rapid multi-destination fan-out (splitting-like pattern)")
    if feats["burst_tx_per_hour"] >= 1.0 and feats["tx_count"] >= 3:
        typologies.append("Elevated transaction velocity burst")
    if feats["vasp_interactions"] >= 1:
        typologies.append("Direct interaction with documented service/VASP endpoint")
    if feats["bridge_interactions"] >= 1:
        typologies.append("Cross-chain bridge movement detected")
    if not typologies and feats["tx_count"] > 0:
        typologies.append("No elevated multi-signal typology observed in current window")

    # Route Bitcoin wallets to REAL trained Elliptic++ Actor XGBoost + exact TreeSHAP!
    btc_bundle = _load_btc_xgb_live() if wallet.network == "bitcoin" else {"booster": None}
    xgb_bundle = _load_xgb_live()
    if wallet.network == "bitcoin" and btc_bundle["booster"] is not None and txs:
        import xgboost as xgb
        fmap = _extract_live_btc_vector(txs, addr)
        fnames = btc_bundle["features"]
        vec = np.array([[fmap.get(f, 0.0) for f in fnames]], dtype=np.float32)
        dm = xgb.DMatrix(vec, feature_names=fnames)
        prob = float(btc_bundle["booster"].predict(dm)[0])
        contribs = btc_bundle["booster"].predict(dm, pred_contribs=True)[0][:-1]
        score = round(prob * 100.0, 1)
        thr = btc_bundle["threshold"]
        tier = "HIGH_REVIEW_PRIORITY" if prob >= max(thr, 0.7) else ("ELEVATED" if prob >= thr * 0.7 else "LOW")
        decision = (
            "High-priority analyst review recommended (Elliptic++ BTC Actor XGBoost)"
            if tier == "HIGH_REVIEW_PRIORITY"
            else ("Elevated BTC wallet risk indicators — inspect counterparties" if tier == "ELEVATED" else "Low illicit-pattern similarity")
        )
        contributions = sorted([
            {
                "feature": f.strip(), "label": f.strip(),
                "value": round(float(fmap.get(f, 0.0)), 6), "baseline_mean": 0.0,
                "deviation_z": round(float(c), 4),
                "impact": "HIGH" if abs(c) >= 0.6 else ("MODERATE" if abs(c) >= 0.2 else "LOW"),
            }
            for f, c in zip(fnames, contribs)
        ], key=lambda x: abs(x["deviation_z"]), reverse=True)
        m_info = btc_bundle["metrics"] or {}
        model_name = "Elliptic++BTC_XGBoost+TreeSHAP"
        model_version = f"btc_live_v1 (disjoint ROC-AUC={m_info.get('roc_auc')})"
        is_exp = False
        limitation = (
            "Trained on REAL Elliptic++ Actors Bitcoin Wallet Dataset (367,472 labeled rows, strict chronological "
            f"+ address-disjoint test, block-height cols dropped, ROC-AUC={m_info.get('roc_auc')}, PR-AUC={m_info.get('pr_auc')}). "
            "Selected over BTC MLP (ROC-AUC 0.6545) via strict model selection. Review priority ONLY — NEVER proof of guilt."
        )
    elif xgb_bundle["booster"] is not None and txs and wallet.network in ("ethereum", "sepolia", "polygon", "bsc", "tron"):
        import xgboost as xgb
        fmap = _extract_live_xgb_vector(txs, addr)
        fnames = xgb_bundle["features"]
        vec = np.array([[fmap.get(f, 0.0) for f in fnames]], dtype=np.float32)
        dm = xgb.DMatrix(vec, feature_names=fnames)
        xgb_prob = float(xgb_bundle["booster"].predict(dm)[0])
        contribs = xgb_bundle["booster"].predict(dm, pred_contribs=True)[0][:-1]  # exact TreeSHAP!

        # Blend with trained PyTorch Residual MLP when available (real 0.65 XGB + 0.35 MLP Ensemble!)
        mlp_prob = None
        mlp_bundle = _load_mlp_live()
        if mlp_bundle["model"] is not None:
            import torch
            meta = mlp_bundle["meta"]
            raw_v = np.array([fmap.get(f, 0.0) for f in meta["features"]], dtype=np.float32)
            raw_v = np.where(np.isfinite(raw_v), raw_v, np.array(meta["medians"], dtype=np.float32))
            log_v = np.sign(raw_v) * np.log1p(np.abs(raw_v))
            mean_v = np.array(meta["scaler_mean"], dtype=np.float32)
            scale_v = np.array(meta["scaler_scale"], dtype=np.float32)
            scaled_v = np.clip((log_v - mean_v) / np.where(scale_v > 1e-8, scale_v, 1.0), -8.0, 8.0)
            with torch.no_grad():
                mlp_prob = float(torch.sigmoid(mlp_bundle["model"](torch.from_numpy(scaled_v).unsqueeze(0))).item())
            prob = 0.65 * xgb_prob + 0.35 * mlp_prob
            model_name = "Ensemble(XGBoost+PyTorchMLP)+TreeSHAP"
        else:
            prob = xgb_prob
            model_name = "XGBoost+TreeSHAP"

        score = round(prob * 100.0, 1)
        thr = xgb_bundle["threshold"]
        if prob >= max(thr, 0.7):
            tier = "HIGH_REVIEW_PRIORITY"
            decision = "High-priority analyst review recommended"
        elif prob >= thr * 0.75:
            tier = "ELEVATED"
            decision = "Elevated behavioral risk indicators — inspect counterparties"
        else:
            tier = "LOW"
            decision = "Low fraud-pattern similarity in current observed window"

        contributions = [
            {
                "feature": f.strip(),
                "label": f.strip(),
                "value": round(float(fmap.get(f, 0.0)), 4),
                "baseline_mean": 0.0,
                "deviation_z": round(float(c), 4),  # exact TreeSHAP log-odds contribution
                "impact": "HIGH" if abs(c) >= 0.8 else ("MODERATE" if abs(c) >= 0.25 else "LOW"),
            }
            for f, c in zip(fnames, contribs)
        ]
        contributions.sort(key=lambda x: abs(x["deviation_z"]), reverse=True)

        m_info = xgb_bundle["metrics"] or {}
        model_version = f"eth_live_v1 (xgb={round(xgb_prob*100,1)}%" + (f", mlp={round(mlp_prob*100,1)}%)" if mlp_prob is not None else ")")
        is_exp = wallet.network != "ethereum"
        limitation = (
            "Trained on Kaggle's real Ethereum Fraud Detection Dataset (9,841 accounts, zero-skew live features, "
            f"held-out ROC-AUC={m_info.get('roc_auc')}, PR-AUC={m_info.get('pr_auc')}, F1={m_info.get('f1')}) with exact TreeSHAP explanations. "
            + (
                f"NOTE: Applied cross-chain to {wallet.network.upper()} via behavioral feature mapping; treat as experimental until {wallet.network.upper()}-native labels are trained. "
                if is_exp else ""
            )
            + "Scores prioritize human analyst review ONLY — NEVER proof of guilt or criminal intent."
        )
    else:
        # Unsupervised Isolation Forest fallback
        feat_names = list(FEATURE_LABELS.keys())
        vec = np.array([[feats[k] for k in feat_names]], dtype=float)
        baseline = _baseline_reference_matrix()
        means = baseline.mean(axis=0)
        stds = np.where(baseline.std(axis=0) > 1e-6, baseline.std(axis=0), 1.0)
        clf = IsolationForest(n_estimators=120, contamination=0.1, random_state=42)
        clf.fit(baseline)
        raw_df = float(clf.decision_function(vec)[0])
        z_scores = np.maximum((vec[0] - means) / stds, 0.0)
        score = round(min(max(float(np.clip((0.25 - raw_df) * 120.0, 0.0, 55.0)) + float(np.clip(z_scores.mean() * 14.0, 0.0, 45.0)), 5.0), 96.0), 1)
        if feats["tx_count"] == 0:
            score = 0.0
        contributions = sorted([
            {
                "feature": fname, "label": FEATURE_LABELS[fname], "value": feats[fname],
                "baseline_mean": round(float(means[idx]), 2),
                "deviation_z": round(float((vec[0][idx] - means[idx]) / stds[idx]), 2),
                "impact": "HIGH" if (vec[0][idx] - means[idx]) / stds[idx] >= 2.0 else ("MODERATE" if (vec[0][idx] - means[idx]) / stds[idx] >= 1.0 else "LOW"),
            }
            for idx, fname in enumerate(feat_names)
        ], key=lambda x: x["deviation_z"], reverse=True)
        tier = "HIGH_REVIEW_PRIORITY" if score >= 70 else ("ELEVATED" if score >= 40 else "LOW")
        decision = "High-priority analyst review recommended" if score >= 70 else ("Elevated indicators — verify context" if score >= 40 else "Low anomaly signal")
        model_name = MODEL_NAME_IF
        model_version = MODEL_VERSION_IF
        is_exp = True
        limitation = "Unsupervised Isolation Forest baseline (used when no trained supervised model applies or wallet has 0 txs). Prioritizes review ONLY."

    if persist:
        db.add(MLAssessment(
            wallet_id=wallet.id,
            case_id=case_id or wallet.case_id,
            model_name=model_name,
            model_version=model_version,
            is_experimental=is_exp,
            anomaly_score=score,
            risk_tier=tier,
            decision_label=decision,
            features=feats,
            feature_contributions=contributions,
            typologies_detected=typologies,
            limitations=limitation,
        ))
        db.flush()

    return {
        "wallet_address": wallet.address,
        "network": wallet.network,
        "model_name": model_name,
        "model_version": model_version,
        "is_experimental": is_exp,
        "anomaly_score": score,
        "risk_tier": tier,
        "decision_label": decision,
        "features": feats,
        "feature_contributions": contributions,
        "typologies_detected": typologies,
        "limitations": limitation,
    }
