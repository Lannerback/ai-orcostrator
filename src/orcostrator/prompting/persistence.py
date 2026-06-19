from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def write_requirements(requirements_path: Path, content: str) -> Path:
    requirements_path.parent.mkdir(parents=True, exist_ok=True)
    requirements_path.write_text(content, encoding="utf-8")
    logger.info("Requirements: wrote requirements document to %s", requirements_path)
    return requirements_path
