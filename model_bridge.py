"""Private S3 checkpoint bridge. Stages candidates; never loads model code or promotes a model."""
import argparse
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

MODELS = ("gen001", "gen002")
FILES = {"weights.pt": 1024**3, "tokenizer.json": 32*1024**2}
CHUNK = 1024*1024
HEX = re.compile(r"[0-9a-f]{64}")
PREFIX = "lira-models"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(path):
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            h.update(chunk)
            size += len(chunk)
    return {"sha256": h.hexdigest(), "size": size}


def make_manifest(model, files):
    payload = {"schema": 1, "model": model, "files": files}
    return {**payload, "version": hashlib.sha256(canonical(payload)).hexdigest()}


def validate(manifest, model):
    if not isinstance(manifest, dict) or set(manifest) != {"schema", "model", "files", "version"}:
        raise ValueError("Invalid manifest fields")
    if manifest["schema"] != 1 or manifest["model"] != model or model not in MODELS:
        raise ValueError("Invalid manifest identity")
    files = manifest["files"]
    if not isinstance(files, dict) or set(files) != set(FILES):
        raise ValueError("Unexpected artifacts")
    for name, maximum in FILES.items():
        info = files[name]
        if not isinstance(info, dict) or set(info) != {"sha256", "size"}:
            raise ValueError("Invalid artifact metadata")
        if type(info["size"]) is not int or not 0 < info["size"] <= maximum:
            raise ValueError("Invalid artifact size")
        if not isinstance(info["sha256"], str) or not HEX.fullmatch(info["sha256"]):
            raise ValueError("Invalid digest")
    if manifest != make_manifest(model, files):
        raise ValueError("Manifest version does not match contents")
    return manifest


def atomic_json(path, data):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".pointer-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(canonical(data))
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def key(model, name):
    return f"{PREFIX}/{model}/{name}"


def publish(client, bucket, model, weights, tokenizer):
    # Invoke only after a successful save. Snapshot the two files to local disk,
    # rather than uploading a checkpoint that could still be changing.
    with tempfile.TemporaryDirectory(prefix="lira-publish-") as tmp:
        root = Path(tmp)
        for name, src in {"weights.pt": weights, "tokenizer.json": tokenizer}.items():
            src = Path(src)
            before = src.stat()
            if not src.is_file() or not 0 < before.st_size <= FILES[name]:
                raise ValueError(f"Missing or invalid source: {src}")
            shutil.copyfile(src, root / name)
            after = src.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError(f"Source changed during export: {src}")
        with (root / "tokenizer.json").open(encoding="utf-8") as stream:
            if not isinstance(json.load(stream), dict):
                raise ValueError("Expected tokenizer JSON object")
        manifest = validate(make_manifest(model, {n: digest(root / n) for n in FILES}), model)
        for name, info in manifest["files"].items():
            objkey = key(model, f"versions/{manifest['version']}/{name}")
            checksum = base64.b64encode(bytes.fromhex(info["sha256"])).decode()
            try:
                with (root / name).open("rb") as stream:
                    client.put_object(Bucket=bucket, Key=objkey, Body=stream,
                                      ContentLength=info["size"], ChecksumSHA256=checksum,
                                      ServerSideEncryption="AES256", IfNoneMatch="*")
            except client.exceptions.ClientError as exc:
                if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                    raise
                # Existing content-addressed object must have the same checksum.
                head = client.head_object(Bucket=bucket, Key=objkey, ChecksumMode="ENABLED")
                if head.get("ChecksumSHA256") != checksum or head["ContentLength"] != info["size"]:
                    raise ValueError("Existing immutable object does not match")
        # Update the pointer only after both artifacts are present.
        client.put_object(Bucket=bucket, Key=key(model, "latest.json"),
                          Body=canonical(manifest), ContentType="application/json",
                          ServerSideEncryption="AES256")
        return manifest


def sync(client, bucket, model, root):
    root = Path(root) / model
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with contextlib.closing(client.get_object(Bucket=bucket, Key=key(model, "latest.json"))["Body"]) as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Manifest too large")
    manifest = validate(json.loads(raw), model)
    dest = root / manifest["version"]
    pointer = root / "candidate.json"
    if dest.is_dir() and all(digest(dest / name) == info for name, info in manifest["files"].items()):
        if not pointer.exists() or pointer.read_bytes() != canonical(manifest):
            atomic_json(pointer, manifest)
        return manifest
    if dest.exists():
        raise ValueError("Existing local candidate failed integrity checks; inspect before retrying")
    needed = sum(info["size"] for info in manifest["files"].values())
    if shutil.disk_usage(root).free < needed + 256*1024**2:
        raise OSError("Insufficient free disk for candidate; retain existing versions")
    with tempfile.TemporaryDirectory(dir=root, prefix=".download-") as tmp:
        staged = Path(tmp) / "artifacts"
        staged.mkdir(mode=0o700)
        for name, info in manifest["files"].items():
            objkey = key(model, f"versions/{manifest['version']}/{name}")
            response = client.get_object(Bucket=bucket, Key=objkey)
            h = hashlib.sha256()
            size = 0
            with contextlib.closing(response["Body"]) as stream, (staged / name).open("xb") as out:
                if response["ContentLength"] != info["size"]:
                    raise ValueError("Unexpected object length")
                for chunk in iter(lambda: stream.read(CHUNK), b""):
                    size += len(chunk)
                    if size > info["size"]:
                        raise ValueError("Object exceeds declared size")
                    h.update(chunk)
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            if size != info["size"] or h.hexdigest() != info["sha256"]:
                raise ValueError(f"Integrity check failed for {name}")
        atomic_json(staged / "manifest.json", manifest)
        os.rename(staged, dest)
    atomic_json(pointer, manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--region", default="us-east-2")
    sub = parser.add_subparsers(dest="action", required=True)
    pub = sub.add_parser("publish")
    pub.add_argument("model", choices=MODELS)
    pub.add_argument("--weights", required=True, type=Path)
    pub.add_argument("--tokenizer", required=True, type=Path)
    for action in ("sync", "watch"):
        p = sub.add_parser(action)
        p.add_argument("model", choices=MODELS)
        p.add_argument("--root", type=Path, default=Path.home() / "lira-model-cache")
        if action == "watch":
            p.add_argument("--interval", type=int, default=300)
    args = parser.parse_args()
    import boto3
    from botocore.config import Config
    client = boto3.client("s3", region_name=args.region,
                          config=Config(connect_timeout=10, read_timeout=90,
                                        retries={"mode": "standard", "max_attempts": 4}))
    if args.action == "publish":
        print(json.dumps(publish(client, args.bucket, args.model, args.weights, args.tokenizer)))
    elif args.action == "sync":
        print(json.dumps(sync(client, args.bucket, args.model, args.root)))
    else:
        if args.interval < 60:
            parser.error("Polling interval must be at least 60 seconds")
        last = None
        while True:
            try:
                result = sync(client, args.bucket, args.model, args.root)
                if last != result["version"]:
                    print(f"Candidate staged: {args.model}/{result['version']}", flush=True)
                    last = result["version"]
            except Exception as exc:
                print(f"Sync failed; existing candidates retained: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
