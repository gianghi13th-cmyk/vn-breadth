"""Validate source-side foreign trading arithmetic without guessing currency.

NEO stockInfo example represents foreignNetValue as foreignBuyValue -
foreignSellValue. Checking raw JSON against that invariant verifies the
sample's internal arithmetic, not the exchange-wide completeness or a
contractual unit declaration. This is pure, read-only and non-network.
"""
from __future__ import annotations

import json
from collections.abc import Iterable

from src.analytics.ws_breadth_analysis import finite


def foreign_source_consistency(raw_rows: Iterable[dict]) -> dict:
    checked=matched=mismatched=missing=0
    total=0
    for row in raw_rows:
        total+=1
        raw=row.get("raw_json")
        try:
            payload=json.loads(raw) if isinstance(raw,str) else raw
        except (ValueError,TypeError):
            payload=None
        if not isinstance(payload,dict):
            missing+=1
            continue
        buy=finite(payload.get("foreignBuyValue"))
        sell=finite(payload.get("foreignSellValue"))
        net=finite(payload.get("foreignNetValue"))
        if buy is None or sell is None or net is None:
            missing+=1
            continue
        checked+=1
        # Allow small float representation error on large values and
        # any legitimate sub-unit source rounding, but NOT 1e3/1e6 mistakes.
        tolerance=max(1.0,abs(buy-sell)*1e-9)
        if abs((buy-sell)-net)<=tolerance:
            matched+=1
        else:
            mismatched+=1
    return {
        "sample_count":total, "checked":checked, "matched":matched,
        "mismatched":mismatched, "missing":missing,
    }
