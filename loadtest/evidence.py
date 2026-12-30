"""Run a local SettleFlow benchmark and save machine-readable evidence.

Requires an already running local Docker Compose stack. Does not read or persist secrets.
"""
import argparse
import json
import os
import platform
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "grafana/k6:1.3.0"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def command_output(args, cwd=ROOT):
    try:
        result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=True, timeout=15)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def collect_metadata(rate, duration):
    dirty = command_output(["git", "status", "--porcelain"])
    return {
        "started_utc": utc_now(),
        "git_revision": command_output(["git", "rev-parse", "HEAD"]),
        "working_tree_dirty": None if dirty is None else bool(dirty),
        "host_os": platform.system(),
        "host_arch": platform.machine(),
        "docker_server": command_output(["docker", "version", "--format", "{{.Server.Version}}"]),
        "docker_resources": command_output(["docker", "info", "--format", "{{.NCPU}} CPUs; {{.MemTotal}} bytes"]),
        "compose_version": command_output(["docker", "compose", "version", "--short"]),
        "k6_image": IMAGE,
        "workload": {"rate_per_second": rate, "duration": duration, "merchants": 20},
        "scope": "local docker compose, simulated acquirer",
    }


def k6_command(output, rate, duration):
    args = [
        "docker", "run", "--rm", "--network", "settleflow_default",
        "-v", f"{ROOT / 'loadtest'}:/scripts:ro",
        "-v", f"{output}:/evidence",
    ]
    if hasattr(os, "getuid") and hasattr(os, "getgid"):
        args += ["--user", f"{os.getuid()}:{os.getgid()}"]
    args += [
        IMAGE, "run", "-e", "BASE_URL=http://api:8080",
        "-e", f"RATE={rate}", "-e", f"DURATION={duration}",
        "--summary-export", "/evidence/k6-summary.json", "/scripts/payments.js",
    ]
    # A non-default demo admin password is intentionally supported only via a
    # local environment variable passed by name to Docker; never place it in output.
    if "ADMIN_PASSWORD" in os.environ:
        args[args.index(IMAGE):args.index(IMAGE)] = ["-e", "ADMIN_PASSWORD"]
    return args


def write_metadata(output, metadata):
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def run(rate, duration, output_root):
    if rate < 1 or not re.fullmatch(r"[1-9][0-9]*(s|m|h)", duration):
        raise ValueError("Rate must be positive and duration must be e.g. 60s or 2m.")
    output_root.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="run-", dir=output_root)).resolve()
    metadata = collect_metadata(rate, duration)
    write_metadata(output, metadata)
    try:
        code = subprocess.run(k6_command(output, rate, duration), cwd=ROOT).returncode
    except OSError:
        code = 127
    summary = output / "k6-summary.json"
    valid_summary = False
    if summary.is_file():
        try:
            metrics = json.loads(summary.read_text(encoding="utf-8")).get("metrics")
            valid_summary = isinstance(metrics, dict) and bool(metrics)
        except (OSError, ValueError, AttributeError):
            pass
    metadata.update({
        "finished_utc": utc_now(),
        "k6_exit_code": code,
        "summary_available": valid_summary,
        "status": "passed" if code == 0 and valid_summary else "failed_or_incomplete",
    })
    write_metadata(output, metadata)
    print(f"Evidence: {output}")
    return 0 if metadata["status"] == "passed" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rate", type=int, default=50)
    parser.add_argument("--duration", default="60s")
    parser.add_argument("--output-root", type=Path, default=ROOT / "loadtest/results")
    args = parser.parse_args()
    raise SystemExit(run(args.rate, args.duration, args.output_root))


if __name__ == "__main__":
    main()
