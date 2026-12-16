# Reference: authentication

Coach login and logout (NFR5) ([changelog](../CHANGELOG.md)). There is no sign-up and no "forgot password": coach accounts are created and their passwords reset by a maintenance script.

Base path: `/api/v1` · All responses are JSON.

- [POST /api/v1/auth/login](#post-apiv1authlogin) — log in, get the session cookie (public)
- [POST /api/v1/auth/logout](#post-apiv1authlogout) — remove the session cookie (public)
- [GET /api/v1/auth/me](#get-apiv1authme) — the logged-in coach (coach)

## How it works

- The coach logs in with e-mail and password. The backend checks the argon2id hash and sets the **access token** as a cookie:

  ```http
  Set-Cookie: kinetune_session=<JWT>; HttpOnly; Max-Age=604800; Path=/api; SameSite=strict
  ```

  In production the cookie also has `Secure` (HTTPS only; browsers also accept it on `http://localhost`).
- The token is a JWT signed with HS256 by a library (PyJWT); the claims are only the coach id (`sub`), the issue time (`iat`) and the expiry (`exp`, 7 days later). It is never in a response body: `HttpOnly` means page scripts cannot read it, so an injected script cannot steal it.
- The browser sends the cookie with every request to `/api`. **Every coach endpoint** (library, plans, sessions, `/auth/me`) checks it. The specification marks them with the `cookieAuth` scheme; the public operations (`/auth/login`, `/auth/logout`, `/checkin/{token}`, `/health`) have `security: []`.
- On every request the backend also reads the account: it must still be active and hold the coach role, and the token must be issued after the last password change (`app_user.password_changed_at`, compared to the second). So a deactivated coach is refused at once, and a password change logs out every other session.
- The session lasts **7 days** from login, then the coach logs in again (no "remember me", no refresh token).
- Logout removes the cookie in this browser. A token is not stored on the server, so it cannot be revoked one by one; other devices stay logged in until the token expires or the password is changed.

**Why a JWT and not a server-side session table** (decided 16 Dec 2026): the account row is read on every request anyway, so the password-change rule and deactivation work without a session table and without a migration; several backend instances can check a token without shared state. The cost is that logout cannot revoke a stolen token on the server; the `HttpOnly` cookie makes stealing it hard. Changing the signing key (`JWT_SECRET`) logs out every coach.

### Cross-site requests (CSRF)

The cookie is `SameSite=Strict`: browsers never send it with a request started by another site. As a second layer, every `POST`, `PATCH` and `DELETE` that carries an `Origin` header must come from the host it is sent to; otherwise `403 origin_not_allowed`. A request without `Origin` (curl, scripts) is allowed: it has no browser cookie to abuse.

### Development

Until the login page of the frontend is built (plan step 6.3), a request **without** the cookie acts as the coach account named by `DEV_COACH_ID` (`.env`; `2` = the demo coach of the test data). A request **with** a cookie is always checked: an invalid cookie answers `401` and never falls back to that coach. Production refuses `DEV_COACH_ID`.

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
