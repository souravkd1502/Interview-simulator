# Interview Simulator

See [PR checks and local deployment](#pr-checks-and-local-deployment) for
GitHub setup and Docker Compose commands.

## Set up a checkout

Install Git, Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/),
Node.js 22.13+ and pnpm 12.31.0. With Node installed, you can get pnpm with
`npm install --global pnpm@12.31.0`.

From the repository root, run

```sh
python scripts/setup.py
pnpm run lint
```

Use `python3` if that is your Python command. In PowerShell, use `pnpm.cmd`
if your execution policy blocks `pnpm.ps1`.

Setup installs the workspace dependencies from `uv.lock` and `pnpm-lock.yaml`,
installs the Git pre-commit hook, and copies `.env.example` to `.env` on first
run. Rerun setup after pulling dependency changes. Keep secrets in `.env` and
document new settings with safe example values in `.env.example`.

## Run the API locally

From the repository root in Git Bash or a POSIX shell, run

```sh
sh scripts/start-api.sh
```

The launcher uses uv to fetch Uvicorn on first run. Check liveness with
`curl http://127.0.0.1:8000/health`. A running API returns HTTP 200 with
`{"status":"ok"}` even when the database and other services are offline.

Open [Swagger UI](http://127.0.0.1:8000/docs) to try the endpoint,
[ReDoc](http://127.0.0.1:8000/redoc) to read the reference, or
[OpenAPI JSON](http://127.0.0.1:8000/openapi.json) for the schema.
Press Ctrl+C to stop the server.

## Check changes

`pnpm run lint` runs Ruff lint and formatting checks, strict mypy type
checking, ESLint for JavaScript, and Prettier for supported files. Keep uv and
pnpm on PATH. The pre-commit hook applies lint fixes and formatting to staged
files and runs mypy across the repository. If files change, review the diff,
stage the fixes and retry the commit.

To run the same fixes across the repository, use

```sh
uv run --locked --all-packages pre-commit run --all-files
```

On pull requests, the lint job fails if it changes files. Download the
`lint-fixes` artifact from the workflow run, extract `lint-fixes.patch` and
run `git apply lint-fixes.patch` from the repository root to apply the changes.
The types job reports mypy errors separately.

## Add a service

The workspaces discover services in these locations automatically.

- For Python, add `services/python/<name>/pyproject.toml` and run `uv lock`.
- For Node, add `services/node/<name>/package.json` and run `pnpm install`.

Commit the updated root lockfile with the service changes.

## PR checks and local deployment

Open feature and dependency PRs into `dev`. Promote changes to `main` with a
PR from this repository's `dev` branch. Other directions fail the merge gate.
Use merge commits for promotions so that both branches share the feature history.

Lint runs on every PR. The changed paths select mypy, pytest, Vitest and
Docker builds. Shared workflow and Docker changes run all four. To run the
tests after setup, use `uv run --locked --all-packages pytest` and `pnpm test`.

### Activate GitHub checks

1. Create `main` and `dev` with the workflow files. In **Settings → Rules →
   Rulesets**, import [merge.json](.github/rulesets/merge.json). Confirm that
   **Merge gate** is required on both branches. It checks failures, cancellations
   and unexpected skips. Verify with a deliberately failing PR into `dev`.
2. Dependabot targets `dev` weekly. CodeQL runs for public repositories.
   For eligible private repositories, enable GitHub Code Security and set the
   Actions repository variable `ENABLE_CODEQL=true`. Use the checked-in advanced
   setup for CodeQL. Enable **Secret scanning** and **Push protection** in the
   repository security settings when available.
3. Register a dedicated self-hosted Linux runner with label `local-compose`,
   Docker Engine and Compose v2.24+ on the deployment machine. Restrict the
   runner group to the trusted deploy workflow on `main` where available.
   Only attach a Docker-capable runner to a repository with trusted workflow
   authors. PR jobs use GitHub-hosted runners.
4. As the runner user, run `python scripts/local_env.py /absolute/path/interview.local.env`
   once outside the checkout. Create the GitHub environment `local`, restrict
   deployment branches to `main` and set its variable `LOCAL_ENV_FILE` to that
   absolute path. Preserve the file between deployments since the databases
   initialize their credentials on first startup.
5. Select **Actions → Deploy locally → Run workflow** and choose `main`.
   The runner builds and starts Compose on its own Docker engine. The workflow
   waits for startup and prints service status. Deployment is manual.

### Run Compose directly

From the repository root, generate credentials once and start the stack.

```sh
python scripts/local_env.py
docker compose --env-file .env.local up --build --wait --wait-timeout 300
docker compose --env-file .env.local ps
```

Run `docker compose --env-file .env.local down` to stop the stack and retain
its named volumes. The `buckets` initializer exits successfully after creating
private MinIO buckets for uploads, originals, recordings and reports.

The [architecture](docs/architecture.md) maps to PostgreSQL, MongoDB, RabbitMQ,
separate application and LiveKit Redis instances, MinIO, LiveKit Server,
Egress and Ollama. LiveKit publishes signaling on `ws://127.0.0.1:7880` and
media on loopback TCP 7881 and UDP 7882. The other services use the internal
Compose network. Ollama starts with an empty model volume. To install a model,
run `docker compose --env-file .env.local exec ollama pull <model>`.

The application API, browser client, isolated runner, agents, workers,
scheduler and speech models still need implementations or model selections.
Recording requires an explicit Egress request from the future API after consent.
