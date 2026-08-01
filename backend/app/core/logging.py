"""Log configuration for the backend and the maintenance worker.

Two things were wrong with the previous one-liner
(``basicConfig(format="%(levelname)s:%(name)s:%(message)s")``): every app line
was emitted **without a timestamp**, and the format was unparseable, so the
only way to read production logs was ``docker compose logs | grep``.

The JSON field names here — ``timestamp``, ``level``, ``logger``, ``event`` —
deliberately match what the agent service already emits, because the LangGraph
image logs through structlog in exactly that shape. One shape across both
services means one parser in whatever log aggregator sits downstream, instead
of a per-service pipeline.

``LOG_FORMAT=text`` (the default) keeps human-readable output for local
development; Compose sets ``json`` in the deployed environment.

Nothing here should ever log financial values. Account and user identifiers are
fine — amounts, balances, and transaction descriptions are not, since logs end
up somewhere with weaker access control than the database.
"""

import datetime
import json
import logging

# Everything the stdlib puts on a LogRecord. Any *other* attribute arrived via
# a caller's `extra=` and is worth carrying into the payload as its own field —
# that is what makes a structured line queryable rather than just readable.
_STANDARD_RECORD_FIELDS = frozenset(
    [
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    ]
)

TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class JsonFormatter(logging.Formatter):
    """One JSON object per line, on stdout, for the container runtime to pick up."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.datetime.fromtimestamp(record.created, datetime.UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "event": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_FIELDS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)
        # default=str so an unserializable extra degrades to its repr instead of
        # raising inside the logging call and losing the line entirely.
        return json.dumps(payload, default=str)


def configure_logging(log_format: str = "text", level: int = logging.INFO) -> None:
    """Install a single root handler in the requested format.

    Uvicorn installs its own handlers on import, which would otherwise bypass
    this and keep emitting unstructured access lines. Clearing them and letting
    the records propagate to root is what brings request logs into the same
    format as application logs.
    """
    handler = logging.StreamHandler()
    handler.setFormatter(
        JsonFormatter() if log_format == "json" else logging.Formatter(TEXT_FORMAT)
    )

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
