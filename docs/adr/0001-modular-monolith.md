# ADR 0001: Modular Monolith

## Decision

Sage uses a modular-monolith backend and feature-oriented frontend. Business modules remain independently organized but deploy as one API process plus one asynchronous knowledge worker.

## Consequences

Imports use the installed `sage` package, runtime data is external to source, and legacy local RAG APIs are not retained.
