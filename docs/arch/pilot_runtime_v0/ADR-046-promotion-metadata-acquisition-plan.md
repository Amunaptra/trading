# ADR-046 — Promotion metadata acquisition remains plan-first

Date: 2026-08-13
Status: ACCEPTED PLAN; fetch not yet authorized

Official Binance documentation confirms that exchangeInfo and user commission
endpoints expose current state, while the documented public-data archive covers
market datasets such as klines/trades. Therefore current API responses may be
used only for validation and cannot be backdated into the February–May Pilot
research period.

The binding acquisition contract permits only official Binance authorities,
requires raw response retention and SHA-256 provenance, separates publication
from effective time, and fails closed on uncovered or contradictory intervals.
Official announcements are the primary historical-change source.

Network fetch, fee fallback, metadata inference and promotion-threshold freeze
each require explicit operator approval. This ADR changes no live component.
