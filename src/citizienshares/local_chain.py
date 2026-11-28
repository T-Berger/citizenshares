"""Execute the packaged local EVM with the trusted Node runtime."""

import json
import subprocess
from pathlib import Path

from .offer_repository import Record


def execute(script: str, payload: Record) -> Record:
    try:
        run = subprocess.run(
            ["node", str(Path(__file__).with_name(script))],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(
            "Local chain execution requires an available Node.js 22 runtime."
        ) from error
    if run.returncode:
        raise ValueError("Local chain rejected the operation: " + run.stderr.strip()[:220])
    result: Record = json.loads(run.stdout)
    return result
