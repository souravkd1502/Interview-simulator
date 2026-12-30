# Recommended folder structure for Interview Simulator

Keep one repository. Use the existing Node and Python workspaces for runnable
applications, then group code inside each application by feature. Start with
the web client, API and assessment worker. A change to MCQ submission should
be easy to trace from the browser form to the API scoring rule and its tests.

The repository currently contains tooling, documentation and local infrastructure.
The application directories below are proposed. This layout assumes a Python API
so it can use the same language as the assessment workers and LiveKit agent.
The [architecture](architecture.md) defines the API's responsibilities and
leaves the implementation language open.

## Target layout

```text
Interview-simulator/
├── services/
│   ├── node/
│   │   └── web/                     # Candidate and admin browser app
│   │       ├── package.json
│   │       ├── src/
│   │       │   ├── features/
│   │       │   │   ├── subjects/
│   │       │   │   ├── mcq/
│   │       │   │   ├── reports/
│   │       │   │   ├── interview/
│   │       │   │   └── coding/
│   │       │   ├── components/      # UI shared across features
│   │       │   └── api/             # Browser client for the application API
│   │       └── tests/
│   └── python/
│       ├── api/                     # Access, attempts, deadlines and final scores
│       │   ├── pyproject.toml
│       │   ├── src/interview_api/
│       │   │   ├── main.py          # Configure and start the API
│       │   │   ├── access/
│       │   │   ├── subjects/
│       │   │   ├── mcq/
│       │   │   ├── attempts/
│       │   │   ├── reports/
│       │   │   ├── interview/
│       │   │   ├── coding/
│       │   │   └── outbox/          # Publish committed events to RabbitMQ
│       │   ├── migrations/          # Shared PostgreSQL schema history
│       │   └── tests/
│       ├── worker/                  # RabbitMQ consumers
│       │   ├── pyproject.toml
│       │   ├── src/assessment_worker/
│       │   │   ├── mcq/             # Generate and validate bank items
│       │   │   ├── grading/         # Evaluate interview answers
│       │   │   └── reports/         # Render PDFs and upload to MinIO
│       │   └── tests/
│       ├── agent/                   # LiveKit room, speech and questioning
│       ├── retention/               # Cron enqueue command and RQ worker
│       └── runner/                  # Isolated execution of candidate code
├── contracts/                       # Schemas exchanged across processes
│   ├── http/                        # Public API specification
│   └── events/                      # Versioned job payloads
├── tests/e2e/                       # Journeys spanning multiple services
├── docker/                          # Local infrastructure configuration
│   └── livekit.yaml
├── docs/                            # Requirements, architecture and guides
├── scripts/                         # Checkout setup, local environment and PR policy
├── .github/                         # Workflows and repository rules
├── .env.example
├── docker-compose.yml
├── Dockerfile                       # Current LiveKit image
├── package.json
├── pnpm-workspace.yaml
├── pnpm-lock.yaml
├── pyproject.toml
├── uv.lock
└── README.md
```

Both workspace patterns discover packages exactly one level below their
language directory. Give each Python service its own `pyproject.toml`, uniquely
named import package under `src/`, and `tests/`. Keep one lockfile per language
at the root. Follow the [service setup instructions](../README.md#add-a-service)
when adding a package.

## Where a change belongs

Paths below are relative to the service directory or its Python `src/` directory.

| Change                    | Location                                                                                                       | Responsibility                                                                                                                                               |
| ------------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Add an MCQ timer          | `web/src/features/mcq/` and `interview_api/attempts/`                                                          | The browser displays time remaining. The API fixes and enforces the deadline.                                                                                |
| Change MCQ scoring        | `interview_api/mcq/`                                                                                           | Compare saved selections with the pinned private key. Keep keys out of browser responses and public schemas.                                                 |
| Change a model prompt     | `assessment_worker/mcq/prompts/`, `assessment_worker/grading/prompts/` or `agent/src/interview_agent/prompts/` | Version prompts with the code and regression samples for their specific task.                                                                                |
| Add a report field        | `interview_api/reports/` and `assessment_worker/reports/`                                                      | The API authorizes access to saved results. The worker renders the PDF from those results.                                                                   |
| Add a database column     | `services/python/api/migrations/`                                                                              | Use one ordered PostgreSQL migration history for all writers. Update affected readers and writers together.                                                  |
| Support a coding language | `services/python/runner/`                                                                                      | Keep execution limits and language adapters in the runner. Run submissions in fresh, network-disabled sandboxes. The API owns hidden tests and final scores. |

Within a feature, keep related routes, rules and persistence code together.
For example, start with `interview_api/mcq/routes.py`, `scoring.py` and
`repository.py`. Test scoring in `api/tests/mcq/test_scoring.py`. Extract a
shared package only when multiple services need the same implementation.
Keep recordings, transcripts, generated PDFs and model weights in the storage
configured by Compose. Use synthetic samples for checked-in test fixtures.

## Build in delivery order

1. **MCQs, subjects and reports.** Add `web/`, `api/` and `worker/` as each
   becomes runnable. Start with one end-to-end journey through an approved
   question, a timed attempt, a saved score and a downloadable report.
   Keep the outbox publisher in the API package and run it as a separate command.
2. **Voice and video interviews.** Add `agent/`, the interview features and
   worker grading. The API decides the next turn and checks recording consent.
   The agent receives the context needed to ask the question.
3. **Live coding and history.** Add `runner/` and the coding features. Extend
   reports for trends and subject material handling for resume tailoring.

Add `retention/` when the first expiring records or uploads are introduced.
Run the scheduler and cleanup worker as separate commands from that package.
These milestones follow the [delivery phases](BRD_AI_Interview_System.md#11-delivery-phases).

## Integrating with the current build

- Keep the root Dockerfile for LiveKit. Put each new application Dockerfile
  beside its package manifest and use the repository root as the Compose build
  context when the image needs a workspace lockfile.
- Add a schema under `contracts/` when two processes exchange a payload. For
  example, `contracts/events/report-requested.v1.json` can describe the attempt
  ID and report version. Test the API publisher and worker against that schema.
- Update [CI path selection](../.github/workflows/ci.yml) when adding
  `contracts/` or root-level end-to-end tests. A schema-only change should
  run checks for each producer and consumer. Wire browser journeys into a
  job that starts the required services.
