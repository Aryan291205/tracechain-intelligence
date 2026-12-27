"""Publicly documented mainnet entity TagPack (clearly labeled PUBLIC_INTELLIGENCE).

Sources: Etherscan public labels, TronScan public tags, official protocol docs, OFAC SDN list.
Never mixes with DEMO_DATA and never implies customer identity from wallet labels.
"""
from sqlalchemy.orm import Session

from app.blockchain.registry import get_adapter_registry
from app.models.entities import VASP, VASPAddressLabel

PUBLIC_ENTITIES = [
    {
        "name": "Binance (Public Hot Wallet Ref)",
        "category": "Exchange",
        "jurisdiction": "Global",
        "fiu_ind_status": "Verify current FIU-IND registration status",
        "description": "Publicly labeled high-volume Binance hot wallet cluster (do NOT auto-expand through hot wallets).",
        "lawful_disclosure_contact": "https://www.binance.com/en/support/law-enforcement",
        "labels": [
            ("ethereum", "0x28c6c06298d514db089934071355e5743bf21d60", "hot_wallet", "Binance 14 Hot Wallet", "Etherscan Public Labels", "https://etherscan.io/address/0x28c6c06298d514db089934071355e5743bf21d60", "VERIFIED"),
            ("ethereum", "0x21a31ee1afc51d94c2efccaa2092ad1028285549", "hot_wallet", "Binance 15 Hot Wallet", "Etherscan Public Labels", "https://etherscan.io/address/0x21a31ee1afc51d94c2efccaa2092ad1028285549", "VERIFIED"),
            ("tron", "TWd4WrZ9wn84f5x1hZhL4DHvk738ns5jwb", "hot_wallet", "Binance-Hot 7 (TRON)", "TronScan Public Labels", "https://tronscan.org/#/address/TWd4WrZ9wn84f5x1hZhL4DHvk738ns5jwb", "STRONGLY_SUPPORTED"),
        ],
    },
    {
        "name": "Coinbase (Public Hot Wallet Ref)",
        "category": "Exchange",
        "jurisdiction": "United States / Global",
        "fiu_ind_status": "Foreign VASP — Official LEA Portal",
        "description": "Publicly labeled Coinbase Exchange hot wallet.",
        "lawful_disclosure_contact": "https://www.coinbase.com/legal/law-enforcement",
        "labels": [
            ("ethereum", "0x71660c4005ba85c37ccec55d0c4493e66fe775d3", "hot_wallet", "Coinbase 1 Hot Wallet", "Etherscan Public Labels", "https://etherscan.io/address/0x71660c4005ba85c37ccec55d0c4493e66fe775d3", "VERIFIED"),
        ],
    },
    {
        "name": "Tether Operations (USDT Issuer)",
        "category": "Stablecoin Issuer",
        "jurisdiction": "Global",
        "fiu_ind_status": "Issuer Blacklist / Freeze Capable (Authorized LEA Only)",
        "description": "Official USDT token smart contracts. Tether maintains administrative freeze/blacklist authority upon valid lawful requests.",
        "lawful_disclosure_contact": "https://tether.to/en/law-enforcement/",
        "labels": [
            ("ethereum", "0xdac17f958d2ee523a2206206994597c13d831ec7", "token_contract", "USDT ERC-20 Contract", "Official Tether Documentation", "https://tether.to/en/supported-protocols", "VERIFIED"),
            ("tron", "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", "token_contract", "USDT TRC-20 Contract", "Official Tether Documentation", "https://tether.to/en/supported-protocols", "VERIFIED"),
        ],
    },
    {
        "name": "Circle (USDC Issuer)",
        "category": "Stablecoin Issuer",
        "jurisdiction": "United States / Global",
        "fiu_ind_status": "Issuer Blacklist / Freeze Capable (Authorized LEA Only)",
        "description": "Official USDC token smart contract. Circle supports lawful freeze requests through official channels.",
        "lawful_disclosure_contact": "https://www.circle.com/en/legal/law-enforcement",
        "labels": [
            ("ethereum", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "token_contract", "USDC ERC-20 Contract", "Official Circle Documentation", "https://developers.circle.com/stablecoins/usdc-on-main-networks", "VERIFIED"),
        ],
    },
    {
        "name": "Stargate Finance Bridge (LayerZero)",
        "category": "Bridge",
        "jurisdiction": "Decentralized Protocol",
        "fiu_ind_status": "Cross-Chain Bridge Router",
        "description": "Major omnichain stablecoin liquidity bridge (Ethereum <-> BSC/Polygon/Arbitrum/Optimism).",
        "lawful_disclosure_contact": None,
        "labels": [
            ("ethereum", "0x8731d54e9d02c286767d56ac03e8037c07e01e98", "bridge_contract", "Stargate Router (ETH)", "Stargate Official Docs", "https://stargateprotocol.gitbook.io/stargate/developers/contract-addresses/mainnet", "VERIFIED"),
        ],
    },
    {
        "name": "Across Protocol Bridge",
        "category": "Bridge",
        "jurisdiction": "Decentralized Protocol",
        "fiu_ind_status": "Cross-Chain Bridge SpokePool",
        "description": "Cross-chain optimistic bridge SpokePool contract on Ethereum mainnet.",
        "lawful_disclosure_contact": None,
        "labels": [
            ("ethereum", "0x5c7bcd6e7de5423a257d81b442095a1a6ced35c5", "bridge_contract", "Across SpokePool (ETH)", "Across Official Docs", "https://docs.across.to/reference/contract-addresses/mainnet-chain-id-1", "VERIFIED"),
        ],
    },
    {
        "name": "Wormhole Token Bridge",
        "category": "Bridge",
        "jurisdiction": "Decentralized Protocol",
        "fiu_ind_status": "Cross-Chain Bridge",
        "description": "Wormhole multi-chain token bridge contract linking Ethereum, Solana, Polygon, BSC, and others.",
        "lawful_disclosure_contact": None,
        "labels": [
            ("ethereum", "0x3ee18b2214aff97000d974cf647e7c347e8fa585", "bridge_contract", "Wormhole Token Bridge (ETH)", "Wormhole Official Docs", "https://wormhole.com/docs/build/reference/contract-addresses/", "VERIFIED"),
        ],
    },
    {
        "name": "Polygon PoS RootChain Bridge",
        "category": "Bridge",
        "jurisdiction": "Decentralized Protocol",
        "fiu_ind_status": "Cross-Chain Bridge",
        "description": "Official Ethereum <-> Polygon PoS RootChainManager bridge contract.",
        "lawful_disclosure_contact": None,
        "labels": [
            ("ethereum", "0xa0c68c638235ee32657e8f720a23cec1bfc77c77", "bridge_contract", "Polygon PoS RootChainManager", "Polygon Official Docs", "https://etherscan.io/address/0xa0c68c638235ee32657e8f720a23cec1bfc77c77", "VERIFIED"),
        ],
    },
    {
        "name": "Uniswap V3 SwapRouter",
        "category": "DEX",
        "jurisdiction": "Decentralized Protocol",
        "fiu_ind_status": "Non-Custodial DEX Contract",
        "description": "Uniswap V3 swap router — commonly used to swap stolen ERC-20 tokens before bridging or cashing out.",
        "lawful_disclosure_contact": None,
        "labels": [
            ("ethereum", "0xe592427a0aece92de3edee1f18e0157c05861564", "dex_contract", "Uniswap V3 SwapRouter", "Uniswap Official Docs", "https://docs.uniswap.org/contracts/v3/reference/deployments/ethereum-deployments", "VERIFIED"),
        ],
    },
    {
        "name": "Tornado Cash (High-Risk Mixer)",
        "category": "Mixer",
        "jurisdiction": "Sanctioned Smart Contract",
        "fiu_ind_status": "OFAC SDN Listed Mixing Protocol",
        "description": "Publicly sanctioned privacy mixer router. Interaction is a high-priority analyst review alert (does not by itself prove guilt).",
        "lawful_disclosure_contact": None,
        "labels": [
            ("ethereum", "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b", "mixer_contract", "Tornado Cash Router", "US Treasury OFAC SDN List", "https://etherscan.io/address/0xd90e2f925da726b50c4ed8d0fb90ad053324f31b", "VERIFIED"),
        ],
    },
]


def seed_public_intelligence(db: Session) -> int:
    """Idempotently loads publicly verified mainnet entity labels tagged PUBLIC_INTELLIGENCE."""
    reg = get_adapter_registry()
    added = 0
    for ent in PUBLIC_ENTITIES:
        vasp = db.query(VASP).filter(VASP.name == ent["name"]).first()
        if not vasp:
            vasp = VASP(
                name=ent["name"],
                category=ent["category"],
                jurisdiction=ent["jurisdiction"],
                fiu_ind_status=ent["fiu_ind_status"],
                description=ent["description"],
                lawful_disclosure_contact=ent["lawful_disclosure_contact"],
            )
            db.add(vasp)
            db.flush()

        for net, addr, addr_type, service, source, ref, vstatus in ent["labels"]:
            vres = reg.get(net).validate_address(addr)
            canonical = vres.canonical_address if vres.valid else addr.lower()
            exists = db.query(VASPAddressLabel).filter(
                VASPAddressLabel.network == net,
                VASPAddressLabel.canonical_address == canonical,
            ).first()
            if exists:
                continue
            db.add(VASPAddressLabel(
                vasp_id=vasp.id,
                wallet_address=vres.address if vres.valid else addr,
                canonical_address=canonical,
                network=net,
                address_type=addr_type,
                associated_service=service,
                source=source,
                source_reference=ref,
                verification_status=vstatus,
                confidence_basis=f"Published official address ({source}).",
                data_provenance="PUBLIC_INTELLIGENCE",
                notes="Publicly documented infrastructure address. Never expand recursive crawls blindly through shared hot wallets or token contracts.",
            ))
            added += 1
    db.commit()
    return added
