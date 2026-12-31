"""Run a local SettleFlow benchmark and save machine-readable evidence.

Requires an already running local Docker Compose stack. Publishes only measurement data;
raw k6 setup data is kept outside the evidence directory and discarded.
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


def publish_summary(raw_summary, published_summary):
    """Allowlist k6 metric/check metadata; never publish setup_data (merchant API keys)."""
    try:
        data = json.loads(raw_summary.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("metrics"), dict) or not data["metrics"]:
            return False
        sanitized = {"metrics": data["metrics"]}
        if isinstance(data.get("root_group"), dict):
            sanitized["root_group"] = data["root_group"]
        published_summary.write_text(json.dumps(sanitized, indent=2) + "\n", encoding="utf-8")
        return True
    except (OSError, ValueError, TypeError):
        published_summary.unlink(missing_ok=True)
        return False


def run(rate, duration, output_root):
    if rate < 1 or not re.fullmatch(r"[1-9][0-9]*(s|m|h)", duration):
        raise ValueError("Rate must be positive and duration must be e.g. 60s or 2m.")
    output_root.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="run-", dir=output_root)).resolve()
    metadata = collect_metadata(rate, duration)
    write_metadata(output, metadata)
    # The raw export may contain k6 setup_data with ephemeral merchant credentials.
    # Mount a private temporary directory, not the artifact directory, so even a failed
    # or cancelled workflow cannot upload the raw summary through loadtest/results/.
    with tempfile.TemporaryDirectory(prefix="settleflow-k6-") as raw_dir:
        raw = Path(raw_dir)
        try:
            code = subprocess.run(k6_command(raw, rate, duration), cwd=ROOT).returncode
        except OSError:
            code = 127
        valid_summary = publish_summary(raw / "k6-summary.json", output / "k6-summary.json")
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

