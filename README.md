# Robotics Telemetry Agent

A small Python agent that uses a real language model to select a read-only telemetry tool and explain the results. It starts with an empty SQLite database. No vehicle controls, synthetic runtime readings, or autonomous driving claims. The test fixtures are isolated from runtime data.

## Run locally (Bash / WSL)

Requires Python 3.10+ and a running Ollama instance with the `llama3.2` model, or a configured OpenAI-compatible model endpoint. No Python packages required.

```bash
ollama pull llama3.2
export AGENT_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
python3 agent.py
```

If Ollama runs on Windows rather than inside WSL, set `LLM_BASE_URL` to its reachable endpoint ending in `/v1`. Keep that endpoint private. Open a second terminal and use the same token value (do not publish it). Alternatively use a hosted model by setting `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` to the endpoint, model and key from your provider. Hosted model calls can incur charges.

```bash
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:8080/ask -H "Authorization: Bearer $AGENT_TOKEN" -H 'Content-Type: application/json' -d '{"question":"What is the latest vehicle status?"}'
python3 -m unittest -v
```

The health endpoint checks the process only. A request to `/ask` checks model connectivity. For ingestion, send actual measurements as an authenticated JSON POST to `/telemetry`. Accepted optional fields: `speed_mps` (nonnegative number), `battery_pct` (0–100), `sensor_ok` and `emergency_stop` (booleans). At least one field must be supplied. The server stores the latest 1,000 messages with receipt timestamps. The C++ project must supply the actual readings and adapt to this schema; no vehicle integration has been performed yet. The question endpoint selects the latest message or up to 20 historical messages, or no tool. Outputs are advisory only and may be wrong; the raw observations are included for verification.

## AWS EC2 deployment

After checking billing, provision a small Linux instance and install Docker. Transfer this folder to the instance. Do not expose port 8080 publicly. Use a hosted model API or a privately reachable model server. Small EC2 instances may be unsuitable for local LLM inference.

```bash
docker build -t robotics-agent .
export AGENT_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
# Export LLM_BASE_URL, LLM_MODEL and LLM_API_KEY for your actual model provider first.
docker volume create robotics-data
docker run -d --name robotics-agent --restart unless-stopped \
  -p 127.0.0.1:8080:8080 -v robotics-data:/data \
  -e AGENT_TOKEN -e LLM_BASE_URL -e LLM_MODEL -e LLM_API_KEY robotics-agent
```

Use SSH port forwarding from your laptop (`ssh -L 8080:127.0.0.1:8080` followed by your instance login). Restrict SSH in the security group to your IP. For public or multi-user use, add HTTPS, rate limiting, managed secrets, stronger identity and operational monitoring before exposing the service. Keep the token private. Docker administrators can inspect container environment variables. EC2, EBS, public IPs and hosted models may generate charges. Stop or remove unused resources and check billing.

## Verification

Run `python3 -m unittest -v`. Unit tests use temporary data and mocked model calls to test dispatch, not actual inference. End-to-end model and AWS deployment checks require your running model and AWS account.

## Contact

Have a project or collaboration in mind? [Contact Ricardo](https://github.com/rcastrejon91/aitaskflo-platform/issues/new?template=project-inquiry.yml). GitHub sign-in is required, and inquiries are public; keep the first message to a non-sensitive project summary.

[Explore more projects](https://github.com/rcastrejon91/aitaskflo-platform)
