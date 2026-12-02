"""Unit tests for column mapping, credit cards, holdings, and market data."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from finpath_core.ingestion import (
    ColumnMapping,
    MappingError,
    UnsupportedStatementError,
    parse_bank_csv,
    parse_broker_csv,
    parse_credit_card_csv,
    parse_mutual_fund_csv,
    reconcile_statement,
)
from finpath_core.market_data import AmfiNavProvider, MarketDataError, parse_price_csv


def test_explicit_mapping_overrides_ambiguous_headers() -> None:
    """A user mapping resolves headers the alias table cannot recognise."""
    csv_text = (
        "When,What,Out,In\n"
        "01/04/2026,UPI CHAI,100.00,\n"
        "02/04/2026,SALARY,,\"1,20,000.00\"\n"
    )
    mapping = ColumnMapping(
        date="When",
        description="What",
        debit="Out",
        credit="In",
    )
    result = parse_bank_csv(csv_text.encode("utf-8"), mapping=mapping)

    assert result.errors == []
    assert result.detected_columns["date"] == "When"
    assert result.detected_columns["debit"] == "Out"
    assert [row.direction for row in result.transactions] == ["debit", "credit"]
    assert result.transactions[1].amount == Decimal("120000.0000")
    assert any("Explicit column mapping applied" in warning for warning in result.warnings)


def test_mapping_rejects_missing_header_and_unknown_field() -> None:
    """Mapping mistakes fail before any row is imported."""
    with pytest.raises(MappingError):
        parse_bank_csv(
            b"Date,Description,Amount\n01/04/2026,CHAI,100\n",
            mapping=ColumnMapping(date="Nope", description="Description"),
        )
    with pytest.raises(UnsupportedStatementError):
        # No header line is recognisable at all, so the file fails as a statement.
        parse_bank_csv(
            b"When,What,Out,In\n01/04/2026,CHAI,100,\n",
            mapping=ColumnMapping(date="Nope", description="What", debit="Out"),
        )
    with pytest.raises(ValueError):
        ColumnMapping.from_dict({"date": "Date", "mystery": "Column"})
    with pytest.raises(ValueError):
        ColumnMapping.from_dict({"amount": "Amount", "debit": "Debit"})


def test_mapping_can_set_date_format_and_invert_directions() -> None:
    """Custom date layouts and provider sign conventions are explicit options."""
    csv_text = "D,M,Out,In\n20260401,REFUND CREDIT,500.00,\n"
    mapping = ColumnMapping(
        date="D",
        description="M",
        debit="Out",
        credit="In",
        date_format="%Y%m%d",
        invert_direction=True,
    )
    result = parse_bank_csv(csv_text.encode("utf-8"), mapping=mapping)

    assert result.errors == []
    assert result.transactions[0].transaction_date == date(2026, 4, 1)
    assert result.transactions[0].direction == "credit"


def test_credit_card_purchases_debit_and_payments_credit() -> None:
    """Credit-card amount sign conventions map to the signed ledger."""
    csv_text = (
        "Txn Date,Merchant Name,Amount\n"
        "01/04/2026,SWIGGY ORDER,450.00\n"
        "05/04/2026,PAYMENT RECEIVED,-5000.00\n"
        "06/04/2026,REFUND FROM MERCHANT,-125.50\n"
    )
    result = parse_credit_card_csv(csv_text.encode("utf-8"))

    assert result.errors == []
    assert [row.direction for row in result.transactions] == ["debit", "credit", "credit"]
    assert result.transactions[1].amount == Decimal("5000.0000")
    assert any("Credit-card import" in warning for warning in result.warnings)


def test_balance_column_drives_reconciliation() -> None:
    """A running balance supports statement-versus-ledger reconciliation."""
    csv_text = (
        "Date,Description,Debit,Credit,Balance\n"
        "01/04/2026,SALARY CREDIT,,5000.00,\"15,000.00\"\n"
        "02/04/2026,GROCERY PURCHASE,1000.00,,\"14,000.00\"\n"
    )
    result = parse_bank_csv(csv_text.encode("utf-8"))

    assert result.statement_opening_balance == Decimal("10000.0000")
    assert result.statement_closing_balance == Decimal("14000.0000")
    assert result.transactions[0].balance_after == Decimal("15000.0000")

    reconciliation = reconcile_statement(
        ledger_opening_balance=Decimal("10000.0000"),
        ledger_net_movement=Decimal("4000.0000"),
        statement_opening_balance=result.statement_opening_balance,
        statement_closing_balance=result.statement_closing_balance,
    )
    assert reconciliation is not None
    assert reconciliation.is_consistent is True
    assert reconciliation.difference == Decimal("0.0000")


def test_credit_card_reconciliation_uses_opposite_sign() -> None:
    """Positive statement amounts due compare with the negative card ledger."""
    reconciliation = reconcile_statement(
        ledger_opening_balance=Decimal("0"),
        ledger_net_movement=Decimal("-1200.0000"),
        statement_opening_balance=None,
        statement_closing_balance=Decimal("1200.0000"),
        balance_sign=-1,
    )
    assert reconciliation is not None
    assert reconciliation.is_consistent is True
    assert reconciliation.difference == Decimal("0.0000")


def test_broker_holdings_parse_and_report_row_errors() -> None:
    """Broker holdings exports produce positions and row-level validation errors."""
    csv_text = (
        "Symbol,Company Name,Quantity,Average Cost,Market Value,As On\n"
        "SYNTHITC,Synthetic IT Services Ltd,10,1500.50,16500.00,30/11/2026\n"
        "SYNTHBANK,Synthetic Bank Ltd,not-a-number,600,12000.00,30/11/2026\n"
        "SYNTHENER,Synthetic Energy Ltd,-5,300,,\n"
    )
    result = parse_broker_csv(csv_text.encode("utf-8"))

    assert len(result.holdings) == 1
    holding = result.holdings[0]
    assert holding.symbol == "SYNTHITC"
    assert holding.quantity == Decimal("10.0000")
    assert holding.average_cost == Decimal("1500.5000")
    assert [error.error_code for error in result.errors] == [
        "INVALID_QUANTITY",
        "NEGATIVE_QUANTITY",
    ]


def test_mutual_fund_holdings_parse_folio_and_scheme() -> None:
    """Mutual-fund statements surface folio, scheme code, units, and NAV."""
    csv_text = (
        "Scheme Code,Scheme Name,Folio No,Units,Average NAV,Market Value,Nav Date\n"
        "900001,FinPath Synthetic Large Cap Fund,FOLIO123456,120.500,45.25,5452.63,28-Nov-2026\n"
    )
    result = parse_mutual_fund_csv(csv_text.encode("utf-8"))

    assert len(result.holdings) == 1
    holding = result.holdings[0]
    assert holding.scheme_code == "900001"
    assert holding.folio == "FOLIO123456"
    assert holding.quantity == Decimal("120.5000")
    assert holding.average_cost == Decimal("45.2500")
    assert holding.as_of_date == date(2026, 11, 28)


def test_amfi_nav_parser_attaches_provenance() -> None:
    """AMFI records carry provider, currency, timestamp, and licensing metadata."""
    payload = (
        "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;"
        "Scheme Name;Net Asset Value;Date\n"
        "900001;INF000000001;INF000000002;FinPath Synthetic Large Cap Fund;45.2500;28-Nov-2026\n"
        "900002;INF000000003;;FinPath Synthetic Bond Fund;N.A.;28-Nov-2026\n"
    )
    result = AmfiNavProvider().parse(payload.encode("utf-8"))

    assert len(result.records) == 1
    record = result.records[0]
    assert record.nav == Decimal("45.2500")
    assert record.nav_date == date(2026, 11, 28)
    assert record.currency == "INR"
    assert record.provider == "AMFI"
    assert record.source_url == "https://www.amfiindia.com/spages/NAVAll.txt"
    assert [issue.code for issue in result.issues] == ["INVALID_NAV"]
    metadata = result.metadata
    assert metadata is not None
    assert metadata.currency == "INR"
    assert metadata.source_timestamp == date(2026, 11, 28)
    assert metadata.is_realtime is False
    assert "commercial" in metadata.license_note.lower()


def test_amfi_rejects_payload_without_header() -> None:
    """A non-AMFI payload fails instead of yielding silent garbage."""
    with pytest.raises(MarketDataError):
        AmfiNavProvider().parse(b"hello,world\n1,2\n")


def test_price_csv_records_explicit_non_realtime_provenance() -> None:
    """Generic price snapshots are marked non-realtime and carry retrieval metadata."""
    retrieved = datetime(2026, 12, 2, 9, 30, tzinfo=UTC)
    payload = b"symbol,date,close\nSYNTHITC,2026-11-28,1650.25\nSYNTHBANK,2026-11-28,bad\n"
    result = parse_price_csv(
        payload,
        provider="test-provider",
        retrieved_at=retrieved,
        license_note="Synthetic fixture; no redistribution rights.",
    )

    assert len(result.records) == 1
    assert result.records[0].price == Decimal("1650.2500")
    assert [issue.code for issue in result.issues] == ["INVALID_PRICE_ROW"]
    metadata = result.metadata
    assert metadata is not None
    assert metadata.retrieved_at == retrieved
    assert metadata.is_realtime is False
    assert metadata.source_timestamp == date(2026, 11, 28)
