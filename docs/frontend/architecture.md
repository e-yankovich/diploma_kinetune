# Frontend architecture

Single Page Application for the coach. **Prototype slice (v0.1.0):** the coach UI shell (navigation, Settings, About) and the exercise library (list, filters, sorting, exercise card, families). Sessions and Plans are placeholders until they are built; login comes later (plan step 6). Code: `frontend/`.

## Architecture diagram

```mermaid
flowchart TB
    subgraph Entry
        main[main.tsx<br/>ErrorBoundary → AppStateProvider → BrowserRouter]
    end
    subgraph Main[App.tsx — main sections: Layout with the tab bar]
        R0["/ → /sessions"]
        R6["/sessions<br/>SessionsPage (placeholder)"]
        R7["/plans<br/>PlansPage (placeholder)"]
        R1["/exercises<br/>ExerciseListPage"]
        R3["/families<br/>FamiliesPage"]
    end
    subgraph Inner[inner screens: Layout inner, Back button]
        R2["/exercises/:id<br/>ExerciseDetailPage"]
        R8["/settings<br/>SettingsPage"]
        R4["/about<br/>AboutPage"]
        R5["*<br/>NotFoundPage"]
    end
    subgraph Components[components/ — reusable UI]
        Layout[Layout: top bar, top nav,<br/>tab bar, Back button]
        LibHeader[LibraryHeader: Exercises / Families tabs]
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
    main --> Main
    main --> Inner
    Main --> Components
    Inner --> Components
    Main --> Hooks
    Inner --> Hooks
    Hooks --> Service --> Client --> API
    Hooks -- errors --> State
    Main -- filters --> State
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

## Navigation

The shell (`components/Layout.tsx`) is the same on every screen; the main sections are listed once in `components/navigation.ts`.

| | Desktop (≥ 48em) | Mobile (< 48em) |
|---|---|---|
| Main sections (Sessions, Plans, Library) | Top bar: Kinetune · Sessions · Plans · Library · gear (Settings) | Top bar: Kinetune · gear; floating bottom tab bar Sessions · Plans · Library |
| Inner screens (exercise card, Settings, About, 404) | Same top bar | Only a Back button in the top bar, no tab bar |

Back returns to the previous page of the app; when the screen was opened directly, it goes to the parent screen (exercise card → library, About → Settings, others → Sessions). The active section is marked with `aria-current="page"`; a "Skip to content" link is the first focusable element. The Library section has two tabs, Exercises and Families, which are links (`/exercises`, `/families`). About is not in the main navigation: it is linked from Settings.

## User flows

```mermaid
flowchart LR
    start((Open app)) --> sessions["/sessions<br/>(placeholder)"]
    sessions -- tab Plans --> plans["/plans<br/>(placeholder)"]
    sessions -- tab Library --> list["/exercises<br/>list + filters"]
    sessions -- gear --> settings["/settings"] -- About Kinetune --> about["/about"]
    list -- apply filters / sort --> list
    list -- click a name --> detail["/exercises/:id<br/>exercise card"]
    detail -- click a variation,<br/>regression, progression --> detail
    detail -- Back<br/>(filters kept) --> list
    list -- tab Families --> fam["/families"]
    fam -- click a family --> list
    start -. unknown URL .-> nf["404 page"] -- Go to the start page --> sessions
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

- Breakpoints in `em`: the navigation switches at 48em (768 px: bottom tab bar below, top navigation above); card grid 1 / 2 / 3 columns at 40em and 64em; the filter form 1 / 2 / 5 columns.
- The table turns into stacked cards on phones (`data-label`), so there is no horizontal scroll at 360 px.
- Relative units everywhere (`rem`, `em`, `%`, `clamp()` for the H1), so browser zoom and system font size scale the interface.
- Touch targets ≥ 44 px (`--touch-target`): buttons, links in lists, form fields, navigation, the toast close button.
- Contrast ≥ 4.5:1 for all text colours (values in `tokens.css`), visible focus outline, labels on every field, `aria-live` for the result count and toasts, `prefers-reduced-motion` respected.
- Contrast was checked for every colour pair of the design; two design colours were changed in the design file too: the error colour `status/error` is `#ad3c19` (5.0:1 on the error background) and text fields have their own outline `border/control` `#87857d` (3.7:1; WCAG 1.4.11 asks 3:1 for the boundary of a control).
- The navigation is always reachable: the top navigation on desktop, the floating tab bar on mobile main sections (the content has room below it, so the tab bar never hides the last lines), a Back button on mobile inner screens.

## Visual style

The style "soft aura" comes from the design file. `tokens.css` holds every value, named after the design's colour variables (`bg/canvas` → `--bg-canvas`): a warm light canvas, white cards with a large radius (24 px), pill-shaped buttons, a lime accent `#d4f25a` for the main action and a dark fill for secondary filled buttons. One fixed background layer with soft colour blobs (`body::before`) is drawn with CSS gradients, so no image is downloaded. Chip colours are the same everywhere: mode (Dynamic / Static / Stato-dynamic), difficulty (Easy / Medium / Hard), load level and status.

Shared components: `Button` (`primary`, `dark`, `secondary`; size `large` = 56 px), `Chip` (`ModeChip`, `DifficultyChip`, `LoadChip`, `LevelChip`), `Card`, `PageHeader`, `LibraryHeader` (segmented tabs). Icons (sections, gear, Back) are the SVG files of the design in `src/assets/icons/`. The system font is used for now (no font download); the design's Inter can be added later in `tokens.css`.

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
