# Reference: authentication

Coach login and logout (NFR5), the coach's own account (Settings) and the rate limits ([changelog](../CHANGELOG.md)). There is no sign-up and no "forgot password": coach accounts are created and their passwords reset by the [account script](../../backend/README.md#account-script).

Base path: `/api/v1` · All responses are JSON.

- [POST /api/v1/auth/login](#post-apiv1authlogin) — log in, get the session cookie (public)
- [POST /api/v1/auth/logout](#post-apiv1authlogout) — remove the session cookie (public)
- [GET /api/v1/auth/me](#get-apiv1authme) — the logged-in coach (coach)
- [PATCH /api/v1/auth/me](#patch-apiv1authme) — change the display name (coach)
- [PUT /api/v1/auth/me/password](#put-apiv1authmepassword) — change the password (coach)

## How it works

- The coach logs in with e-mail and password. The backend checks the argon2id hash and sets the **access token** as a cookie:

  ```http
  Set-Cookie: kinetune_session=<JWT>; HttpOnly; Max-Age=604800; Path=/api; SameSite=strict
  ```

  In production the cookie also has `Secure` (HTTPS only; browsers also accept it on `http://localhost`).
- The token is a JWT signed with HS256 by a library (PyJWT); the claims are only the coach id (`sub`), the issue time (`iat`, with microseconds) and the expiry (`exp`, 7 days later). It is never in a response body: `HttpOnly` means page scripts cannot read it, so an injected script cannot steal it.
- The browser sends the cookie with every request to `/api`. **Every coach endpoint** (library, plans, sessions, `/auth/me`) checks it. The specification marks them with the `cookieAuth` scheme; the public operations (`/auth/login`, `/auth/logout`, `/checkin/{token}`, `/health`) have `security: []`.
- On every request the backend also reads the account: it must still be active and hold the coach role, and the token must be issued after the last password change (`app_user.password_changed_at`, compared exactly; `iat` has microseconds, which a JWT NumericDate allows). So a deactivated coach is refused at once, and a password change logs out every other session.
- The session lasts **7 days** from login, then the coach logs in again (no "remember me", no refresh token).
- Logout removes the cookie in this browser. A token is not stored on the server, so it cannot be revoked one by one; other devices stay logged in until the token expires or the password is changed.

**Why a JWT and not a server-side session table** (decided 16 Dec 2026): the account row is read on every request anyway, so the password-change rule and deactivation work without a session table and without a migration; several backend instances can check a token without shared state. The cost is that logout cannot revoke a stolen token on the server; the `HttpOnly` cookie makes stealing it hard. Changing the signing key (`JWT_SECRET`) logs out every coach.

### Cross-site requests (CSRF)

The cookie is `SameSite=Strict`: browsers never send it with a request started by another site. As a second layer, every `POST`, `PATCH` and `DELETE` that carries an `Origin` header must come from the host it is sent to; otherwise `403 origin_not_allowed`. A request without `Origin` (curl, scripts) is allowed: it has no browser cookie to abuse.

### Rate limits

Decided 23 Nov 2026 and 16 Dec 2026. **No IP address** is stored, logged or used as a key (NFR7, LR1); the keys are the coach account and the login e-mail.

| What | Limit | Answer over the limit |
|---|---|---|
| Every coach request (all operations with `cookieAuth`) | 120 per account in any 60 seconds (the live check-in counter takes 12) | `429 too_many_requests` with `Retry-After` (seconds) |
| Failed logins, and wrong current passwords in Settings | 5 per e-mail in any 15 minutes; a successful login clears them | `429 too_many_requests` with `Retry-After`, also for the right password, until the oldest failure is 15 minutes old |
| Runs of the recommendation agent (`POST /sessions/{id}/agent`): each one costs calls of a language model | 10 per account in an hour | `429 too_many_requests` with `Retry-After` |

The public operations have no limit here: the check-in accepts answers only while it is open and at most 30 per session, and login and logout cost nothing until a failure. Anyone can lock the login of an e-mail for at most 15 minutes by failing on purpose; that is accepted for a one-coach pilot (the alternative, limits by IP address, is not allowed).

The per-coach limit can be raised with `RATE_LIMIT_COACH_PER_MINUTE` only for test stacks: the end-to-end tests run 12 flows in parallel as one coach account (`docker-compose.test.yml` sets 2000); every other stack keeps 120.

The counters live in the memory of the backend process (one process serves the prototype): a restart clears them, and several backend instances would need a shared store such as Redis.

### Development

There is no development shortcut: the local stack also needs a login. The test data has coach accounts (`laura@kinetune.test` is the demo coach, password `Test-Only-2026!`, [test data](../../database/test_data.md)); a real account is made with the account script ([backend → account script](../../backend/README.md#account-script)). The development fallback `DEV_COACH_ID` of API 0.9.0 was removed with the login page of the frontend (plan step 6.3); an old `.env` that still sets it is ignored.

The frontend logs in through `POST /auth/login` on its login page, learns on start whether a session exists from `GET /auth/me`, and goes back to the login page on any `401` ([frontend → authentication](../../frontend/architecture.md#authentication)).

## POST /api/v1/auth/login

Public.

Request body:

| Field | Type | Rules |
|---|---|---|
| `email` | string | 3–254 characters; case and surrounding spaces are ignored |
| `password` | string | 1–256 characters |

Unknown fields → `422`.

```bash
curl -i -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email": "laura@kinetune.test", "password": "Test-Only-2026!"}'
```

`200 OK` (and the `Set-Cookie` header above; `Cache-Control: no-store`):

```json
{"id": 2, "email": "laura@kinetune.test", "display_name": "Laura (demo coach)"}
```

(`Test-Only-2026!` is the password of every account of the test data, never of a real one.)

| Status | When |
|---|---|
| 200 | Logged in |
| 401 `invalid_credentials` | Wrong e-mail, wrong password, inactive account or no coach role — always the same message "Wrong email or password", and the same work for a missing e-mail, so the answer does not tell which e-mails exist |
| 403 `origin_not_allowed` | Sent by a page of another site |
| 422 `validation_error` | Invalid body |

## POST /api/v1/auth/logout

Public: works also without a valid session. Answers `204` with an expired `kinetune_session` cookie, which the browser deletes.

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/api/v1/auth/logout
```

| Status | When |
|---|---|
| 204 | Always (also without a session) |
| 403 `origin_not_allowed` | Sent by a page of another site |

## GET /api/v1/auth/me

Coach. The frontend asks this on start to learn whether the coach is logged in (it cannot read the cookie).

```bash
curl -b cookies.txt http://localhost:8000/api/v1/auth/me
```

`200 OK`: the same object as the login answer.

| Status | When |
|---|---|
| 200 | The cookie is valid |
| 401 `unauthorized` | No cookie, or it is invalid, expired, older than the last password change, or the account is inactive |

## PATCH /api/v1/auth/me

Coach. Settings: change the display name (shown on the participant's check-in form). The e-mail is read-only.

| Field | Type | Rules |
|---|---|---|
| `display_name` | string | 1–80 characters after trimming; inner runs of spaces become one |

Any other field (also `email`) → `422`.

```bash
curl -b cookies.txt -X PATCH http://localhost:8000/api/v1/auth/me \
  -H 'Content-Type: application/json' -d '{"display_name": "Laura"}'
```

`200 OK`: the account with the new name.

| Status | When |
|---|---|
| 200 | Saved (an unchanged name writes nothing) |
| 401, 403, 429 | As every coach operation |
| 422 `validation_error` | Empty or too long name (`body.display_name`), unknown field |

## PUT /api/v1/auth/me/password

Coach. Settings: change the password.

| Field | Type | Rules |
|---|---|---|
| `current_password` | string | The password now |
| `new_password` | string | 10–256 characters, not only spaces, not the current one |

```bash
curl -b cookies.txt -c cookies.txt -X PUT http://localhost:8000/api/v1/auth/me/password \
  -H 'Content-Type: application/json' \
  -d '{"current_password": "Test-Only-2026!", "new_password": "a new long password"}'
```

`204 No Content` with a **new** session cookie for this browser. The database moves `password_changed_at` (trigger, migration 0006), so every other session of the account answers `401` from its next request.

| Status | When |
|---|---|
| 204 | Changed |
| 401, 403 | As every coach operation |
| 422 `validation_error` | `body.current_password`: "The current password is wrong" (counts as a failed login); `body.new_password`: too short, too long, only spaces, or the same as the current one |
| 429 `too_many_requests` | 5 wrong current passwords or failed logins for this e-mail in 15 minutes, or the per-coach limit |
