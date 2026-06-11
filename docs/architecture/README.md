# Architecture

Sage is a modular monolith. Backend modules own their API, schemas, and application services while sharing infrastructure through `sage.core` and external clients through `sage.integrations`. The frontend mirrors business capabilities under `features` and keeps framework bootstrap in `app`.
