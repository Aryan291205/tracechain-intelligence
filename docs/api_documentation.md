# Multi-Chain Blockchain Adapters

All networks implement `BaseBlockchainAdapter` (`backend/app/blockchain/base_adapter.py`) and output normalized transaction records preserving native raw payloads and full provenance.

| Network | Chain Model | Validation | Live API Support | Status |
|---|---|---|---|---|
| **Ethereum (`ethereum`)** | Account / EVM | EIP-55 Keccak-256 checksum & format | JSON-RPC (`web3.py` / HTTPX) + Blockscout V2 / Etherscan V2 indexed history | **Phase 1 — Implemented** |
| **TRON (`tron`)** | Account / TVM | Base58Check (`T...`, double SHA-256 checksum) | TronGrid API (`TRX` + `TRC-20` USDT transfers) | **Phase 1 — Implemented** |
| **Bitcoin (`bitcoin`)** | UTXO | Base58Check (`1`/`3`) & Bech32 (`bc1`) | Optional public Mempool.space / Esplora read-only API | **Phase 2 — Implemented (Read-Only UTXO)** |
| **BNB Smart Chain (`bsc`)** | Account / EVM | EIP-55 checksum | EVM JSON-RPC (`bsc-rpc.publicnode.com` or custom) | **Phase 2 — Adapter Ready** |
| **Polygon (`polygon`)** | Account / EVM | EIP-55 checksum | EVM JSON-RPC (`polygon-bor-rpc.publicnode.com` or custom) | **Phase 2 — Adapter Ready** |
| **Solana (`solana`)** | Account / Instruction | Base58 32-byte pubkey length check | JSON-RPC `getSignaturesForAddress` (stubbed parser boundary) | **Phase 3 — Boundary Ready** |

## Failure & Data-Coverage Semantics

Adapters **never** masquerade API errors as empty histories. Every response explicitly classifies status as one of:
- `OK` (with `is_partial` flag if paginated/capped)
- `NO_TRANSACTIONS_FOUND`
- `PROVIDER_UNAVAILABLE`
- `RATE_LIMITED`
- `HISTORICAL_DATA_UNAVAILABLE`
- `INVALID_ADDRESS`
- `NETWORK_MISMATCH`

## Manual Configuration for Higher Live Rate Limits
1. **Ethereum**: Add a free `ETHERSCAN_API_KEY` (etherscan.io) or dedicated Alchemy/Infura `ETHEREUM_RPC_URL` in `.env`. Without keys, the adapter uses Blockscout public API + public Ethereum RPC (subject to shared rate limits).
2. **TRON**: Add a free `TRONGRID_API_KEY` (trongrid.io) in `.env`. Without a key, TronGrid free anonymous rate limits apply.
3. **Bitcoin**: Works with `https://mempool.space/api` out of the box (no key required) for read-only UTXO inspection.
