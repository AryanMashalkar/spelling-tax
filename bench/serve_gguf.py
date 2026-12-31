"""Small OpenAI-compatible server for the v6 GGUF with thinking off (llama-cpp-python).
pip install llama-cpp-python jinja2;  python bench/serve_gguf.py path/to/v6.gguf [port]
Then set MODEL_URL=http://127.0.0.1:8081"""
import json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jinja2 import Environment
from llama_cpp import Llama

llm = Llama(sys.argv[1], n_ctx=1024, n_gpu_layers=-1, verbose=False)  # ignored by CPU-only builds
env = Environment()
env.globals["raise_exception"] = lambda m: (_ for _ in ()).throw(ValueError(m))
template = env.from_string(llm.metadata["tokenizer.chat_template"])
lock = threading.Lock()  # one generation at a time

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass  # requests contain names

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = template.render(messages=body["messages"], add_generation_prompt=True, enable_thinking=False)
        with lock:
            llm.reset()
            out = llm.create_completion(prompt, max_tokens=body.get("max_tokens", 64), temperature=0, stop=["<|im_end|>"])
        reply = json.dumps({"choices": [{"message": {"role": "assistant", "content": out["choices"][0]["text"]}}], "usage": out["usage"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2]) if len(sys.argv) > 2 else 8081), Handler).serve_forever()
