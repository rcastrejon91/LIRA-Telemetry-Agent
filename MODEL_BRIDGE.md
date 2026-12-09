# GEN model update bridge

The bridge publishes immutable, SHA-256-addressed weights and tokenizer pairs to private S3, then writes a latest pointer. EC2 polls this pointer and stages verified candidates without loading PyTorch or interrupting LIRA. It does not activate models: model architecture, strict checkpoint loading, memory and inference evaluations must be implemented and passed first. Training remains in Colab. Never put weights, credentials, patient data or operational hospital telemetry in this public Git repository.

## AWS setup

Create a general-purpose S3 bucket in us-east-2 with Block Public Access enabled, default SSE-S3 encryption and versioning enabled. Use a globally unique name and record it. Budget for storage, requests and retained versions. No bucket is created by this script. Configure a lifecycle policy after deciding how many old versions to retain; do not delete any version still referenced by a pointer or required for rollback.

Attach a scoped identity policy to the existing EC2 instance role, retaining its Systems Manager policy. Grant s3:GetObject only on arn:aws:s3:::YOUR-BUCKET/lira-models/*. No write/delete permissions. A separate authorized Colab publishing identity needs s3:PutObject and s3:GetObject on that same prefix, no delete permission. The latter allows checksum verification for existing immutable objects. Use temporary AWS credentials from an authorized role for Colab (including the session token); do not embed credentials in code, notebook output or the repo. boto3 uses its standard credential chain. EC2 uses its instance profile.

## Publish after training

In Colab, mount Drive, clone this repo, install boto3 and run the bridge after a successful checkpoint save. Example using the reported GEN-002 Stage 3 path (verify the files exist before running). Replace YOUR-BUCKET with your actual private bucket name.

    !pip -q install --upgrade boto3
    !git clone https://github.com/rcastrejon91/LIRA-Telemetry-Agent.git /content/lira-bridge
    !python /content/lira-bridge/model_bridge.py --bucket YOUR-BUCKET publish gen002 --weights /content/drive/MyDrive/GEN002_Research/stage3_generalization/gen002_phd_reasoning_final.pt --tokenizer /content/drive/MyDrive/GEN001_Research/tokenizer/gen001.json

Use the exact checkpoint actually saved by each training job. Do not automatically publish intermediate optimizer checkpoints or files still being written. One publisher per model is assumed. Use gen001 and its own checkpoint path for GEN-001.

## EC2

In Session Manager, from the repository directory:

    git pull --ff-only
    sudo apt install -y python3-venv
    python3 -m venv .bridge-venv
    .bridge-venv/bin/pip install --upgrade boto3
    .bridge-venv/bin/python model_bridge.py --bucket YOUR-BUCKET sync gen002

After a first successful sync, use the watch command instead of sync for continual polling:

    .bridge-venv/bin/python model_bridge.py --bucket YOUR-BUCKET watch gen002 --interval 300

For unattended operation after the terminal closes, install a systemd service with the same watch command, absolute paths to the interpreter/script, an unprivileged service user and Restart=on-failure. Configure one service per model; do not run simultaneous sync processes for the same model. The default cache is ~/lira-model-cache. Each content-addressed version is retained; monitor disk space and prune unused candidates manually after evaluation. Stop the watcher if no longer needed.

## Promotion and rollback

A candidate.json pointer indicates transfer integrity only, not model quality or safety. There is intentionally no automatic promotion, deserialization, or inference endpoint yet. Validate the actual architecture and tokenizer, load weights safely, compare on held-out questions and measure peak RSS under the EC2 memory budget. Only then connect an approved inference service to LIRA's OpenAI-compatible endpoint. Keep the previous verified model for rollback. This bridge does not change the existing telemetry container or its network settings.
