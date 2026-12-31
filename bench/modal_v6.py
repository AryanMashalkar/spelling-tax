"""Serve the v6 GGUF on Modal CPU with llama.cpp's OpenAI-compatible server.
pip install modal;  python -m modal setup;  python -m modal deploy bench/modal_v6.py
Then set MODEL_URL to the printed address. It scales to zero when idle."""
import subprocess
import time
import urllib.request

import modal

REPO, FILE = "AryanM121/kyc-name-match-judge-qwen3.5-4b-v6-GGUF", "kyc-name-match-judge-v6-Q8_0.gguf"

image = (modal.Image.from_registry("ghcr.io/ggml-org/llama.cpp:server", add_python="3.12")
         .entrypoint([])
         .pip_install("huggingface_hub")
         .run_commands(f"python -c \"from huggingface_hub import hf_hub_download as d; d('{REPO}', '{FILE}', local_dir='/models')\""))

app = modal.App("spelling-tax-v6", image=image)


@app.function(cpu=8, memory=8192, scaledown_window=120, max_containers=1, timeout=600)
@modal.concurrent(max_inputs=4)
@modal.web_server(8000, startup_timeout=300)
def serve():
    server = subprocess.Popen(["/app/llama-server", "-m", f"/models/{FILE}", "--host", "0.0.0.0", "--port", "8000",
                               "-t", "8", "-c", "4096", "-np", "1", "--jinja", "--log-disable"])
    end = time.monotonic() + 240  # the port opens before the model has loaded, so wait for /health
    while time.monotonic() < end:
        if server.poll() is not None:
            raise RuntimeError(f"llama-server exited with code {server.returncode}")
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=5) as r:
                if r.status == 200:
                    return
        except OSError:  # not listening yet, or 503 while the model loads
            pass
        time.sleep(0.25)
    server.kill()
    raise RuntimeError("llama-server was not ready within 240 s")
