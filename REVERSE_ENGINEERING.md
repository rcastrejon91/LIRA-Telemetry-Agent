# Static artifact inspection tool

LIRA can now inspect explicitly supplied, authorized Python source and JSON text. This is a bounded architecture inspection tool, not a universal decompiler or an autonomous penetration-testing tool.

- Python: imports, class/function names, source locations, parameter counts and AST complexity.
- JSON: object and array structure, value type counts and depth, without returning keys or values.
- Input integrity: SHA-256 and byte count.
- Limits: 12,000 UTF-8 bytes, 3,000 structural nodes, 24 levels of nesting, bounded reports.
- No execution, subprocesses, host paths, network fetching, binary loading or file changes. Do not submit credentials, sensitive data, third-party proprietary code without permission or harmful designs.
- The caller supplies explicit authorization. Never permit a model to assert authorization on the user's behalf.

## Test without changing the running container

From the repository directory on EC2:

    git pull --ff-only
    sudo docker build -t lira-telemetry:v1.1 .
    sudo docker run --rm \
      -v "$PWD/test_agent.py:/app/test_agent.py:ro" \
      -v "$PWD/test_reverse_engineering.py:/app/test_reverse_engineering.py:ro" \
      -e PYTHONDONTWRITEBYTECODE=1 \
      lira-telemetry:v1.1 python -m unittest -v

## API

Once v1.1 is deployed, POST /analyze using the existing bearer token, with the exact JSON fields kind, source and authorized. For example:

    curl -sS http://127.0.0.1:8080/analyze \
      -H "Authorization: Bearer $AGENT_TOKEN" \
      -H 'Content-Type: application/json' \
      -d '{"kind":"python","source":"import math\nclass Demo:\n    def area(self, radius):\n        return math.pi * radius ** 2\n","authorized":true}'

The endpoint returns deterministic structural evidence and does not call a language model. The module exports TOOL_SPEC and dispatch_tool for future integration with a validated GEN-002 orchestration layer. That integration is not activated by this change; do not let an AI select files or fabricate user authorization. Treat the returned names as untrusted data and any later model explanation as advisory.

The existing telemetry endpoint is unchanged. Keep the API bound to localhost. Do not replace the running container before tests pass and existing model environment settings and the data volume have been preserved.
