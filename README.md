# SentinelLog

A local support queue that turns fictional login failures into review tickets and suggests a team for short help desk messages. A person decides how to resolve every ticket.

```mermaid
flowchart TD
  A[Login log] --> B[Window by account]
  B --> C{Four failures?}
  C -->|Yes| D[Check for duplicate alert]
  C -->|No| E[Continue]
  D -->|New| F[Suggest team]
  G[Support request] --> F
  F --> H[Open ticket]
  H --> I[Human review]
  I --> J[Resolved]
```

## Run

Use Python 3.12 in a virtual environment. Run from this folder.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python -m uvicorn app:app --host 127.0.0.1
```

Open [the queue](http://127.0.0.1:8000/) or [interactive API docs](http://127.0.0.1:8000/docs). Import the sample twice. The first run should create one identity ticket and the second should create none. Enter “VPN connection timeout”, then “Export calendar”. The first goes to Connectivity and the second falls back to Review. Advance a ticket twice and refresh to verify persistence.

## Design

- **Detection.** Each POST to /events processes an independent batch of up to 5,000 events. It sorts timezone-aware timestamps, maintains a rolling five-minute deque per account and clears it on success. Four failures including the exact five-minute boundary trigger a ticket. An uninterrupted burst above the threshold creates just one ticket. Sorting is O(n log n).
- **Routing.** A multinomial Naive Bayes model learns token counts from 15 fictional messages, with add-one smoothing. Fewer than two distinct familiar tokens or a top-to-runner-up likelihood ratio below 2 sends the message to Review. Queue suggestions are illustrative. This tiny sample cannot establish real accuracy.
- **Persistence.** SQLite stores tickets in queue.sqlite3. A unique key identifies an alert by account and trigger instant. Replaying the same batch cannot recreate a resolved ticket. State changes check the previous state to avoid two operators accidentally advancing the same item.
- **Limits.** Use synthetic inputs only. This is a local demonstration without authentication, streaming, external AI services or automatic account actions. Events spanning multiple uploads are not correlated. Repeated rows within a batch count as separate events. Manual tickets can be repeated. Do not expose this server to the internet.

A useful next experiment is to label a separate validation set, measure per-class recall and see how changing the fallback threshold affects manual workload.
