"""Local execution of whitelisted automation tasks."""

from agent.automation.registry import EXECUTORS, execute, missing_executors
from agent.automation.tasks import TaskContext, TaskResult

__all__ = ["EXECUTORS", "TaskContext", "TaskResult", "execute", "missing_executors"]
