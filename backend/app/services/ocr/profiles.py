from functools import lru_cache
import json
from pathlib import Path
from typing import Any

PROFILES_PATH = Path(__file__).resolve().parent / "insurer_profiles.json"


@lru_cache
def load_ocr_profiles() -> dict[str, Any]:
    with PROFILES_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def reload_ocr_profiles() -> dict[str, Any]:
    load_ocr_profiles.cache_clear()
    return load_ocr_profiles()
