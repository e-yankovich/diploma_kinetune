# Getting started

This guide starts the Kinetune stack locally, logs in and makes the first API calls. Time: about 10 minutes.

## 1. Requirements

- Docker with Docker Compose v2
- `curl` (or any HTTP client)

## 2. Start the stack

From the repository root, on an empty database:

```bash
cp .env.example .env                       # set real passwords
docker compose up -d --build               # database, migrations, backend, frontend
docker compose --profile import run --rm import-library    # load the exercise library
docker compose --profile test run --rm seed-test           # load the test data: demo coach, plans, sessions
```

Check that the backend is up:

```bash
curl -s http://localhost:8000/health
```

```json
{"status": "ok"}
```

If you get `503` with `"code": "service_unavailable"`, the database is not ready yet: wait a few seconds and try again (`docker compose ps` shows the state of each service).

## 3. Log in

The library, plans, sessions and groups belong to a coach, so they need a login. The test data has the demo coach `laura@kinetune.test`; the login sets a session cookie, which curl keeps in the file `cookies.txt`:

```bash
curl -s -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email": "laura@kinetune.test", "password": "Test-Only-2026!"}'
```

```json
{"id": 2, "email": "laura@kinetune.test", "display_name": "Laura (demo coach)"}
```

Send the cookie with every following request (`-b cookies.txt`). Without it the answer is `401`:

```json
{
  "error": {
    "code": "unauthorized",
    "message": "Authentication required",
    "request_id": "b371826e2ff24245bf4e9a84d1a5eb2e"
  }
}
```

## 4. First request: list exercises

```bash
curl -s -b cookies.txt "http://localhost:8000/api/v1/exercises?difficulty=1&sort=name"
```

```json
{
  "items": [
    {
      "id": 2,
      "name": "Ankle Circles – Seated",
      "mode": "dynamic",
      "starting_pose": "seated",
      "difficulty": 1,
      "is_symmetric": true,
      "rep_duration_sec": 6,
      "is_active": true,
      "families": ["ankle mobility"]
    }
  ],
  "total": 55,
  "limit": 20,
  "offset": 0
}
```

(The answer is shortened; ids and totals depend on the imported library.) Lists come in pages of 20: `total` is the number of all matching exercises; ask for the next page with `offset=20`, or for a bigger page with `limit` (at most 100). See [pagination](../strategy.md#pagination).

## 5. Open one exercise

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/exercises/1
```

The answer contains the joints with their load level, the muscles, the compensating exercises and the two exercise graphs: `variations` (exercises of the same family, each with a `level`), `regressions` (one step easier) and `progressions` (one step harder). Full example: [reference](../reference/exercises.md#get-apiv1exercisesexercise_id).

## 6. Handle errors

Every error has the same JSON body:

```bash
curl -s -b cookies.txt "http://localhost:8000/api/v1/exercises?mode=yoga"
```

```json
{
  "error": {
    "code": "validation_error",
    "message": "Invalid request",
    "details": [
      {"location": "query.mode", "message": "Input should be 'dynamic', 'static' or 'stato_dynamic'"}
    ],
    "request_id": "9fabc97b5ec041278a3007b83b8490a9"
  }
}
```

Read `error.code` in your client, not the message text. All codes: [errors](../reference/errors.md).

## 7. Try it in the browser

Swagger UI at <http://localhost:8000/docs> shows every operation with an example. Run `POST /api/v1/auth/login` there first ("Try it out"): the browser keeps the cookie for the other operations.

## Security note

- The session cookie is `HttpOnly`: page scripts cannot read it. It is valid for 7 days ([authentication](../reference/auth.md)).
- `cookies.txt` holds a valid session. Do not commit or share it.
- The password above belongs only to the test data. A real account is made with the [account script](../../backend/README.md#account-script).
- Passwords are stored only as argon2id hashes. Participant check-ins are anonymous: no account, no IP address stored or logged.
- **Do not expose the local stack to a public network.** It binds its ports to `127.0.0.1` only.
- Never put tokens or passwords into URLs, logs or the repository.

## Next steps

- [Tutorial: find a gentler exercise](tutorial-find-a-gentler-exercise.md)
- [Tutorial: from a plan to a finished class](tutorial-one-class.md)
- [Advice for client developers](client-advice.md)
- [Reference](../README.md#contents)
