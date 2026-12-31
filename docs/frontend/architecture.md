# Frontend architecture

Single-page application for the coach and for the participants of a class. Code: `frontend/`.

- **The coach** (login needed) builds plans (autosave, exercise picker, drag-and-drop, live plan check), creates sessions, shares the check-in link or QR code, closes the check-in, accepts or declines the recommendations (of the rules, or of AI), teaches from the class view and looks at the group history. The library, the rules and Settings complete it.
- **A participant** (no account) opens `/c/:token` and answers three questions anonymously, in English or Russian.

How to run it and its tests: [README → Quick start](../../README.md#quick-start), [Commands](#commands) below, [testing](../testing.md).

## Requirements overview

Where each item of the frontend criterion (`front-requirements.md`, Minimum) is met.

| Requirement | How it is met | Where |
|---|---|---|
| SPA with a modern framework | React 18 + TypeScript | `frontend/`, [Tech stack](#tech-stack) |
| Documentation: architecture diagram, approach, API used, user flows, stack justification | this document | [Architecture diagram](#architecture-diagram), [Approach](#approach), [API used](#api-used), [User flows](#user-flows), [Tech stack](#tech-stack) |
| Components / pages / hooks and services | reusable UI components, route containers, data hooks, API services | `src/components/`, `src/pages/`, `src/hooks/`, `src/api/` |
| Routing (3–4+ routes) | 15 screens with their own addresses, the 404 page and 5 redirects (21 routes); coach routes are protected; every screen is loaded on demand | `src/App.tsx`, [Navigation](#navigation) |
| Local + global state | global: library filters, plans filters, toasts (Context + `useReducer`, why no Redux: see Approach) and the auth state (who is logged in, `AuthProvider`); local: search text, open menu, loading and error | `src/state/`, [Approach](#approach) |
| Project structure | folders for components, pages, hooks, api, state, types, utils, i18n, styles, assets | [Project structure](#project-structure) |
| Real API, typed data | the types are generated from the OpenAPI document, CI checks that they are up to date; no `any` (ESLint error) | `src/types/api.generated.ts`, `src/types/api.ts` |
| Centralised requests | one fetch wrapper (`apiGet`, `apiPost`, `apiPut`, `apiPatch`, `apiDelete`): base URL, JSON, `ApiError` with status, code and request id; every 401 goes to one listener (back to the login page) | `src/api/client.ts` |
| Error handling and loading states | skeletons, error state with retry, empty states | `src/hooks/useAsync.ts`, `src/hooks/usePagedList.ts`, `src/components/Skeleton.tsx`, `StateMessage.tsx` |
| Bundler | Vite 6 | `vite.config.ts` |
| Reusable and layout components | `Layout`, `PageHeader`, `Card`, `Button`, `Chip`, `SearchBox`, `PillSelect`, `RowMenu`, `ExerciseTable`, `PlanTable`, skeletons, toasts | `src/components/` |
| UI library or custom components | custom components on design tokens (no UI kit) | `src/components/`, `src/styles/tokens.css`, [Visual style](#visual-style) |
| Forms and validation | login (both fields required, one message for a wrong e-mail or password); Settings: name 1–80 characters, Change password (current required, new at least 10 characters, repeat must match, must differ), API field errors shown at their fields; controlled search and filter forms; search 2–100 characters with an inline error; plan builder: plan name 1–120 characters, reps 1–200 (whole number), target duration from a list, each with an inline error and no request for invalid input | `src/components/SearchBox.tsx`, `ExerciseFilterBar.tsx`, `PlanItemRow.tsx`, `src/pages/PlanBuilderPage.tsx`, `src/utils/validation.ts`, `src/utils/planBuilder.ts` |
| Data tables / lists | exercise, plans and sessions tables, cards on phones; "Show more" pagination | `ExerciseTable.tsx`, `PlanTable.tsx` |
| Filtering, search, sorting | library: search, five filters, sort (table header, on phones the "Sort" pill); plans: search, status filter, sort | `ExerciseFilterBar.tsx`, `src/pages/PlansPage.tsx` |
| Responsive layout | phone / tablet / desktop, no horizontal scroll at 360 px, 44 px touch targets, WCAG AA contrast | `src/styles/`, [Responsive and accessible UI](#responsive-and-accessible-ui) |
| ESLint + Prettier | `npm run lint`, `npm run format:check` | `eslint.config.js`, `.prettierrc.json` |
| Basic logging | API and render errors logged to the console with context | `src/utils/logger.ts` |
| Global error handler | error boundary with a fallback and "Reload" | `src/components/ErrorBoundary.tsx` |
| Clear messages | toasts for server and network errors and for results (a copy created) | `src/components/Toasts.tsx`, `src/state/` |
| 401 / 403 / 404 / 500 | 401 → the login page (and back after the login); status-specific messages; 404 shows "not found" | `src/api/client.ts`, [Error handling and loading](#error-handling-and-loading) |
| Skeleton / loading for all async operations | list and card skeletons, "Loading…" on "Show more" | `src/components/Skeleton.tsx` |
| Unit tests (≥ 3 components or services) | API client, reducer, validation, plan texts, filter bar, tables, error boundary, buttons, chips, dialog (keyboard focus), shell | `src/**/*.test.ts(x)` |
| Integration / e2e tests | pages with hooks, API client and state (`fetch` stubbed); Playwright flows in a real browser | `src/pages/*.test.tsx`, `src/App.test.tsx`, `e2e/tests/` |
| Performance | Lighthouse 97–100 on a phone and a desktop, screens loaded on demand | [Performance](#performance) |
| Result | **196 tests, 92 % coverage**; 14 end-to-end flows on a desktop and a phone layout | [`docs/testing.md`](../testing.md) |

## Architecture diagram

```mermaid
flowchart TB
    subgraph Entry
        main["main.tsx<br/>ErrorBoundary → AppStateProvider → BrowserRouter → App<br/>every screen is loaded on demand"]
        auth["AuthProvider: who is logged in<br/>RequireAuth: coach screens only after login"]
    end
    subgraph Public["public, no login"]
        R13["/c/:token<br/>CheckinPage EN/RU"]
        R15["/login<br/>LoginPage"]
        R4["/about<br/>AboutPage"]
    end
    subgraph Main["App.tsx — main sections: Layout with the tab bar"]
        R0["/ → /sessions"]
        R6["/sessions<br/>SessionsPage"]
        R7["/plans<br/>PlansPage"]
        R1["/library/exercises<br/>ExerciseListPage"]
        R3["/library/families<br/>FamiliesPage"]
        R14["/rules<br/>RulesPage"]
        R9["/library, /exercises, /families,<br/>/exercises/:id → redirects"]
    end
    subgraph Inner["inner screens: Layout inner, Back button"]
        R2["/library/exercises/:id<br/>ExerciseDetailPage"]
        R10["/plans/new, /plans/:id<br/>PlanBuilderPage"]
        R11["/sessions/:id<br/>SessionPage"]
        R11b["/sessions/:id/class<br/>ClassViewPage"]
        R8["/settings<br/>SettingsPage"]
        R11c["/groups?name=…<br/>GroupHistoryPage"]
        R5["*<br/>NotFoundPage"]
    end
    subgraph Bare["full screen, no navigation"]
        R12["/sessions/:id/qr<br/>SessionQrPage"]
    end
    subgraph Components["components/ — reusable UI"]
        Layout["Layout: top bar, top nav,<br/>tab bar, Back button"]
        LibHeader["LibraryHeader: Exercises / Families tabs"]
        Filters["ExerciseFilterBar:<br/>search + filter pills"]
        Search["SearchBox, PillSelect"]
        Table["ExerciseTable"]
        Plans["PlanTable, PlanStatusChip, RowMenu"]
        Sessions["SessionList, GroupList, NextSessionCard,<br/>SessionFormDialog, PlanPicker,<br/>PresentDialog, QrCode, CheckinSummaryCard,<br/>PreparationPlan, RecommendationItem,<br/>AiCard, SuggestionSource"]
        Detail["JointLoadList, RelatedList"]
        Ui["Button, Chip, Card, PageHeader"]
        Skel["Skeleton"]
        Msg["StateMessage"]
        Toasts["Toasts"]
    end
    subgraph Logic["hooks/ + api/ — data and API"]
        Hooks["useExercises, useExercise, useFamilies, useBodyAreas, useOpenFamily, usePlans,<br/>useSessions, useCheckinCount (polling),<br/>useAgent (polling), usePlanBuilder (write queue)<br/>useAsync: loading, error, retry<br/>usePagedList: pages, Show more"]
        Service["api/exercises.ts, api/plans.ts, api/sessions.ts,<br/>api/groups.ts, api/auth.ts, api/checkin.ts"]
        Types["types/: generated from the OpenAPI document"]
        Client["api/client.ts<br/>fetch wrapper: apiGet, apiPost, ApiError"]
    end
    State[(state/appState.ts<br/>global: library filters,<br/>plans filters, toasts)]
    API[[Backend /api/v1]]
    main --> Public
    main --> auth
    auth --> Main
    auth --> Inner
    auth --> Bare
    Public --> Components
    Public --> Service
    auth --> Service
    Client -- 401 --> auth
    Types -.-> Service
    Bare --> Components
    Bare --> Hooks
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

- **Component-based.** Pages (`pages/`) read the global state, call the data hooks and decide which state to show (loading, error, empty, data). Components (`components/`) are reusable parts that get data and callbacks through props; a few larger ones (the exercise and plan pickers, the session form) load their own lists through the same hooks.
- **Data access in one place.** Components never call `fetch`. `api/client.ts` is the only HTTP wrapper (base URL, JSON, error mapping to `ApiError`); `api/exercises.ts` has one function per endpoint; `hooks/` wrap them with loading/error state.
- **Global state: React Context + `useReducer`** (`state/appState.ts`). Three small slices need to live across routes: the library filters (kept when the coach opens an exercise and comes back), the plans list filters (kept when the coach opens a plan and comes back) and the toast queue (any page can report an error). A state library (Redux, Zustand) would add a dependency and boilerplate for three slices; the reducer is a pure function and is unit-tested. Server data is not cached globally — each page loads what it shows.
- **Local state** for the search text while the coach types (`SearchBox`, shared by the library and the plans list), an open row menu (`RowMenu`), the plan being copied, per-request loading/error (`useAsync`) and the loaded pages of a list (`usePagedList`).
- **Instant filters.** Each filter pill applies at once (no Apply button): the global filters change, `usePagedList` loads the first page again. The search waits 300 ms after the last key press and is sent only when valid (empty or 2–100 characters); one character shows "Enter at least 2 characters." The filter pills are native `select` elements made transparent over a text label, so the pill is as wide as its text and still works with the keyboard, screen readers and the phone's own picker. The Body part pill offers only areas with joints (the filter works through joints; Abdomen has none).
- **Pagination: "Show more".** Lists load 20 items (`limit=20&offset=…`, [API pagination](../api/strategy.md#pagination)); "Show more · N left" appends the next page, so the coach keeps the place in the list. No infinite scroll (the end of the list and the tab bar stay reachable) and no page numbers (the coach looks for an exercise, not a page). A response for old filters is dropped; if a further page fails, the shown items stay and a toast explains the error. When the coach comes back from an exercise, the filters are kept and the first page is loaded again.
- **Plan builder: autosave, one request per action.** Every action (rename, target, add, reps, side, move, remove) is one request (`hooks/usePlanBuilder.ts`); there is no "Save" request. Writes go through one queue, so they reach the server in the order the coach made them, and each carries the plan version it is based on (`If-Match`); the answer is the whole plan with its new version. Moves and removals are shown at once (optimistic) and the server answer replaces them. On any error (412 "changed meanwhile", 409 locked, network) a toast explains it and the plan is loaded again, so the screen always shows what is saved. After each saved change the plan check (`GET /plans/{id}/check`) runs again; an answer for an older version is dropped. A new plan (`/plans/new`) is created on the coach's first action (a name or the first exercise, "Untitled plan" without a name); opening the page and leaving creates nothing. Then the address becomes `/plans/{id}` without a new history entry.
- **Drag-and-drop with dnd-kit.** Items are reordered within a phase and moved to another phase (also into an empty one) with the handle; the same works with the keyboard (focus the handle, Space, arrow keys, Space) and is announced to screen readers by dnd-kit. One drop = one move request. Screen readers hear the exercise name and the place ("Ankle Circles – Standing is over position 1 of the warm-up.") instead of the internal ids dnd-kit would read (`dragAnnouncements` in `utils/planBuilder.ts`).
- **Live check-in counter: polling.** `useCheckinCount` asks `GET /sessions/{id}/checkins/count` every 5 s while the check-in is open and the tab is visible (Page Visibility API), asks once more when the tab becomes visible again, stops when the status leaves `open` and keeps the last number on a network error. The session page, its full-screen QR page and the "Next session" card on `/sessions` use it; the session page and the card load the session again when the live status changes. No SSE or WebSocket: a number that changes a few times before a class does not need a push channel, and polling works through nginx and any proxy without extra setup.
- **QR code in the browser.** `QrCode` draws the check-in link with `qrcode` (MIT) as one SVG path (no canvas, no `innerHTML`, no image request to a third party); the link is `<origin>/c/<token>`. The full-screen QR page shows only the date and time of the class, never the group name (participants do not see it).
- **Studio time.** Session dates and times are entered and shown in the studio time zone Europe/Vilnius (`utils/sessionTime.ts`, offsets from `Intl`), whatever the zone of the coach's device.
- **Participant form languages (i18n).** `i18n/checkin.ts` holds one dictionary per form language (EN, RU) with the same keys; TypeScript refuses a language with a missing key, and a unit test checks that no text is empty. A language is added by adding its code, dictionary and label; the coach screens can use the same pattern later without rework (the coach screens are in English only). No i18n library: two short dictionaries do not need one. The first language is the one chosen before on this browser (`localStorage`), else the browser's first language when it is Russian, else English; the switch keeps the answers (US3.3 AC3) and sets `<html lang>`. Body part names come from the API in both languages. Dates follow the language ("Tue, 22 Dec" / "вт, 22 дек.") in the studio time zone.
- **Repeated check-ins: a browser flag only** (`utils/checkinFlag.ts`, LR1). After a sent answer the browser keeps `kinetune.checkin.<token> = sent`; the next visit shows "You have already checked in" (US3.3 AC2). Nothing about it is sent to the server. Without storage (blocked) there is no flag; the server still takes at most 30 answers per session.
- <a id="authentication"></a>**Authentication: an HttpOnly cookie, the state from the API.** The login (`POST /auth/login`) sets the session cookie; the browser sends it by itself, and page scripts never see the token, so a script injected into the page cannot steal it (no token in `localStorage`). The app therefore learns the state from the API: `AuthProvider` asks `GET /auth/me` once on start (`checking` → `in` / `out`; a network error shows "Cannot reach the server" with "Try again"), and `api/client.ts` reports every `401` to one listener, which sets the state to `out` (session expired, password changed on another device). `RequireAuth` is the layout route around every coach screen: `out` → `/login`, keeping the address in the router state; after the login the coach returns to it (only an address inside the app is used). `/login` and `/about` are public; the participant check-in `/c/:token` is outside `AuthProvider`, so it never asks for the coach. Logout calls `POST /auth/logout` (the API deletes the cookie) and opens `/login`. A password change answers with a new cookie for this browser, so the coach stays logged in; other devices get `401` and go to their login page.
- <a id="types"></a>**Types from the API description.** `npm run api-types` (`openapi-typescript`, MIT, only for development) generates `types/api.generated.ts` from [`docs/api/schemas/openapi.json`](../api/schemas/openapi.json), which itself is exported from the backend code; `types/api.ts` gives the types the names the screens use and adds what belongs only to the interface (filters, option lists). So a renamed or removed field is a build error in the screen that uses it. CI fails when the generated file does not match the document (`npm run api-types:check`). No `any` (ESLint rule `no-explicit-any` is an error).
- **Screens loaded on demand.** Every screen is its own file (`utils/screen.ts`, `React.lazy`): a participant downloads the check-in form without the coach screens, and drag-and-drop comes only with the plan builder. The file of the screen the browser was opened with is requested at once, while the login is still being checked. The navigation stays on the screen while the next one loads. After a deployment an open tab may ask for a file that no longer exists; then the page is loaded again once (`utils/reloadOnMissingFile.ts`). Results: [Performance](#performance).
- **Memoised components.** The exercise table (up to 100 rows) and the exercise picker of the plan builder are drawn again only when their own data change, not for a toast, a save or a dragged exercise.

## Project structure

| Folder | Content |
|---|---|
| `src/pages/` | Route containers |
| `src/components/` | Reusable UI: layout, buttons, chips, cards, page header, dialog, forms, tables, lists, skeletons, state messages, toasts, error boundary |
| `src/hooks/` | `useAsync`, `usePagedList`, the library and plans data hooks, `usePlanBuilder` (plan state, write queue, plan check), `useSessions` and `useCheckinCount` (live counter), `useMediaQuery` |
| `src/api/` | HTTP client (GET, POST, PUT, PATCH, DELETE, `If-Match`, field details of 422 errors, the 401 listener) and the auth, check-in, exercise, group, plan and session services |
| `src/state/` | Global state (context, reducer, provider) and the auth state (`auth.ts`, `AuthProvider.tsx`) |
| `src/types/` | `api.generated.ts` (generated from the OpenAPI document) and `api.ts` (the names the screens use, filters, option lists) |
| `src/i18n/` | Texts of the check-in form in English and Russian |
| `src/assets/` | Icons (SVG) |
| `src/utils/` | Labels, validation rules, date, plan and session texts, studio time, plan builder helpers (phase times, local move, target state, reps check, rule titles), logger |
| `src/styles/` | `tokens.css` (palette, type, spacing) → `base.css` → `layout.css` → `components.css` |

## API used

The client uses the endpoints documented in [docs/api](../api/README.md):

| Screen | Endpoint |
|---|---|
| Login, start of the app | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` (is there a session?) |
| Settings | `PATCH /api/v1/auth/me` (name), `PUT /api/v1/auth/me/password`, `POST /api/v1/auth/logout` |
| Exercise library | `GET /api/v1/exercises` (filters `q`, `mode`, `difficulty`, `family_id`, `body_area_id`, `starting_pose`; `sort`), `GET /api/v1/families` and `GET /api/v1/body-areas` (filter options) |
| Exercise card | `GET /api/v1/exercises/{id}` |
| Families | `GET /api/v1/families` |
| Plans list | `GET /api/v1/plans` (`q`, `display_status`, `sort`, `limit`, `offset`), `POST /api/v1/plans/{id}/copies` |
| Plan builder | `GET /api/v1/plans/{id}`, `POST /api/v1/plans`, `PATCH /api/v1/plans/{id}`, `POST /api/v1/plans/{id}/items`, `PATCH` and `DELETE /api/v1/plans/{id}/items/{item_id}`, `GET /api/v1/plans/{id}/check`, `POST /api/v1/plans/{id}/finish`; exercise picker: `GET /api/v1/exercises` (active only), `GET /api/v1/families` |
| Sessions | `GET /api/v1/sessions` (`scope` upcoming / past, `limit`, `offset`), `POST /api/v1/sessions`, `GET /api/v1/sessions/groups` (group suggestions), `GET /api/v1/sessions/{id}/checkins/count` (next session with an open check-in, every 5 s) |
| Plan picker | `GET /api/v1/plans?schedulable=true` (ready and locked plans; `q`, `sort`) |
| Participant check-in (public) | `GET /api/v1/checkin/{token}` (coach name, start, body parts EN/RU, open or closed), `POST /api/v1/checkin/{token}` (one anonymous answer, `204`) |
| Session page | `GET`, `PATCH`, `DELETE /api/v1/sessions/{id}`, `POST /api/v1/sessions/{id}/close`, `PATCH` participants present, `GET /api/v1/sessions/{id}/checkins/count` (every 5 s), `GET /api/v1/sessions/{id}/checkins/summary` (after closing); Prepare for class: `GET /api/v1/plans/{id}` (the class plan), `GET /api/v1/sessions/{id}/recommendations`, `POST` and `DELETE /api/v1/sessions/{id}/recommendations/{rid}/decision`, `POST /api/v1/sessions/{id}/finish-preparation`, `PATCH /api/v1/sessions/{id}` with `confirm_recalculation`; AI: `GET` (every 2 s while a run works) and `POST /api/v1/sessions/{id}/agent`, `GET /api/v1/sessions/{id}/recommendations?set=ai` |
| Groups tab | `GET /api/v1/groups` (`limit`, `offset`) |
| Group history | `GET /api/v1/groups/summary`, `GET /api/v1/groups/sessions` (`limit`, `offset`) |
| Class view | `GET /api/v1/sessions/{id}`, `GET /api/v1/sessions/{id}/plan`, `POST /api/v1/sessions/{id}/finish` |

In development Vite proxies `/api` to the backend (`API_PROXY_TARGET`, default `http://localhost:8000`); in the container nginx serves the build and proxies `/api` to the backend service, so the browser talks to one origin (no CORS).

## Navigation

The shell (`components/Layout.tsx`) is the same on every screen; the main sections are listed once in `components/navigation.ts`.

| | Desktop (≥ 48em) | Mobile (< 48em) |
|---|---|---|
| Main sections (Sessions, Plans, Library, Rules) | Top bar: Kinetune · Sessions · Plans · Library · Rules · gear (Settings) | Top bar: Kinetune · gear; floating bottom tab bar Sessions · Plans · Library · Rules |
| Inner screens (exercise card, plan, session, class view, group history, Settings, About, 404) | Same top bar | Only a Back button in the top bar, no tab bar |
| Login | No shell: "Kinetune" in the corner, the form in a white card in the middle | No shell: "Kinetune" above the form |

Back returns to the previous page of the app; when the screen was opened directly, it goes to the parent screen (exercise card → library, a plan → plans list, About → Settings, others → Sessions). The active section is marked with `aria-current="page"`; a "Skip to content" link is the first focusable element. The Library section has two tabs, Exercises and Families, which are routes (`/library/exercises`, `/library/families`); the old addresses `/exercises`, `/exercises/:id` and `/families` redirect to them. **Rules** (`/rules`) describes the training rules in plain words in three sections: the plan check (the same titles as in the builder), the suggestions from check-ins and how a substitute is chosen. The contents list "On this page" stays in view on desktop and marks the section being read; on a phone it is a row of links. The text is static and has no rule codes; its source is the `rule` table, so a changed rule is changed on this page too. About is not in the main navigation: it is linked from Settings and from the login page, and it is readable without a login.

The **About page** (`/about`; linked from Settings and from the login page, readable without login) explains the platform to the coach: four numbered steps of a class (a row on desktop, a list on a phone), the exercise library, privacy. "How the rules work" opens `/rules` and "Open the library" the exercises; without a login both ask for it first.

The **login page** (`/login`) has e-mail, password (with a Show / Hide button), "Log in" and two notes: participants need no account, and "No account or forgot the password? Ask the studio admin." (no sign-up and no reset: the account script makes accounts and resets passwords). A wrong e-mail or password shows one message, "Wrong email or password. Check them and try again.", and marks both fields, so the page never tells which e-mail has an account; after 5 failed attempts the API locks the e-mail for 15 minutes and the page shows its message. **Settings** (`/settings`, 640 px wide) has Profile (the name, which participants see on the check-in page, with Save, enabled only when the name changed; the e-mail read-only with a lock: "Your login. Only the admin can change it."), Password ("Change password" opens a dialog, a bottom sheet on phones: current, new with "At least 10 characters.", repeat; "You stay logged in on this device. Other devices will need the new password."), the About link and "Log out". English is the only coach language, so there is no language switch.

The **plans list** (`/plans`) shows the coach's plans 20 at a time with "Show more": search by name (the same `SearchBox` as the library: 300 ms pause, 2–100 characters), status filter All / Draft / Ready / Locked (a segmented control, buttons with `aria-pressed`), sort Recently used (default) / Last edited / Name / Duration, and the count next to the title. Status, duration, "used in N classes" and "last used" come from the API (`display_status`, `duration_sec`, `used_count`, `last_used_at`); dates are shown in the studio time zone (Europe/Vilnius) as "Tue, 15 Dec", edits as "edited today / yesterday / N days ago". Desktop: a table; the name opens the plan, a draft has "Continue", the "…" menu has Duplicate (the copy is a new draft; a toast names it and the list reloads). Mobile (from 360 px): one card per plan with the status chip and one line "45 min · 16 exercises · last used Tue, 15 Dec"; the card opens the plan; no row buttons, as in the design. Ready and locked plans have "Schedule" (desktop), which opens New session with that plan chosen (`/sessions?new=1&plan=ID`).

The **plan builder** (`/plans/new`, `/plans/:id`) shows the plan in three phases (Warm-up, Main part, Cool-down). Above them: the name with a pencil to rename it, the status (Draft / Ready), the save state ("Saving…", "All changes saved", "Not saved") and a duration card (calculated minutes, the target as a choice of 10–125 minutes, "Within ±5 min" or "N min over/under the target", a bar from 0 to the target plus 10 minutes with the allowed ±5 minutes and the target mark, the time of each phase). Each item shows its number, name, mode, difficulty and seconds per repetition, the reps (1–200, saved on Enter or when the field is left, Escape restores), the side (Alternating / Left / Right; alternating reps are the total of both sides, so an odd number shows "Even numbers only." and is not saved; "Symmetric" for symmetric exercises; Left adds the Right item right after it), the time and a remove button. A new exercise gets 10 reps, a static one 2 (decided 15 and 29 Dec 2026; the coach changes them in the row). A dynamic exercise of one side alternates, so the 10 cover both sides. A static or stato-dynamic exercise of one side is added as a Left and Right pair, a static one with 2 reps each, a stato-dynamic one with 10 each; Alternating can still be chosen in the row. Exercises taken out of the library show "Not in the library any more". Wide screens (≥ 75em): three columns — the library panel (search, the same five filters as in the library, the phase buttons "Add to" right above the list, the count "20 of 100 exercises", a + button per exercise; an exercise already in the plan has a tinted row and "✓ In plan · Warm-up" with its phases, and adding it again is allowed with a toast "… is already in this plan. It was added again.": the recommendations never propose an exercise that is already in the plan), the plan, the plan check. Narrower screens: the plan alone; "Add" of a phase opens the library full screen with that phase chosen; a "N warnings · Show" bar opens the plan check as a bottom sheet. The plan check shows a card per warning: a short title by the meaning of the rule (`RULE_TITLE` in `utils/planBuilder.ts`, no BR codes), the API message, the place of its exercises with their current numbers ("Main part, exercises 2, 3") and "Show in plan" (highlights the items for 5 seconds and scrolls to them), then "Passed · N rules". A warning is titled by the problem ("Compensation missing"), a passed rule by the rule ("Compensation follows"). An exercise can be dragged inside its phase or to another one: it lands where it is dropped, between two rows (a line marks the place, a card with the name follows the pointer), below the last row at the end (`utils/planDrop.ts`). "Save as draft" only goes back to the list (everything is saved). "Finish plan" needs a target ("Set the target duration first."); without warnings the plan becomes Ready and the list opens with a toast; with warnings a dialog "Finish with N warnings?" lists the rules and offers "Finish anyway" / "Back to plan". A **locked plan** () opens read only on the same route, not in the builder: the title with the Locked chip, one line "40 min · 18 exercises · used in 2 classes, last on Tue, 1 Dec", a banner "This plan was used in N classes, so it can’t be changed: past classes keep exactly this plan. Make a copy to edit it.", the button "Duplicate to edit" (the copy opens in the builder, a toast names it) and the plan by phase: number, name, "20 reps × 4 s · Symmetric / Alternating / Left / Right", time; exercises taken out of the library are marked. No plan check runs for a locked plan. "Schedule a session" opens New session with this plan chosen; the banner adds "You can still schedule it."


The **sessions** home (`/sessions`) shows "New session", the next session as a large card and the tabs Upcoming / Past / Groups (`?tab=`, kept in the address so Back returns to the tab; 20 at a time, "Show more"; the next session is not repeated in the list). The next session card has "Show QR" and "Close check-in" while the check-in is open, otherwise "Open session". Desktop: a table (date, time, group, plan, status); mobile: cards with a date tile. Status chips: Scheduled, Check-in open (with a dot), Check-in closed, Ready to teach, Completed, Not completed. **New session** is a dialog (a bottom sheet on phones): date, start time, group (suggestions from earlier sessions as chips and a list), plan; the plan field opens the plan picker as the second step of the same dialog (search, sort A–Z / Duration, "Recently used", all ready and locked plans, "+ New plan"; drafts are not listed, a hint says so). A summary line shows the date, time range and length. Field errors of the API are shown at their fields. After creating, the session page opens. The **session page** (`/sessions/:id`) shows the date and time, the group, the plan and the status; the check-in count (live while open); the share card (QR code, link, "Copy link", "Show QR") right after the count on phones and in its own column on desktop; the class plan link; "Close check-in" with a stepper dialog (default = the check-ins, 1–200, a warning when fewer people than check-ins); after closing, the **check-in summary** (): the people present (a pencil changes the number while the session is closed; the counts load again) and the check-ins, a warning when there are more check-ins than people present (the shares are then counted from the check-ins), and one row per factor that anyone reported, most frequent first: "Knee · 3 of 8" with a bar (discomfort per body part, low energy, poor sleep; factors with 0 are left out). Only group counts are shown (US3.4). With no check-ins: "No check-ins received. Nobody checked in for this class. Stick to your plan." The summary is not shown while the check-in is open: a summary that changes live would let the coach link a new answer to the person who has just scanned the code. On a **recommendation card** each fact stands once: the type tag, the trigger line with the numbers, the exercises with their repetitions and side in two blocks ("In your plan" and, in the colour of the tag, "Replace with" or "+ Also show to the group"; a left/right pair is one card numbered "31–32"), and a short reason. The API explanation names the rule, the numbers and both exercises as well (US4.3); `shortExplanation()` in `src/utils/recommendationText.ts` leaves out what the card already shows, and shows an unknown or an AI-written text whole. A decided card keeps the name, the repetitions and the side; a declined or skipped one has no coloured tag, only a grey text ("Replacement declined", "Alternative declined", "Reminder skipped"); the tag of an accepted one is the short "Replacement", so the tag, the decision and Undo fit one line at 360 px. "Edit session" uses the same dialog (after check-ins the date is fixed, only changed fields are sent); "Delete session" asks first and is disabled once anyone has checked in. **Prepare for class** (; the same page while the session is `closed`): the title "Prepare for class", the check-in summary, then "Class plan" with "N of M decided" and the toggle Full plan / Only changes. The plan is shown by phase; a recommendation card stands at the place of its item, and one card stands for both items of a left/right pair (the second item is not listed again). A card shows the type tag by meaning (Replacement for everyone, Alternative, Keep in mind; no rule codes), the trigger ("Knee · 3 of 8, Low energy · 2 of 8": every factor with its count of the base), the original and the candidate with their reps ("4 reps each side" for a pair), and the explanation (an "AI-written" badge when the text comes from the LLM, LR5) and the buttons Decline / Accept (on a warning Skip / Remind in class). A decided card collapses to one row with the decision and an Undo button (an arrow back; the card opens again with the same choice); an accepted replacement shows the new exercise. Every answer of the API is the whole list, so the screen never computes decisions itself; a refused decision (e.g. decided in another tab) shows the API message and loads the list again. When more than half of the main part has a card, a notice suggests another plan. "Finish preparation" stays disabled with "Decide on all N recommendations to continue" until every card has a decision; with no cards it reads "Start class". New plan-rule warnings of the session plan open a sheet with the messages and "Finish anyway" / "Back to preparation". Changing the number present when decisions exist asks first ("Changing the number will recalculate the recommendations. Your N decisions will be reset.") and sends `confirm_recalculation`; a 409 `decisions_exist` (decided meanwhile in another tab) opens the same question. From `reviewed` on the cards are read only, without Undo. "Finish preparation" opens the class view. The session page links the class view in every status except while preparing ("Open class view"; primary when the class is ready; "Class plan as taught" after it is completed). The **class view** (`/sessions/:id/class`) shows the date and time range, the group, the plan line and the plan of the class by phase with the minutes of each phase: number, name and "10 reps · 40 s · Alternating" (Symmetric / Alternating / Left / Right). An accepted replacement simply takes the place of the original (no mark); accepted alternatives stand in a framed group "Two versions · show both to the group" numbered N.1 and N.2; an accepted warning adds "Fewer reps, smaller range, slower pace". No check-in counts are shown (US5.2 AC1). "Finish class" opens "Finish this class? The class will be marked as completed. You can’t undo this." with "Finish class" / "Keep going", and a hint below the button says when the class finishes by itself ("If you don’t, it finishes automatically at 20:00" = planned end + 15 min, the backend's rule). A class without check-ins that is still open asks "How many people came?" (the stepper of Close check-in) and is completed at once. While the preparation is not finished a notice links the session page instead. After finishing: "Class completed" with "Back to sessions". Back goes to the session page also when the class view was opened directly. The **full-screen QR** (`/sessions/:id/qr`, no navigation) shows "Scan to check in", the date and time, the QR code, the live count and the link; × or Escape goes back.

**Rules and AI** (US4.4, US4.5). While the class is prepared, the coach can ask AI for a second whole set of suggestions. The AI card has an optional wish ("Anything AI should consider?") with the warning not to write names or health details; it is hidden when the API says that no language model is configured. While AI works, the card shows its steps and the Rules set stays usable; after an error or the time limit it says so and offers "Try again" (NFR9). With an AI set the switch "Rules | AI" appears above the plan: the sets are never mixed, decisions belong to one set, and the button says which one the class uses ("Finish with Rules set" / "Finish with AI set"). The AI set opens by itself, except when the coach has already decided something in the Rules set. AI texts are marked "AI-written" (LR5); a card says whether Rules suggest the same exercise. "Ask AI again" replaces the AI set and asks first when it has decisions. On desktop the check-in summary, the AI card, the notes and the finish button stand in the left column, the plan in the right one.

The **group history** (`/groups?name=<group>`, US6.2) opens from the Groups tab, from the group name in the lists of sessions (the rest of the row opens the session) and from "Group history" on a session page. It shows the number of completed classes, the average number of people and the share of check-ins; "What repeats": in how many of the latest 10 classes with check-ins each factor was reported; and the classes, latest first, with counts and accepted changes (20 at a time, "Show more"). It appears after two completed classes. The name is a query parameter because a group is only a free text name. A new name in the session form gets a hint when the coach already has other groups, because a typo would split the history.

The **participant check-in** (`/c/:token`) opens from the QR code or the link, without an account and without the coach navigation: "Kinetune" and the RU / EN switch on top, then one line with the coach's name and the date and time of the class (never the group name), "How are you today?" and three questions: energy (Low / Normal / High, required, radio buttons), where there is discomfort (the body parts of the form as chips, several allowed, or "No discomfort", which clears the others; at least one choice) and "Poor sleep last night" (optional switch). A note says the check-in is anonymous and voluntary, that the coach sees only group totals, that it is not medical advice, that the browser only remembers that the participant answered and that group totals are used in a study of this platform (LR3, LR4). "Submit" stays disabled until the form is complete; a hint linked to it says what is missing. States: thanks after sending, "You have already checked in" (browser flag), "The check-in is closed" (closed by the coach or 30 answers; also when it closes while the form is open), "This link does not work" (unknown or malformed token, no request for a malformed one) and a load error with "Try again". A failed send keeps the answers and shows an error. Phones: one column of cards from 360 px; from 48em one 520 px panel in the middle. Inputs are native (radio, checkbox, a checkbox with `role="switch"`) inside fieldsets with legends, so the form works with the keyboard and screen readers; the language buttons are `aria-pressed` toggles named "RU Русский" / "EN English" (the name starts with the visible text).

## User flows

```mermaid
flowchart LR
    start((Open app)) -- no session --> login["/login"] -- Log in --> sessions
    start -- logged in --> sessions["/sessions<br/>next session + list"]
    sessions -- New session<br/>(plan picker) --> session["/sessions/:id<br/>session page"]
    sessions -- a session, Open session --> session
    session -- Show QR --> qr["/sessions/:id/qr<br/>full-screen QR"] -- × / Escape --> session
    qr -. participant scans .-> checkin["/c/:token<br/>check-in EN/RU"] -- Submit --> thanks["thanks; next visit:<br/>already checked in"]
    session -- Close check-in / Change /<br/>Edit / Delete --> session
    session -- decide, Undo,<br/>Finish preparation --> classview["/sessions/:id/class<br/>class view"]
    sessions -- tab Groups,<br/>group name --> group
    session -- Group history --> group["/groups?name=…<br/>group history"] -- a class --> session
    session -- Open class view --> classview
    classview -- Finish class<br/>(confirm) --> done["Class completed"] -- Back to sessions --> sessions
    plans -- Schedule --> sessions
    sessions -- tab Plans --> plans["/plans<br/>plans list"]
    plans -- search / status / sort /<br/>Show more / Duplicate --> plans
    plans -- a plan, Continue,<br/>New plan --> plan["/plans/:id, /plans/new<br/>plan builder"]
    plan -- add / reps / side / drag /<br/>remove / target (autosave) --> plan
    plan -- Finish plan: no warnings,<br/>or Finish anyway --> plans
    plan -- Back, Save as draft<br/>(filters kept) --> plans
    plans -- a locked plan --> locked["/plans/:id<br/>locked plan (read only)"]
    locked -- Duplicate to edit --> plan
    locked -- Schedule a session --> sessions
    sessions -- tab Library --> list["/library/exercises<br/>list + filters"]
    sessions -- tab Rules --> rules["/rules<br/>training rules"]
    sessions -- gear --> settings["/settings"] -- About Kinetune --> about["/about"]
    settings -- name / Change password --> settings
    settings -- Log out --> login
    login -- About --> about
    list -- filter / search / sort /<br/>Show more --> list
    list -- click a row --> detail["/library/exercises/:id<br/>exercise card"]
    detail -- click a variation,<br/>regression, progression --> detail
    detail -- Back<br/>(filters kept) --> list
    list -- tab Families --> fam["/library/families"]
    fam -- click a family --> list
    start -. unknown URL .-> nf["404 page"] -- Go to the start page --> sessions
```

Main flow ("find a gentler exercise"): open the library → filter by body part or family → open the exercise → pick a version under **Easier** → check its muscles and joint load.

The **exercise card** follows the design: chips with the main facts (mode, difficulty, starting pose, symmetric or "Asymmetric", seconds per repetition); Description (hidden when empty); Muscles and joints (main muscles, secondary muscles, joint load as a three-step bar with the level also in words); Families (each chip opens the list filtered by that family); Easier and harder (US1.3: regressions under ↓ Easier, same-level variations under = Same level, progressions under ↑ Harder; one step each; a variation that is also a regression or progression is listed only there); Compensation (any one of the listed exercises satisfies the rule). Two columns from 64em, one column below. On desktop a "‹ Library" link leads back to the list; on mobile the Back button of the top bar does it.

The **Families** tab loads all families at once (about 20, the endpoint is not paginated) and searches them by name in the browser. Each card shows the number of active exercises, the first three by name and "+ N more"; the whole card opens the filtered list.

## Error handling and loading

| Situation | Behaviour |
|---|---|
| Rendering error | `ErrorBoundary` shows a fallback with "Reload"; the error is logged |
| 404 (unknown exercise, bad id) | The page shows "Exercise not found" (no request for an invalid id) |
| 422 | The form validates first (search 2–100 characters), so the API does not see invalid input |
| 401 | The auth state becomes `out` and the login page opens; after the login the coach returns to the same screen |
| 403 | "No access" message (`origin_not_allowed` only comes from a page of another site) |
| 429 | The API message ("Too many failed attempts; try again in 15 min", or a short wait for too many requests) |
| 500 / 503 / network | Toast with a clear message + error state with "Try again" |
| Loading | Skeletons for lists and the card |

All API errors are logged to the console by `utils/logger.ts` with status, code and request id (no personal data).

## Performance

Lighthouse 12.8.2 on the production build (nginx in the container, test data), the middle one of three runs for every page. *Phone* is the standard setting of Lighthouse: a slow 4G network (1.6 Mbit/s, 150 ms delay) and a processor four times slower. *Loaded* is the largest contentful paint, the moment when the main content is visible.

| Screen | Phone: performance | Phone: loaded | Desktop: performance | Desktop: loaded | Accessibility (phone / desktop) |
|---|---|---|---|---|---|
| Check-in `/c/:token` | **99** | **1.8 s** | 100 | 0.5 s | 100 / 100 |
| Login | 99 | 1.8 s | 100 | 0.4 s | 100 / 100 |
| Sessions | 98 | 2.1 s | 100 | 0.5 s | 96 / 100 |
| Session, open check-in | 98 | 2.3 s | 100 | 0.5 s | 100 / 100 |
| Plans | 98 | 2.1 s | 100 | 0.5 s | 100 / 100 |
| Plan builder | 97 | 2.4 s | 100 | 0.6 s | 100 / 100 |
| Exercise library | 98 | 2.0 s | 100 | 0.5 s | 100 / 100 |

- **NFR1** (the check-in form loads in at most 2 s on 4G) is met: 1.8 s.
- "Best practices" is 100, and 96 on the login page: Lighthouse counts the expected `401` of `GET /auth/me` (no session yet) as a console error.
- Accessibility 96 on Sessions (phone): Lighthouse measures the text of the group link (23 px); its touch area is 44 px high (`::before`).

**Size of the application** (compressed): the common part 72 KB of JavaScript and 13 KB of CSS. The check-in form adds 10 KB and the plan builder, with drag-and-drop, 38 KB. As one file the JavaScript would be 138 KB for everybody. Very small shared files are merged in the build (`vite.config.ts`), because on a phone network twenty requests cost more than a few kilobytes too many. File names contain a hash of the content, so nginx lets the browser keep them for a year; `index.html` is checked on every visit.

To repeat the measurement: start the stack, then `npx lighthouse@12.8.2 http://localhost:8080/c/<token>` (phone) and the same with `--preset=desktop`; for a coach screen add the session cookie with `--extra-headers`.

## Responsive and accessible UI

- Breakpoints in `em`: the navigation switches at 48em (768 px: bottom tab bar below, top navigation above); card grid 1 / 2 / 3 columns at 40em and 64em; the filter bar is one row from 48em, below it the search is above the pills and the pills scroll sideways in their own row.
- Line breaks: headings use `text-wrap: balance`, other texts `text-wrap: pretty`, so a line does not hold a single last word. The participant's texts also get non-breaking spaces after prepositions and before the last word (`src/i18n/tidy.ts`), because older phones do not know `text-wrap`. `e2e/tests/wrapping.spec.ts` measures the lines at six phone widths in Chromium and WebKit, in English and Russian.
- Text fields and selects have 16 px text on touch screens (`--font-size-field`, `pointer: coarse`): iOS zooms the page in when a field with smaller text gets the focus and keeps the zoom on the next screens. Zooming by the user stays allowed (no `maximum-scale`).
- The exercise table turns into cards below 48em (name; mode, difficulty, starting pose; families), the same markup laid out with CSS grid, so there is no horizontal scroll at 360 px. The cards have no table header, so the list is sorted there with the "Sort" pill next to the count. The name link covers the whole row or card, so the row is one large touch target.
- Relative units everywhere (`rem`, `em`, `%`, `clamp()` for the H1), so browser zoom and system font size scale the interface.
- Dialogs: the keyboard focus moves into the dialog, Tab and Shift+Tab stay inside it, Escape closes it and the focus returns to where it was (`components/Dialog.tsx`).
- Touch targets ≥ 44 px (`--touch-target`): buttons, links in lists, form fields, navigation, the toast close button.
- Contrast ≥ 4.5:1 for all text colours (values in `tokens.css`), visible focus outline, labels on every field, `aria-live` for the result count and toasts, `prefers-reduced-motion` respected.
- The participant check-in (WCAG 2.1 AA, LR9) was checked with axe-core (rules WCAG 2.0/2.1 A and AA) in Chromium at 360 px and 1440 px, in English and Russian, empty, filled and closed: no violations. The radio circles and the switch, which show the state, have the 3:1 control outline.
- The login page, Settings and the Change password dialog (a bottom sheet on phones) were checked in Chromium at 360 × 800 and 1440 × 900, empty, with errors and filled: no horizontal scroll, every button and field at least 44 px high and wide. Field errors stand right under their field; under "New password" the hint "At least 10 characters." gives way to the error, so the same rule is not shown twice. The password fields have a Show / Hide button (`aria-pressed`, named "Show password" / "Hide password"); the e-mail field uses `autocomplete="username"` and the password fields `current-password` / `new-password`, so password managers fill them.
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
| dnd-kit (`@dnd-kit/core`, `@dnd-kit/sortable`, MIT) | Drag-and-drop for the plan items: pointer, touch and keyboard, screen reader announcements, small and maintained; native HTML drag-and-drop has no touch or keyboard support |
| Context + useReducer | Enough for three global slices; no extra dependency (see Approach) |
| Custom components + CSS tokens | A small UI; a UI kit would add weight. Tokens keep one palette and type scale |
| openapi-typescript (MIT) | The types follow the API description; only types, so nothing is added to the application |
| ESLint (typescript-eslint, react-hooks) + Prettier | Code quality and one formatting style (`npm run lint`, `npm run format:check`) |

## Commands

```bash
cd frontend
npm ci
npm run dev            # http://localhost:5173, API proxied to http://localhost:8000
npm run lint
npm run format:check
npm run api-types      # types from docs/api/schemas/openapi.json (api-types:check in CI)
npm run build          # type check + production build into dist/
```
