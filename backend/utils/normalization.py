import re
import unicodedata
from typing import Any
from urllib.parse import urlparse

NULL_VALUES = {
    "",
    "não encontrado",
    "nao encontrado",
    "null",
    "none",
    "n/a",
    "não informado",
    "nao informado",
    "undefined",
}
YEAR_PATTERN = re.compile(r"\b(?:19[9][0-9]|20[0-4][0-9])\b")


def fold_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(character for character in text if not unicodedata.combining(character)).strip()


def normalize_text(value: Any) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    if value.lower() in NULL_VALUES:
        return None
    return value


def extract_years(text: Any) -> list[int]:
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
