# Docker deployment and a second monitoring target

## First run: local payment demo

1. Install/start Docker Desktop with Compose, and open a terminal in the unzipped folder.
2. In PowerShell, run `Copy-Item .env.example .env`. In Bash, use `cp .env.example .env`. Fill in your own model and API key **in that local file**. Add `PAYMENT_FAILURE_MODE=database_timeout` to simulate a failing payment service.
3. Run `docker compose -f compose.yaml -f compose.app.yaml up --build`.
4. In another terminal run `docker compose -f compose.yaml -f compose.app.yaml exec -e PAYMENT_SERVICE_URL=http://payment-service:8000 api python /app/scripts/generate_traffic.py`. Leave it running while you test. On an idle demo, allow time for at least two Prometheus scrapes before interpreting a rate.
5. Open `http://127.0.0.1:8080`, choose **Running the demo locally? → Fill demo credentials**, and sign in. Submit a payment incident and wait for **Report ready**. **Run again** creates a separate investigation.
6. Stop with `docker compose -f compose.yaml -f compose.app.yaml down`. Don't add `-v` unless you mean to remove local data volumes.

The dashboard is the only **application** listener mapped to the host. Legacy demo telemetry ports in the base file bind only to loopback. FastAPI and both MCP endpoints have no host port mapping. Missing model access or a rate limit can cause a failed job even when the dashboard loads. Local Jaeger traces and API incident history are both in memory and clear when their respective services restart.

## Optional: bring your own Prometheus

Keep Sentinel and your app separate. For example, Booking Service exposes a request counter and Prometheus scrapes it; Sentinel reads the counter from Prometheus, not from your application code or database. If Prometheus is not already collecting an HTTP request counter with status codes for that service, set up that monitoring first. Use a Prometheus instance you are authorized to query.

This release can connect to **one additional service** and report its HTTP 5xx error percentage. No custom logs, traces, or automatic service discovery. Connection details are configured server-side, not in a browser form.

1. In `.env`, set `SENTINEL_DOCKER_CUSTOM_MCP_URL=http://connected-mcp:8003/mcp`. Set `SENTINEL_CUSTOM_SERVICE` to the display/service identifier and `SENTINEL_CUSTOM_PROMETHEUS_JOB` to the matching Prometheus `job` label. Set `SENTINEL_CUSTOM_PROMETHEUS_URL` to an approved origin reachable from the container. For a Prometheus container attached to the same Compose network, use its DNS name; for a host process on Docker Desktop, use `host.docker.internal`, not localhost. Use HTTPS when a read-only bearer token is configured. When serving a private network exporter, keep the connection on the intended network rather than exposing it publicly.
2. Configure `SENTINEL_CUSTOM_REQUEST_COUNTER` and `SENTINEL_CUSTOM_STATUS_LABEL` to match an HTTP request counter with a three-digit status label. For example, `http_requests_total` and `status`. The tool reports HTTP 5xx, requires observed request traffic and usable status data, and reports no measurement when the query lacks data. It does not attempt Loki or Jaeger on the connected target.
3. Run `docker compose -f compose.yaml -f compose.app.yaml --profile connected up --build`. In local development sign in with the demo account and choose **Connected service**. A local non-Docker backend can use `SENTINEL_CUSTOM_MCP_URL=http://127.0.0.1:8003/mcp` and run `uv run python -m sentinel_ai.mcp_servers.connected` in a second process instead.
4. Test against known traffic. Confirm a measurement is shown for the selected job label, then check a no-traffic case. Never assume “No evidence” means healthy.

### Example: booking-service on the same Windows laptop

If Prometheus is reachable on Windows at port 9090, add these lines to Sentinel's `.env`. The three service/metric names are examples; copy the actual names from your Prometheus results before running.

```dotenv
SENTINEL_DOCKER_CUSTOM_MCP_URL=http://connected-mcp:8003/mcp
SENTINEL_CUSTOM_PROMETHEUS_URL=http://host.docker.internal:9090
SENTINEL_CUSTOM_SERVICE=booking-service
SENTINEL_CUSTOM_PROMETHEUS_JOB=booking-service
SENTINEL_CUSTOM_REQUEST_COUNTER=http_requests_total
SENTINEL_CUSTOM_STATUS_LABEL=status
```

Use the correct port if your own Prometheus doesn't use 9090 or if that port is already taken by the payment demo. If Prometheus is in a different Compose project, either publish it to a suitable host port or explicitly share an authorized Docker network. Keep the service private; don't expose Prometheus to the public internet just for this demo. Leave the token unset for a tokenless local example; a bearer token requires an HTTPS origin.

Start Compose with the `connected` profile (step 3 above), pick **Connected service**, generate traffic in the booking app, then submit "Bookings are failing." Allow at least two scrapes. The selector means Sentinel has loaded your settings; the actual investigation checks whether it can get data. For no traffic or a missing status-labeled counter, expect no measurement, not 0%.

## Hosting checklist

The archive contains Dockerfiles and Compose configuration to build locally, not prebuilt images or a live deployment. The happy path requires your own tested model credential, a reachable metrics endpoint for the optional target, and Docker network access to pull images.

- Keep the default localhost bind until you have run both live and missing-evidence cases. For a guided internet demo, use a trusted HTTPS reverse proxy with access restricted to intended viewers. Leave both MCP services, telemetry, and the backend behind it.
- Set `SENTINEL_ENVIRONMENT=production` before hosting. Set a fresh random `SENTINEL_JWT_SECRET_KEY`, an operator username, and an Argon2id `SENTINEL_OPERATOR_PASSWORD_HASH`. From the project root, generate the hash without typing the password into a command argument: `uv run python -c "from argon2 import PasswordHasher; from getpass import getpass; print(PasswordHasher().hash(getpass()))"`. In the Compose `.env`, single-quote the value so dollar signs in the hash are literal. Production rejects development login and will not start with an invalid configuration.
- Restrict public traffic, set request/model spend budgets, and use synthetic data. Do not expose arbitrary monitoring connections. The current design is **single operator, not multi-tenant**; do not use it as a shared public service.
- Keep one API instance. Jobs are in process, not durable across restarts. A public shared product would need a real identity provider, separate project access policies, durable shared job storage, and quotas.
- When you publish source, share a demonstration video or a clearly labeled replay before offering a live anonymous backend. Do not commit real environment files, credentials, or telemetry.
