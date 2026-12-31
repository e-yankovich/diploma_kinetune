# Tutorial: from a plan to a finished class

**Goal:** follow the main process of the platform with the API: create a session, collect anonymous check-ins, get recommendations, decide, and teach the class.

```mermaid
sequenceDiagram
    actor C as Coach
    participant A as API
    actor P as Participant
    C->>A: POST /sessions (a ready plan)
    A-->>C: session with checkin_token
    P->>A: GET, POST /checkin/{token} (no login)
    C->>A: POST /sessions/{id}/close (people present)
    A->>A: calculate the recommendations
    C->>A: GET /sessions/{id}/recommendations
    C->>A: POST .../decision (accepted or declined)
    C->>A: POST /sessions/{id}/finish-preparation
    C->>A: GET /sessions/{id}/plan
    C->>A: POST /sessions/{id}/finish
```

Prerequisite: the stack runs with the library and the test data, and you are logged in ([getting started](getting-started.md), steps 2 and 3). The answers below are shortened; your ids and dates are different. The tutorial changes the test data, so use a local stack.

The commands use two variables:

```bash
API=http://localhost:8000/api/v1
JSON='Content-Type: application/json'
```

## Step 1: log in

```bash
curl -s -c cookies.txt -X POST $API/auth/login -H "$JSON" \
  -d '{"email": "laura@kinetune.test", "password": "Test-Only-2026!"}'
```

## Step 2: create a session

A session needs a **ready** plan. Plan 1 of the test data ("Hips and hamstrings") is one. Use a date in the future.

```bash
curl -s -b cookies.txt -X POST $API/sessions -H "$JSON" \
  -d '{"plan_id": 1, "group_name": "Evening flow", "starts_at": "2027-01-07T18:00:00+02:00"}'
```

```json
{
  "id": 8,
  "group_name": "Evening flow",
  "starts_at": "2027-01-07T16:00:00Z",
  "ends_at": "2027-01-07T17:18:00Z",
  "status": "open",
  "display_status": "scheduled",
  "checkin_count": 0,
  "checkin_token": "YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY"
}
```

Keep both values:

```bash
ID=8
TOKEN=YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY    # the checkin_token of your answer
```

## Step 3: participants check in

The participant opens the link behind the QR code. There is **no login and no cookie**: the token is the only key.

```bash
curl -s $API/checkin/$TOKEN
```

The answer names the coach, the start of the class and the body parts of the form. Send five answers, three of them with discomfort in the knee (`9`):

```bash
for i in 1 2 3; do
  curl -s -X POST $API/checkin/$TOKEN -H "$JSON" \
    -d '{"energy": "normal", "poor_sleep": false, "discomfort": [9], "language": "en"}'
done
for i in 1 2; do
  curl -s -X POST $API/checkin/$TOKEN -H "$JSON" \
    -d '{"energy": "normal", "poor_sleep": false, "discomfort": [], "language": "en"}'
done
```

Each answer is `204` without a body: a check-in cannot be read back. The coach sees only the number:

```bash
curl -s -b cookies.txt $API/sessions/$ID/checkins/count
```

```json
{"count": 5, "status": "open"}
```

## Step 4: close the check-in

Six people are present. The API closes the check-in, locks the plan and calculates the recommendations in one transaction.

```bash
curl -s -b cookies.txt -X POST $API/sessions/$ID/close -H "$JSON" -d '{"participants_present": 6}'
```

The same request again answers `409 checkin_closed`: nothing happens twice.

## Step 5: read the recommendations

```bash
curl -s -b cookies.txt $API/sessions/$ID/recommendations
```

```json
{
  "session_id": 8,
  "set": "rules",
  "base_count": 6,
  "items": [
    {
      "id": 10,
      "rule_id": 10,
      "form": "replacement",
      "place": {"plan_item_id": 110, "exercise": {"id": 35, "name": "Quadriceps Stretch – Half-Kneeling – Dynamic"}, "reps_count": 40},
      "candidate": {"id": 39, "name": "High Lunge – Dynamic"},
      "candidate_reps_count": 40,
      "affected_count": 3,
      "decision": null
    }
  ]
}
```

Three of six people is half of the group, so the rules suggest a **replacement** for everybody. With fewer people the form would be `alternative`: the original stays and the candidate is offered next to it.

## Step 6: decide

Every card needs a decision. Here step 5 gave two cards, `10` and `11`; use the `id` values of your answer:

```bash
for CARD in 10 11; do
  curl -s -b cookies.txt -X POST $API/sessions/$ID/recommendations/$CARD/decision -H "$JSON" \
    -d '{"decision": "accepted"}'
done
```

`DELETE` on the same path takes the decision back. The platform never changes the plan by itself: only accepted cards change the class, and only this one.

## Step 7: finish the preparation

```bash
curl -s -b cookies.txt -X POST $API/sessions/$ID/finish-preparation -H "$JSON" -d '{"recommendation_set": "rules"}'
```

If a card has no decision, the answer is `409 recommendations_undecided`. Otherwise the session gets the status `reviewed`, and the decisions are final.

## Step 8: read the plan of the class

```bash
curl -s -b cookies.txt $API/sessions/$ID/plan
```

The accepted exercise stands in the place of the original, which `replaced_exercise` still names:

```json
{
  "plan_item_id": 110,
  "phase": "main",
  "exercise": {"id": 39, "name": "High Lunge – Dynamic", "is_symmetric": false},
  "reps_count": 40,
  "replaced_exercise": {"id": 35, "name": "Quadriceps Stretch – Half-Kneeling – Dynamic", "is_symmetric": false},
  "alternatives": [],
  "keep_in_mind": false
}
```

## Step 9: finish the class

```bash
curl -s -b cookies.txt -X POST $API/sessions/$ID/finish -H "$JSON" -d '{}'
```

The session is now `done`, and the class is part of the [group history](../reference/groups.md).

## Error cases to handle

| Situation | Status | `error.code` | What to do |
|---|---|---|---|
| The plan is a draft | 409 | `plan_not_ready` | Finish the plan first |
| A participant is late | 409 | `checkin_closed` | Show that the check-in is closed |
| More than 30 answers | 409 | `checkin_full` | Show the form as closed |
| A card was already decided | 409 | `already_decided` | Take the decision back, then decide again |
| The number of people changes after decisions | 409 | `decisions_exist` | Ask the coach, then send `confirm_recalculation: true` |

Optional: ask the [recommendation agent](../reference/sessions.md#get--post-apiv1sessionssession_idagent) for a second set between steps 5 and 6. All details: [sessions](../reference/sessions.md).
