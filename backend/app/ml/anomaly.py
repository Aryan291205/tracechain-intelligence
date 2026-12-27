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

MODEL_NAME = "IsolationForest"
MODEL_VERSION = "1.0.0-experimental"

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

    span_hours = 1.0
    if len(timestamps) >= 2:
        span_hours = max((max(timestamps) - min(timestamps)) / 3600.0, 0.25)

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
    """Representative low-velocity normal-wallet baseline used solely for experimental unsupervised ranking."""
    rng = np.random.default_rng(42)
    normal = np.column_stack([
        rng.integers(1, 5, size=80),           # tx_count
        rng.uniform(0.6, 1.8, size=80),        # in_out_ratio
        rng.integers(1, 4, size=80),           # unique_counterparties
        rng.integers(0, 3, size=80),           # max_fan_out
        rng.uniform(0.02, 0.4, size=80),       # burst_tx_per_hour
        rng.integers(0, 1, size=80),           # vasp_interactions
        np.zeros(80),                          # bridge_interactions
        rng.uniform(0.1, 0.6, size=80),        # amount_cv
    ])
    return normal.astype(float)


def score_wallet_anomaly(
    db: Session,
    wallet: Wallet,
    case_id: Optional[int] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """Runs Isolation Forest anomaly detection + transparent feature-contribution explanations."""
    feats = extract_wallet_features(db, wallet)
    feat_names = list(FEATURE_LABELS.keys())
    vec = np.array([[feats[k] for k in feat_names]], dtype=float)

    baseline = _baseline_reference_matrix()
    means = baseline.mean(axis=0)
    stds = np.where(baseline.std(axis=0) > 1e-6, baseline.std(axis=0), 1.0)

    clf = IsolationForest(n_estimators=120, contamination=0.1, random_state=42)
    clf.fit(baseline)
    raw_df = float(clf.decision_function(vec)[0])  # negative = more anomalous

    # Map decision function smoothly into 0..100 analyst priority index
    z_scores = np.maximum((vec[0] - means) / stds, 0.0)
    structural_boost = float(np.clip(z_scores.mean() * 14.0, 0.0, 45.0))
    if_score = float(np.clip((0.25 - raw_df) * 120.0, 0.0, 55.0))
    score = round(min(max(if_score + structural_boost, 5.0), 96.0), 1)

    if feats["tx_count"] == 0:
        score = 0.0

    contributions = []
    for idx, fname in enumerate(feat_names):
        z = float((vec[0][idx] - means[idx]) / stds[idx])
        contributions.append({
            "feature": fname,
            "label": FEATURE_LABELS[fname],
            "value": feats[fname],
            "baseline_mean": round(float(means[idx]), 2),
            "deviation_z": round(z, 2),
            "impact": "HIGH" if z >= 2.0 else ("MODERATE" if z >= 1.0 else "LOW"),
        })
    contributions.sort(key=lambda x: x["deviation_z"], reverse=True)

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

    if score >= 70:
        tier = "HIGH_REVIEW_PRIORITY"
        decision = "High-priority analyst review recommended"
    elif score >= 40:
        tier = "ELEVATED"
        decision = "Elevated indicators — verify context and counterparties"
    else:
        tier = "LOW"
        decision = "Low anomaly signal within current observed window"

    limitation = (
        "EXPERIMENTAL MODEL: Fitted against an unsupervised reference baseline due to absence of "
        "validated real-world labeled cybercrime training data. Scores prioritize analyst review ONLY "
        "and must never be treated as proof of fraud or criminal intent."
    )

    if persist:
        rec = MLAssessment(
            wallet_id=wallet.id,
            case_id=case_id or wallet.case_id,
            model_name=MODEL_NAME,
            model_version=MODEL_VERSION,
            is_experimental=True,
            anomaly_score=score,
            risk_tier=tier,
            decision_label=decision,
            features=feats,
            feature_contributions=contributions,
            typologies_detected=typologies,
            limitations=limitation,
        )
        db.add(rec)
        db.flush()

    return {
        "wallet_address": wallet.address,
        "network": wallet.network,
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "is_experimental": True,
        "anomaly_score": score,
        "risk_tier": tier,
        "decision_label": decision,
        "features": feats,
        "feature_contributions": contributions,
        "typologies_detected": typologies,
        "limitations": limitation,
    }
