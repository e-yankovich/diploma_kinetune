# Tutorial: find a gentler version of an exercise

**Goal:** a participant reports knee discomfort; the coach looks for a gentler exercise for the same stretch. This tutorial shows how a client (for example the coach's frontend) walks the exercise graphs with the API.

Background: a **variation** is another execution of the same movement — the two exercises share a family. A **regression** is an easier version (a progression followed backwards). One pair can be both: then it is "a gentler version of the same stretch".

Prerequisite: the stack runs with the library and the test data ([getting started](getting-started.md), step 2). The answers are shortened; ids and totals depend on the imported library.

## Step 0: log in

The library is open only to a logged-in coach. The login sets a session cookie; `-c` saves it in a file and `-b` sends it back:

```bash
curl -s -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email": "laura@kinetune.test", "password": "Test-Only-2026!"}'
```

```json
{"id": 2, "email": "laura@kinetune.test", "display_name": "Laura (demo coach)"}
```

A request without the cookie answers `401 unauthorized` ([authentication](../reference/auth.md)).

## Step 1 — list the families

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/families
```

```json
[
  {
    "id": 1,
    "name": "ankle mobility",
    "exercise_count": 13,
    "first_exercises": ["Ankle Circles – Seated", "Ankle Circles – Standing", "Ankle Flexion and Extension – Seated"]
  },
  {
    "id": 3,
    "name": "calf flexibility",
    "exercise_count": 17,
    "first_exercises": ["Calf Stretch – Quadruped – Dynamic", "Calf Stretch – Quadruped – Static", "Calf Stretch – Quadruped – Static-Dynamic"]
  }
]
```

Pick a family id for the filter in the next step (here `1`, "ankle mobility").

## Step 2 — list the exercises of the family

```bash
curl -s -b cookies.txt "http://localhost:8000/api/v1/exercises?family_id=1&sort=difficulty"
```

The list is sorted by difficulty, then by name, and comes as a page: the exercises are in `items`, and `total` (13) is the size of the whole family. Each item has the `id` you need for step 3.

## Step 3 — open the exercise from the plan

Suppose the plan contains "Ankle Circles – Standing" (`id` 1):

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/exercises/1
```

Shortened response:

```json
{
  "id": 1,
  "name": "Ankle Circles – Standing",
  "starting_pose": "balance",
  "joints": [{"joint": "ankle", "is_primary": true, "load_level": "medium"}],
  "variations": [
    {"id": 2, "name": "Ankle Circles – Seated", "difficulty": 1, "level": "easier"},
    {"id": 4, "name": "Ankle Flexion and Extension – Standing", "difficulty": 1, "level": "same_level"}
  ],
  "regressions": [{"id": 2, "name": "Ankle Circles – Seated", "difficulty": 1}],
  "progressions": []
}
```

## Step 4 — choose a candidate

Use the `level` of each variation:

| `level` | Meaning | Use it as |
|---|---|---|
| `same_level` | Same family, neither easier nor harder | "Same level, another execution" |
| `easier` | Same family **and** a regression | "A gentler version of the same stretch" |
| `harder` | Same family **and** a progression | Never offered to a participant with discomfort |

Here "Ankle Circles – Seated" (`easier`) removes the balance and lowers the ankle load.

## Step 5 — check the candidate

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/exercises/2
```

Compare the joints and their `load_level` with the original. A candidate for a participant with discomfort should not load the reported joint more.

## Error cases to handle

| Situation | Status | `error.code` | What to do |
|---|---|---|---|
| No cookie, or the session is older than 7 days | 401 | `unauthorized` | Log in again |
| The id does not exist (e.g. a stale link) | 404 | `not_found` | Reload the list |
| Wrong filter value (e.g. `difficulty=7`) | 422 | `validation_error` | Show `error.details[].message` next to the field |
| Database restarting | 503 | `service_unavailable` | Retry after a few seconds |

In the platform this search runs on the server: the rules BR9–BR11 find the candidate, and the coach only accepts or declines it. The next tutorial shows it: [from a plan to a finished class](tutorial-one-class.md).
