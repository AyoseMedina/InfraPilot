"""InfraPilot agent entry point.

Usage::

    python -m agent.agent run                 # collect + report forever
    python -m agent.agent once                # one cycle, then exit
    python -m agent.agent collect             # print a report, send nothing
    python -m agent.agent selftest            # verify catalog/executor parity
"""

from __future__ import annotations

import argparse
import logging
import platform
import signal
import sys
import time
from typing import Any

from agent.automation import registry
from agent.automation.tasks import TaskContext
from agent.collectors import services as service_collector
from agent.collectors import system as system_collector
from agent.config import AgentConfig, load_config
from agent.services.api_client import ApiError, InfraPilotClient

logger = logging.getLogger("infrapilot.agent")


def build_report(config: AgentConfig, cpu_interval: float = 0.3) -> dict[str, Any]:
    """Collect metrics and service states into an API payload."""
    system_name = platform.system()
    snapshot = system_collector.collect(config.disk_path or None, cpu_interval=cpu_interval)
    watched = config.default_services(system_name)
    critical = set(config.critical_services or watched)

    observations = service_collector.detect_services(watched, system=system_name)
    return {
        "hostname": config.hostname or snapshot.hostname,
        "os": snapshot.os,
        "ip_address": snapshot.ip_address,
        "agent_version": config.agent_version,
        "cpu_percent": snapshot.cpu_percent,
        "memory_percent": snapshot.memory_percent,
        "disk_percent": snapshot.disk_percent,
        "memory_total_mb": snapshot.memory_total_mb,
        "disk_total_gb": snapshot.disk_total_gb,
        "uptime_seconds": snapshot.uptime_seconds,
        "load_average": snapshot.load_average,
        "network_sent_mb": snapshot.network_sent_mb,
        "network_recv_mb": snapshot.network_recv_mb,
        "services": [
            {
                "name": observation.name,
                "state": observation.state,
                "detail": observation.detail,
                "is_critical": observation.name in critical,
            }
            for observation in observations
        ],
    }


def run_pending_jobs(
    client: InfraPilotClient, ctx: TaskContext, limit: int = 5
) -> list[dict[str, Any]]:
    """Claim queued jobs, run them locally and report the outcome."""
    try:
        jobs = client.fetch_jobs(limit=limit)
    except ApiError as exc:
        logger.error("could not fetch jobs: %s", exc)
        return []

    completed: list[dict[str, Any]] = []
    for job in jobs:
        execution_id = job.get("execution_id")
        task_key = job.get("task_key", "")
        logger.info("running job %s (%s)", execution_id, task_key)

        result, duration_ms = registry.execute(task_key, job.get("parameters") or {}, ctx)
        payload = {
            "success": result.success,
            "output": result.output or None,
            "error": result.error,
            "exit_code": result.exit_code,
            "duration_ms": duration_ms,
        }
        try:
            client.submit_job_result(int(execution_id), payload)
        except ApiError as exc:
            logger.error("could not report job %s: %s", execution_id, exc)
            continue
        completed.append({"execution_id": execution_id, **payload})
        logger.info(
            "job %s finished: %s", execution_id, "success" if result.success else "failed"
        )
    return completed


def run_cycle(
    config: AgentConfig, client: InfraPilotClient, ctx: TaskContext
) -> dict[str, Any]:
    """One full agent cycle: report metrics, then drain the job queue."""
    report = build_report(config)
    response = client.send_report(report)
    logger.info(
        "report sent: server_id=%s alerts_opened=%s alerts_resolved=%s pending_jobs=%s",
        response.get("server_id"),
        response.get("alerts_opened"),
        response.get("alerts_resolved"),
        response.get("pending_jobs"),
    )

    jobs: list[dict[str, Any]] = []
    if response.get("pending_jobs"):
        jobs = run_pending_jobs(client, ctx)
    return {"report": response, "jobs": jobs}


class AgentRunner:
    """Runs :func:`run_cycle` on an interval until asked to stop."""

    def __init__(self, config: AgentConfig, client: InfraPilotClient | None = None) -> None:
        self.config = config
        self.client = client or InfraPilotClient(
            config.api_url, config.token, config.timeout_seconds, config.verify_tls
        )
        self.ctx = TaskContext(config=config)
        self._stop = False

    def stop(self, *_: Any) -> None:
        logger.info("stop requested, finishing current cycle")
        self._stop = True

    def run_forever(self, max_cycles: int | None = None) -> int:
        cycles = 0
        while not self._stop:
            try:
                run_cycle(self.config, self.client, self.ctx)
            except ApiError as exc:
                logger.error("cycle failed: %s", exc)
            except Exception:  # pragma: no cover - defensive
                logger.exception("unexpected error during cycle")

            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                break
            for _ in range(self.config.interval_seconds):
                if self._stop:
                    break
                time.sleep(1)
        return cycles


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="infrapilot-agent", description=__doc__)
    parser.add_argument(
        "command",
        choices=["run", "once", "collect", "selftest"],
        nargs="?",
        default="run",
    )
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--api-url", help="override the API base URL")
    parser.add_argument("--token", help="override the agent token")
    parser.add_argument("--interval", type=int, help="seconds between cycles")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _configure_logging(args.verbose)

    config = load_config(args.config)
    if args.api_url:
        config.api_url = args.api_url
    if args.token:
        config.token = args.token
    if args.interval:
        config.interval_seconds = args.interval

    if args.command == "selftest":
        missing = registry.missing_executors()
        report = build_report(config, cpu_interval=0.1)
        print(f"hostname:        {report['hostname']}")
        print(f"os:              {report['os']}")
        print(f"cpu/mem/disk:    {report['cpu_percent']}% / {report['memory_percent']}% / {report['disk_percent']}%")
        print(f"services:        {len(report['services'])} watched")
        print(f"executors:       {len(registry.EXECUTORS)} registered")
        if missing:
            print(f"MISSING EXECUTORS: {', '.join(missing)}")
            return 1
        print("selftest OK")
        return 0

    if args.command == "collect":
        import json

        print(json.dumps(build_report(config), indent=2, sort_keys=True))
        return 0

    if not config.token:
        print(
            "No agent token configured. Set INFRAPILOT_AGENT_TOKEN or pass --token.",
            file=sys.stderr,
        )
        return 2

    runner = AgentRunner(config)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, runner.stop)
        except (ValueError, OSError):  # pragma: no cover - non-main thread
            pass

    logger.info(
        "InfraPilot agent starting: host=%s api=%s interval=%ss",
        config.hostname,
        config.api_url,
        config.interval_seconds,
    )
    runner.run_forever(max_cycles=1 if args.command == "once" else None)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
