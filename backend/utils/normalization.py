import re
import unicodedata
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

NULL_VALUES = {"", "não encontrado", "nao encontrado", "null", "none", "n/a", "não informado", "nao informado", "undefined"}
YEAR_PATTERN = re.compile(r"\b(?:19[9][0-9]|20[0-4][0-9])\b")


def normalize_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    if value.lower() in NULL_VALUES:
        return None
    return value


def normalize_key(value: str) -> str:
    value = str(value or "").strip().lower()
    value = unicodedata.normalize("NFD", value)
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_")


def clean_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    cleaned: Dict[str, Any] = {}
    for key, value in (data or {}).items():
        if isinstance(value, str):
            norm = normalize_text(value)
            if norm is not None:
                cleaned[key] = norm
        elif isinstance(value, list):
            items = [item for item in value if item not in (None, "")]
            if items:
                cleaned[key] = items
        elif isinstance(value, dict):
            sub = clean_dict(value)
            if sub:
                cleaned[key] = sub
        elif value is not None:
            cleaned[key] = value
    return cleaned


def ensure_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        if not value.strip():
            return []
        parts = [p.strip() for p in re.split(r"[,;|]\s*", value) if p.strip()]
        return parts or [value.strip()]
    return [value]


def unique_list(items: Iterable[Any]) -> List[Any]:
    result = []
    seen = set()
    for item in items:
        key = str(item).strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(item)
    return result


def extract_years(text: Any) -> List[int]:
    return [int(y) for y in YEAR_PATTERN.findall(str(text or ""))]


def extract_username(url: str, platform: str = "") -> str:
    if not url:
        return ""
    url_clean = str(url).strip().rstrip("/")
    if not url_clean:
        return ""
    if "://" not in url_clean:
        return url_clean.split("?")[0].strip("/")

    parsed = urlparse(url_clean)
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        return ""

    domain = parsed.netloc.lower()
    if "linkedin.com" in domain:
        if parts[0].lower() in {"in", "pub"} and len(parts) >= 2:
            return parts[1]
        return parts[-1]
    if "github.com" in domain:
        return parts[0]
    if "lattes.cnpq.br" in domain:
        return parts[-1]
    return parts[-1]
