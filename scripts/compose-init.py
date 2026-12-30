"""Offline Compose preflight. Never prints credentials or downloads models."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.runtime.model import MAX_MODEL_BYTES, MODEL

LOCAL = ROOT / ".local"
ENV = LOCAL / "compose.env"
KEYS = ("CG_DB_PASSWORD", "CG_CACHE_PASSWORD", "CG_JWT_SECRET", "CG_STORAGE_KEY")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def check_model():
    directory = LOCAL / "models"
    name, tag = MODEL.split(":")
    manifest = directory / "manifests" / "registry.ollama.ai" / "library" / name / tag
    require(manifest.is_file(), "Missing local SmolLM2 model. See docs/phase-8.md.")
    size = sum(p.stat().st_size for p in directory.rglob("*") if p.is_file())
    require(0 < size <= MAX_MODEL_BYTES, "Model directory exceeds the configured limit.")
    spec = json.loads(manifest.read_bytes())
    for item in [spec["config"], *spec["layers"]]:
        algorithm, digest = item["digest"].split(":")
        require(algorithm == "sha256" and len(digest) == 64 and
                all(c in "0123456789abcdef" for c in digest), "Invalid model digest.")
        blob = directory / "blobs" / ("sha256-" + digest)
        require(blob.is_file() and blob.stat().st_size == item["size"], "Incomplete model blob.")
        with blob.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == digest, "Damaged model blob.")
    print(f"{MODEL} verified. Model directory {size:,} bytes.")


def prepare_env():
    require(not any(key in os.environ for key in KEYS), "Unset exported CG_* Compose keys first.")
    if not ENV.exists():
        fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as out:
            for key in KEYS:
                out.write(f"{key}={secrets.token_hex(32)}\n")
        print("Created .local/compose.env. Back it up securely before first deployment.")
    pairs = dict(line.split("=", 1) for line in ENV.read_text().splitlines() if "=" in line)
    require(set(pairs) == set(KEYS) and len(set(pairs.values())) == len(KEYS) and
            all(len(v) == 64 and all(c in "0123456789abcdef" for c in v)
                for v in pairs.values()), "Invalid Compose credentials. Restore the original key file.")


def validate():
    binary = shutil.which("docker-compose")
    if not binary and os.name == "nt":
        candidate = Path.home() / "AppData/Local/Programs/DockerDesktop/resources/bin/docker-compose.exe"
        if candidate.exists():
            binary = str(candidate)
    command = [binary] if binary else ["docker", "compose"]
    cmd = command + ["--env-file", str(ENV), "-f", "docker-compose.yml", "config", "--format", "json"]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True)
    require(result.returncode == 0, "Compose rejected the configuration. Check config --quiet.")
    config = json.loads(result.stdout)
    services = config["services"]
    require(set(services) == {"api","ui","cache","db","ollama","migrate"}, "Unexpected services.")
    require(config["networks"]["private"]["internal"], "Private network must be internal.")
    for name, spec in services.items():
        if name != "ui":
            require(not spec.get("ports") and set(spec["networks"]) == {"private"},
                    "Unexpected public service.")
    ports = services["ui"]["ports"]
    require(len(ports) == 1 and ports[0]["host_ip"] == "127.0.0.1" and
            str(ports[0]["published"]) == "8080", "Check UI binding.")
    model = services["ollama"]["volumes"][0]
    require(model.get("read_only") and model["target"] == "/models", "Model must be read-only.")
    api = services["api"]
    require(api["depends_on"]["migrate"]["condition"] == "service_completed_successfully",
            "Migration gate missing.")
    require(api["environment"]["WEB_ENDPOINTS"] == "[]" and
            api["environment"]["CG_COMPOSE"] == "1", "Unexpected API configuration.")
    print("Compose configuration verified offline. No images built or containers started.")


if __name__ == "__main__":
    check_model()
    prepare_env()
    validate()

