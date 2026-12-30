from __future__ import annotations
import hashlib
import json
from typing import Any
from .models import PairJob


def _job_payload(job: PairJob) -> dict[str, Any]:
    return {
        "index": job.index,
        "audio": str(job.audio.expanduser()),
        "media": str(job.media.expanduser()),
        "media_sequence": [str(path.expanduser()) for path in job.media_sequence],
        "output": str(job.output.expanduser()),
        "fast_path": job.fast_path,
    }


def job_identity(job: PairJob) -> str:
    stable = {
        "audio": str(job.audio.expanduser()),
        "media": str(job.media.expanduser()),
        "media_sequence": [str(path.expanduser()) for path in job.media_sequence],
        "output": str(job.output.expanduser()),
    }
    encoded = json.dumps(stable, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
