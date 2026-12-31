# Advice for client developers

Short rules for a client that works well with the Kinetune API. The platform's own frontend follows them.

| Situation | Do | Do not |
|---|---|---|
| An error | Decide by `error.code` | Compare the message text: it can change |
| `401 unauthorized` | Go to the login page once, then return to the same place | Repeat the request in a loop |
| `422 validation_error` | Show `details[].message` next to the field named in `details[].location` | Show only "Invalid request" |
| `429 too_many_requests` | Wait the seconds of the `Retry-After` header | Try again at once |
| `503 service_unavailable` | Try again after a few seconds: a failed write changed nothing | Treat it as lost data |
| A change of a plan | Send the last `version` in `If-Match`; on `412` load the plan again | Overwrite a change made in another tab |
| No answer to a `POST` that creates something | Read the list first, then decide ([repeated requests](../strategy.md#repeated-requests)) | Repeat it blindly: it can create a second object |
| A long list | Ask for the next page with `offset`; stop when `offset + limit >= total` | Ask for everything at once |
| The recommendation agent | Start it once, then ask for its state every 2 seconds until the status is not `running` | Wait for the answer in the first request |
| The number of check-ins | Ask every 5 seconds, only while the page is visible and the check-in is open | Ask all the time |
| An unknown field in an answer | Ignore it: new fields can be added in v1 | Fail on it |
| A problem to report | Quote `request_id` | Send personal data or the cookie |

**Order of requests.** Send the changes of one plan one after another. Each answer has the whole plan and its new `version`, which the next change needs.

**Privacy.** The check-in form needs no account. Do not add names, contacts or free text to it: unknown fields are refused. The coach's request to the agent goes to an external service, so it must not name people or describe their health.
