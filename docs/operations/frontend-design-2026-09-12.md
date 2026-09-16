# Frontend design update — 2026-09-12

The deployed Sage frontend uses white content surfaces, a light-gray sidebar,
restrained blue accents, fine borders, and a compact geometric wordmark.
Login is a single focused form; chat starts with a short greeting, composer,
and three functional links. Document, memory, and Agent views share the same
tokens. Decorative orbital graphics, glows, grids, and promotional headings
are absent. Chinese IME composition does not trigger Enter-to-send.

Source: `/data/sage/frontend/src`.
Production build: `/data/sage/artifacts/ui-simple-dist`.
Served directory: `/data/sage/frontend/dist` at `https://lizhiqi.site/sage/`.
The release copies assets first and atomically replaces `index.html`, retaining
older hashed assets for open browser tabs. No backend restart is required.
Previous frontend backup: `/data/backups/sage-ui-light-20260912T054421Z/frontend-before.tar.gz`.

Validation: TypeScript, read-only ESLint, production build, and all three
Playwright flows passed (registration, upload, streaming chat with citations).
Desktop and narrow-screen previews cover login, chat, documents, memory, and
Agents using mocked account data; these checks do not alter production records.
Screenshots are under `/data/sage/artifacts/ui-tech/`.

## Readability refinement

Body/composer text is 16px, sidebar navigation 15px, session history 14px,
and supporting text 12–13px. Increased text contrast, form control heights,
and Agent card width. The composer has a softer 24px radius.
Typecheck, lint, production build and all three Playwright flows passed again.
Pre-refinement backup: `/data/backups/sage-ui-readable-20260912T054908Z/frontend-before.tar.gz`.

## Information simplification

Removed duplicate shell breadcrumbs, subtitles, account labels, chat shortcuts,
and repeated feature descriptions. Agent list entries show name and status;
document entries show filename/status; memory entries show content and relevant
lifecycle flags. Metadata and optional Agent description use native disclosures.
Error messages, destructive confirmations, and existing management actions remain.
Typecheck, lint, build, all three critical flows and desktop/mobile preview passed.
