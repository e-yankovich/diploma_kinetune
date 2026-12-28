# Reference: groups

History of a group (US6.2): what the coach can learn from the earlier classes when planning the next one. [Changelog](../CHANGELOG.md).

Base path: `/api/v1` · Authentication: **coach** (the same as [plans](plans.md#authentication)) · All responses are JSON.

- [GET /api/v1/groups/summary](#get-apiv1groupssummary) — totals and what participants report repeatedly
- [GET /api/v1/groups/sessions](#get-apiv1groupssessions) — completed classes, paginated

**What a group is.** A group is the free text name of a session, not a separate object, so it has no id and the name is a query parameter. Names that differ only in letter case or repeated spaces are one group ("Tuesday evening" = "tuesday  EVENING"); "Tue evening" is another group.

**What is counted.** Only the coach's own **completed** classes (`done`). Only counts of the group are returned, never a single answer (US3.4, LR1). The average feedback rating of US6.2 is not included: participant feedback comes after the MVP.

| Parameter | Type | Required | Rules |
|---|---|---|---|
| `group_name` | string | yes | 1–80 characters after trimming |

## GET /api/v1/groups/summary

```http
GET /api/v1/groups/summary?group_name=Tuesday%20evening
```

```json
{
  "group_name": "Tuesday evening",
  "class_count": 2,
  "average_present": 7.0,
  "checkin_share": 0.857,
  "recent_class_count": 2,
  "factors": [
    {"factor": "discomfort", "body_area_id": 9, "name": "Knee", "class_count": 1},
    {"factor": "poor_sleep", "body_area_id": null, "name": null, "class_count": 1}
  ]
}
```

- `group_name`: as written in the latest completed class.
- `checkin_share`: all check-ins divided by all participants (the same base as KPI K2), 0–1.
- `factors`: in how many of the **latest 10 completed classes with check-ins** (`recent_class_count`) at least one participant reported the factor, most frequent first. A class without check-ins says nothing about the group, so it is not in this base.
- A name without completed classes answers 200 with `class_count` 0, `null` for the average and the share, and no factors. The page shows the history from two completed classes on (US6.2 AC1).

(The example is shortened: the test data report more factors.)

## GET /api/v1/groups/sessions

Latest first; `limit` and `offset` as in every list ([pagination](../strategy.md#pagination)).

```json
{
  "items": [
    {
      "id": 1, "starts_at": "2026-12-14T15:00:00Z",
      "plan": {"id": 1, "title": "Hips and hamstrings"},
      "participants_present": 8, "checkin_count": 6, "base_count": 8,
      "low_energy_count": 0, "poor_sleep_count": 1,
      "discomfort": [{"body_area_id": 9, "code": "knee", "name": "Knee", "count": 4}],
      "accepted_changes": [
        {"kind": "replacement",
         "exercise_name": "Quadriceps Stretch – Half-Kneeling – Static",
         "new_exercise_name": "Quadriceps Stretch – Standing – Static"}
      ]
    }
  ],
  "total": 2, "limit": 20, "offset": 0
}
```

- `discomfort`: only body parts that were reported.
- `accepted_changes`: the accepted recommendations in class order; `kind` is `replacement`, `alternative` or `advice` (an accepted warning, `new_exercise_name` is `null`). Declined ones are not listed.

## Status codes (both)

| Status | When |
|---|---|
| 200 | Always for a valid name |
| 401 | No current coach |
| 422 | `group_name` missing, empty or longer than 80 characters; invalid `limit` or `offset` |
