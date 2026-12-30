"""Serve the project's small local model using Ollama."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx

local = Path(__file__).resolve().parents[1] / ".local"
exe = local / "ollama/ollama.exe"
url = "http://127.0.0.1:11439"
sys.path.insert(0, str(local.parent / "backend"))
from app.runtime.model import MODEL as model, MAX_MODEL_BYTES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pull", action="store_true", help="Install or update local model")
    args = parser.parse_args()
    if not exe.exists():
        raise SystemExit("Run scripts/install-ollama.ps1 first")
    home = local / "ollama-home"
    home.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "TEMP", "TMP", "WINDIR", "PROGRAMFILES", "COMSPEC"}}
    env.update(HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home),
               APPDATA=str(home), OLLAMA_MODELS=str(local / "models"),
               OLLAMA_HOST=url, OLLAMA_NO_CLOUD="1", OLLAMA_NUM_PARALLEL="1",
               OLLAMA_KEEP_ALIVE="2m")
    with (local / "ollama.log").open("ab") as log, httpx.Client(
            base_url=url, trust_env=False, timeout=5) as client:
        proc = subprocess.Popen([exe, "serve"], cwd=home, stdout=log, stderr=log, env=env,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            for _ in range(60):
                time.sleep(.5)
                if proc.poll() is not None:
                    raise SystemExit("Ollama exited. Check .local/ollama.log and port 11439.")
                try:
                    if client.get("/api/version").is_success:
                        break
                except httpx.TransportError:
                    continue
            else:
                raise SystemExit("Ollama startup timed out")
            if args.pull:
                print("Downloading", model, flush=True)
                with client.stream("POST", "/api/pull", json={"model": model}, timeout=180) as res:
                    res.raise_for_status()
                    import json
                    last = -1
                    for line in res.iter_lines():
                        row = json.loads(line)
                        if "error" in row:
                            raise SystemExit(row["error"].split("?")[0])
                        step = row.get("completed", 0) // 10_000_000
                        if step > last:
                            print(step * 10, "MB received", flush=True)
                            last = step
            installed = next((item for item in client.get("/api/tags").json()["models"]
                              if item["name"] == model), None)
            if not installed:
                raise SystemExit("Model missing. Start with --pull once.")
            if installed["size"] > MAX_MODEL_BYTES:
                raise SystemExit("Model exceeds the 100 MB budget.")
            print(f"{model} ready on port 11439 ({installed['size']} bytes). Ctrl+C stops it.", flush=True)
            while proc.poll() is None and not (local / "stop-ollama").exists():
                time.sleep(.5)
            (local / "stop-ollama").unlink(missing_ok=True)
        except KeyboardInterrupt:
            pass
        finally:
            if proc.poll() is None:
                try:
                    client.post("/api/generate", json={"model": model, "keep_alive": 0})
                except httpx.HTTPError:
                    pass
                proc.terminate()
                proc.wait()


if __name__ == "__main__":
    main()

