FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home --uid 10001 agent && mkdir /data && chown agent:agent /data
COPY agent.py reverse_engineering.py /app/
USER agent
ENV AGENT_HOST=0.0.0.0 PORT=8080 AGENT_DB=/data/telemetry.db PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "agent.py"]
