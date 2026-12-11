"""Deterministic synthetic FinPath dataset generator.

The generator is intentionally pure (no database, network, or wall-clock reads) so
the same seed always produces byte-identical data. It emits per-account bank CSV
statements, JSON reference files, and an all-transactions Parquet file.

Run it with::

    python -m finpath_core.synthetic --output-dir data/synthetic --users 100
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from finpath_core.fingerprint import clean_description
from finpath_core.parquet import write_parquet_file
from finpath_core.types import INR, quantize_inr

FIRST_NAMES = (
    "Aarav",
    "Ananya",
    "Arjun",
    "Diya",
    "Ishaan",
    "Kavya",
    "Kabir",
    "Meera",
    "Neha",
    "Rohan",
    "Priya",
    "Siddharth",
    "Sneha",
    "Vikram",
    "Aditi",
    "Rahul",
    "Pooja",
    "Nikhil",
    "Shreya",
    "Manish",
)

LAST_NAMES = (
    "Sharma",
    "Verma",
    "Patel",
    "Iyer",
    "Nair",
    "Gupta",
    "Reddy",
    "Mehta",
    "Joshi",
    "Singh",
    "Kulkarni",
    "Chatterjee",
    "Rao",
    "Desai",
    "Mishra",
)

INSTITUTIONS = ("HDFC Bank", "ICICI Bank", "State Bank of India", "Axis Bank", "Kotak Bank")

GROCERY_MERCHANTS = ("BigBasket", "Zepto", "Blinkit", "DMart", "Reliance Fresh")
DINING_MERCHANTS = ("Swiggy", "Zomato", "Third Wave Coffee", "Blue Tokai")
UTILITY_MERCHANTS = ("Airtel Postpaid", "Jio Fiber", "Tata Power", "BWSSB Water")
FUEL_MERCHANTS = ("Indian Oil", "HP Petrol Pump", "Shell Fuel")
SHOPPING_MERCHANTS = ("Amazon India", "Flipkart", "Myntra", "Decathlon")
SUBSCRIPTION_MERCHANTS = ("Netflix", "Spotify", "Google One", "Cult.fit")

ASSET_CLASSES = ("fixed_deposit", "gold", "real_estate", "epf_ppf")

#: Demo personas (spec §3). Users cycle through them deterministically by index,
#: so every generated dataset contains a mix: salaried professional, freelancer
#: with irregular multi-source income, family finance, retail investor, and a
#: young professional with subscriptions and a personal loan.
PERSONAS: tuple[str, ...] = (
    "salaried",
    "freelancer",
    "family",
    "investor",
    "young_professional",
)

#: Monthly salary range per salaried persona (freelancers earn per-invoice).
_SALARY_RANGES: dict[str, tuple[int, int]] = {
    "salaried": (55_000, 260_000),
    "family": (80_000, 320_000),
    "investor": (90_000, 280_000),
    "young_professional": (30_000, 90_000),
}


@dataclass(frozen=True)
class DemoInstrument:
    """A real security used by the demo portfolios.

    Only the *identity* of the security is real. Demo quantities, purchase
    dates and cost bases are synthetic (``SIMULATED_HOLDING_NOTE``) and market
    prices always come from the named provider at read/refresh time — the
    generator never emits a price series of its own.
    """

    symbol: str
    name: str
    asset_type: str
    provider: str
    provider_asset_id: str
    exchange: str
    currency: str
    cost_anchor: Decimal


SIMULATED_HOLDING_NOTE = (
    "Simulated demo position: quantity, purchase date and cost basis are "
    "synthetic. Market value uses stored provider prices when available and is "
    "shown as unavailable otherwise — never fabricated."
)

#: Real, provider-verified instruments. Coverage was checked against the live
#: APIs before enabling each row:
#: * Finnhub quotes — AAPL/MSFT/NVDA/VOO (US).
#: * Alpha Vantage GLOBAL_QUOTE — RELIANCE.BSE (BSE; free-tier quota applies).
#: * AMFI NAVAll — direct-plan growth scheme codes below.
#: * CoinGecko — bitcoin (USD quote, converted with Frankfurter FX).
DEPOSITORY_FREE_DEMO_INSTRUMENTS: tuple[DemoInstrument, ...] = (
    DemoInstrument("AAPL", "Apple Inc.", "equity", "finnhub", "AAPL", "NASDAQ", "USD", Decimal("190.00")),
    DemoInstrument(
        "MSFT", "Microsoft Corporation", "equity", "finnhub", "MSFT", "NASDAQ", "USD", Decimal("380.00")
    ),
    DemoInstrument(
        "NVDA", "NVIDIA Corporation", "equity", "finnhub", "NVDA", "NASDAQ", "USD", Decimal("95.00")
    ),
    DemoInstrument(
        "VOO", "Vanguard S&P 500 ETF", "etf", "finnhub", "VOO", "NYSE Arca", "USD", Decimal("480.00")
    ),
    DemoInstrument(
        "RELIANCE.BSE",
        "Reliance Industries Limited",
        "equity",
        "alpha_vantage",
        "RELIANCE.BSE",
        "BSE",
        "INR",
        Decimal("1180.00"),
    ),
    DemoInstrument(
        "122639",
        "Parag Parikh Flexi Cap Fund - Direct Plan - Growth",
        "mutual_fund",
        "amfi",
        "122639",
        "AMFI",
        "INR",
        Decimal("65.00"),
    ),
    DemoInstrument(
        "120505",
        "Axis Midcap Fund - Direct Plan - Growth",
        "mutual_fund",
        "amfi",
        "120505",
        "AMFI",
        "INR",
        Decimal("110.00"),
    ),
    DemoInstrument(
        "125497",
        "SBI Small Cap Fund - Direct Plan - Growth",
        "mutual_fund",
        "amfi",
        "125497",
        "AMFI",
        "INR",
        Decimal("165.00"),
    ),
    DemoInstrument(
        "118989",
        "HDFC Mid Cap Fund - Direct Plan - Growth",
        "mutual_fund",
        "amfi",
        "118989",
        "AMFI",
        "INR",
        Decimal("190.00"),
    ),
    DemoInstrument(
        "120716",
        "UTI Nifty 50 Index Fund - Direct Plan - Growth",
        "mutual_fund",
        "amfi",
        "120716",
        "AMFI",
        "INR",
        Decimal("145.00"),
    ),
    DemoInstrument(
        "BTC", "Bitcoin", "crypto", "coingecko", "bitcoin", "Crypto", "USD", Decimal("62000.00")
    ),
)

DEMO_INSTRUMENTS_BY_SYMBOL: dict[str, DemoInstrument] = {
    instrument.symbol: instrument for instrument in DEPOSITORY_FREE_DEMO_INSTRUMENTS
}

#: Persona-level instrument baskets, by real symbol. Quantities/costs are
#: synthetically generated below so every demo user gets a coherent portfolio.
_PERSONA_BASKETS: dict[str, tuple[str, ...]] = {
    "salaried": ("AAPL", "VOO", "122639", "125497"),
    "freelancer": ("MSFT", "NVDA", "120505", "118989"),
    "family": ("VOO", "RELIANCE.BSE", "122639", "120716"),
    "investor": ("AAPL", "NVDA", "VOO", "RELIANCE.BSE", "BTC", "125497", "118989"),
    "young_professional": ("NVDA", "VOO", "120716"),
}

#: Retained for callers that imported the previous names; both now refer to
#: real instruments, and no synthetic prices are generated.
SYNTHETIC_STOCKS: tuple[tuple[str, str, int], ...] = tuple(
    (inst.symbol, inst.name, int(inst.cost_anchor))
    for inst in DEPOSITORY_FREE_DEMO_INSTRUMENTS
    if inst.asset_type == "equity" and inst.currency == "INR"
)
SYNTHETIC_FUNDS: tuple[tuple[str, str, int], ...] = tuple(
    (inst.symbol, inst.name, int(inst.cost_anchor))
    for inst in DEPOSITORY_FREE_DEMO_INSTRUMENTS
    if inst.asset_type == "mutual_fund"
)
SYNTHETIC_US_STOCKS: tuple[tuple[str, str, int], ...] = tuple(
    (inst.symbol, inst.name, int(inst.cost_anchor))
    for inst in DEPOSITORY_FREE_DEMO_INSTRUMENTS
    if inst.asset_type in {"equity", "etf"} and inst.currency == "USD"
)

SYNTHETIC_MARKET_LICENSE = (
    "Demo identities are real securities, but holdings are simulated. No price "
    "is generated by FinPath; values come from the named market-data provider "
    "or are reported unavailable."
)


@dataclass(frozen=True)
class SyntheticDataset:
    """In-memory synthetic dataset with JSON-friendly records."""

    seed: int
    start_month: date
    end_month: date
    users: list[dict[str, Any]] = field(default_factory=list)
    accounts: list[dict[str, Any]] = field(default_factory=list)
    transactions: list[dict[str, Any]] = field(default_factory=list)
    assets: list[dict[str, Any]] = field(default_factory=list)
    liabilities: list[dict[str, Any]] = field(default_factory=list)
    statement_defects: list[dict[str, Any]] = field(default_factory=list)
    holdings: list[dict[str, Any]] = field(default_factory=list)
    market_prices: list[dict[str, Any]] = field(default_factory=list)
    injected: dict[str, int] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        """Return counts and provenance metadata for a manifest file."""
        return {
            "seed": self.seed,
            "start_month": self.start_month.isoformat(),
            "end_month": self.end_month.isoformat(),
            "users": len(self.users),
            "accounts": len(self.accounts),
            "transactions": len(self.transactions),
            "asset_valuations": len(self.assets),
            "liability_valuations": len(self.liabilities),
            "statement_rows": len(self.transactions) + len(self.statement_defects),
            "holdings": len(self.holdings),
            "market_prices": len(self.market_prices),
            "injected": dict(self.injected),
        }


def _month_sequence(end_month: date, months: int) -> list[date]:
    if months < 1:
        raise ValueError("months must be at least 1")
    end = date(end_month.year, end_month.month, 1)
    sequence: list[date] = []
    year, month = end.year, end.month
    for _ in range(months):
        sequence.append(date(year, month, 1))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return list(reversed(sequence))


def _money(rng: random.Random, low: int, high: int) -> Decimal:
    """Return a random rupee amount in ``[low, high]`` with 2 paise precision."""
    paise = rng.randint(low * 100, high * 100)
    return quantize_inr(Decimal(paise) / Decimal(100))


def _amount_text(amount: Decimal) -> str:
    return format(quantize_inr(amount), "f")


def _safe_day(rng: random.Random, month: date, low: int = 1, high: int = 28) -> date:
    return date(month.year, month.month, rng.randint(low, high))


def _add_transaction(
    rows: list[dict[str, Any]],
    *,
    user_key: str,
    account_key: str,
    transaction_date: date,
    direction: str,
    amount: Decimal,
    description: str,
    reference: str | None,
) -> None:
    rows.append(
        {
            "user_key": user_key,
            "account_key": account_key,
            "transaction_date": transaction_date.isoformat(),
            "direction": direction,
            "amount": _amount_text(amount),
            "currency": INR,
            "description_raw": description,
            "description_clean": clean_description(description),
            "reference_number": reference or "",
        }
    )


def _inject_duplicates(
    transactions: list[dict[str, Any]], *, duplicate_rate: float, seed: int
) -> int:
    """Append exact duplicate transactions so import dedup can be exercised."""
    if duplicate_rate <= 0 or not transactions:
        return 0
    if duplicate_rate > 1:
        raise ValueError("duplicate_rate must be between 0 and 1")
    rng = random.Random(seed ^ 0xD0D0)
    count = max(1, int(len(transactions) * duplicate_rate))
    count = min(count, len(transactions))
    for row in rng.sample(transactions, count):
        transactions.append(dict(row))
    return count


def _inject_statement_defects(
    transactions: list[dict[str, Any]],
    *,
    missing_rate: float,
    invalid_rate: float,
    seed: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Create unparseable statement rows without corrupting canonical ledger rows."""
    if not 0 <= missing_rate <= 1:
        raise ValueError("missing_value_rate must be between 0 and 1")
    if not 0 <= invalid_rate <= 1:
        raise ValueError("invalid_row_rate must be between 0 and 1")
    if not transactions:
        return [], {"missing_amount": 0, "missing_description": 0, "invalid_date": 0}

    rng = random.Random(seed ^ 0xDEFE)
    defects: list[dict[str, Any]] = []
    counts = {"missing_amount": 0, "missing_description": 0, "invalid_date": 0}

    missing_count = min(int(len(transactions) * missing_rate), len(transactions))
    for index, row in enumerate(rng.sample(transactions, missing_count)):
        kind = "missing_amount" if index % 2 == 0 else "missing_description"
        counts[kind] += 1
        defects.append(
            {
                "account_key": row["account_key"],
                "kind": kind,
                "date": row["transaction_date"],
                "description": ("" if kind == "missing_description" else "INJECTED MISSING AMOUNT"),
                "debit": "" if kind == "missing_amount" else "100.00",
                "credit": "",
                "reference": f"DEFECT-{index:04d}",
            }
        )

    invalid_count = min(int(len(transactions) * invalid_rate), len(transactions))
    for index, row in enumerate(rng.sample(transactions, invalid_count)):
        counts["invalid_date"] += 1
        defects.append(
            {
                "account_key": row["account_key"],
                "kind": "invalid_date",
                "date": "31/02/2026",
                "description": "INJECTED INVALID DATE",
                "debit": "250.00",
                "credit": "",
                "reference": f"DEFECT-INV-{index:04d}",
            }
        )

    return defects, counts


def _generate_investments(
    users: list[dict[str, Any]],
    month_sequence: list[date],
    *,
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate simulated holdings in real, provider-mapped instruments.

    No market price is generated: the second return value is always empty so
    the loader can never persist a fabricated price. Demo cost bases are
    synthetic but are anchored to plausible per-unit levels.
    """
    rng = random.Random(seed ^ 0x1A5E)
    holdings: list[dict[str, Any]] = []
    first_month = month_sequence[0]
    last_month = month_sequence[-1]
    anchor_day = date(last_month.year, last_month.month, 15)

    def _units(instrument: DemoInstrument) -> Decimal:
        if instrument.asset_type == "crypto":
            return (Decimal(rng.randint(10, 150)) / Decimal("1000")).quantize(
                Decimal("0.00000001")
            )
        if instrument.asset_type == "mutual_fund":
            return (Decimal(rng.randint(50, 900)) / Decimal("10")).quantize(
                Decimal("0.00000001")
            )
        if instrument.asset_type == "etf":
            return Decimal(rng.randint(2, 20))
        return Decimal(rng.randint(4, 90))

    def _purchase_date(instrument: DemoInstrument) -> date:
        # Buy dates stay inside the generated statement window and never in the
        # future, so historical valuation has a coherent holding period.
        span = max(1, (anchor_day - first_month).days)
        return first_month + timedelta(days=rng.randint(0, span))

    for user in users:
        user_key = str(user["user_key"])
        persona = str(user.get("persona") or "salaried")
        basket = _PERSONA_BASKETS.get(persona, _PERSONA_BASKETS["salaried"])
        for symbol in basket:
            instrument = DEMO_INSTRUMENTS_BY_SYMBOL[symbol]
            quantity = _units(instrument)
            variation = Decimal(str(round(rng.uniform(0.82, 1.12), 4)))
            average_cost = quantize_inr(instrument.cost_anchor * variation)
            purchased_at = _purchase_date(instrument)
            holdings.append(
                {
                    "user_key": user_key,
                    "symbol": instrument.symbol,
                    "isin": None,
                    "name": instrument.name,
                    "quantity": format(quantity, "f"),
                    "average_cost": _amount_text(average_cost),
                    "purchased_at": purchased_at.isoformat(),
                    "currency": instrument.currency,
                    "folio": (
                        f"FOLIO{rng.randint(100000, 999999)}"
                        if instrument.asset_type == "mutual_fund"
                        else None
                    ),
                    "scheme_code": (
                        instrument.provider_asset_id
                        if instrument.asset_type == "mutual_fund"
                        else None
                    ),
                    "asset_class": instrument.asset_type,
                    "provider": instrument.provider,
                    "provider_asset_id": instrument.provider_asset_id,
                    "exchange": instrument.exchange,
                    "provider_status": "active",
                    "is_simulated": True,
                    "notes": SIMULATED_HOLDING_NOTE,
                }
            )

    return holdings, []



def generate_dataset(
    *,
    num_users: int = 100,
    months: int = 12,
    seed: int = 42,
    end_month: date | None = None,
    duplicate_rate: float = 0.0,
    missing_value_rate: float = 0.0,
    invalid_row_rate: float = 0.0,
    include_investments: bool = False,
) -> SyntheticDataset:
    """Generate a deterministic synthetic dataset."""
    if num_users < 1:
        raise ValueError("num_users must be at least 1")
    rng = random.Random(seed)
    end = end_month or date.today().replace(day=1)
    month_sequence = _month_sequence(end, months)
    first_month = month_sequence[0]

    users: list[dict[str, Any]] = []
    accounts: list[dict[str, Any]] = []
    transactions: list[dict[str, Any]] = []
    assets: list[dict[str, Any]] = []
    liabilities: list[dict[str, Any]] = []

    for index in range(num_users):
        user_key = f"user-{index:03d}"
        persona = PERSONAS[index % len(PERSONAS)]
        first = FIRST_NAMES[index % len(FIRST_NAMES)]
        last = LAST_NAMES[(index * 7 + 3) % len(LAST_NAMES)]
        full_name = f"{first} {last}"
        email = f"{first.lower()}.{last.lower()}.{index:03d}@finpath.demo"
        users.append(
            {
                "user_key": user_key,
                "persona": persona,
                "email": email,
                "full_name": full_name,
                "base_currency": INR,
                "demo_password": "FinPath@1234",
            }
        )

        institution = INSTITUTIONS[index % len(INSTITUTIONS)]
        savings_key = f"{user_key}-savings"
        card_key = f"{user_key}-card"
        wallet_key = f"{user_key}-wallet"
        opening_savings = _money(rng, 25_000, 250_000)
        opening_date = first_month.isoformat()

        accounts.extend(
            [
                {
                    "account_key": savings_key,
                    "user_key": user_key,
                    "name": f"{first}'s Savings",
                    "account_type": "savings",
                    "institution_name": institution,
                    "masked_account_number": f"XXXX{rng.randint(1000, 9999)}",
                    "currency": INR,
                    "opening_balance": _amount_text(opening_savings),
                    "opening_balance_date": opening_date,
                },
                {
                    "account_key": card_key,
                    "user_key": user_key,
                    "name": f"{first}'s Credit Card",
                    "account_type": "credit_card",
                    "institution_name": institution,
                    "masked_account_number": f"XXXX{rng.randint(1000, 9999)}",
                    "currency": INR,
                    "opening_balance": "0.0000",
                    "opening_balance_date": opening_date,
                },
                {
                    "account_key": wallet_key,
                    "user_key": user_key,
                    "name": "UPI Wallet",
                    "account_type": "wallet",
                    "institution_name": "Paytm",
                    "masked_account_number": None,
                    "currency": INR,
                    "opening_balance": "500.0000",
                    "opening_balance_date": opening_date,
                },
            ]
        )

        monthly_salary = (
            _money(rng, *_SALARY_RANGES[persona]) if persona in _SALARY_RANGES else Decimal("0")
        )
        rent = _money(rng, 12_000, 48_000)
        card_payment = Decimal("0")

        # Term loans by persona (credit cards are accounts, never liabilities).
        loans: list[dict[str, Any]] = []

        def _loan(name: str, liability_type: str, lo: int, hi: int, decay: str) -> dict[str, Any]:
            return {
                "name": name,
                "liability_type": liability_type,
                "principal": _money(rng, lo, hi),
                "rate": quantize_inr(Decimal(rng.uniform(7.5, 13.0))),
                "emi": _money(rng, 5_000, 55_000),
                "decay": Decimal(decay),
            }

        if persona in ("salaried", "family"):
            loans.append(_loan("Home Loan", "home_loan", 800_000, 6_000_000, "0.008"))
        if persona == "family":
            loans.append(_loan("Education Loan", "education_loan", 300_000, 1_500_000, "0.012"))
        if persona == "young_professional" or (persona == "freelancer" and rng.random() < 0.5):
            loans.append(_loan("Personal Loan", "personal_loan", 200_000, 1_000_000, "0.02"))

        for month_index, month in enumerate(month_sequence):
            reference_seq = index * 100_000 + month_index * 1_000

            if persona == "freelancer":
                # Irregular income: 1-3 client invoices of varying size.
                for invoice in range(rng.randint(1, 3)):
                    _add_transaction(
                        transactions,
                        user_key=user_key,
                        account_key=savings_key,
                        transaction_date=_safe_day(rng, month, 1, 20),
                        direction="credit",
                        amount=_money(rng, 20_000, 180_000),
                        description=f"CLIENT PAYMENT INV-{reference_seq + 1 + invoice}",
                        reference=f"INV{reference_seq + 1 + invoice:09d}",
                    )
            else:
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month, 1, 2),
                    direction="credit",
                    amount=monthly_salary,
                    description=f"SALARY CREDIT - {institution.upper()} SALARY",
                    reference=f"UTR{reference_seq + 1:09d}",
                )
                if persona == "family" and month_index % 3 == 2:
                    _add_transaction(
                        transactions,
                        user_key=user_key,
                        account_key=savings_key,
                        transaction_date=_safe_day(rng, month, 10, 15),
                        direction="credit",
                        amount=_money(rng, 500, 4_000),
                        description="INTEREST CREDIT - SAVINGS ACCOUNT",
                        reference=f"INT{reference_seq + 40:09d}",
                    )
                if persona == "investor" and month_index % 3 == 2:
                    _add_transaction(
                        transactions,
                        user_key=user_key,
                        account_key=savings_key,
                        transaction_date=_safe_day(rng, month, 10, 20),
                        direction="credit",
                        amount=_money(rng, 2_000, 25_000),
                        description="DIVIDEND CREDIT - DEMO EQUITY ETF",
                        reference=f"DIV{reference_seq + 41:09d}",
                    )
            _add_transaction(
                transactions,
                user_key=user_key,
                account_key=savings_key,
                transaction_date=_safe_day(rng, month, 2, 5),
                direction="debit",
                amount=rent,
                description="NEFT DR RENT PAYMENT LANDLORD",
                reference=f"UTR{reference_seq + 2:09d}",
            )

            for merchant in rng.sample(GROCERY_MERCHANTS, k=rng.randint(2, 4)):
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month),
                    direction="debit",
                    amount=_money(rng, 250, 4_500),
                    description=f"UPI-{merchant.upper()}-{rng.randint(100000, 999999)}",
                    reference=f"UPI{reference_seq + rng.randint(10, 900):09d}",
                )

            for merchant in rng.sample(DINING_MERCHANTS, k=rng.randint(1, 3)):
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=card_key,
                    transaction_date=_safe_day(rng, month),
                    direction="debit",
                    amount=_money(rng, 150, 2_600),
                    description=f"{merchant.upper()} ORDER {rng.randint(1000, 9999)}",
                    reference=f"TXN{reference_seq + rng.randint(10, 900):09d}",
                )

            _add_transaction(
                transactions,
                user_key=user_key,
                account_key=savings_key,
                transaction_date=_safe_day(rng, month, 5, 12),
                direction="debit",
                amount=_money(rng, 500, 3_500),
                description=f"BILLPAY {rng.choice(UTILITY_MERCHANTS).upper()}",
                reference=f"BILL{reference_seq + 3:09d}",
            )
            _add_transaction(
                transactions,
                user_key=user_key,
                account_key=card_key,
                transaction_date=_safe_day(rng, month, 8, 20),
                direction="debit",
                amount=_money(rng, 800, 4_000),
                description=f"FUEL {rng.choice(FUEL_MERCHANTS).upper()}",
                reference=f"POS{reference_seq + 4:09d}",
            )
            if rng.random() < 0.6:
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=card_key,
                    transaction_date=_safe_day(rng, month),
                    direction="debit",
                    amount=_money(rng, 600, 12_000),
                    description=f"{rng.choice(SHOPPING_MERCHANTS).upper()} PURCHASE",
                    reference=f"TXN{reference_seq + rng.randint(10, 900):09d}",
                )

            _add_transaction(
                transactions,
                user_key=user_key,
                account_key=card_key,
                transaction_date=_safe_day(rng, month, 1, 7),
                direction="debit",
                amount=_money(rng, 149, 1_499),
                description=f"{rng.choice(SUBSCRIPTION_MERCHANTS).upper()} SUBSCRIPTION",
                reference=f"SUB{reference_seq + 5:09d}",
            )

            if card_payment > 0:
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month, 15, 20),
                    direction="debit",
                    amount=card_payment,
                    description="CREDIT CARD BILL PAYMENT",
                    reference=f"CCPAY{reference_seq + 6:09d}",
                )
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=card_key,
                    transaction_date=_safe_day(rng, month, 15, 20),
                    direction="credit",
                    amount=card_payment,
                    description="PAYMENT RECEIVED - THANK YOU",
                    reference=f"CCPAY{reference_seq + 6:09d}",
                )
            card_payment = _money(rng, 2_000, 18_000)

            # Wallet top-ups and small UPI spends keep the wallet history realistic.
            _add_transaction(
                transactions,
                user_key=user_key,
                account_key=wallet_key,
                transaction_date=_safe_day(rng, month, 3, 10),
                direction="credit",
                amount=_money(rng, 500, 5_000),
                description="UPI WALLET TOPUP FROM SAVINGS",
                reference=f"WLT{reference_seq + 7:09d}",
            )
            wallet_merchant = rng.choice(("CHAI POINT", "METRO CARD", "LOCAL KIRANA"))
            _add_transaction(
                transactions,
                user_key=user_key,
                account_key=wallet_key,
                transaction_date=_safe_day(rng, month),
                direction="debit",
                amount=_money(rng, 50, 700),
                description=f"UPI-{wallet_merchant}",
                reference=f"WLT{reference_seq + 8:09d}",
            )

            # Persona-specific recurring outflows/inflows.
            for loan in loans:
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month, 1, 5),
                    direction="debit",
                    amount=loan["emi"],
                    description=f"{loan['name'].upper()} EMI",
                    reference=f"EMI{reference_seq + 50:09d}",
                )
            if persona == "family":
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month, 3, 8),
                    direction="debit",
                    amount=_money(rng, 8_000, 30_000),
                    description="SCHOOL FEES PAYMENT",
                    reference=f"EDU{reference_seq + 51:09d}",
                )
                if month_index % 3 == 0:
                    _add_transaction(
                        transactions,
                        user_key=user_key,
                        account_key=savings_key,
                        transaction_date=_safe_day(rng, month, 5, 10),
                        direction="debit",
                        amount=_money(rng, 6_000, 25_000),
                        description="INSURANCE PREMIUM - FAMILY POLICY",
                        reference=f"INS{reference_seq + 52:09d}",
                    )
            elif persona == "freelancer" and rng.random() < 0.7:
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month, 5, 12),
                    direction="debit",
                    amount=_money(rng, 1_000, 8_000),
                    description="SOFTWARE SUBSCRIPTION - BUSINESS TOOLS",
                    reference=f"SAAS{reference_seq + 53:09d}",
                )
            elif persona == "investor" and rng.random() < 0.3:
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month, 15, 25),
                    direction="credit",
                    amount=_money(rng, 5_000, 60_000),
                    description="STOCK SALE PROCEEDS - DEMO BROKER",
                    reference=f"SALE{reference_seq + 54:09d}",
                )
            elif persona == "young_professional":
                _add_transaction(
                    transactions,
                    user_key=user_key,
                    account_key=savings_key,
                    transaction_date=_safe_day(rng, month, 1, 7),
                    direction="debit",
                    amount=_money(rng, 149, 1_499),
                    description=f"{rng.choice(SUBSCRIPTION_MERCHANTS).upper()} SUBSCRIPTION",
                    reference=f"SUB{reference_seq + 55:09d}",
                )

        # A fixed deposit and gold holding, revalued monthly.
        fd_principal = _money(rng, 50_000, 500_000)
        gold_grams = Decimal(rng.randint(5, 120))
        gold_rate = _money(rng, 5_800, 7_400)
        for month_index, month in enumerate(month_sequence):
            fd_value = quantize_inr(
                fd_principal
                * (Decimal("1") + Decimal("0.065") * Decimal(month_index) / Decimal(12))
            )
            gold_value = quantize_inr(
                gold_grams * gold_rate * (Decimal("1") + Decimal(rng.randint(-4, 6)) / Decimal(100))
            )
            for asset_class, name, value in (
                ("fixed_deposit", "Emergency Fixed Deposit", fd_value),
                ("gold", "Gold Jewellery", gold_value),
            ):
                assets.append(
                    {
                        "user_key": user_key,
                        "name": name,
                        "asset_class": asset_class,
                        "current_value": _amount_text(value),
                        "currency": INR,
                        "valuation_date": date(month.year, month.month, 28).isoformat(),
                    }
                )

        # Monthly liability snapshots for the persona's term loans.
        for loan in loans:
            for month_index, month in enumerate(month_sequence):
                outstanding = quantize_inr(
                    loan["principal"] - loan["principal"] * loan["decay"] * Decimal(month_index)
                )
                liabilities.append(
                    {
                        "user_key": user_key,
                        "name": loan["name"],
                        "liability_type": loan["liability_type"],
                        "principal_outstanding": _amount_text(max(outstanding, Decimal("0"))),
                        "interest_rate_annual": format(loan["rate"], "f"),
                        "emi_amount": _amount_text(loan["emi"]),
                        "currency": INR,
                        "as_of_date": date(month.year, month.month, 28).isoformat(),
                    }
                )

    statement_defects, injected = _inject_statement_defects(
        transactions,
        missing_rate=missing_value_rate,
        invalid_rate=invalid_row_rate,
        seed=seed,
    )
    injected["duplicates"] = _inject_duplicates(
        transactions, duplicate_rate=duplicate_rate, seed=seed
    )

    holdings: list[dict[str, Any]] = []
    market_prices: list[dict[str, Any]] = []
    if include_investments:
        holdings, market_prices = _generate_investments(users, month_sequence, seed=seed)

    return SyntheticDataset(
        seed=seed,
        start_month=first_month,
        end_month=date(end.year, end.month, 1),
        users=users,
        accounts=accounts,
        transactions=transactions,
        assets=assets,
        liabilities=liabilities,
        statement_defects=statement_defects,
        holdings=holdings,
        market_prices=market_prices,
        injected=injected,
    )


def _write_json(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(records, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def _write_statements(dataset: SyntheticDataset, directory: Path) -> int:
    directory.mkdir(parents=True, exist_ok=True)
    by_account: dict[str, list[dict[str, Any]]] = {}
    defects_by_account: dict[str, list[dict[str, Any]]] = {}
    for row in dataset.transactions:
        by_account.setdefault(str(row["account_key"]), []).append(row)
    for defect in dataset.statement_defects:
        defects_by_account.setdefault(str(defect["account_key"]), []).append(defect)

    for account_key in sorted(set(by_account) | set(defects_by_account)):
        rows = by_account.get(account_key, [])
        path = directory / f"{account_key}.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Date", "Description", "Debit", "Credit", "Reference"])
            for row in sorted(rows, key=lambda item: (item["transaction_date"], item["amount"])):
                amount = row["amount"]
                writer.writerow(
                    [
                        row["transaction_date"],
                        row["description_raw"],
                        amount if row["direction"] == "debit" else "",
                        amount if row["direction"] == "credit" else "",
                        row["reference_number"],
                    ]
                )
            for defect in defects_by_account.get(account_key, []):
                writer.writerow(
                    [
                        defect["date"],
                        defect["description"],
                        defect["debit"],
                        defect["credit"],
                        defect["reference"],
                    ]
                )
    return len(set(by_account) | set(defects_by_account))


def _write_csv(records: list[dict[str, Any]], path: Path) -> None:
    if not records:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(dict.fromkeys(key for row in records for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def write_dataset(
    dataset: SyntheticDataset,
    output_dir: Path,
    *,
    formats: tuple[str, ...] = ("csv", "json", "parquet"),
) -> dict[str, str]:
    """Write the dataset in the selected formats and return manifest paths.

    ``csv`` writes per-account statement files plus flat dataset tables, ``json``
    writes reference entities, and ``parquet`` writes the all-transactions table
    (plus holdings and prices when investments are enabled).
    """
    unknown = set(formats) - {"csv", "json", "parquet"}
    if unknown:
        raise ValueError(f"Unsupported output formats: {', '.join(sorted(unknown))}")

    output_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {"output_dir": str(output_dir)}
    statement_count = 0

    if "json" in formats:
        _write_json(dataset.users, output_dir / "users.json")
        _write_json(dataset.accounts, output_dir / "accounts.json")
        _write_json(dataset.assets, output_dir / "assets.json")
        _write_json(dataset.liabilities, output_dir / "liabilities.json")
        _write_json(dataset.holdings, output_dir / "holdings.json")
        _write_json(dataset.market_prices, output_dir / "market_prices.json")

    if "csv" in formats:
        statement_count = _write_statements(dataset, output_dir / "statements")
        _write_csv(dataset.users, output_dir / "users.csv")
        _write_csv(dataset.accounts, output_dir / "accounts.csv")
        _write_csv(dataset.transactions, output_dir / "transactions.csv")
        _write_csv(dataset.holdings, output_dir / "holdings.csv")
        _write_csv(dataset.market_prices, output_dir / "market_prices.csv")
        paths["statements_dir"] = str(output_dir / "statements")

    if "parquet" in formats:
        write_parquet_file(
            [dict(row) for row in dataset.transactions], output_dir / "transactions.parquet"
        )
        paths["transactions_parquet"] = str(output_dir / "transactions.parquet")
        if dataset.holdings:
            write_parquet_file(
                [dict(row) for row in dataset.holdings], output_dir / "holdings.parquet"
            )
            paths["holdings_parquet"] = str(output_dir / "holdings.parquet")
        if dataset.market_prices:
            write_parquet_file(
                [dict(row) for row in dataset.market_prices],
                output_dir / "market_prices.parquet",
            )
            paths["market_prices_parquet"] = str(output_dir / "market_prices.parquet")

    manifest = dataset.summary()
    manifest["formats"] = list(formats)
    if "csv" in formats:
        manifest["statement_files"] = statement_count
    paths["manifest"] = str(output_dir / "manifest.json")
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return paths


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for synthetic data generation."""
    parser = argparse.ArgumentParser(description="Generate deterministic FinPath synthetic data")
    parser.add_argument("--output-dir", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--users", type=int, default=100)
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end-month", type=date.fromisoformat, default=None)
    parser.add_argument("--duplicate-rate", type=float, default=0.0)
    parser.add_argument("--missing-rate", type=float, default=0.0)
    parser.add_argument("--invalid-rate", type=float, default=0.0)
    parser.add_argument("--include-investments", action="store_true")
    parser.add_argument(
        "--formats",
        default="csv,json,parquet",
        help="Comma-separated subset of csv,json,parquet",
    )
    args = parser.parse_args(argv)
    formats = tuple(item.strip().lower() for item in args.formats.split(",") if item.strip())

    dataset = generate_dataset(
        num_users=args.users,
        months=args.months,
        seed=args.seed,
        end_month=args.end_month,
        duplicate_rate=args.duplicate_rate,
        missing_value_rate=args.missing_rate,
        invalid_row_rate=args.invalid_rate,
        include_investments=args.include_investments,
    )
    paths = write_dataset(dataset, args.output_dir, formats=formats)
    summary = dataset.summary()
    print(json.dumps({"summary": summary, "paths": paths}, indent=2))
    return 0


__all__ = [
    "DEPOSITORY_FREE_DEMO_INSTRUMENTS",
    "DEMO_INSTRUMENTS_BY_SYMBOL",
    "DemoInstrument",
    "SIMULATED_HOLDING_NOTE",
    "SyntheticDataset",
    "generate_dataset",
    "main",
    "write_dataset",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
