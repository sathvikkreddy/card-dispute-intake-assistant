"""Local case storage for the missing refund or delivery flow."""

import json
import os
from tempfile import NamedTemporaryFile


def _case_path(storage_dir, case_id):
    return storage_dir / f"{case_id}.json"


def read_case(storage_dir, case_id, customer_id):
    """Return a saved case only if it belongs to the given customer."""
    try:
        case = json.loads(_case_path(storage_dir, case_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    return case if case["customer_id"] == customer_id else None


def save_case(storage_dir, case):
    """Write one complete record per intake. A repeated save returns the first record."""
    storage_dir.mkdir(parents=True, exist_ok=True)
    target = _case_path(storage_dir, case["case_id"])

    pending = NamedTemporaryFile(dir=storage_dir, mode="w", encoding="utf-8", delete=False)
    try:
        with pending:
            json.dump(case, pending, ensure_ascii=False, indent=2)
            pending.write("\n")
        try:
            os.link(pending.name, target)
        except FileExistsError:
            return json.loads(target.read_text(encoding="utf-8"))
        return case
    finally:
        os.unlink(pending.name)
