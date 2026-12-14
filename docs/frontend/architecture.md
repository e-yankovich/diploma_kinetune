# Frontend architecture

Single Page Application for the coach. **Prototype slice (v0.1.0):** the exercise library (list, filters, sorting, exercise card, families). Code: `frontend/`.

## Architecture diagram

```mermaid
flowchart TB
    subgraph Entry
        main[main.tsx<br/>ErrorBoundary → AppStateProvider → BrowserRouter]
    end
    subgraph Routes[App.tsx — routes]
        R1["/exercises<br/>ExerciseListPage"]
        R2["/exercises/:id<br/>ExerciseDetailPage"]
        R3["/families<br/>FamiliesPage"]
        R4["/about<br/>AboutPage"]
        R5["*<br/>NotFoundPage"]
    end
    subgraph Components[components/ — reusable UI]
        Layout[Layout + nav]
        Filters[ExerciseFiltersForm]
        Table[ExerciseTable]
        RefList[ExerciseRefList]
        Ui[Button, Chip, Card, PageHeader]
        Skel[Skeleton]
        Msg[StateMessage]
        Toasts[Toasts]
    end
    subgraph Logic[hooks/ + api/ — data and API]
        Hooks[useExercises, useExercise, useFamilies<br/>useAsync: loading, error, retry]
        Service[api/exercises.ts]
        Client[api/client.ts<br/>fetch wrapper, ApiError]
    end
    State[(state/appState.ts<br/>global: filters, toasts)]
    API[[Backend /api/v1]]
    main --> Routes
    Routes --> Components
    Routes --> Hooks
    Hooks --> Service --> Client --> API
    Hooks -- errors --> State
    Routes -- filters --> State
    Toasts -- reads --> State
```

## Approach

- **Component-based, container/presentational split.** Pages (`pages/`) are containers: they read the global state, call the data hooks and decide which state to show (loading, error, empty, data). Components (`components/`) are presentational and reusable: they get data and callbacks through props.
- **Data access in one place.** Components never call `fetch`. `api/client.ts` is the only HTTP wrapper (base URL, JSON, error mapping to `ApiError`); `api/exercises.ts` has one function per endpoint; `hooks/` wrap them with loading/error state.
- **Global state: React Context + `useReducer`** (`state/appState.ts`). Two small slices need to live across routes: the library filters (kept when the coach opens an exercise and comes back) and the toast queue (any page can report an error). A state library (Redux, Zustand) would add a dependency and boilerplate for two slices; the reducer is a pure function and is unit-tested. Server data is not cached globally — each page loads what it shows.
- **Local state** for form drafts (`ExerciseFiltersForm`) and per-request loading/error (`useAsync`).
- **Types:** `types/api.ts` mirrors the API data models ([docs/api/reference/data-models.md](../api/reference/data-models.md)); no `any` (ESLint rule `no-explicit-any` is an error).

## Project structure

| Folder | Content |
|---|---|
| `src/pages/` | Route containers |
| `src/components/` | Reusable UI: layout, buttons, chips, cards, page header, form, table, lists, skeletons, state messages, toasts, error boundary |
| `src/hooks/` | `useAsync` and the library data hooks |
| `src/api/` | HTTP client and the exercise service |
| `src/state/` | Global state (context, reducer, provider) |
| `src/types/` | API data interfaces and enumerations |
| `src/utils/` | Labels, validation rules, logger |
| `src/styles/` | `tokens.css` (palette, type, spacing) → `base.css` → `layout.css` → `components.css` |

## API used

The client uses the endpoints documented in [docs/api](../api/README.md):

| Screen | Endpoint |
|---|---|
| Exercise library | `GET /api/v1/exercises` (filters `q`, `mode`, `difficulty`, `family_id`, `sort`), `GET /api/v1/families` (filter options) |
| Exercise card | `GET /api/v1/exercises/{id}` |
| Families | `GET /api/v1/families` |

In development Vite proxies `/api` to the backend (`API_PROXY_TARGET`, default `http://localhost:8000`); in the container nginx serves the build and proxies `/api` to the backend service, so the browser talks to one origin (no CORS).

## User flows

```mermaid
flowchart LR
    start((Open app)) --> list["/exercises<br/>list + filters"]
    list -- apply filters / sort --> list
    list -- click a name --> detail["/exercises/:id<br/>exercise card"]
    detail -- click a variation,<br/>regression, progression --> detail
    detail -- Back to the library<br/>(filters kept) --> list
    start --> fam["/families"]
    fam -- click a family --> list
    list -. unknown URL .-> nf["404 page"] -- link --> list
```

Main flow ("find a gentler exercise"): open the library → filter by family → open the exercise → pick a variation marked **Easier** → check its joints and load.

## Error handling and loading

| Situation | Behaviour |
|---|---|
| Rendering error | `ErrorBoundary` shows a fallback with "Reload"; the error is logged |
| 404 (unknown exercise, bad id) | The page shows "Exercise not found" (no request for an invalid id) |
| 422 | The form validates first (search 2–100 characters), so the API does not see invalid input |
| 401 / 403 | Mapped to "Please sign in" / "No access" messages (ready for authentication) |
| 500 / 503 / network | Toast with a clear message + error state with "Try again" |
| Loading | Skeletons for lists and the card |

All API errors are logged to the console by `utils/logger.ts` with status, code and request id (no personal data).

## Responsive and accessible UI

- Breakpoints in `em`: phone < 40em (640 px), tablet 40–64em, desktop ≥ 64em. Card grid 1 / 2 / 3 columns; the filter form 1 / 2 / 5 columns.
- The table turns into stacked cards on phones (`data-label`), so there is no horizontal scroll at 360 px.
- Relative units everywhere (`rem`, `em`, `%`, `clamp()` for the H1), so browser zoom and system font size scale the interface.
- Touch targets ≥ 44 px (`--touch-target`): buttons, links in lists, form fields, navigation, the toast close button.
- Contrast ≥ 4.5:1 for all text colours (values in `tokens.css`), visible focus outline, labels on every field, `aria-live` for the result count and toasts, `prefers-reduced-motion` respected.
- Two colours differ from the design file on purpose: the error text is `#ad3c19` instead of `#c2441c` (4.1:1 → 5.0:1 on the error background), and text fields have a darker outline `--border-control` (3.7:1, WCAG 1.4.11 asks 3:1 for the boundary of a control).
- The navigation stays in a sticky header on every screen size.

## Visual style

The style "soft aura" comes from the design file. `tokens.css` holds every value, named after the design's colour variables (`bg/canvas` → `--bg-canvas`): a warm light canvas, white cards with a large radius (24 px), pill-shaped buttons, a lime accent `#d4f25a` for the main action and a dark fill for secondary filled buttons. One fixed background layer with soft colour blobs (`body::before`) is drawn with CSS gradients, so no image is downloaded. Chip colours are the same everywhere: mode (Dynamic / Static / Stato-dynamic), difficulty (Easy / Medium / Hard), load level and status.

Shared components: `Button` (`primary`, `dark`, `secondary`; size `large` = 56 px), `Chip` (`ModeChip`, `DifficultyChip`, `LoadChip`, `LevelChip`), `Card`, `PageHeader`. The system font is used for now (no font download); the design's Inter can be added later in `tokens.css`.

## Tech stack

| Choice | Why |
|---|---|
| React 18 + TypeScript | Component model fits the screens; TypeScript catches API contract mistakes at build time; large ecosystem for tests (Testing Library) |
| Vite 6 + Vitest 4 | Fast dev server with an API proxy, simple production build; tests in the same tool chain. Versions chosen so that `npm audit` reports no known vulnerability |
| React Router 7 | Standard client-side routing with nested layout routes; version 7 (7.18.6) because the fixes of known vulnerabilities in 6.x (open redirect in `<Link>`, ReDoS in route matching) exist only there. The app used the v7 behaviour flags before the upgrade, so no route code changed |
| Context + useReducer | Enough for two global slices; no extra dependency (see Approach) |
| Custom components + CSS tokens | A small UI; a UI kit would add weight. Tokens keep one palette and type scale |
| ESLint (typescript-eslint, react-hooks) + Prettier | Code quality and one formatting style (`npm run lint`, `npm run format:check`) |

## Commands

```bash
cd frontend
npm ci
npm run dev            # http://localhost:5173, API proxied to http://localhost:8000
npm run lint
npm run format:check
npm run build          # type check + production build into dist/
```
