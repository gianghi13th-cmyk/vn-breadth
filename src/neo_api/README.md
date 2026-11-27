# NEO API integration entry point (structure guide)

The existing production collector and NEO REST universe integration are
implemented in `src/data/ws_collector.py` and `src/data/neo_universe.py`.
They already contain provider-specific connectivity and are kept in place
to avoid risking the live VPS near submission. Financial analytics live
under `src/analytics/`, and provider credentials are read via the VPS
environment, never committed.

This folder documents the lecturer's suggested source layout; it is
not a second collector or an additional API integration. If code is
refactored here later, it must remain compatible with the running
systemd services and the existing SQLite schema.
