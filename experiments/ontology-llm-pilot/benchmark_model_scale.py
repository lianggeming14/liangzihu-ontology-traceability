"""Run reproducible model-size comparisons against the local public CAD snapshot."""

import argparse
import json
import subprocess
import threading
from datetime import datetime, timezone
from http.client import HTTPConnection
from pathlib import Path
from time import monotonic, sleep

from expanded_test import CASES as EXPANDED_CASES
from model_scale_checks import judge
from pilot import CASES as BASE_CASES
from pilot import DEFAULT_SNAPSHOT, PROMPT_VERSION, ROOT, TOOLS, Snapshot, run_case


CASES = {f"B{index:02}": text for index, text in enumerate(BASE_CASES.values(), 1)} | EXPANDED_CASES
SEEDS = tuple(range(101, 111))
SAMPLING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5, "max_tokens": 512}
PORT = 8877
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def request(method, path, payload=None, timeout=5):
    connection = HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    try:
        body = None if payload is None else json.dumps(payload).encode()
        connection.request(method, path, body, {"Content-Type": "application/json"})
        with connection.getresponse() as response:
            raw = response.read()
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}: {raw[:1024].decode(errors='replace')}")
            return json.loads(raw)
    finally:
        connection.close()


class VramMonitor:
    """Sample GPU 0 board memory at 250 ms, including other local usage."""

    def __init__(self):
        args = ["nvidia-smi", "-i", "0", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits", "-lms", "250"]
        self.samples = []
        self.lock = threading.Lock()
        self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, text=True, creationflags=NO_WINDOW)
        self.thread = threading.Thread(target=self.read)
        self.thread.start()

    def read(self):
        for line in self.proc.stdout:
            values = line.strip().split(",")
            if len(values) == 2 and all(v.strip().isdigit() for v in values):
                with self.lock:
                    self.samples.append((monotonic(), int(values[0]), int(values[1])))

    def window(self, begin):
        with self.lock:
            samples = [sample for sample in self.samples if sample[0] >= begin]
            if not samples and self.samples:
                samples = self.samples[-1:]
        if not samples:
            raise RuntimeError("No GPU memory samples received")
        return {"median_mib": sorted(s[1] for s in samples)[len(samples) // 2],
                "peak_mib": max(s[1] for s in samples), "total_mib": samples[0][2], "samples": len(samples)}

    def close(self):
        self.proc.terminate()
        self.proc.wait(timeout=5)
        self.thread.join(timeout=5)


def wait_ready(proc):
    expires = monotonic() + 120
    while monotonic() < expires and proc.poll() is None:
        try:
            if request("GET", "/health", timeout=2).get("status") == "ok":
                return
        except (OSError, ValueError):
            pass
        sleep(0.5)
    raise RuntimeError("Model server did not become ready, see its local log")


def run_trial(snapshot, model, case, seed):
    requests = []

    def complete(messages):
        round_seed = seed * 1009 + len(requests)
        payload = {
            "model": model, "messages": messages, "tools": TOOLS, "tool_choice": "auto", "stream": False,
            "chat_template_kwargs": {"enable_thinking": False}, "cache_prompt": False, "seed": round_seed, **SAMPLING,
        }
        record = {"request_seed": round_seed}
        requests.append(record)
        started = monotonic()
        try:
            response = request("POST", "/v1/chat/completions", payload, timeout=180)
            choice = response["choices"][0]
            record.update(usage=response.get("usage"), timings=response.get("timings"), finish_reason=choice.get("finish_reason"))
            return choice["message"]
        finally:
            record["seconds"] = round(monotonic() - started, 4)

    result = run_case(snapshot, complete, CASES[case])
    result["requests"] = requests
    if result["status"] == "answered" and requests[-1].get("finish_reason") == "length":
        result["status"] = "output_limit"
    result["judgment"] = judge(case, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--weight-sha256", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--context", type=int, default=8192)
    parser.add_argument("--gpu-layers", default="auto")
    parser.add_argument("--log-verbosity", type=int, default=3)
    parser.add_argument("--case", choices=tuple(CASES))
    parser.add_argument("--seed", type=int, choices=SEEDS)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    snapshot = Snapshot.load(DEFAULT_SNAPSHOT)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "model": args.model, "weight_sha256": args.weight_sha256, "weight_bytes": args.weights.stat().st_size,
        "context": args.context, "gpu_layers_requested": args.gpu_layers, "snapshot_id": snapshot.snapshot_id,
        "prompt_version": PROMPT_VERSION, "sampling": SAMPLING, "seeds": [args.seed] if args.seed else list(SEEDS),
    }
    completed = set()
    if args.output.exists():
        for line in args.output.read_text(encoding="utf-8").splitlines():
            previous = json.loads(line)
            if previous["config"] != metadata:
                raise ValueError("Existing output is from a different configuration")
            completed.add((previous["case"], previous["seed"]))
    cases = [args.case] if args.case else CASES
    seeds = metadata["seeds"]
    queue = [(case, seed) for case in cases for seed in seeds if (case, seed) not in completed]
    if not queue:
        print("Already recorded all requested trials")
        return

    command = [str(args.server.resolve()), "-m", str(args.weights.resolve()), "--alias", args.model, "--host", "127.0.0.1",
               "--port", str(PORT), "--jinja", "-c", str(args.context), "-np", "1", "-t", "8", "-ngl", args.gpu_layers,
               "--fit-target", "1800", "--cache-ram", "0", "--no-context-shift", "-lv", str(args.log_verbosity)]
    monitor = VramMonitor()
    try:
        sleep(1.0)
        baseline = monitor.window(0)["median_mib"]
        with args.output.with_suffix(".server.log").open("wb") as log, args.output.open("a", encoding="utf-8") as output:
            proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
            try:
                wait_ready(proc)
                print(f"{args.model}: ready, {len(queue)} trials", flush=True)
                for index, (case, seed) in enumerate(queue, start=1):
                    begin = monotonic()
                    result = run_trial(snapshot, args.model, case, seed)
                    vram = monitor.window(begin)
                    vram["baseline_mib"] = baseline
                    vram["peak_pct"] = round(100 * vram["peak_mib"] / vram["total_mib"], 3)
                    row = {"case": case, "seed": seed, "config": metadata, "vram": vram,
                           "time_utc": datetime.now(timezone.utc).isoformat(), "wall_seconds": round(monotonic() - begin, 4), **result}
                    output.write(json.dumps(row, ensure_ascii=False) + "\n")
                    output.flush()
                    if index % 10 == 0 or index == len(queue):
                        print(f"{args.model}: {index}/{len(queue)}", flush=True)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=10)
    finally:
        monitor.close()


if __name__ == "__main__":
    main()
