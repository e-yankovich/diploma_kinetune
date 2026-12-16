# Getting started

This guide starts the Kinetune stack locally and makes the first API calls. Time: about 10 minutes.

## 1. Requirements

- Docker with Docker Compose v2
- `curl` (or any HTTP client)

## 2. Start the stack

From the repository root:

```bash
cp .env.example .env                       # set real passwords
docker compose up -d --build               # database, migrations, backend, frontend
docker compose --profile import run --rm import-library    # load the exercise library
```

Check that the backend is up:

```bash
curl -s http://localhost:8000/health
```

```json
{"status": "ok"}
```

If you get `503` with `"code": "service_unavailable"`, the database is not ready yet: wait a few seconds and try again (`docker compose ps` shows the state of each service).

## 3. First request: list exercises

```bash
curl -s "http://localhost:8000/api/v1/exercises?difficulty=1&sort=name"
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
      "rep_duration_sec": 2,
      "is_active": true,
      "families": ["ankle mobility"]
    }
  ],
  "total": 55,
  "limit": 20,
  "offset": 0
}
```

(The response is shortened.) Lists come in pages of 20: `total` is the number of all matching exercises; ask for the next page with `offset=20`, or for a bigger page with `limit` (at most 100). See [pagination](../strategy.md#pagination).

## 4. Open one exercise

```bash
curl -s http://localhost:8000/api/v1/exercises/1
```

The response contains the joints with their load level, the muscles, the compensating exercises and the two exercise graphs: `variations` (exercises of the same family, each with a `level`), `regressions` (one step easier) and `progressions` (one step harder). Full example: [reference](../reference/exercises.md#get-apiv1exercisesexercise_id).

## 5. Handle errors

Every error has the same JSON body:

```bash
curl -s "http://localhost:8000/api/v1/exercises?mode=yoga"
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

## Security note

- **Coach endpoints** (library, plans, sessions) need a login: `POST /api/v1/auth/login` sets an `HttpOnly` session cookie for 7 days, and the specification marks these operations with the `cookieAuth` scheme. With curl, keep the cookie in a file:

  ```bash
  curl -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login \
    -H 'Content-Type: application/json' \
    -d '{"email": "laura@kinetune.test", "password": "Test-Only-2026!"}'
  curl -b cookies.txt 'http://localhost:8000/api/v1/exercises?limit=2'
  ```

  Every environment needs the login, the local one too; the test data has the demo coach `laura@kinetune.test` with the password `Test-Only-2026!` ([authentication](../reference/auth.md)).
- Passwords are stored only as argon2id hashes; the token is a JWT from a library, never readable by page scripts. Participant check-ins stay anonymous: no account, no IP address stored or logged.
- **Do not expose the prototype on a public network.** The Compose stack binds the ports to `127.0.0.1` only.
- Never put tokens or passwords into URLs, logs or the repository.

## Next steps

- [Tutorial: find a gentler exercise](tutorial-find-a-gentler-exercise.md)
- [Endpoint reference](../reference/exercises.md)
