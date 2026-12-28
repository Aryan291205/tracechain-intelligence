# ML Model Evaluation Report — TRACECHAIN INTELLIGENCE

Trained using [train_models.py](../backend/app/ml/train_models.py) with **XGBoost 3.5.0** and **native exact TreeSHAP** (`pred_contribs=True`). No synthetic labels used for supervised evaluation.

## 1. Ethereum Fraud Detection Dataset (`vagifa/ethereum-frauddetection-dataset`)
- **Total rows:** 9,841 labeled accounts (22.14% fraudulent, `scale_pos_weight = 3.516`)

| Model | Features | ROC-AUC | PR-AUC | F1 | Precision | Recall | Confusion Matrix (Test n=1,969) |
|---|---|---|---|---|---|---|---|
| **Full Benchmark (`eth_fraud_full_xgb.json`)** | 38 numeric | **0.9983** *(5-fold CV: 0.9988)* | **0.9949** *(5-fold CV: 0.9964)* | **0.9710** *(5-fold CV: 0.9721)* | **0.9813** | **0.9610** | TN=1525, FP=8, FN=17, TP=419 (`thr=0.40`) |
| **Live Production (`eth_live_xgb.json`)** *(zero train/serve skew)* | 17 live-computable | **0.9971** | **0.9911** | **0.9563** | **0.9585** | **0.9541** | TN=1515, FP=18, FN=20, TP=416 (`thr=0.47`) |

Top TreeSHAP features (`eth_live_xgb.json`): `Total ERC20 tnxs` (3.73), `Time Diff between first and last (Mins)` (1.44), `Unique Received From Addresses` (1.16), `avg val received` (0.72), `total transactions` (0.53).

## 2. Elliptic Bitcoin Transactions Dataset (`ellipticco/elliptic-data-set`)
- **Total transactions:** 203,769 (46,564 labeled: 4,545 illicit, 42,019 licit; 157,205 unknown excluded)
- **Split strategy:** **Strict chronological split** — train on timesteps **1–34** (29,894 rows), test on timesteps **35–49** (16,670 rows, 1,083 illicit) — **zero future leakage**
- **Class imbalance weight:** `scale_pos_weight = 7.635`

| Threshold | ROC-AUC | PR-AUC | F1 | Precision | Recall | Confusion Matrix (Test n=16,670) |
|---|---|---|---|---|---|---|
| `0.50` (standard) | **0.9311** | **0.8001** | 0.7815 | 0.8344 | 0.7350 | TN=15429, FP=158, FN=287, TP=796 |
| `0.90` (F1-tuned) | **0.9311** | **0.8001** | **0.8242** | **0.9784** | 0.7119 | TN=15570, FP=17, FN=312, TP=771 |

## 3. PyTorch Deep Learning & Ensemble Results (`train_neural.py`, PyTorch 2.16.0+cpu)

| Model | Dataset & Split | ROC-AUC | PR-AUC | F1 | Precision | Recall |
|---|---|---|---|---|---|---|
| **Residual Tabular MLP (`eth_live_mlp.pt`)** | Ethereum (17 live zero-skew features) | **0.9959** | **0.9876** | **0.9395** | **0.9730** | **0.9083** |
| **Live Ensemble (`0.65 XGB + 0.35 MLP`)** *(active live!)* | Ethereum (17 live zero-skew features) | **0.9970** | **0.9907** | **0.9508** | **0.9713** | **0.9312** |
| **2-Layer GraphSAGE GNN (`elliptic_btc_gnn.pt`)** | Elliptic BTC (**203,769 nodes × 234,355 edges**, train `1–30`, val `31–34`, test `35–49`) | **0.8900** | 0.4408 *(val: 0.9529)* | 0.5212 | — | — |
| **Elliptic Ensemble (`0.70 XGB + 0.30 GNN`)** | Elliptic BTC untouched temporal test (`35–49`) | **0.9300** | **0.7933** | **0.8186** | **0.9434** | **0.7230** |

> **Honest Research Finding (Elliptic Timestep 43 Shift):** The GraphSAGE GNN achieves **`0.9529` validation PR-AUC** on timesteps `31–34`, then experiences classic darknet-market distribution shift after timestep 43 (well-documented in Elliptic literature). Engineered-feature XGBoost stays stronger out-of-distribution (`PR-AUC 0.8001`), while adding the GNN boosts ensemble recall (`0.7119 → 0.7230`).

## 4. Elliptic++ Full Dataset Results (`train_elliptic_pp.py`, **2.1 GB real Google Drive data**)

### A. Elliptic++ Transactions (`182` features = +17 new BTC domain features, `203,769` nodes × `234,355` edges)
*Strict chronological split: train `1–30`, val `31–34` (early stop + blend/threshold tuning), untouched test `35–49`:*

| Model | ROC-AUC | PR-AUC | F1 | Precision | Recall |
|---|---|---|---|---|---|
| **XGBoost (182 features)** (`elliptic_pp_tx_xgb.json`) | **0.9085** | 0.7711 | 0.7569 | 0.8239 | 0.6999 |
| **PyTorch 2-Layer GraphSAGE GNN** (`elliptic_pp_tx_gnn.pt`) | **0.8943** *(+0.0043 vs v1)* | 0.3788 *(val: 0.9462)* | 0.5218 | — | — |
| **Val-Tuned Ensemble (`0.85 XGB + 0.15 GNN`)** | **0.9079** | **0.7739** *(+0.0028)* | **0.7763** *(+0.0194)* | **0.8496** *(+0.0257)* | **0.7147** *(+0.0148)* |

> Adding GraphSAGE GNN to XGBoost improved **PR-AUC, F1, Precision, AND Recall simultaneously** on Elliptic++ Transactions!

### B. Elliptic++ Actors / Real Bitcoin Wallets (`1,268,260` rows, `367,472` labeled, `28,601` illicit)
*Strict zero-leakage protocol: **block-height proxy columns dropped**, chronological split (`1–30 / 31–34 / 35–49`), and **7,460 overlapping test addresses REMOVED** (`n=114,345` completely unseen future wallets, `8,519` illicit = `7.45%` base rate):*

| Model | Features | ROC-AUC | PR-AUC | F1 | Precision | Recall |
|---|---|---|---|---|---|---|
| **Full Actor XGBoost** (`elliptic_pp_actors_full_xgb.json`) | 51 non-leakage | **0.8691** | **0.4652** *(>6× random)* | **0.4666** | 0.4030 | 0.5538 |
| **Live BTC Actor XGBoost** (`btc_live_xgb.json`) *(active live!)* | 17 Mempool-live | **0.8164** | **0.2687** *(>3.6× random)* | **0.3470** | 0.3476 | 0.3464 |
| **Live BTC Residual MLP** (`btc_live_mlp.pt`) *(not deployed)* | 17 Mempool-live | 0.6545 | 0.1421 | 0.2210 | — | — |
| **Live BTC Blend (`0.65 XGB + 0.35 MLP`)** *(not deployed)* | 17 Mempool-live | 0.7934 | 0.2131 | 0.1971 | — | — |

> **Disciplined Model Selection:** Because the tabular MLP underperformed XGBoost on heavy-tailed UTXO wallet features (`0.6545` vs `0.8164` ROC-AUC), TRACECHAIN **deploys `btc_live_xgb.json` + exact TreeSHAP directly** for live Bitcoin wallets instead of forcing a weaker blend.

## 5. Responsible AI Notice
- Supervised scores prioritize wallets/transactions for **human analyst review only** — never proof of criminal intent or legal guilt.
- Applying `eth_live_xgb.json` to TRON uses behavioral feature mapping and is explicitly tagged `experimental` until TRON-native labeled datasets are trained.
