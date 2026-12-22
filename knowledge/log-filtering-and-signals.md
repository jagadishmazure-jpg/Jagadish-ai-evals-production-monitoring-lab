# Log filtering and signals

By Aventure Cloud

Most interactions are fine. Filtering finds the rest: priority rules examine
more enterprise logs, explicit signals (thumbs, written feedback) carry the
most weight, and implicit signals (repeats, heavy editing, retries,
abandonment, unusual length) catch dissatisfaction users never state.
Dynamic configuration lowers the bar on day 1 and in week 1 after a release,
then raises it again — no redeploy required.

```mermaid
flowchart LR
  A[All logs] --> B[Priority + signal filters]
  B --> C[Flagged queue]
  C --> D[Human / judge review]
  D --> E[Patterns and fixes]
```
