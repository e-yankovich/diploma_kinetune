# Reference: errors

## Structure

Every error response — whatever the endpoint — has the same JSON body and a matching HTTP status:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Invalid request",
    "details": [
      {"location": "query.difficulty", "message": "Input should be less than or equal to 3"}
    ],
    "request_id": "61ecd5d3813c4f9e836c74afa28c7f23"
  }
}
```

| Field | Always | Description |
|---|---|---|
| `code` | yes | Stable machine-readable code (use this in clients) |
| `message` | yes | Human-readable text (may change) |
| `details` | only for `validation_error` | One entry per invalid field: `location` (`query.x`, `path.x`, `body.x`) and `message` |
| `request_id` | yes | Same value as the `X-Request-ID` response header; quote it when reporting a problem |

`405` and `500` can happen on any path, so the specification does not repeat them for every operation.

The API never returns `200` for an error, and never returns stack traces or SQL to the client; details are logged on the server.

## Codes

| HTTP | `code` | Cause | Recovery |
|---|---|---|---|
| 401 | `unauthorized` | A coach endpoint without a valid session cookie: none, invalid, expired (7 days), older than the last password change, or the account is inactive | Log in again (`POST /auth/login`) |
| 401 | `invalid_credentials` | Login with a wrong e-mail or password (one message for both) | Check the e-mail and password |
| 429 | `too_many_requests` | More than 120 coach requests a minute for one account, or 5 failed logins (or wrong current passwords) for one e-mail in 15 minutes, or 10 runs of the recommendation agent in an hour | Wait the seconds in the `Retry-After` header |
| 403 | `origin_not_allowed` | A `POST`, `PUT`, `PATCH` or `DELETE` whose `Origin` header names another site (CSRF protection) | Send the request from the app itself |
| 404 | `not_found` | The resource does not exist, belongs to another coach, or the URL is unknown | Check the id or path; reload lists |
| 405 | `http_error` | Method not allowed (e.g. `POST /api/v1/exercises`) | Use the documented method |
| 409 | `plan_locked` | A change of a locked plan (a session that uses it has its check-in closed) | Copy the plan (`POST /plans/{id}/copies`) and change the copy |
| 409 | `target_duration_missing` | Finish of a plan without a target duration | Set `target_duration_min` (`PATCH /plans/{id}`), then finish again |
| 409 | `plan_not_ready` | A session with a plan that is not ready (draft or completed): create, change the plan, close the check-in | Finish the plan, then repeat |
| 409 | `session_not_editable` | The session status does not allow the change: details after the check-in is closed, participants present before it is closed, delete after it is closed, decisions or "Finish preparation" outside `closed`, "Finish class" before the preparation is finished or after the class is completed | Reload the session |
| 409 | `session_date_fixed` | A new day for a session that already has check-ins | Keep the day; only the time can move |
| 409 | `session_has_checkins` | Delete of a session with check-ins | Keep the session |
| 409 | `already_decided` | A decision on a recommendation that already has one | Undo it (`DELETE …/decision`), then decide again |
| 409 | `recommendations_undecided` | "Finish preparation" while a recommendation has no decision | Decide every card, warnings too |
| 409 | `nothing_to_recommend` | The agent is asked, but the rules found no place that needs a change | Nothing to do |
| 409 | `agent_running` | The agent is already working on this session | Follow the run with `GET …/agent` |
| 409 | `ai_set_missing` | "Finish preparation" with the AI set, but there is none | Use the Rules set or ask the agent |
| 409 | `decisions_exist` | A new number of participants present, or a new run of the agent, would delete the coach's decisions | Send the request again with `confirm_recalculation: true` (number) or `confirm_replace: true` (agent) |
| 409 | `checkin_closed` | Closing a check-in that is already closed; a participant's answer after the check-in was closed | Coach: reload the session. Participant: nothing to do |
| 409 | `checkin_full` | A participant's answer to a session that already has 30 check-ins | Nothing to do; the form shows it as closed |
| 409 | `conflict` | A rule of the database refused the change (message from the database rule), or a value is already used | Reload; the message says what is not allowed |
| 412 | `plan_changed` | `If-Match` does not match the current plan version: another request changed the plan | Reload the plan and repeat the change |
| 422 | `validation_error` | A parameter or body field is missing, of the wrong type, out of range or unknown; or a value a rule does not allow (inactive exercise, one side of a symmetric exercise, position after the end) | Fix the field named in `details[].location` |
| 500 | `internal_error` | Unexpected server error | Retry later; report with `request_id` |
| 503 | `service_unavailable` | The database is not available, or busy (deadlock, lock or statement timeout) | Retry after a few seconds; a failed write changed nothing (one transaction per request) |
| 503 | `ai_unavailable` | No language model is configured | Use the Rules set |

Database errors are translated in one place (`app/core/error_handlers.py`): a rule of a trigger → `409`, a duplicate or a missing reference → `409`, another constraint → `422`, deadlock or timeout → `503`; the SQL text never reaches the client.

A resource of another coach answers `404`, not `403`, so its existence is not revealed.
