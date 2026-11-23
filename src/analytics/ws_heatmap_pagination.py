"""Browsable market heatmap pages from observed NEO stockInfo rows only.

Only stocks with valid source percent changes and safe symbols are eligible.
A page is a visualization choice, not a market-wide coverage claim.
"""
from __future__ import annotations

from src.analytics.ws_breadth_analysis import finite
from src.analytics.ws_stock_insights import clean_stock_symbol

HEATMAP_PAGE_SIZE = 72


def ordered_heatmap_items(rows):
    """Return each valid observed ticker once, largest absolute change first."""
    selected={}
    for row in rows:
        symbol=clean_stock_symbol(row.get("symbol"))
        change=finite(row.get("_change"))
        if symbol is None or change is None:
            continue
        if symbol in selected:
            # Callers normally use one saved last snapshot per symbol.
            # Keep the first occurrence rather than counting it twice.
            continue
        selected[symbol]={**row,"symbol":symbol,"_change":change}
    return sorted(
        selected.values(),
        key=lambda item:(-abs(item["_change"]),item["symbol"]),
    )


def heatmap_page_count(items, page_size=HEATMAP_PAGE_SIZE):
    if not isinstance(page_size,int) or page_size<=0:
        raise ValueError("page_size must be positive")
    return (len(items)+page_size-1)//page_size


def slice_heatmap_page(items, page, page_size=HEATMAP_PAGE_SIZE):
    """Pages are 1-based. Out-of-range pages are rejected, not silently faked."""
    total=heatmap_page_count(items,page_size)
    if not isinstance(page,int) or page<1 or page>total:
        raise ValueError("Invalid heatmap page")
    offset=(page-1)*page_size
    return items[offset:offset+page_size]
