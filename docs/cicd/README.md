# CI/CD

Report on the CI/CD criteria (`cicd-requirements.md`). Every push and pull request runs the CI pipeline in GitHub Actions: code checks, build, tests, a quality gate and the Docker images. After a green CI run on `main`, the CD pipeline deploys the new images to the production stack on a self-hosted runner, checks it and rolls back on failure.

Workflows: [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml), [`.github/workflows/deploy.yml`](../../.github/workflows/deploy.yml). Scripts they run: `scripts/test-in-docker.sh`, `scripts/e2e.sh`, `scripts/docker-build.sh`, `scripts/deploy.sh`, `scripts/lock-deps.sh`, `scripts/ci/`. Checklist "requirement → where → how to check": [README](../../README.md#cicd-requirement--where--how-to-check). Related: [containers](../containers/README.md), [testing](../testing.md).

**Contents** (the documentation sections the criteria ask for)

| Required section | Here |
|---|---|
| CI/CD pipeline diagram | [Pipeline](#pipeline) |
| Description of the tool | [Tool](#tool-github-actions) |
| What is automated and why | [Stages](#stages-what-is-automated-and-why) |
| List of artifacts | [Artifacts](#artifacts) |
| Environments | [Environments](#environments) |
| Maximum level | [Deployment](#deployment-cd), [Quality gates](#quality-gates), [Maximum directions](#maximum-directions) |

## Pipeline

```mermaid
flowchart LR
    trigger([push / pull request / manual]) --> checks
    subgraph checks[1. code checks]
        lb[lint backend<br/>ruff, lock files]
        lf[lint frontend<br/>ESLint, Prettier, tsc,<br/>API types up to date]
        li[lint infrastructure<br/>shellcheck, hadolint,<br/>compose, actionlint]
        api[API spec<br/>up to date, Redocly]
        sec[dependency audit<br/>pip-audit, npm audit]
    end
    lf --> bf[2. build frontend<br/>artifact dist]
    lb --> tb[3. backend tests<br/>coverage >= 80 %]
    bf --> tf[3. frontend tests<br/>coverage >= 70 %]
    tb & tf --> sonar[4. SonarCloud<br/>quality gate]
    tb & tf --> it[4. integration tests<br/>in containers]
    tb & tf --> e2e[4. e2e tests<br/>Playwright]
    sonar & it & e2e & li & api & sec --> img[5. images<br/>bake, Trivy scan,<br/>push to GHCR on main]
    img -->|CI green on main| deploy
    subgraph deploy[Deploy workflow, self-hosted runner]
        pull[pull images<br/>sha-commit] --> up[start stack<br/>migrations first]
        up --> check{check:<br/>healthy, version,<br/>frontend, API}
        check -->|ok| good([last good version])
        check -->|failed| rb[roll back to the<br/>last good version]
    end
```

A later stage starts only when the stages it needs are green (`needs:`); any failed step fails its job and the pipeline. A newer push to the same branch cancels the older run (`concurrency`).

## Tool: GitHub Actions

| Why | Detail |
|---|---|
| The repository is on GitHub | workflows live next to the code (`.github/workflows/`), runs are linked to commits and pull requests |
| Free for a public repository | hosted Ubuntu runners for CI, GitHub Container Registry for the images |
| Built-in security features | encrypted secrets per repository and per environment, a short-lived `GITHUB_TOKEN` with per-job permissions, rulesets for `main` |
| Self-hosted runners | the CD job runs on the author's machine (label `kinetune-prod`), where the production stack lives |

Other tools (GitLab CI, Jenkins) would need a second platform or a server to run; Jenkins also has no free hosted runners. All actions are **pinned to a commit SHA** (with the version as a comment), the tool images to exact versions: a moved tag cannot change what the pipeline runs (Trivy release images were compromised in March 2026).

## Stages: what is automated and why

| Stage / job | What it does | Why | Fails when |
|---|---|---|---|
| Lint backend | `ruff check`, `ruff format --check`; lock files match the requirements (`scripts/lock-deps.sh --check`) | one code style, common mistakes found before review; the images get exactly the tested package versions | a lint or format error; a requirements file changed without its lock file |
| Lint frontend | ESLint, Prettier check, TypeScript type check, generated API types match the OpenAPI document | the same for the SPA | any error |
| Lint infrastructure | shellcheck (all shell scripts), hadolint (all Dockerfiles), `docker compose config` for every environment, actionlint | broken scripts, Dockerfiles, Compose files or workflows are found before they run | any error (hadolint from level warning) |

The infrastructure linters are installed from their GitHub releases with pinned versions and SHA-256 checksums (`scripts/ci/install-lint-tools.sh`), and `scripts/lock-deps.sh` takes the official Python image through the AWS ECR Public mirror (`public.ecr.aws/docker/library/…`, the same digest as on Docker Hub). Reason (16 Dec 2026): anonymous pulls from Docker Hub on the GitHub-hosted runners failed (`docker run` exit code 125) and stopped the pipeline although the code was fine. The other jobs still pull base images from Docker Hub (PostgreSQL, Python, nginx); if the limit hits them too, the next step is an authenticated Docker Hub login in CI (a token as a repository secret) or the same ECR mirror for those images.
| API specification | regenerates `openapi.json` from the code and compares it with the committed file; Redocly lint | the published API documentation always matches the code | the document is out of date or invalid |
| Dependency audit | `pip-audit` on the three lock files, `npm audit --audit-level=high` | known vulnerable packages never reach an image | a known vulnerability (npm: high or critical) |
| Build frontend | `tsc` + `vite build` | the SPA builds; the result is kept as an artifact | a build error |
| Backend tests | pytest: unit, API and contract tests (answers against the OpenAPI document), coverage in Cobertura XML | business logic and the HTTP layer work | a failing test or coverage below 80 % |
| Frontend tests | Vitest: unit, component and page tests, coverage | the SPA works | a failing test or coverage below 70 % |
| SonarCloud | static analysis of backend and frontend with the coverage of the test jobs; waits for the quality gate | bugs, vulnerabilities, code smells and duplication are checked on every change | the quality gate fails |
| Integration tests | `scripts/test-in-docker.sh`: database (DDL smoke, privileges, data quality), backend with PostgreSQL, frontend — in containers, throw-away database, random passwords | the parts work together on the real database | any suite fails |
| End-to-end tests | `scripts/e2e.sh`: Playwright in a real browser against the whole stack, desktop and phone | the user flows work end to end | any flow fails |
| Images | `docker buildx bake` from `docker-compose.yml` with a layer cache; sizes and Trivy scan (`scripts/docker-build.sh --no-build --scan`); on `main` and `v*` tags push to GHCR | only tested and scanned images are published | a build error or a fixable HIGH/CRITICAL vulnerability in a project image |
| Deploy (CD) | pull the images of the commit, start the production stack (migrations first), import an empty library, check, roll back on failure (`scripts/deploy.sh`) | every green commit on `main` runs without a manual step | pull, start or check fails (the previous version is restored) |

**Triggers.** CI: every push (all branches and `v*` tags), pull requests to `main`, manual run. Deploy: after a successful CI run of a push to `main` (`workflow_run`), or manually with a version.

**Caching.** pip and npm caches of `actions/setup-python` / `actions/setup-node` (keys: the lock files); Docker layer cache in GitHub Actions per image (`type=gha`); BuildKit cache mounts for pip and npm inside the image builds.

**Reports.** Every job writes a summary on the run page: number of tests (passed, failed, skipped, time) and coverage for each suite (`scripts/ci/test-summary.py`), the result of every linter and audit, image sizes and the scan result, the SonarCloud dashboard link, the published image names, the deployed version. Linter findings of ruff appear as annotations on the changed lines.

## Artifacts

| Artifact | Produced by | Content | Kept |
|---|---|---|---|
| Docker images `ghcr.io/e-yankovich/kinetune-backend`, `-db-tools`, `-frontend` | job Images (on `main` and `v*`) | the application images, tags `sha-<commit>` or the version (`v0.2.0` → `0.2.0`); never `latest`, no moving tag | GHCR, public |
| `frontend-dist` | Build frontend | the built SPA (`dist/`) | 90 days |
| `backend-test-reports` | Backend tests | JUnit XML, Cobertura coverage XML | 90 days |
| `frontend-test-reports` | Frontend tests | JUnit XML, coverage (json-summary, lcov) | 90 days |
| `integration-test-log` | Integration tests | full log of all suites in containers | 90 days |
| `e2e-report` | End-to-end tests | JUnit XML, HTML report, trace and screenshot of a failed test | 90 days |
| `image-scan-report` | Images | image sizes and the Trivy report | 90 days |

Nothing is uploaded by hand: every artifact and image is produced by the pipeline from a commit.

## Environments

| | Dev | Test | Production |
|---|---|---|---|
| Where | the developer's machine | GitHub-hosted Ubuntu runners | AWS EC2 server in `eu-central-1` ([cloud](../cloud/README.md)); before it was set up, the author's machine — both with a self-hosted runner labelled `kinetune-prod` |
| Started by | `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build` | CI jobs Integration tests and End-to-end tests | Deploy workflow (`scripts/deploy.sh`) |
| Compose project | `kinetune` | `kinetune_test`, `kinetune_e2e` (created and removed per run) | `kinetune_prod` in `~/kinetune-prod` |
| Images | built locally | built in the job | from GHCR, the tested `sha-<commit>` |
| Database | volume `kinetune_pgdata` | tmpfs, empty on every run | volume `kinetune_prod_pgdata` |
| Passwords | `.env` | random per run (`scripts/ci/make-test-env.sh`) | cloud: AWS Parameter Store, read by the server's role (`PROD_SECRETS=ssm`); local runner: secrets of the GitHub environment `production`; written as Docker secret files |
| Address | 127.0.0.1:8080 | none (no host ports) | `https://<SITE_ADDRESS>` through Caddy; 127.0.0.1:8090 on the server |

There is no staging environment on purpose: the test stack is started in CI from the same images, the e2e tests run against it, the deployment checks the new version and rolls back, and every deployment needs a manual approval. Dev and test are separated by Compose project, volume and port, so they run side by side on one machine. Details of each environment: [containers → Environments](../containers/README.md#environments-dev--test--prod).

## Deployment (CD)

`scripts/deploy.sh --version sha-<commit>`, run by `deploy.yml` on the self-hosted runner:

0. **Approval:** the job uses the GitHub environment `production`, whose protection rule asks the author to approve the deployment (Actions → the run → Review deployments). Several merges can wait; approving only the newest deploys them together.
1. **Prepare:** copy the Compose files and mounted files of the tested commit to `~/kinetune-prod` (also the Caddy config, `backup-db.sh` and `compose.sh`); write `.env` (settings, including `SITE_ADDRESS`) and `secrets/*.txt`. Cloud (`PROD_SECRETS=ssm`): all passwords and the token key from AWS Parameter Store (`scripts/fetch-ssm-secrets.sh`). Local runner: passwords from the environment secrets, and `secrets/jwt_secret.txt` (the key that signs coach access tokens) created once on the runner if it is missing.
2. **Pull** the images of the version from GHCR. If a pull fails (e.g. the tag does not exist), nothing is changed and the running version keeps working.
3. **Start** the stack; the one-shot `migrate` service applies new migrations before the backend starts (automatic database migration).
4. **Import** the exercise library if the database is new.
5. **Check:** every service healthy or completed (the backend healthcheck includes the database), backend and frontend run the new tag, the frontend answers, and the API answers through the frontend with 401 to `GET /api/v1/auth/me` without a session (every coach endpoint needs a login since API 0.9.0; until 18 Dec 2026 the check asked for 200 from the library, which the login closed). With `SITE_ADDRESS` set, the same request goes to `https://<SITE_ADDRESS>` (DNS, firewall, certificate, Caddy; it waits up to 90 s for the first certificate).
6. **Good:** the version is written to `last-good-version`; older `kinetune-*` images are removed, the new and the previous good version stay (disk space, rollback). **Failed:** the last good version is started again and checked; the job fails, so the failure is visible.

Manual run: Actions → Deploy → Run workflow, with a version (to roll back to an older release) and the option "simulate failure", which makes the check of the new version fail on purpose to demonstrate the rollback. Only one deployment runs at a time (`concurrency`).

Checked on 4 Dec 2026: first deployment (migrations, library import, checks), update with data kept, simulated failure with rollback to the previous version, deployment of a missing tag (stopped at the pull, the running version untouched). Deployment time: about 25–40 s.

Limits:
- A rollback changes the images, not the database: migrations only go forward, so a rollback is safe as long as migrations add objects and do not remove them.
- An automatic rollback works only to a version with the same migrations. The `migrate` service of an older image does not know a newer revision and stops ("Can't locate revision identified by '0007'", seen on 19 Dec 2026 when the deployment of `sha-54d3892` failed its check and the rollback to `sha-f6062b8` from before migrations 0006–0007 could not start); the stack then needs a fixed version deployed, or a manual `alembic downgrade` with the newer image before the older one starts.
- Until 19 Dec 2026 the deploy step piped the script through `tee` without `pipefail`, so a failed deployment ended with a green job; the step now runs with `shell: bash` (`-eo pipefail`) and the job fails when `scripts/deploy.sh` fails.
- The images job runs on an ARM runner and publishes `linux/arm64` images only: the cloud server (EC2 t4g) and the author's Apple Silicon machine are both ARM. The test jobs run on x86. Images published before this change (up to `sha-62095fd`) are `linux/amd64` and do not start on the cloud server, so a rollback there cannot go back to them.
- The production stack runs on AWS in Frankfurt since 27 Dec 2026 and is reachable at <https://kinetune.live> since 28 Dec 2026 ([cloud guide](../cloud/README.md)).

## Quality and error handling

- Every job fails on an error (`set -euo pipefail` in all scripts, non-zero exit codes of the tools); a failed job stops the stages that need it, so no image is published and nothing is deployed after a failure.
- Logs: one job per check, named steps, a summary per job (see Reports).
- Deployment errors: the deployment runs only after a green CI run; a failed pull changes nothing; a failed check rolls back and fails the job.

## Security

- **Secrets:** the production passwords and the token key are in AWS Parameter Store (encrypted); the server reads them with its own role during a deployment, so they are not stored in GitHub (the secrets of the GitHub environment `production` are only a fallback for a runner outside AWS); `SONAR_TOKEN` as a repository secret; the registry login uses the short-lived `GITHUB_TOKEN`. No secret is in the code or the YAML files; the test stacks use random passwords created during the run.
- **Least privilege:** `permissions: contents: read` for the workflows; only the Images job gets `packages: write`.
- **Static security analysis:** `pip-audit` and `npm audit` (dependencies), Trivy (images), SonarCloud (code); all block the pipeline.
- **Supply chain:** actions pinned to commit SHAs, tool images to exact versions; Python packages installed only from lock files with hashes, npm from `package-lock.json`.
- **Self-hosted runner and a public repository:** the deploy workflow never runs for pull requests; the automatic path accepts only CI runs of pushes to `main` of this repository; workflow runs from forks need approval (repository setting).

## Quality gates

| Gate | Where | Effect |
|---|---|---|
| Coverage ≥ 80 % backend, ≥ 70 % frontend | `backend/pyproject.toml` (`fail_under = 80`, the maximum level of the backend criteria), `frontend/vite.config.ts` (thresholds 70 %) | the test job fails below the threshold (measured: backend 99 % with the database, 91 % without; frontend 92 %) |
| SonarCloud quality gate ("Sonar way") | `sonar-project.properties`, job SonarCloud | bugs, vulnerabilities, security hotspots, maintainability, duplication on new code; the job waits for the gate and fails with it. State on 4 Dec 2026: gate passed, 0 bugs, 0 vulnerabilities, 0 code smells, ratings A/A/A, coverage 92.8 % |
| Ruleset for `main` | repository settings | the 12 CI jobs are required status checks, changes go through a pull request, no force push, no deletion of `main` |
| Pull request template | `.github/pull_request_template.md` | checklist: green pipeline, tests, docs, migrations, no secrets, OpenAPI |

Code review: the ruleset requires a pull request with 0 approvals and lets the repository owner bypass it. The project has one developer, and GitHub does not let an author approve their own pull request; a required approval would block all work. With a second contributor the number of approvals is raised to 1.

## Maximum directions

| Direction | What is done |
|---|---|
| 1. Advanced CD | automatic database migration in CD (`migrate` before the backend); checks after the deployment; automatic rollback to the last good version; manual rollback to any published version; one deployment at a time |
| 2. Containerization | multi-stage Dockerfiles, Compose with several services and environments, images built with layer cache, scanned and published to GHCR — [containers report](../containers/README.md) |
| 4. Quality gates | SonarCloud quality gate, coverage ≥ 80 % (backend) and ≥ 70 % (frontend) as blocking checks, required status checks and pull requests for `main`, pull request template |

Also done from direction 3 (Observability): auto-tagging of the images with versions (`sha-<commit>`, release tags); Prometheus monitoring of the running stack ([monitoring](../containers/README.md#monitoring)).

## Metrics

From the run of commit `2414e29` (4 Dec 2026), GitHub-hosted runners:

| Job | Time |
|---|---|
| Lint infrastructure / frontend / backend | 12 s / 19 s / 23 s |
| API specification | 35 s |
| Dependency audit | 41 s |
| Build frontend | 20 s |
| Backend tests / frontend tests | 36 s / 16 s |
| Integration tests in containers | 67 s |
| End-to-end tests | 91 s |
| SonarCloud | 106 s |
| Images (build, scan, publish) | 100 s |
| **Whole CI pipeline** (jobs run in parallel) | **4.6 min** |
| Deploy job on the self-hosted runner | 24 s |

## Pipeline runs

Examples of successful and failed runs (logs of every stage, test and linter reports in the job summaries):

| Run | Result | What it shows |
|---|---|---|
| [CI, commit 13d36b5](https://github.com/e-yankovich/diploma_kinetune/actions/runs/47403011579) | success | all 13 jobs; test counts, coverage, linter and audit results, image sizes and scan in the summaries; images published to GHCR |
| [Deploy after CI, 13d36b5](https://github.com/e-yankovich/diploma_kinetune/actions/runs/47403932241) | success | automatic deployment after the green CI run: pull, migrations, checks |
| [CI, commit c905881](https://github.com/e-yankovich/diploma_kinetune/actions/runs/47390570584) | failure | backend test coverage below 70 %: the job fails, the later stages are skipped, no image is published |
| [CI, commit 5008ec4](https://github.com/e-yankovich/diploma_kinetune/actions/runs/47394563307) | failure | the SonarCloud quality gate fails (a vulnerability in new code): no image, the deployment is skipped |
| [Deploy, manual with "simulate failure"](https://github.com/e-yankovich/diploma_kinetune/actions/runs/47404879183) | failure | the check of the new version fails, the last good version is started again and checked; the job fails so the problem is visible |
| [Pull request #1](https://github.com/e-yankovich/diploma_kinetune/pull/1), [first run](https://github.com/e-yankovich/diploma_kinetune/actions/runs/47406243917) | failure | demo pull request with deliberate errors (never merged): ruff finds an unused import, shown on the changed line; the tests and all later jobs are skipped |
| [Pull request #1, second run](https://github.com/e-yankovich/diploma_kinetune/actions/runs/47407143917) | failure | lint fixed, one test still wrong: the backend tests fail and the summary names the failed test; the required checks block the merge |

## Restrictions

| Must not | How it is avoided |
|---|---|
| Upload artifacts by hand | all artifacts and images come from the pipeline |
| Store secrets in the repository | GitHub secrets, random passwords for test stacks; `.env` and `secrets/` git-ignored |
| "One command inside one job" | 13 jobs in CI, one per check, plus the deploy job |
| No tests | unit, API, database, integration and end-to-end tests run on every push |
| No pipeline documentation | this document |
| Fully manual deployment | automatic after every green CI run on `main`; one approval click, no manual steps |

## Setting up the runner (once)

Cloud server: [cloud → First setup](../cloud/README.md#first-setup-once) (runner, environment variables, approval, ruleset). The steps below are for a runner on the author's machine.

1. Repository → Settings → Actions → Runners → New self-hosted runner (macOS, ARM64); download into `~/actions-runner` and configure with the label: `./config.sh --url https://github.com/e-yankovich/diploma_kinetune --token <token> --name kinetune-mac --labels kinetune-prod --unattended`; start with `./run.sh` or as a service (`./svc.sh install && ./svc.sh start`). Docker must be running.
2. Settings → Environments → `production` → five environment secrets: `POSTGRES_PASSWORD`, `MIGRATOR_PASSWORD`, `API_PASSWORD`, `READER_PASSWORD`, `ADMIN_PASSWORD` (e.g. `openssl rand -hex 16` each).
3. Settings → Actions → General → require approval for workflow runs from outside collaborators.
4. SonarCloud: project `e-yankovich_diploma_kinetune` (analysis with GitHub Actions, automatic analysis off), repository secret `SONAR_TOKEN`.
5. Settings → Rules → Rulesets: `main protection` as described in Quality gates.
6. After the first deployment: create the coach account on the runner, from `~/kinetune-prod`: `docker compose -p kinetune_prod exec backend python -m app.cli.accounts create --email <e-mail> --name "<name>"` (asks for the password; [account script](../backend/README.md#account-script)).
