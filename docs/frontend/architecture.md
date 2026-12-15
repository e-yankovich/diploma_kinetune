# Frontend architecture

Single Page Application for the coach. **Prototype slice (v0.1.0):** the coach UI shell (navigation, Settings, About) the exercise library (list with search, instant filters, sorting and "Show more"; exercise card; families) and the plans list (search, status filter, sort, "Show more", Duplicate). Sessions and the plan builder are placeholders until they are built; login comes later (plan step 6). Code: `frontend/`.

## Architecture diagram

```mermaid
flowchart TB
    subgraph Entry
        main[main.tsx<br/>ErrorBoundary → AppStateProvider → BrowserRouter]
    end
    subgraph Main[App.tsx — main sections: Layout with the tab bar]
        R0["/ → /sessions"]
        R6["/sessions<br/>SessionsPage (placeholder)"]
        R7["/plans<br/>PlansPage"]
        R1["/library/exercises<br/>ExerciseListPage"]
        R3["/library/families<br/>FamiliesPage"]
        R9["/library, /exercises, /families,<br/>/exercises/:id → redirects"]
    end
    subgraph Inner[inner screens: Layout inner, Back button]
        R2["/library/exercises/:id<br/>ExerciseDetailPage"]
        R10["/plans/new, /plans/:id<br/>PlanPage (placeholder)"]
        R8["/settings<br/>SettingsPage"]
        R4["/about<br/>AboutPage"]
        R5["*<br/>NotFoundPage"]
    end
    subgraph Components[components/ — reusable UI]
        Layout[Layout: top bar, top nav,<br/>tab bar, Back button]
        LibHeader[LibraryHeader: Exercises / Families tabs]
        Filters[ExerciseFilterBar:<br/>search + filter pills]
        Search[SearchBox, PillSelect]
        Table[ExerciseTable]
        Plans[PlanTable, PlanStatusChip, RowMenu]
        Detail[JointLoadList, RelatedList]
        Ui[Button, Chip, Card, PageHeader]
        Skel[Skeleton]
        Msg[StateMessage]
        Toasts[Toasts]
    end
    subgraph Logic[hooks/ + api/ — data and API]
        Hooks[useExercises, useExercise, useFamilies, useBodyAreas, useOpenFamily, usePlans<br/>useAsync: loading, error, retry<br/>usePagedList: pages, Show more]
        Service[api/exercises.ts, api/plans.ts]
        Client[api/client.ts<br/>fetch wrapper: apiGet, apiPost, ApiError]
    end
    State[(state/appState.ts<br/>global: library filters,<br/>plans filters, toasts)]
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
- **Global state: React Context + `useReducer`** (`state/appState.ts`). Three small slices need to live across routes: the library filters (kept when the coach opens an exercise and comes back), the plans list filters (kept when the coach opens a plan and comes back) and the toast queue (any page can report an error). A state library (Redux, Zustand) would add a dependency and boilerplate for three slices; the reducer is a pure function and is unit-tested. Server data is not cached globally — each page loads what it shows.
- **Local state** for the search text while the coach types (`SearchBox`, shared by the library and the plans list), an open row menu (`RowMenu`), the plan being copied, per-request loading/error (`useAsync`) and the loaded pages of a list (`usePagedList`).
- **Instant filters.** Each filter pill applies at once (no Apply button): the global filters change, `usePagedList` loads the first page again. The search waits 300 ms after the last key press and is sent only when valid (empty or 2–100 characters); one character shows "Enter at least 2 characters." The filter pills are native `select` elements made transparent over a text label, so the pill is as wide as its text and still works with the keyboard, screen readers and the phone's own picker. The Body part pill offers only areas with joints (the filter works through joints; Abdomen has none).
- **Pagination: "Show more".** Lists load 20 items (`limit=20&offset=…`, [API pagination](../api/strategy.md#pagination)); "Show more · N left" appends the next page, so the coach keeps the place in the list. No infinite scroll (the end of the list and the tab bar stay reachable) and no page numbers (the coach looks for an exercise, not a page). A response for old filters is dropped; if a further page fails, the shown items stay and a toast explains the error. When the coach comes back from an exercise, the filters are kept and the first page is loaded again.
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

Back returns to the previous page of the app; when the screen was opened directly, it goes to the parent screen (exercise card → library, a plan → plans list, About → Settings, others → Sessions). The active section is marked with `aria-current="page"`; a "Skip to content" link is the first focusable element. The Library section has two tabs, Exercises and Families, which are routes (`/library/exercises`, `/library/families`); the old addresses `/exercises`, `/exercises/:id` and `/families` redirect to them. About is not in the main navigation: it is linked from Settings (and later from the login page). It is one text card: what the platform does, how a class works, families and easier/harder versions, privacy of check-ins. It shows no version number and no build status (the Sessions and plan builder placeholders say what is not built yet).

The **plans list** (`/plans`, Figma "3 · Plans list") shows the coach's plans 20 at a time with "Show more": search by name (the same `SearchBox` as the library: 300 ms pause, 2–100 characters), status filter All / Draft / Ready / Locked (a segmented control, buttons with `aria-pressed`), sort Recently used (default) / Last edited / Name / Duration, and the count next to the title. Status, duration, "used in N classes" and "last used" come from the API (`display_status`, `duration_sec`, `used_count`, `last_used_at`; decided 10 Dec 2026); dates are shown in the studio time zone (Europe/Vilnius) as "Tue, 15 Dec", edits as "edited today / yesterday / N days ago". Desktop: a table; the name opens the plan, a draft has "Continue", the "…" menu has Duplicate (the copy is a new draft; a toast names it and the list reloads). Mobile (from 360 px): one card per plan with the status chip and one line "45 min · 16 exercises · last used Tue, 15 Dec"; the card opens the plan; no row buttons, as in the design. "Schedule" for ready and locked plans comes with the sessions (step 5). `/plans/new` and `/plans/:id` are placeholders until the plan builder (step 4.5) and the locked plan view (step 4.6) are built.

## User flows

```mermaid
flowchart LR
    start((Open app)) --> sessions["/sessions<br/>(placeholder)"]
    sessions -- tab Plans --> plans["/plans<br/>plans list"]
    plans -- search / status / sort /<br/>Show more / Duplicate --> plans
    plans -- a plan, Continue,<br/>New plan --> plan["/plans/:id, /plans/new<br/>(placeholder)"]
    plan -- Back<br/>(filters kept) --> plans
    sessions -- tab Library --> list["/library/exercises<br/>list + filters"]
    sessions -- gear --> settings["/settings"] -- About Kinetune --> about["/about"]
    list -- filter / search / sort /<br/>Show more --> list
    list -- click a row --> detail["/library/exercises/:id<br/>exercise card"]
    detail -- click a variation,<br/>regression, progression --> detail
    detail -- Back<br/>(filters kept) --> list
    list -- tab Families --> fam["/library/families"]
    fam -- click a family --> list
    start -. unknown URL .-> nf["404 page"] -- Go to the start page --> sessions
```

Main flow ("find a gentler exercise"): open the library → filter by body part or family → open the exercise → pick a version under **Easier** → check its muscles and joint load.

The **exercise card** follows the design: chips with the main facts (mode, difficulty, starting pose, symmetric or "Asymmetric · per side", seconds per repetition); Description (hidden when empty); Muscles and joints (main muscles, secondary muscles, joint load as a three-step bar with the level also in words); Families (each chip opens the list filtered by that family); Easier and harder (US1.3: regressions under ↓ Easier, same-level variations under = Same level, progressions under ↑ Harder; one step each; a variation that is also a regression or progression is listed only there); Compensation (any one of the listed exercises satisfies the rule). Two columns from 64em, one column below. On desktop a "‹ Library" link leads back to the list; on mobile the Back button of the top bar does it.

The **Families** tab loads all families at once (about 20, the endpoint is not paginated) and searches them by name in the browser. Each card shows the number of active exercises, the first three by name and "+ N more"; the whole card opens the filtered list.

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

- Breakpoints in `em`: the navigation switches at 48em (768 px: bottom tab bar below, top navigation above); card grid 1 / 2 / 3 columns at 40em and 64em; the filter bar is one row from 48em, below it the search is above the pills and the pills scroll sideways in their own row.
- The exercise table turns into cards below 48em (name; mode, difficulty, starting pose; families), the same markup laid out with CSS grid, so there is no horizontal scroll at 360 px. The name link covers the whole row or card, so the row is one large touch target.
- Relative units everywhere (`rem`, `em`, `%`, `clamp()` for the H1), so browser zoom and system font size scale the interface.
- Touch targets ≥ 44 px (`--touch-target`): buttons, links in lists, form fields, navigation, the toast close button.
- Contrast ≥ 4.5:1 for all text colours (values in `tokens.css`), visible focus outline, labels on every field, `aria-live` for the result count and toasts, `prefers-reduced-motion` respected.
- Contrast was checked for every colour pair of the design; two design colours were changed in the design file too: the error colour `status/error` is `#ad3c19` (5.0:1 on the error background) and text fields have their own outline `border/control` `#87857d` (3.7:1; WCAG 1.4.11 asks 3:1 for the boundary of a control).
- The navigation is always reachable: the top navigation on desktop, the floating tab bar on mobile main sections (the content has room below it, so the tab bar never hides the last lines), a Back button on mobile inner screens.

## Visual style

The style "soft aura" comes from the design file. `tokens.css` holds every value, named after the design's colour variables (`bg/canvas` → `--bg-canvas`): a warm light canvas, white cards with a large radius (24 px), pill-shaped buttons, a lime accent `#d4f25a` for the main action and a dark fill for secondary filled buttons. One fixed background layer with soft colour blobs (`body::before`) is drawn with CSS gradients, so no image is downloaded. Chip colours are the same everywhere: mode (Dynamic / Static / Stato-dynamic), difficulty (Easy / Medium / Hard), load level and status.

Shared components: `Button` (`primary`, `dark`, `secondary`; size `large` = 56 px), `Chip` (tones incl. `plain`; `ModeChip`, `DifficultyChip`), `Card`, `PageHeader`, `LibraryHeader` (segmented tabs). Icons (sections, gear, Back) are the SVG files of the design in `src/assets/icons/`. The system font is used for now (no font download); the design's Inter can be added later in `tokens.css`.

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
