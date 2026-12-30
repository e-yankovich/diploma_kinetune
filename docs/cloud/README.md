# Cloud deployment (AWS)

The production stack runs on one small server in AWS, region Frankfurt
(`eu-central-1`, EU, LR2). It is reachable at <https://kinetune.live> and
is deployed by the same pipeline as before: CI → manual approval → Deploy on a
self-hosted runner, which now runs on the cloud server.

The whole infrastructure is code: [`deploy/aws/kinetune.yaml`](../../deploy/aws/kinetune.yaml)
(CloudFormation). Nothing is created by hand in the console except the stack
itself, the passwords (by a script) and the GitHub settings.

## Architecture

```text
participant / coach (browser)
        │ HTTPS 443 (HTTP 80 only redirects)
        ▼
┌─ AWS eu-central-1 ─ VPC 10.20.0.0/16 ─ public subnet ───────────────────────┐
│  Security group: in 80, 443 only (no SSH)          Elastic IP (fixed)      │
│  EC2 t4g.micro, Amazon Linux 2023, encrypted gp3 disk, 1 GB swap           │
│   ┌ Docker Compose project kinetune_prod ─────────────────────────────┐    │
│   │ caddy (80/443, Let's Encrypt) → frontend (nginx) → backend → db   │    │
│   │                         network "web"           network "data"    │    │
│   │                                                 (internal)        │    │
│   └───────────────────────────────────────────────────────────────────┘    │
│   GitHub runner (user kinetune) · daily backup timer · security updates    │
└─────────────┬───────────────────────────┬──────────────────────────────────┘
              │ instance role (IAM)       │
   SSM Parameter Store             S3 bucket (backups)      CloudWatch alarms → SNS e-mail
   /kinetune/prod/* passwords      db/*.dump, 30 days       AWS Budgets → e-mail
```

| AWS service | What for | Managed by AWS |
|---|---|---|
| EC2 + Elastic IP + VPC | the server, its fixed address, own network | — |
| Systems Manager Parameter Store | passwords and the token key (SecureString, KMS encrypted) | yes |
| Systems Manager Session Manager | shell on the server without SSH keys or an open port | yes |
| S3 | database backups (encrypted, private, TLS only, expire after 30 days) | yes |
| CloudWatch alarms + SNS | automatic recovery / reboot, e-mail on failure | yes |
| AWS Budgets | e-mail when the monthly cost (before credits) passes the limit | yes |
| IAM | the server's role: only its own parameters, only write backups | yes |

## Decisions

| Decision | Why | Not chosen |
|---|---|---|
| One EC2 instance with Docker Compose | the stack is already Compose files, tested in CI; one coach, ≤ 30 check-ins per class; ~230 MB RAM measured | ECS/Fargate, Kubernetes: more cost and parts for no gain at this size |
| PostgreSQL in a container, backups to S3 | RDS costs about as much as the whole server; the schema needs our login roles and migrations anyway | RDS (would be the next step with real users) |
| Caddy in front of nginx | automatic Let's Encrypt certificates and renewal, HTTP→HTTPS, HSTS; HTTPS is required for the `Secure` session cookie | ALB + ACM: about 18 $/month |
| Session Manager, no SSH | no open port 22, no keys to lose, every session is logged by AWS | SSH with a key pair |
| Passwords in Parameter Store, read by the instance role | no passwords in GitHub, in the repository or on a laptop; generated in CloudShell | GitHub environment secrets (kept as fallback for the local runner) |
| IMDSv2 with hop limit 1 | containers cannot reach the server's AWS credentials | — |
| No NAT gateway, no load balancer | each costs more than the server | — |
| No staging | test stack in CI from the same images, e2e, smoke check with rollback, manual approval; see [CI/CD](../cicd/README.md) | a second server |

Accepted limits: one server = one availability zone; a hardware failure is
handled by EC2 automatic recovery (same disk and IP), a lost disk by the S3
backup (at most one day of data). The runner user is in the `docker` group,
which is root-equivalent on that server; the server runs nothing else.

## Cost

About 10–11 $ per month: t4g.micro ~6.1 $, public IPv4 ~3.6 $, 16 GB gp3 ~1.3 $;
S3, Parameter Store (standard), alarms and Session Manager cost cents or nothing.
Deployments do not add cost: images are built in GitHub Actions and pulled
into AWS (inbound traffic is free); `scripts/deploy.sh` keeps only the current
and the previous version on disk. The budget alarm compares the cost **before
credits**, so it also shows how fast credits are used.

## First setup (once)

Needs: an AWS account with billing access, the repository admin rights.

### 1. Passwords — AWS CloudShell

Console → region **Europe (Frankfurt)** → CloudShell (icon at the top). Upload
`deploy/aws/create-secrets.sh` (Actions → Upload file) and run:

```bash
bash create-secrets.sh
```

It creates six SecureString parameters under `/kinetune/prod/`. They are never
shown or downloaded.

### 2. Infrastructure — CloudFormation

Console → CloudFormation → Create stack → Upload `deploy/aws/kinetune.yaml`.
Stack name `kinetune`. Parameter `AlertEmail` = your e-mail; keep the others.
Tick "I acknowledge that AWS CloudFormation might create IAM resources" → Create.
About 5 minutes. Then:

- confirm the "AWS Notification – Subscription Confirmation" e-mail;
- Outputs: note `PublicIp` and `SslipAddress`.

### 3. Runner — Session Manager

GitHub → repository → Settings → Actions → Runners → **remove the old
`kinetune-mac` runner** (the old prod on the Mac stops receiving deployments)
→ New self-hosted runner → Linux, ARM64 → copy only the token from the
`config.sh` line.

AWS console → EC2 → Instances → `kinetune-prod` → Connect → Session Manager →
Connect. In that shell:

```bash
cloud-init status --wait          # first boot finished (Docker installed)
curl -fsSLO https://raw.githubusercontent.com/e-yankovich/diploma_kinetune/main/deploy/aws/install-runner.sh
sudo bash install-runner.sh <token>
```

The runner `kinetune-aws` shows as Idle.

### 4. GitHub settings

Settings → Environments → `production`:

| Setting | Value |
|---|---|
| Required reviewers | yourself ("Prevent self-review" off) |
| Deployment branches and tags | Selected: `main` |
| Variable `PROD_SECRETS` | `ssm` |
| Variable `SITE_ADDRESS` | `kinetune.live` (no `https://`); for a new server without a domain, `SslipAddress` from step 2 |
| Variable `PROD_URL` | `https://` + `SITE_ADDRESS` |

The old environment secrets (`POSTGRES_PASSWORD` …) are not used with
`PROD_SECRETS=ssm`; delete them after the first successful cloud deployment.

Settings → Rules → the ruleset of `main`: pull request required, **0
approvals** (one developer merges her own pull requests), the 12 required
checks; no bypass list (or only for emergencies).

### 5. First deployment

Actions → Deploy → Run workflow → version = the latest `sha-…` of `main`
(or merge a pull request) → approve the deployment. The log ends with
`ok   https://… answers with a valid certificate`.

### 6. Coach account

Session Manager shell:

```bash
sudo -iu kinetune
cd ~/kinetune-prod
./compose.sh exec backend python -m app.cli.accounts create --email <e-mail> --name "<name>"
```

`compose.sh` (from [`scripts/prod-compose.sh`](../../scripts/prod-compose.sh))
runs Docker Compose with the files, settings and version of the last deployment.

### 7. Own domain

Done on 28 Dec 2026: `kinetune.live`. The steps for a new domain or a new server
address:

At the registrar: DNS record **A**, host `@` (and `www` if wanted), value =
`PublicIp`. Wait until `dig +short <domain>` shows the IP. Then change the
environment variables `SITE_ADDRESS` and `PROD_URL` and run Deploy again (same
version). Caddy gets the certificate for the new name by itself. Hand out QR
codes only after this step: a check-in link contains the address.

## Daily work

1. Branch from `main` (`fix/…`, `feat/…`), commit, push, open a pull request.
2. CI runs on the pull request; merge when green.
3. CI runs on `main` and publishes the images; Deploy waits for approval.
4. Approve (Actions → the waiting run → Review deployments). Several merges
   can wait and be deployed once: approve only the newest run and reject
   the older ones.

## Operations

| Task | How |
|---|---|
| Shell on the server | EC2 → Connect → Session Manager; then `sudo -iu kinetune` |
| Stack status | `~/kinetune-prod/compose.sh ps` |
| Logs | `~/kinetune-prod/compose.sh logs --tail 100 backend` |
| Roll back | Actions → Deploy → Run workflow → an older version (same migrations and ARM images only: newer than `sha-62095fd`, see [CI/CD](../cicd/README.md)) |
| Backup now | `~/kinetune-prod/backup-db.sh` |
| Backup timer | `systemctl list-timers kinetune-backup.timer`; log: `journalctl -u kinetune-backup` |
| Restore a backup | below |
| Change a password | below |
| Pause costs (e.g. after the pilot) | delete the stack (the backup bucket is kept); create it again before the defence, restore the last backup |

### Do not update the running stack without a check

The template takes the latest Amazon Linux image. If a newer image exists, a
stack update replaces the server, and its disk with the database is deleted.
Before any update: make a backup, create a change set and check that `Instance`
does not show "Replacement: True". Changes to the first-boot script (`UserData`)
do not reach a running server; make them there by hand as well.

### Restore a backup

The server may write but not read backups. Download in CloudShell
(`aws s3 ls s3://<bucket>/db/`, `aws s3 cp s3://<bucket>/db/<file> .`), then
copy it to the server, e.g. through a short-lived presigned URL
(`aws s3 presign s3://<bucket>/db/<file> --expires-in 600`, then `curl -o` on
the server). On the server, as `kinetune`, in `~/kinetune-prod`:

```bash
./compose.sh stop backend frontend caddy
./compose.sh exec -T db sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 \
    -c "DROP SCHEMA IF EXISTS kinetune CASCADE" -c "DROP TABLE IF EXISTS public.alembic_version"'
./compose.sh exec -T db sh -c \
  'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --single-transaction' < kinetune-<date>.dump
./compose.sh start backend frontend caddy
```

The first command deletes the current data, so make a backup of it first if it
still works. `pg_restore --clean` is not enough when the database is newer than the
dump: it drops only what the dump knows, and objects of a later migration would
stay and block the next deployment. After the restore the database has the migration of
the dump; the next deployment applies the newer ones.

Tested on 29 Dec 2026 in a temporary local database with a production backup
(migration 0007), also over a database with migration 0008: the schema equals a
fresh migration, all row counts equal the dump, migration 0008 applies and
keeps every duration, the data-quality checks have no errors, the backend starts.

The login-role passwords live outside the dump (Parameter Store and the
roles); a restore into a fresh stack uses the same parameters.

### Change a password

The database login roles keep the password set when the volume was first
created. To change one: `ALTER ROLE … PASSWORD …` in the database first, then
`aws ssm put-parameter --name /kinetune/prod/<name> --type SecureString --overwrite --value …`
in CloudShell, then deploy. Changing `jwt_secret` logs every coach out.

### Key of the language model ("Ask AI")

Optional: without it the platform works with the rules only. In CloudShell
(`read -s` keeps the key out of the screen and the shell history):

```bash
read -rs OPENAI_KEY
aws ssm put-parameter --name /kinetune/prod/openai_api_key --type SecureString --overwrite --value "$OPENAI_KEY"
unset OPENAI_KEY
```

Then deploy: `scripts/fetch-ssm-secrets.sh` writes it to the server. To switch
AI off, delete the parameter and deploy again. The spending limit is the
prepaid balance at OpenAI with automatic recharge switched off.

## Requirements check (cloud-requirements)

| Item | Where |
|---|---|
| Public URL | <https://kinetune.live> (`PROD_URL`) |
| Managed services (≥ 2) | Parameter Store, S3, CloudWatch/SNS, Budgets, Session Manager |
| Secrets in a cloud store, none in the repository | Parameter Store, read by the instance role |
| Security groups / firewall | `WebSecurityGroup`: 80, 443 in; `data` network internal |
| IAM least privilege | `InstanceRole` |
| Infrastructure as code | `deploy/aws/kinetune.yaml` |
| Containers + CI/CD | Compose stack, Deploy workflow with approval and rollback |
| Restarts and recovery | `restart: unless-stopped`, healthchecks, EC2 recover/reboot alarms |
| Monitoring | CloudWatch status alarms; Prometheus stack optional (`docker-compose.monitoring.yml`) |
| Cost control | AWS Budgets, small instance, no NAT/ALB |
| Fault test | Deploy with "simulate failure" (rollback); `docker kill` a container (restart) |
