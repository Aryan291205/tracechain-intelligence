"""TRACECHAIN INTELLIGENCE — Elliptic++ Full Training Suite (Zero-Leakage).

Uses the complete Elliptic++ datasets placed in data/datasets/drive/:
  1. Transactions (182 features = 165 original + 17 NEW BTC domain features, 203,769 nodes x 234,355 edges):
       - elliptic_pp_tx_xgb.json   (XGBoost, strict temporal split: 1-30 train, 31-34 val, 35-49 untouched test)
       - elliptic_pp_tx_gnn.pt     (PyTorch 2-Layer Mean-Aggregator GraphSAGE GNN, temporal split)
       - Evaluates tuned XGBoost + GraphSAGE Ensemble vs Elliptic v1!
  2. Actors / Bitcoin Wallets (wallets_features_classes_combined.csv, 822k+ addresses, 1.26M rows):
       - Drops raw block-height leakage columns (first_block_appeared_in, last_block_appeared_in, first_sent_block, first_received_block)
       - Enforces STRICT chronological split (1-30 train, 31-34 val, 35-49 test)
       - ALSO enforces ADDRESS-DISJOINT test evaluation (removes any test wallet seen in train/val!)
       - Trains:
           * elliptic_pp_actors_full_xgb.json (all non-leakage behavioral features)
           * btc_live_xgb.json + btc_live_mlp.pt (ZERO train/serve skew LIVE Bitcoin Wallet Ensemble using exact features
             computable from our Mempool.space Bitcoin adapter!)
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import xgboost as xgb
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

from app.ml.train_models import _best_f1_threshold, _build_xgb, _eval_binary, _top_shap_importance
from app.ml.train_neural import (
    GraphSAGE2Layer,
    ResidualFraudMLP,
    _build_row_normalized_adj,
    _signed_log1p,
    set_seed,
)

ROOT_DIR = Path(__file__).resolve().parents[3]
DRIVE_DIR = ROOT_DIR / "data" / "datasets" / "drive"
MODELS_DIR = ROOT_DIR / "data" / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

# Raw block heights trivially leak cohort/time rather than fraud behavior — MUST DROP!
ACTOR_LEAKAGE_COLS = {
    "address",
    "Time step",
    "class",
    "first_block_appeared_in",
    "last_block_appeared_in",
    "first_sent_block",
    "first_received_block",
}

# Exact subset of Elliptic++ Actor features computable LIVE from Mempool.space UTXO API!
LIVE_BTC_ACTOR_FEATURES = [
    "num_txs_as_sender",
    "num_txs_as receiver",
    "total_txs",
    "btc_transacted_total",
    "btc_transacted_min",
    "btc_transacted_max",
    "btc_transacted_mean",
    "btc_sent_total",
    "btc_sent_min",
    "btc_sent_max",
    "btc_sent_mean",
    "btc_received_total",
    "btc_received_min",
    "btc_received_max",
    "btc_received_mean",
    "fees_total",
    "fees_mean",
]


def train_elliptic_pp_transactions() -> Dict:
    set_seed(42)
    feat_path = DRIVE_DIR / "txs_features.csv"
    cls_path = DRIVE_DIR / "txs_classes.csv"
    edge_path = DRIVE_DIR / "txs_edgelist.csv"
    if not (feat_path.exists() and cls_path.exists() and edge_path.exists()):
        return {"skipped": True, "reason": "Elliptic++ transaction CSVs not found in data/datasets/drive/."}

    print("[ELLIPTIC++ TX] Loading 182-feature transactions dataset (662 MB)...")
    feats = pd.read_csv(feat_path)
    classes = pd.read_csv(cls_path)
    edges = pd.read_csv(edge_path)

    df = feats.merge(classes, on="txId", how="left")
    feat_cols = [c for c in feats.columns if c not in ("txId", "Time step")]
    print(f"[ELLIPTIC++ TX] Loaded {len(df)} nodes, {len(edges)} edges, {len(feat_cols)} features.")

    X_raw = df[feat_cols].replace([np.inf, -np.inf], np.nan).to_numpy(dtype=np.float32)
    X_raw_clean = np.nan_to_num(X_raw, nan=0.0, posinf=0.0, neginf=0.0)
    tsteps = df["Time step"].to_numpy()
    cls_str = df["class"].astype(str).to_numpy()
    labeled_mask = np.isin(cls_str, ["1", "2"])
    y_all = (cls_str == "1").astype(int)

    tr_mask = labeled_mask & (tsteps <= 30)
    va_mask = labeled_mask & (tsteps >= 31) & (tsteps <= 34)
    te_mask = labeled_mask & (tsteps >= 35)
    spw = float((tr_mask.sum() - y_all[tr_mask].sum()) / max(y_all[tr_mask].sum(), 1))

    # 1) Tuned XGBoost on 182 features (early stop on val 31-34!)
    xgb_model = xgb.XGBClassifier(
        n_estimators=700,
        max_depth=6,
        learning_rate=0.04,
        subsample=0.85,
        colsample_bytree=0.80,
        min_child_weight=3,
        reg_alpha=0.3,
        reg_lambda=2.0,
        scale_pos_weight=spw,
        eval_metric="aucpr",
        early_stopping_rounds=40,
        random_state=42,
        n_jobs=-1,
        tree_method="hist",
    )
    xgb_model.fit(
        X_raw[tr_mask], y_all[tr_mask],
        eval_set=[(X_raw[va_mask], y_all[va_mask])],
        verbose=False,
    )
    xgb_va = xgb_model.predict_proba(X_raw[va_mask])[:, 1]
    xgb_te = xgb_model.predict_proba(X_raw[te_mask])[:, 1]
    xgb_thr = _best_f1_threshold(y_all[va_mask], xgb_va)  # tuned on VAL, never test!
    xgb_metrics = _eval_binary(y_all[te_mask], xgb_te, xgb_thr)
    xgb_metrics["top_shap_features"] = _top_shap_importance(
        xgb_model, pd.DataFrame(X_raw[te_mask][:4000], columns=feat_cols), feat_cols
    )
    xgb_metrics_05 = _eval_binary(y_all[te_mask], xgb_te, 0.5)
    xgb_out = MODELS_DIR / "elliptic_pp_tx_xgb.json"
    xgb_model.save_model(str(xgb_out))
    print(f"[ELLIPTIC++ TX XGB] Test (35-49) -> ROC-AUC={xgb_metrics['roc_auc']} PR-AUC={xgb_metrics['pr_auc']} F1={xgb_metrics['f1']} Prec={xgb_metrics['precision']} Rec={xgb_metrics['recall']} (val-tuned thr={xgb_thr})")

    # 2) PyTorch 2-Layer GraphSAGE GNN on 182 features
    tx_ids = df["txId"].to_numpy()
    id_to_idx = {int(tid): idx for idx, tid in enumerate(tx_ids)}
    s_m = edges["txId1"].map(id_to_idx)
    d_m = edges["txId2"].map(id_to_idx)
    valid_e = s_m.notna() & d_m.notna()
    adj_norm = _build_row_normalized_adj(
        s_m[valid_e].to_numpy(dtype=np.int64),
        d_m[valid_e].to_numpy(dtype=np.int64),
        len(df),
    )

    scaler = StandardScaler()
    scaler.fit(X_raw_clean[tsteps <= 34])
    X_sc = np.clip(scaler.transform(X_raw_clean), -10.0, 10.0).astype(np.float32)
    x_t = torch.from_numpy(X_sc)
    y_t = torch.from_numpy(y_all.astype(np.float32))
    tr_idx = torch.from_numpy(np.where(tr_mask)[0])
    va_idx = torch.from_numpy(np.where(va_mask)[0])

    gnn = GraphSAGE2Layer(in_dim=len(feat_cols), hidden_dim=128, dropout=0.35)
    opt = torch.optim.AdamW(gnn.parameters(), lr=1.8e-3, weight_decay=3e-4)
    epochs = 90
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([spw], dtype=torch.float32))

    best_val_pr, best_state, best_ep = -1.0, None, 0
    print(f"[ELLIPTIC++ TX GNN] Training 2-Layer GraphSAGE on {len(feat_cols)} features...")
    for ep in range(1, epochs + 1):
        gnn.train()
        opt.zero_grad()
        loss = loss_fn(gnn(x_t, adj_norm)[tr_idx], y_t[tr_idx])
        loss.backward()
        torch.nn.utils.clip_grad_norm_(gnn.parameters(), 2.0)
        opt.step()
        sched.step()
        if ep % 5 == 0 or ep == epochs:
            gnn.eval()
            with torch.no_grad():
                vp = torch.sigmoid(gnn(x_t, adj_norm)[va_idx]).numpy()
                vpr = average_precision_score(y_all[va_mask], vp)
                if vpr > best_val_pr:
                    best_val_pr, best_ep = vpr, ep
                    best_state = {k: v.clone() for k, v in gnn.state_dict().items()}

    gnn.load_state_dict(best_state)
    gnn.eval()
    with torch.no_grad():
        all_p = torch.sigmoid(gnn(x_t, adj_norm)).numpy()
    gnn_va, gnn_te = all_p[va_mask], all_p[te_mask]
    gnn_thr = _best_f1_threshold(y_all[va_mask], gnn_va)
    gnn_metrics = _eval_binary(y_all[te_mask], gnn_te, gnn_thr)
    gnn_metrics["best_val_pr_auc"] = round(float(best_val_pr), 4)
    gnn_metrics["best_epoch"] = int(best_ep)
    gnn_out = MODELS_DIR / "elliptic_pp_tx_gnn.pt"
    torch.save({"state_dict": best_state, "in_dim": len(feat_cols), "hidden_dim": 128, "threshold": gnn_thr}, str(gnn_out))
    print(f"[ELLIPTIC++ TX GNN] Test (35-49) -> ROC-AUC={gnn_metrics['roc_auc']} PR-AUC={gnn_metrics['pr_auc']} F1={gnn_metrics['f1']} (val PR-AUC={gnn_metrics['best_val_pr_auc']})")

    # 3) Find best Ensemble blend weight on VAL (31-34), evaluate once on untouched TEST (35-49)!
    best_w, best_ens_val = 1.0, -1.0
    for w in (0.60, 0.70, 0.80, 0.85, 0.90):
        vp = w * xgb_va + (1.0 - w) * gnn_va
        sc = average_precision_score(y_all[va_mask], vp)
        if sc > best_ens_val:
            best_ens_val, best_w = sc, w
    ens_va = best_w * xgb_va + (1.0 - best_w) * gnn_va
    ens_te = best_w * xgb_te + (1.0 - best_w) * gnn_te
    ens_thr = _best_f1_threshold(y_all[va_mask], ens_va)
    ens_metrics = _eval_binary(y_all[te_mask], ens_te, ens_thr)
    print(f"[ELLIPTIC++ TX ENSEMBLE ({best_w:.2f} XGB + {1-best_w:.2f} GNN)] -> ROC-AUC={ens_metrics['roc_auc']} PR-AUC={ens_metrics['pr_auc']} F1={ens_metrics['f1']} Prec={ens_metrics['precision']} Rec={ens_metrics['recall']}")

    return {
        "dataset": "Elliptic++ Transactions (203,769 nodes, 234,355 edges, 182 features)",
        "split_strategy": "Strict chronological split: train 1-30, val 31-34 (early stop + blend/threshold tuning), test 35-49 (untouched)",
        "feature_count": len(feat_cols),
        "new_domain_features_added": 17,
        "xgb_model": {"artifact": xgb_out.name, "metrics": xgb_metrics, "metrics_at_0_5": xgb_metrics_05},
        "gnn_model": {"artifact": gnn_out.name, "metrics": gnn_metrics},
        "ensemble": {"weights": {"xgboost": best_w, "graphsage_gnn": round(1 - best_w, 2)}, "metrics": ens_metrics},
    }


def train_elliptic_pp_actors() -> Dict:
    set_seed(42)
    path = DRIVE_DIR / "wallets_features_classes_combined.csv"
    if not path.exists():
        return {"skipped": True, "reason": "wallets_features_classes_combined.csv not found."}

    print("[ELLIPTIC++ ACTORS] Loading wallet CSV (580 MB)...")
    df = pd.read_csv(path)
    total_rows = len(df)
    labeled = df[df["class"].isin([1, 2, "1", "2"])].copy()
    labeled["y"] = (labeled["class"].astype(str) == "1").astype(int)
    print(f"[ELLIPTIC++ ACTORS] Total rows={total_rows} | Labeled rows={len(labeled)} (illicit={int(labeled['y'].sum())}, licit={int((labeled['y']==0).sum())})")

    # STRICT temporal split + drop block-height leakage columns!
    tr_df = labeled[labeled["Time step"] <= 30].copy()
    va_df = labeled[(labeled["Time step"] >= 31) & (labeled["Time step"] <= 34)].copy()
    te_raw = labeled[labeled["Time step"] >= 35].copy()

    # ADDRESS-DISJOINT test set (prevents wallet identity memorization leakage!)
    seen_addrs = set(tr_df["address"].astype(str)) | set(va_df["address"].astype(str))
    te_disjoint = te_raw[~te_raw["address"].astype(str).isin(seen_addrs)].copy()
    overlap_removed = len(te_raw) - len(te_disjoint)
    print(f"[ELLIPTIC++ ACTORS] Removed {overlap_removed} overlapping test rows (strict address-disjoint test n={len(te_disjoint)}, illicit={int(te_disjoint['y'].sum())}).")

    full_cols = [c for c in labeled.columns if c not in ACTOR_LEAKAGE_COLS and c != "y"]
    live_cols = [c for c in LIVE_BTC_ACTOR_FEATURES if c in labeled.columns]

    spw = float((len(tr_df) - tr_df["y"].sum()) / max(tr_df["y"].sum(), 1))

    # 1) Full non-leakage Bitcoin Actor XGBoost
    def _clean(frame, cols):
        return frame[cols].replace([np.inf, -np.inf], np.nan).to_numpy(dtype=np.float32)

    X_tr_f, y_tr = _clean(tr_df, full_cols), tr_df["y"].to_numpy()
    X_va_f, y_va = _clean(va_df, full_cols), va_df["y"].to_numpy()
    X_te_f, y_te = _clean(te_disjoint, full_cols), te_disjoint["y"].to_numpy()

    actor_xgb = xgb.XGBClassifier(
        n_estimators=600, max_depth=6, learning_rate=0.05,
        subsample=0.85, colsample_bytree=0.85, min_child_weight=5,
        reg_alpha=0.3, reg_lambda=2.0, scale_pos_weight=spw,
        eval_metric="aucpr", early_stopping_rounds=35,
        random_state=42, n_jobs=-1, tree_method="hist",
    )
    actor_xgb.fit(X_tr_f, y_tr, eval_set=[(X_va_f, y_va)], verbose=False)
    af_va = actor_xgb.predict_proba(X_va_f)[:, 1]
    af_te = actor_xgb.predict_proba(X_te_f)[:, 1]
    af_thr = _best_f1_threshold(y_va, af_va)
    af_metrics = _eval_binary(y_te, af_te, af_thr)
    af_metrics["top_shap_features"] = _top_shap_importance(
        actor_xgb, pd.DataFrame(X_te_f[:5000], columns=full_cols), full_cols
    )
    af_out = MODELS_DIR / "elliptic_pp_actors_full_xgb.json"
    actor_xgb.save_model(str(af_out))
    print(f"[ACTORS FULL XGB] Disjoint Test -> ROC-AUC={af_metrics['roc_auc']} PR-AUC={af_metrics['pr_auc']} F1={af_metrics['f1']} Prec={af_metrics['precision']} Rec={af_metrics['recall']} (thr={af_thr})")

    # 2) ZERO-SKEW LIVE Bitcoin Wallet XGBoost + PyTorch Residual MLP Ensemble!
    X_tr_l = _clean(tr_df, live_cols)
    X_va_l = _clean(va_df, live_cols)
    X_te_l = _clean(te_disjoint, live_cols)

    btc_live_xgb = xgb.XGBClassifier(
        n_estimators=600, max_depth=6, learning_rate=0.05,
        subsample=0.85, colsample_bytree=0.85, min_child_weight=5,
        reg_alpha=0.3, reg_lambda=2.0, scale_pos_weight=spw,
        eval_metric="aucpr", early_stopping_rounds=35,
        random_state=42, n_jobs=-1, tree_method="hist",
    )
    btc_live_xgb.fit(X_tr_l, y_tr, eval_set=[(X_va_l, y_va)], verbose=False)
    bl_va = btc_live_xgb.predict_proba(X_va_l)[:, 1]
    bl_te = btc_live_xgb.predict_proba(X_te_l)[:, 1]
    bl_thr = _best_f1_threshold(y_va, bl_va)
    bl_metrics = _eval_binary(y_te, bl_te, bl_thr)
    bl_metrics["top_shap_features"] = _top_shap_importance(
        btc_live_xgb, pd.DataFrame(X_te_l[:5000], columns=live_cols), live_cols
    )
    bl_xgb_out = MODELS_DIR / "btc_live_xgb.json"
    btc_live_xgb.save_model(str(bl_xgb_out))
    print(f"[BTC LIVE XGB] Disjoint Test -> ROC-AUC={bl_metrics['roc_auc']} PR-AUC={bl_metrics['pr_auc']} F1={bl_metrics['f1']} Prec={bl_metrics['precision']} Rec={bl_metrics['recall']}")

    # PyTorch Residual MLP on LIVE Bitcoin features
    medians = np.nanmedian(X_tr_l, axis=0)
    medians = np.where(np.isfinite(medians), medians, 0.0).astype(np.float32)

    def _fill(a):
        return np.where(np.isfinite(a), a, medians).astype(np.float32)

    scaler = StandardScaler()
    X_tr_s = np.clip(scaler.fit_transform(_signed_log1p(_fill(X_tr_l))), -8.0, 8.0).astype(np.float32)
    X_va_s = np.clip(scaler.transform(_signed_log1p(_fill(X_va_l))), -8.0, 8.0).astype(np.float32)
    X_te_s = np.clip(scaler.transform(_signed_log1p(_fill(X_te_l))), -8.0, 8.0).astype(np.float32)

    mlp = ResidualFraudMLP(in_dim=len(live_cols), hidden_dim=128, dropout=0.25)
    opt = torch.optim.AdamW(mlp.parameters(), lr=1.5e-3, weight_decay=3e-4)
    epochs = 20
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([spw], dtype=torch.float32))

    x_tr_t = torch.from_numpy(X_tr_s)
    y_tr_t = torch.from_numpy(y_tr.astype(np.float32))
    x_va_t = torch.from_numpy(X_va_s)
    x_te_t = torch.from_numpy(X_te_s)

    best_vpr, best_st, best_ep = -1.0, None, 0
    bs = 1024
    print(f"[BTC LIVE MLP] Training Residual MLP ({epochs} epochs, {len(X_tr_s)} rows)...")
    for ep in range(1, epochs + 1):
        mlp.train()
        perm = torch.randperm(len(x_tr_t))
        for i in range(0, len(x_tr_t), bs):
            idx = perm[i:i + bs]
            opt.zero_grad()
            loss = loss_fn(mlp(x_tr_t[idx]), y_tr_t[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(mlp.parameters(), 2.0)
            opt.step()
        sched.step()
        mlp.eval()
        with torch.no_grad():
            vp = torch.sigmoid(mlp(x_va_t)).numpy()
            vpr = average_precision_score(y_va, vp)
            if vpr > best_vpr:
                best_vpr, best_ep = vpr, ep
                best_st = {k: v.clone() for k, v in mlp.state_dict().items()}

    mlp.load_state_dict(best_st)
    mlp.eval()
    with torch.no_grad():
        mlp_va = torch.sigmoid(mlp(x_va_t)).numpy()
        mlp_te = torch.sigmoid(mlp(x_te_t)).numpy()
    mlp_thr = _best_f1_threshold(y_va, mlp_va)
    mlp_metrics = _eval_binary(y_te, mlp_te, mlp_thr)
    mlp_metrics["best_val_pr_auc"] = round(float(best_vpr), 4)
    mlp_metrics["best_epoch"] = int(best_ep)

    bl_mlp_out = MODELS_DIR / "btc_live_mlp.pt"
    torch.save({
        "state_dict": best_st,
        "in_dim": len(live_cols),
        "hidden_dim": 128,
        "features": live_cols,
        "medians": [float(v) for v in medians],
        "scaler_mean": [float(v) for v in scaler.mean_],
        "scaler_scale": [float(v) for v in scaler.scale_],
        "threshold": mlp_thr,
    }, str(bl_mlp_out))
    print(f"[BTC LIVE MLP] Disjoint Test -> ROC-AUC={mlp_metrics['roc_auc']} PR-AUC={mlp_metrics['pr_auc']} F1={mlp_metrics['f1']}")

    # Live BTC Ensemble (0.65 XGB + 0.35 MLP)
    ens_va = 0.65 * bl_va + 0.35 * mlp_va
    ens_te = 0.65 * bl_te + 0.35 * mlp_te
    ens_thr = _best_f1_threshold(y_va, ens_va)
    ens_metrics = _eval_binary(y_te, ens_te, ens_thr)
    print(f"[BTC LIVE ENSEMBLE] Disjoint Test -> ROC-AUC={ens_metrics['roc_auc']} PR-AUC={ens_metrics['pr_auc']} F1={ens_metrics['f1']} Prec={ens_metrics['precision']} Rec={ens_metrics['recall']}")

    return {
        "dataset": "Elliptic++ Actors / Bitcoin Wallets (wallets_features_classes_combined.csv)",
        "total_rows": int(total_rows),
        "labeled_rows": int(len(labeled)),
        "overlapping_test_rows_removed": int(overlap_removed),
        "disjoint_test_rows": int(len(te_disjoint)),
        "disjoint_test_illicit": int(y_te.sum()),
        "leakage_columns_dropped": sorted(ACTOR_LEAKAGE_COLS),
        "split_strategy": "Strict chronological (train 1-30, val 31-34, test 35-49) + ADDRESS-DISJOINT test + block-height cols dropped",
        "full_actor_xgb": {"artifact": af_out.name, "feature_count": len(full_cols), "metrics": af_metrics},
        "live_btc_xgb": {"artifact": bl_xgb_out.name, "feature_count": len(live_cols), "features": live_cols, "threshold": bl_thr, "metrics": bl_metrics},
        "live_btc_mlp": {"artifact": bl_mlp_out.name, "threshold": mlp_thr, "metrics": mlp_metrics},
        "live_btc_ensemble": {"weights": {"xgboost_live": 0.65, "residual_mlp": 0.35}, "threshold": ens_thr, "metrics": ens_metrics},
    }


def main():
    report = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "xgboost_version": xgb.__version__,
        "torch_version": torch.__version__,
        "elliptic_pp_transactions": train_elliptic_pp_transactions(),
        "elliptic_pp_actors": train_elliptic_pp_actors(),
    }
    out = MODELS_DIR / "elliptic_pp_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved Elliptic++ evaluation report to {out}")


if __name__ == "__main__":
    main()
