"""JSON-lines audit log — same approach as the write server's audit_log()."""
import json
import logging
from typing import Dict, Any
from app.config import settings

logger = logging.getLogger("mcp_query")


def audit_log(entry: Dict[str, Any]) -> None:
    try:
        with open(settings.AUDIT_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, default=str) + "\n")
    except Exception:
        logger.exception("Failed to write audit log")
