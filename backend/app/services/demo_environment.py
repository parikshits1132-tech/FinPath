"""Demo-environment loader: turn the synthetic generator into real, login-able data.

The generator in ``finpath_core.synthetic`` only emits files/dicts. This service
loads one deterministic dataset into the canonical tables so the dashboard shows
meaningful numbers for a real (demo) user:

- users (``is_demo=true``, ``@finpath.demo``, real Argon2 password hash)
- financial accounts (savings / credit_card / wallet; credit cards exist ONLY here)
- transactions with deterministic fingerprints, system-category keyword rules,
  and self-transfers (credit-card bill payments paired by reference) flagged so
  income/expense analytics exclude them
- latest asset/liability snapshots (the generator emits monthly valuations; the
  ``assets``/``liabilities`` tables hold current state, so the latest wins)
- budgets for the final month derived from actual spend, and goals derived from
  average monthly income
- optionally: holdings in real provider-mapped instruments. Quantities, cost
  bases and purchase dates are generated and flagged ``is_simulated``; prices
  come from the configured providers at refresh time (never from the generator)

Re-running with the same seed first deletes the generated demo users (cascade
removes their data) and recreates them: the operation is idempotent and never
touches non-demo accounts. Run it through ``app.jobs.seed_demo``; never in
production (the job refuses to run there).
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, cast
from uuid import NAMESPACE_DNS, UUID, uuid5

from finpath_core.categorisation import CategoryRule, classify
from finpath_core.fingerprint import compute_fingerprint, fingerprint_occurrence_key
from finpath_core.synthetic import SyntheticDataset, generate_dataset
from finpath_core.types import quantize_inr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.db.models import (
    Asset,
    Budget,
    CategorisationRule,
    DataSource,
    FinancialAccount,
    FinancialGoal,
    FinancialTransaction,
    HistoricalMarketPrice,
    ImportBatch,
    InvestmentHolding,
    InvestmentInstrument,
    Liability,
    MarketPrice,
    TransactionCategory,
    User,
)
from app.services.demo_market_data import refresh_demo_market_data
from app.services.networth import build_snapshots

logger = logging.getLogger("finpath.demoEnvironment")

SYNTHETIC_PROVIDER = "finpath-synthetic"
_DEMO_PASSWORD_FALLBACK = "FinPath@1234"

# Keyword (lowercase, contains-match) -> system category name. Lower priority
# numbers win; transfer rules come first so bill payments are never expenses.
_RULES: tuple[tuple[int, str, str], ...] = (
    (10, "credit card bill payment", "Self Transfer & Card Payment"),
    (11, "payment received - thank you", "Self Transfer & Card Payment"),
    (12, "wallet topup", "Self Transfer & Card Payment"),
    (20, "salary", "Salary"),
    (21, "rent payment", "Rent & Housing"),
    (22, "billpay", "Utilities & Bills"),
    (23, "fuel", "Fuel & Transport"),
    (24, "subscription", "Subscriptions & Entertainment"),
    (25, "bigbasket", "Groceries"),
    (26, "zepto", "Groceries"),
    (27, "blinkit", "Groceries"),
    (28, "dmart", "Groceries"),
    (29, "reliance fresh", "Groceries"),
    (30, "swiggy", "Dining & Food Delivery"),
    (31, "zomato", "Dining & Food Delivery"),
    (32, "third wave coffee", "Dining & Food Delivery"),
    (33, "blue tokai", "Dining & Food Delivery"),
    (34, "amazon india", "Shopping"),
    (35, "flipkart", "Shopping"),
    (36, "myntra", "Shopping"),
    (37, "decathlon", "Shopping"),
    (38, " order ", "Dining & Food Delivery"),
    (39, "client payment", "Freelance & Consulting"),
    (40, "dividend", "Interest & Dividends"),
    (41, "interest credit", "Interest & Dividends"),
    (42, "stock sale", "Other Income"),
    (43, "school fees", "Education"),
    (44, "insurance premium", "Insurance"),
    (45, "loan emi", "Loan EMI"),
)


def _dec(value: Any) -> Decimal:
    result: Decimal = quantize_inr(Decimal(str(value)))
    return result


def _round_to(value: Decimal, step: int) -> Decimal:
    return (value / Decimal(step)).to_integral_value(rounding="ROUND_HALF_UP") * Decimal(step)


def _shift_months(day: date, months: int) -> date:
    total = (day.year * 12 + (day.month - 1)) + months
    return date(total // 12, total % 12 + 1, 1)


async def _system_categories(session: AsyncSession) -> dict[str, TransactionCategory]:
    rows = (
        (
            await session.execute(
                select(TransactionCategory).where(
                    TransactionCategory.user_id.is_(None),
                    TransactionCategory.is_system.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    return {row.name: row for row in rows}


async def _synthetic_source(session: AsyncSession) -> DataSource | None:
    return (
        await session.execute(select(DataSource).where(DataSource.code == "finpath_synthetic"))
    ).scalar_one_or_none()


async def _load_user_finances(
    session: AsyncSession,
    *,
    dataset: SyntheticDataset,
    user_info: dict[str, Any],
    user: User,
    categories: dict[str, TransactionCategory],
    source: DataSource | None,
) -> dict[str, int]:
    """Load accounts, transactions, snapshots, budgets and goals for one user."""
    user_key = str(user_info["user_key"])
    counts: Counter[str] = Counter()

    # --- categorisation rules (per user, pointing at system categories) ---
    rules: list[CategoryRule] = []
    for priority, keyword, category_name in _RULES:
        category = categories.get(category_name)
        if category is None:  # pragma: no cover - seed migration guarantees these
            continue
        rule_row = CategorisationRule(
            user_id=user.id,
            priority=priority,
            keyword=keyword,
            match_type="contains",
            category_id=category.id,
            is_active=True,
        )
        session.add(rule_row)
        await session.flush()
        rules.append(
            CategoryRule(
                id=str(rule_row.id),
                keyword=keyword,
                match_type="contains",
                category_id=str(category.id),
                category_kind=category.kind,
                priority=priority,
                is_active=True,
            )
        )

    # --- accounts ---
    account_ids: dict[str, UUID] = {}
    own_accounts = [a for a in dataset.accounts if a["user_key"] == user_key]
    for spec in own_accounts:
        account = FinancialAccount(
            user_id=user.id,
            name=str(spec["name"]),
            account_type=str(spec["account_type"]),
            institution_name=spec.get("institution_name"),
            masked_account_number=spec.get("masked_account_number"),
            currency="INR",
            opening_balance=_dec(spec["opening_balance"]),
            opening_balance_date=date.fromisoformat(str(spec["opening_balance_date"])),
            is_active=True,
        )
        session.add(account)
        await session.flush()
        account_ids[str(spec["account_key"])] = account.id
        counts["accounts"] += 1

    # --- transactions (fingerprinted like a real statement import) ---
    own_rows = [r for r in dataset.transactions if r["user_key"] == user_key]
    # Pair credit-card bill payment legs (shared CCPAY reference) as one transfer.
    payment_refs = {
        str(r["reference_number"])
        for r in own_rows
        if str(r["reference_number"]).startswith("CCPAY")
    }
    occurrence: Counter[tuple[str, ...]] = Counter()
    monthly_income: defaultdict[tuple[int, int], Decimal] = defaultdict(Decimal)
    last_month_spend: defaultdict[UUID, Decimal] = defaultdict(Decimal)
    last_month = dataset.end_month
    rows_by_account: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in own_rows:
        account_id = account_ids[str(row["account_key"])]
        tx_date = date.fromisoformat(str(row["transaction_date"]))
        amount = _dec(row["amount"])
        direction = str(row["direction"])
        description_clean = str(row["description_clean"])
        reference = str(row["reference_number"] or "")
        fp_key = fingerprint_occurrence_key(
            transaction_date=tx_date,
            amount=amount,
            direction=direction,
            description_clean=description_clean,
            reference_number=reference or None,
            currency="INR",
        )
        occ_key = (str(row["account_key"]), *fp_key)
        occurrence_index = occurrence[occ_key]
        occurrence[occ_key] += 1
        fingerprint = compute_fingerprint(
            user_id=str(user.id),
            account_id=str(account_id),
            transaction_date=tx_date,
            amount=amount,
            direction=direction,
            description_clean=description_clean,
            reference_number=reference or None,
            occurrence_index=occurrence_index,
            currency="INR",
        )
        classification = classify(description_clean, rules)
        is_transfer = classification.is_transfer
        transfer_group = (
            uuid5(NAMESPACE_DNS, f"{user_key}:{reference}")
            if is_transfer and reference in payment_refs
            else None
        )
        session.add(
            FinancialTransaction(
                user_id=user.id,
                account_id=account_id,
                transaction_date=tx_date,
                direction=direction,
                amount=amount,
                currency="INR",
                description_raw=str(row["description_raw"]),
                description_clean=description_clean,
                reference_number=reference or None,
                category_id=UUID(classification.category_id)
                if classification.category_id
                else None,
                categorisation_source=classification.categorisation_source,
                is_transfer=is_transfer,
                transfer_group_id=transfer_group,
                fingerprint=fingerprint,
            )
        )
        counts["transactions"] += 1
        rows_by_account[str(row["account_key"])].append(row)
        if direction == "credit" and not is_transfer:
            monthly_income[(tx_date.year, tx_date.month)] += amount
        if (
            direction == "debit"
            and not is_transfer
            and classification.category_id
            and (tx_date.year, tx_date.month) == (last_month.year, last_month.month)
        ):
            last_month_spend[UUID(classification.category_id)] += amount

    # --- import batch lineage per account ---
    for account_key, rows in rows_by_account.items():
        payload = json.dumps(rows, sort_keys=True).encode()
        session.add(
            ImportBatch(
                user_id=user.id,
                account_id=account_ids[account_key],
                source_id=source.id if source else None,
                dataset_type="transactions",
                source_kind="synthetic",
                is_demo=True,
                parser_name="synthetic",
                file_name=f"{account_key}.csv",
                file_sha256=hashlib.sha256(payload).hexdigest(),
                raw_object_key=f"synthetic/{user_key}/{account_key}.csv",
                file_size_bytes=max(len(payload), 1),
                status="completed",
                total_rows=len(rows),
                inserted_rows=len(rows),
                completed_at=datetime.now(UTC),
            )
        )
        counts["import_batches"] += 1

    # --- assets / liabilities: latest monthly valuation wins ---
    latest_assets: dict[tuple[str, str], dict[str, Any]] = {}
    for row in dataset.assets:
        if row["user_key"] != user_key:
            continue
        key = (str(row["name"]), str(row["asset_class"]))
        if key not in latest_assets or str(row["valuation_date"]) > str(
            latest_assets[key]["valuation_date"]
        ):
            latest_assets[key] = row
    fd_value = Decimal("0")
    for row in latest_assets.values():
        value = _dec(row["current_value"])
        session.add(
            Asset(
                user_id=user.id,
                name=str(row["name"]),
                asset_class=str(row["asset_class"]),
                current_value=value,
                currency="INR",
                valuation_date=date.fromisoformat(str(row["valuation_date"])),
            )
        )
        counts["assets"] += 1
        if row["asset_class"] == "fixed_deposit":
            fd_value = value

    latest_liabilities: dict[tuple[str, str], dict[str, Any]] = {}
    for row in dataset.liabilities:
        if row["user_key"] != user_key:
            continue
        key = (str(row["name"]), str(row["liability_type"]))
        if key not in latest_liabilities or str(row["as_of_date"]) > str(
            latest_liabilities[key]["as_of_date"]
        ):
            latest_liabilities[key] = row
    for row in latest_liabilities.values():
        session.add(
            Liability(
                user_id=user.id,
                name=str(row["name"]),
                liability_type=str(row["liability_type"]),
                principal_outstanding=_dec(row["principal_outstanding"]),
                interest_rate_annual=_dec(row["interest_rate_annual"]),
                emi_amount=_dec(row["emi_amount"]),
                currency="INR",
                as_of_date=date.fromisoformat(str(row["as_of_date"])),
            )
        )
        counts["liabilities"] += 1

    # --- budgets for the final month: actual spend + 15%, rounded up ---
    for category_id, spend in last_month_spend.items():
        session.add(
            Budget(
                user_id=user.id,
                category_id=category_id,
                period_month=last_month,
                limit_amount=_round_to(spend * Decimal("1.15"), 100),
                currency="INR",
            )
        )
        counts["budgets"] += 1

    # --- goals derived from average monthly (non-transfer) income ---
    avg_income = (
        sum(monthly_income.values(), Decimal("0")) / Decimal(len(monthly_income))
        if monthly_income
        else Decimal("0")
    )
    if avg_income > 0:
        emergency_target = _round_to(avg_income * 3, 1_000)
        session.add(
            FinancialGoal(
                user_id=user.id,
                name="Emergency Fund",
                goal_type="emergency_fund",
                target_amount=emergency_target,
                current_amount=min(fd_value, emergency_target),
                monthly_contribution=_round_to(avg_income * Decimal("0.05"), 100),
                currency="INR",
                target_date=_shift_months(last_month, 12),
            )
        )
        counts["goals"] += 1
        session.add(
            FinancialGoal(
                user_id=user.id,
                name="Retirement Corpus",
                goal_type="retirement",
                target_amount=_round_to(avg_income * 120, 10_000),
                current_amount=Decimal("0"),
                monthly_contribution=_round_to(avg_income * Decimal("0.10"), 100),
                currency="INR",
                target_date=_shift_months(last_month, 120),
            )
        )
        counts["goals"] += 1

    await session.flush()
    return dict(counts)


async def _load_investments(
    session: AsyncSession, dataset: SyntheticDataset, user_ids: dict[str, UUID]
) -> dict[str, int]:
    """Load real instruments and simulated holdings (no generated prices)."""
    counts: Counter[str] = Counter()
    instruments: dict[tuple[str, str, str], InvestmentInstrument] = {}

    async def instrument_for(holding: dict[str, Any]) -> InvestmentInstrument:
        symbol = str(holding.get("symbol") or holding.get("scheme_code"))
        asset_type = str(holding["asset_class"])
        provider = str(holding.get("provider") or "")
        key = (symbol, asset_type, provider)
        if key in instruments:
            return instruments[key]
        existing = (
            await session.execute(
                select(InvestmentInstrument).where(
                    InvestmentInstrument.symbol == symbol,
                    InvestmentInstrument.asset_type == asset_type,
                    InvestmentInstrument.provider == provider,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            existing = InvestmentInstrument(
                symbol=symbol,
                name=str(holding["name"]),
                asset_type=asset_type,
                provider=provider,
                provider_asset_id=str(holding.get("provider_asset_id") or symbol),
                quote_currency=str(holding.get("currency") or "INR").upper(),
                exchange=str(holding.get("exchange") or "") or None,
                provider_status=str(holding.get("provider_status") or "unverified"),
            )
            session.add(existing)
            await session.flush()
            counts["instruments"] += 1
        else:
            # Keep reference metadata fresh on re-seed without touching prices.
            existing.name = str(holding["name"])
            existing.quote_currency = str(holding.get("currency") or "INR").upper()
            existing.exchange = str(holding.get("exchange") or "") or existing.exchange
            existing.provider_status = str(
                holding.get("provider_status") or existing.provider_status
            )
            existing.provider_asset_id = str(
                holding.get("provider_asset_id") or existing.provider_asset_id or symbol
            )
        instruments[key] = existing
        return existing

    for holding in dataset.holdings:
        user_id = user_ids.get(str(holding["user_key"]))
        if user_id is None:
            continue
        instrument = await instrument_for(holding)
        session.add(
            InvestmentHolding(
                user_id=user_id,
                instrument_id=instrument.id,
                quantity=_dec(holding["quantity"]),
                average_cost_per_unit=_dec(holding["average_cost"]),
                cost_currency=str(holding.get("currency") or "INR").upper(),
                purchased_at=(
                    date.fromisoformat(str(holding["purchased_at"]))
                    if holding.get("purchased_at")
                    else None
                ),
                notes=str(holding.get("notes") or "") or None,
                is_simulated=bool(holding.get("is_simulated", True)),
            )
        )
        counts["holdings"] += 1

    await session.flush()
    return dict(counts)


async def _clear_synthetic_market_data(session: AsyncSession) -> None:
    """Remove legacy ``finpath-synthetic`` rows created by older seeds.

    Instruments are reference data and may still be referenced by real users;
    only unreferenced synthetic instruments are deleted. Real provider data is
    never touched.
    """
    await session.execute(delete(MarketPrice).where(MarketPrice.provider == SYNTHETIC_PROVIDER))
    await session.execute(
        delete(HistoricalMarketPrice).where(
            HistoricalMarketPrice.provider == SYNTHETIC_PROVIDER
        )
    )
    referenced = select(InvestmentHolding.instrument_id)
    await session.execute(
        delete(InvestmentInstrument).where(
            InvestmentInstrument.provider == SYNTHETIC_PROVIDER,
            InvestmentInstrument.id.not_in(referenced),
        )
    )
    await session.flush()


async def seed_demo_dataset(
    session: AsyncSession,
    *,
    num_users: int = 1,
    months: int = 12,
    seed: int = 42,
    include_investments: bool = True,
    refresh_prices: bool = False,
) -> dict[str, Any]:
    """(Re)seed ``num_users`` demo users from one deterministic dataset.

    Existing demo users with the same emails are deleted first (cascade), so
    re-running is a reset, not a duplicate. ``refresh_prices`` opts into real
    provider calls (latest quotes, FX and supported history); it defaults to
    false so tests and CI never make network calls. Returns row counts plus the
    list of login emails/passwords for the operator terminal (never persisted).
    """
    dataset = generate_dataset(
        num_users=num_users,
        months=months,
        seed=seed,
        include_investments=include_investments,
    )
    categories = await _system_categories(session)
    source = await _synthetic_source(session)

    emails = [str(u["email"]) for u in dataset.users]
    stale = list(
        (await session.execute(select(User).where(User.email.in_(emails), User.is_demo.is_(True))))
        .scalars()
        .all()
    )
    for old in stale:
        await session.delete(old)
    if stale:
        await session.flush()

    await _clear_synthetic_market_data(session)

    totals: Counter[str] = Counter()
    user_ids: dict[str, UUID] = {}
    logins: list[dict[str, str]] = []
    for user_info in dataset.users:
        password = str(user_info.get("demo_password") or _DEMO_PASSWORD_FALLBACK)
        user = User(
            email=str(user_info["email"]),
            full_name=str(user_info["full_name"]),
            password_hash=hash_password(password),
            base_currency="INR",
            is_active=True,
            is_demo=True,
        )
        session.add(user)
        await session.flush()
        user_ids[str(user_info["user_key"])] = user.id
        logins.append({"email": user.email, "password": password, "full_name": user.full_name})
        totals.update(
            await _load_user_finances(
                session,
                dataset=dataset,
                user_info=user_info,
                user=user,
                categories=categories,
                source=source,
            )
        )

    if include_investments and dataset.holdings:
        totals.update(await _load_investments(session, dataset, user_ids))

    market_data: dict[str, Any] | None = None
    if include_investments and refresh_prices:
        market_data = await refresh_demo_market_data(session)

    for user_id in user_ids.values():
        await build_snapshots(session, user_id, backfill_estimated=True, months=months)

    await session.flush()
    summary: dict[str, Any] = {
        "users": len(user_ids),
        **dict(totals),
        "logins": logins,
    }
    if market_data is not None:
        summary["market_data"] = market_data
    logger.info("Seeded demo dataset: %s", {k: v for k, v in summary.items() if k != "logins"})
    return summary


async def reset_demo_users(session: AsyncSession) -> int:
    """Delete every ``is_demo`` user (cascade removes their financial data).

    Returns the number of demo users deleted. Real users are never matched.
    """
    from sqlalchemy import delete

    result = await session.execute(delete(User).where(User.is_demo.is_(True)))
    await session.flush()
    return int(cast(int, getattr(result, "rowcount", 0) or 0))


class DemoEnvironmentService:
    """Backwards-compatible wrapper: seed/reset demo users on one session."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def seed_demo_user(self, seed: int = 42, email_prefix: str = "demo") -> User:
        """Create/reset one demo user and return it (legacy helper)."""
        summary = await seed_demo_dataset(self.session, num_users=1, seed=seed)
        email = summary["logins"][0]["email"]
        user = (await self.session.execute(select(User).where(User.email == email))).scalar_one()
        return user
