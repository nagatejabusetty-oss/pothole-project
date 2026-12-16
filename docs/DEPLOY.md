# Deploy on AWS (load balancer + EC2 + RDS)

```
Phone / laptop --https--> Route 53 domain
   --> Application Load Balancer (HTTPS, free ACM certificate, http -> https redirect)
   --> Target group: EC2 server(s), port 80, health check /healthz
         each server: web (Caddy: React files + /api/* -> backend) + backend (FastAPI + model)
   --> RDS PostgreSQL 16 + PostGIS (private, shared by all servers)
```
Region: **ap-south-1 (Mumbai)** for everything.
Why HTTPS: phone browsers give motion sensors only on HTTPS.

Files: `docker-compose.prod.yml`, `deploy/Caddyfile`, `deploy/env.prod.example`,
`backend/Dockerfile`, `frontend/Dockerfile`, `.dockerignore`.
Local development still uses `docker-compose.yml` (PostGIS in Docker, nothing else).

## 1. Domain + certificate
1. Buy a domain (Route 53 or any registrar). If outside Route 53, point its name servers to a
   Route 53 hosted zone (easiest) or add records at the registrar.
2. ACM (Mumbai) -> Request public certificate for `pothole.<domain>` -> DNS validation -> create
   the record -> wait for "Issued".

## 2. Security groups (create first)
| name | inbound |
|---|---|
| `sg-alb` | 80, 443 from anywhere |
| `sg-app` | 80 from `sg-alb` only; 22 from My IP only |
| `sg-db` | 5432 from `sg-app` only |
Never open 5432 or 4000 to the internet.

## 3. Database (RDS)
RDS -> PostgreSQL 16, template Free tier / Dev, `db.t4g.micro`, 20 GB, DB name `pothole`,
public access **No**, security group `sg-db`, automated backups on (7 days).
PostGIS: migration 001 runs `CREATE EXTENSION IF NOT EXISTS postgis;` (works on RDS).

## 4. App server(s) (EC2)
1. Ubuntu 24.04, **t3.small**, 20 GB, security group `sg-app`, key pair (keep the `.pem` safe).
2. Install and start:
```
ssh -i key.pem ubuntu@<server-ip>
curl -fsSL https://get.docker.com | sh && sudo usermod -aG docker ubuntu && exit
git clone <repo-url> pothole-project && cd pothole-project
cp deploy/env.prod.example deploy/.env.prod      # edit DOMAIN, DATABASE_URL, JWT_SECRET
openssl rand -hex 32                             # JWT_SECRET (SAME value on every server)
docker compose -f docker-compose.prod.yml --env-file deploy/.env.prod up -d --build
docker compose -f docker-compose.prod.yml --env-file deploy/.env.prod exec backend python -m scripts.seed   # once, demo data
```
3. Second server (for the scaling demo): same steps, same `.env.prod`. Or make an AMI from the
   first and launch it.

## 5. Load balancer
1. Target group: type Instances, HTTP 80, health check path `/healthz`, register the server(s).
2. Application Load Balancer: internet-facing, 2+ subnets, security group `sg-alb`.
   Listener 443 HTTPS -> target group, certificate from step 1. Listener 80 -> redirect to 443.
   Idle timeout 60 s is fine (uploads return 202 at once).
3. Route 53: A record (Alias) `pothole.<domain>` -> the load balancer.
4. Open `https://pothole.<domain>` on the phone.

## 6. Update / check
```
git pull && docker compose -f docker-compose.prod.yml --env-file deploy/.env.prod up -d --build   # on each server
docker compose -f docker-compose.prod.yml logs -f backend
curl https://pothole.<domain>/api/health
```
Update one server at a time so the site stays up.

## Rules for the code (so it works behind the load balancer)
- **Stateless servers**: no data in server memory or local files that another server needs. All
  state in RDS. JWT (same JWT_SECRET everywhere), no server sessions.
- Two servers may process batches at the same time. When clustering, take
  `pg_advisory_xact_lock` on a grid cell key (e.g. lat/lon rounded to 0.001) before finding or
  creating a pothole, so two servers never create two potholes for one spot.
- `python -m db.migrate` runs on every server start: it takes `pg_advisory_lock` first, so two
  servers never migrate at once, and every migration is safe to run again.
- `DATABASE_URL` uses `sslmode=require` (RDS).
- Frontend calls the API at `/api` (`VITE_API_URL=/api` in the Dockerfile); locally
  `http://localhost:4000`. Backend routes have NO `/api` prefix (Caddy removes it).
- Client IP comes from `X-Forwarded-For` (load balancer). Backend listens on `0.0.0.0:4000`.
- The backend image copies only `ai/predict.py`, `ai/features.py`, `ai/models/rf_nospeed.joblib`,
  `ai/reports/severity_levels.json`. If the model file changes in `ai/predict.py`, change
  `backend/Dockerfile` too.

## Local testing on a phone before deploy (optional)
Same Wi-Fi, `http://<laptop-ip>:5173`. Sensors are blocked on plain http, so use Android Chrome
`chrome://flags` -> "Insecure origins treated as secure", or USB `adb reverse tcp:5173 tcp:5173`.

## Money and safety
- Load balancer, RDS and EC2 all cost per hour even when idle. Billing -> Budgets alert at $10.
  After the hackathon: delete the load balancer, stop EC2, snapshot + stop RDS.
- Never commit `deploy/.env.prod`, `.pem` keys or AWS access keys.

## Scaling story (slides)
Auto Scaling Group behind the same load balancer, SQS queue + worker for batch processing,
RDS read replica for the dashboard, S3 + CloudFront for the frontend.
