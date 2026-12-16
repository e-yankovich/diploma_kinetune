# Reference: check-in (public)

The participant's anonymous check-in form behind the QR code (US3.2, US3.3). [Changelog](../CHANGELOG.md).

Base path: `/api/v1` · Authentication: **none** (public) · All responses are JSON.

- [GET /api/v1/checkin/{token}](#get-apiv1checkintoken) — the form of a session
- [POST /api/v1/checkin/{token}](#post-apiv1checkintoken) — send one anonymous check-in

## Privacy and protection

- **Anonymous.** A check-in holds only energy, poor sleep, the body parts with discomfort, the form language and the time. No name, no contact, no free text; unknown fields are refused (`422`). The answer cannot be read back or changed, and the coach sees only counts ([sessions → summary](sessions.md#get-apiv1sessionssession_idcheckinssummary)).
- **No IP address** is stored, logged or used (NFR7, LR1). The token in the path is written as `***` in the nginx and backend logs.
- **Repeated answers** from the same phone are prevented by the form with a flag in the browser (localStorage), not by the server: the server has nothing that could recognise a person.
- **The token is the only key.** It is random (32 bytes, 43 characters), created with the session and printed as the QR code. An unknown token answers `404` with the same message for every token.
- **No limit per address** (decided 23 Nov 2026). Instead: answers are accepted only while the check-in is open (from the creation of the session until the coach closes it), at most **30 per session** (decided 15 Dec 2026, the same number as the NFR load target), and every field is validated. The 31st participant sees the form as closed.
- **Concurrent answers** are written one after another: the session row is locked first (`SELECT … FOR UPDATE`), so the limit holds also when many participants send at the same second (checked: 35 parallel requests → 30 × `204`, 5 × `409 checkin_full`).

## GET /api/v1/checkin/{token}

| Name | In | Rules |
|---|---|---|
| `token` | path | 43 characters `A–Z a–z 0–9 _ -`; another format → `422` |

```http
GET /api/v1/checkin/YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY
```

```json
{
  "status": "open",
  "coach_name": "Laura (demo coach)",
  "starts_at": "2026-12-22T17:00:00Z",
  "body_areas": [
    {"id": 1, "code": "head_neck", "name_en": "Head and neck", "name_ru": "Голова и шея"},
    {"id": 2, "code": "shoulder_girdle", "name_en": "Shoulder girdle", "name_ru": "Плечевой пояс"},
    {"id": 4, "code": "wrists_hands", "name_en": "Wrists and hands", "name_ru": "Запястья и кисти"},
    "…"
  ]
}
```

`status` is `open` while answers are accepted, `closed` when the coach has closed the check-in or the session already has 30 answers. `coach_name` is the display name of the coach; with `starts_at` it tells the participant which class the form is for. `body_areas` are the body parts of the check-in form (`is_in_checkin`), in body order, with names in both form languages. There is no group name (participants do not see it, decided 15 Dec 2026), no session id and no count in the answer.

| Status | When |
|---|---|
| 200 | The form |
| 404 | Unknown token: `This check-in link does not exist` |
| 422 | Malformed token |

## POST /api/v1/checkin/{token}

### Body

| Field | Type | Required | Rules |
|---|---|---|---|
| `energy` | enum | yes | `low`, `normal`, `high` |
| `poor_sleep` | boolean | yes | |
| `discomfort` | integer[] | no | Ids of body parts of the form (default empty = no discomfort), at most 10; duplicates are ignored |
| `language` | enum | yes | `en`, `ru`: the language the form was filled in |

```http
POST /api/v1/checkin/YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY
Content-Type: application/json

{"energy": "low", "poor_sleep": true, "discomfort": [9], "language": "ru"}
```

The answer is `204 No Content`: nothing to read back.

| Status | When |
|---|---|
| 204 | Received |
| 404 | Unknown token |
| 409 `checkin_closed` | `This check-in is closed`: the coach has closed the check-in |
| 409 `checkin_full` | `This check-in has received the maximum number of answers` (30) |
| 422 | Invalid or unknown field; a body part that is not in the form (`body.discomfort`) |
