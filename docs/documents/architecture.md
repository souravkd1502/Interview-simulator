# AI Interview Simulator · Local architecture

This design assumes a single development machine running Docker Compose, self-hosted LiveKit and local speech and language models. The browser connects directly to the LiveKit room for media and to the application API for session control. The API owns authorization, question order, follow-up limits, assessment deadlines and final scores.

## System overview

```mermaid
flowchart TB
    WEB["Browser · LiveKit SDK<br/>Interview, editor, MCQs and review"]

    subgraph HOST["Local machine · Docker Compose"]
        API["Application API<br/>Access, attempts and scoring"]
        RUN["Isolated code runner<br/>Test cases · no network"]

        subgraph LIVE["Live interview"]
            LK["LiveKit Server<br/>WebRTC room"]
            AG["LiveKit Agents · Python<br/>Listen, ask and speak"]
            EG["LiveKit Egress<br/>Recording with consent"]
            BUS[("LiveKit Redis<br/>Egress coordination")]
            LK <-->|Audio and captions| AG
            LK -->|Media| EG
            LK --- BUS
            EG --- BUS
        end

        subgraph JOBS["Background work"]
            MQ["RabbitMQ<br/>Assessment queues"]
            PY["Python workers<br/>MCQs, grading and reports"]
            CRON["Cron scheduler"]
            RQ[("App Redis<br/>Cache and RQ jobs")]
            CLEAN["Python RQ workers<br/>Retention and cleanup"]
            MQ --> PY
            CRON --> RQ --> CLEAN
        end

        AI["Local AI models<br/>Speech recognition, LLM and speech synthesis"]
        subgraph DATA["Persistent storage"]
            PG[("PostgreSQL<br/>Attempts, keys, grades and audit")]
            MG[("MongoDB<br/>Transcripts and subject material")]
            S3[("MinIO<br/>Recordings, uploads and PDFs")]
        end
    end

    WEB <-->|HTTPS| API
    WEB <-->|WebRTC| LK
    API -->|Dispatch| LK
    API <-->|Source and results| RUN
    API <-->|Turn state| AG
    API -->|Publish| MQ
    API <-->|Cache| RQ
    AG <--> AI
    PY <--> AI
    API <-->|Read and write| DATA
    PY -->|Save results| DATA
    CLEAN -->|Purge expired data| DATA
    EG -->|S3 upload| S3

    classDef app fill:#e2edff,stroke:#3465aa,color:#143565
    classDef live fill:#d6f5ed,stroke:#208675,color:#0d5048
    classDef job fill:#ffefd6,stroke:#bc7824,color:#754116
    classDef db fill:#eee8ff,stroke:#7958be,color:#422679
    classDef model fill:#183553,stroke:#183553,color:#ffffff
    class WEB,API,RUN app
    class LK,AG,EG,BUS live
    class MQ,PY,RQ,CLEAN,CRON job
    class PG,MG,S3 db
    class AI model
    style HOST fill:#f8fafc,stroke:#95a5bb
    style LIVE fill:#f4fffc,stroke:#91c9c1
    style JOBS fill:#fffaf2,stroke:#e7c392
    style DATA fill:#faf8ff,stroke:#bfade3
```

### What runs where

| Component | Responsibility |
| --- | --- |
| PostgreSQL | Users, roles, subjects, question versions, private keys, rubric snapshots, consent, checkpoints, scores, flags, reviewer changes and job status. |
| MongoDB | Timestamped transcript segments, approved text chunks and source references. The report links each score to its supporting transcript segments. |
| MinIO | Private buckets for uploads, approved originals, recordings and PDF reports. PostgreSQL stores object references. The API authorizes playback and downloads. |
| App Redis | Cache active turns and locks. Use a dedicated queue namespace for Python Redis Queue (RQ) cleanup jobs. Rebuild interview state from saved checkpoints after a restart. |
| LiveKit Redis | A separate Redis instance for LiveKit Server and Egress coordination. |
| RabbitMQ | Carry generation, validation, grading and report jobs to Python workers. The broker carries attempt IDs and version references. |
| Python RQ workers | A single cron scheduler enqueues retention sweeps. Workers also process deletion requests and remove abandoned uploads, expired objects and temporary files. |
| Local models | LiveKit Agents calls speech recognition, the interviewer model and speech synthesis. Assessment workers use separate generation, validation and grading prompts. Give live speech priority over batch work. |

## Voice, video and live coding

```mermaid
sequenceDiagram
    actor User as Interviewee
    participant Web as Browser
    participant API as Application API
    participant LK as LiveKit Server
    participant Agent as Python agent
    participant AI as Local models
    participant Jobs as Python workers

    User->>Web: Choose subject and check camera and microphone
    Web->>API: Start or resume with recording preference
    API->>API: Authorize, persist consent and load checkpoint
    API->>LK: Dispatch interviewer for this room if absent
    API-->>Web: Short-lived room token
    Web->>LK: Join and publish camera and microphone
    LK->>Agent: Assign room to registered agent server
    Agent->>LK: Join and subscribe to audio
    opt Active recording consent
        API->>LK: Start Egress to private MinIO bucket
    end
    loop Each question and permitted follow-up
        Agent->>API: Get approved context and remaining turns
        Agent->>AI: Generate question and synthesize speech
        Agent->>API: Commit question and rubric reference before playback
        Agent->>LK: Publish voice and captions
        LK-->>Web: Play question with captions
        Web->>LK: Send spoken answer and camera stream
        LK->>Agent: Forward audio
        Agent->>AI: Stream speech for transcription
        AI-->>Agent: Final transcript with timestamps
        Agent->>API: Save answer, usage and next checkpoint
        API->>Jobs: Queue answer grading via RabbitMQ
        Jobs->>AI: Apply fixed rubric and request evidence
        Jobs->>API: Persist score and cited transcript spans
    end
    opt Coding subject
        Web->>API: Run or submit code
        API->>API: Execute tests in sandbox and store results
        API-->>Web: Return permitted test feedback
        Agent->>API: Read code snapshot for spoken follow-up
    end
    Web->>API: Submit attempt
    API->>LK: Stop any recording and close room
    API->>Jobs: Queue remaining reviews via RabbitMQ
    Jobs->>API: Save final results and trigger report when complete
    API-->>Web: Report ready for authorized access
```

- **Resume.** Bind the room to the attempt. After a disconnect, authorize a fresh token, check for an existing agent and restore the current question, last committed answer and remaining follow-ups.
- **Recording.** Show the retention period before consent. Start Egress only with consent and stop on withdrawal or session end. Configure the shared LiveKit Redis address, a trusted local HTTPS MinIO endpoint and `force_path_style: true`. Keep camera frames out of the scoring pipeline.
- **Scoring.** Grade each completed transcript against the saved rubric on a 0–5 scale. Keep the rubric, model and prompt versions with the evidence. Send the interviewer only the context needed to ask the next question. Reviewers can correct a grade with an audited reason.
- **Code.** Use an allowed language and a fresh sandbox with CPU, wall-time and memory limits. Keep hidden tests server-side. Combine test outcomes (60%), code quality (25%) and spoken reasoning (15%).
- **Timing.** Grade completed answers while the interview continues. Track time to next question against the five-second target and time from submission to report against the 60-second target. Measure concurrency on the intended hardware.

## Multiple-choice assessment

```mermaid
flowchart TD
    ADMIN["Admin approves material and selects a topic"] --> MQ["RabbitMQ · bank generation"]
    MQ --> GEN["Python worker retrieves approved MongoDB passages"]
    GEN --> LLM["Local LLM drafts four options, a key and an explanation"]
    LLM --> CHECK{"Independent check finds one correct answer<br/>and no duplicate?"}
    CHECK -->|No| HOLD["Hold for review or regenerate"]
    CHECK -->|Yes| BANK[("PostgreSQL · versioned question bank")]
    BANK --> SELECT["API selects unseen items and fixes a deadline"]
    SELECT --> WEB["Browser receives questions and options"]
    WEB -->|Submit or time expires| SCORE["API matches saved selections to the pinned key"]
    BANK -->|Private answer key| SCORE
    SCORE --> RESULT["Save score and show explanations by topic"]
    RESULT --> PDF["RabbitMQ · Python worker creates PDF in MinIO"]

    classDef process fill:#e2edff,stroke:#3465aa,color:#143565
    classDef check fill:#d6f5ed,stroke:#208675,color:#0d5048
    classDef job fill:#ffefd6,stroke:#bc7824,color:#754116
    classDef db fill:#eee8ff,stroke:#7958be,color:#422679
    class ADMIN,SELECT,WEB,SCORE,RESULT process
    class CHECK,GEN,LLM check
    class MQ,PDF,HOLD job
    class BANK db
```

The API checks the subject, topic, difficulty and requested count against the approved bank. When supply runs low, it queues generation and validation before starting the timer. A correct selection earns one point. Wrong and skipped answers earn zero. Flags go to the admin review queue.

## Recovery and cleanup

Commit each assessment event to a PostgreSQL outbox with the attempt update. A publisher retries until RabbitMQ confirms delivery. Workers use a unique key per attempt, item and grading version to prevent duplicate grades. After the required results arrive, publish one report job. Surface failures for retry and keep the attempt accessible.

Cron enqueues a sweep for expired records. RQ workers check deletion eligibility in PostgreSQL, delete related MinIO objects and MongoDB documents, clear cached state and mark completion. Track progress per resource so a retry can finish a partially completed deletion.

## LiveKit references

Agents framework · Explicit room dispatch · Self-hosted Egress · MinIO output settings
