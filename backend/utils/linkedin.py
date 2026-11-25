from datetime import UTC, datetime
from typing import Any

from backend.utils.normalization import fold_text, normalize_text

_PROFILE_FIELDS = ("fullPositions", "position", "positions", "experience", "experiences")
_PROFILE_WRAPPERS = ("details", "overview", "profile", "data")
_SECTION_WRAPPERS = ("items", "elements", "data")


def profile_titles(profile: Any, sections: set[str], title_fields: tuple[str, ...]) -> list[str]:
    titles = []

    def read_section(value):
        if isinstance(value, str):
            title = normalize_text(value)
            if title:
                titles.append(title)
        elif isinstance(value, list):
            for item in value:
                read_section(item)
        elif isinstance(value, dict):
            title = _text_field(value, *title_fields)
            if title:
                titles.append(title)
            else:
                for key, item in value.items():
                    if key in _SECTION_WRAPPERS or key.casefold() in sections:
                        read_section(item)

    def visit(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key.startswith("_"):
                    continue
                if key.casefold() in sections:
                    read_section(item)
                elif isinstance(item, (dict, list)):
                    visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(profile)
    return titles


def merge_certification_titles(existing: list[Any], profile: Any) -> list[str]:
    """Reconhece título e título com emissor como o mesmo certificado coletado."""
    sections = {
        "certifications",
        "certificacoes",
        "licensesandcertifications",
        "licenses_and_certifications",
    }
    collected = profile_titles(profile, sections, ("name", "certificationName"))
    aliases = {fold_text(title): fold_text(title) for title in collected}

    def visit(value: Any, in_section: bool = False):
        if isinstance(value, list):
            for item in value:
                visit(item, in_section)
        elif isinstance(value, dict):
            if in_section and (title := _text_field(value, "name", "certificationName")):
                company = value.get("company")
                issuer = _text_field(value, "authority", "issuedBy") or (
                    _text_field(company, "name") if isinstance(company, dict) else ""
                )
                if issuer:
                    for separator in (" - ", " – ", " — "):
                        aliases[fold_text(title + separator + issuer)] = fold_text(title)
            for key, item in value.items():
                if not key.startswith("_") and isinstance(item, (dict, list)):
                    visit(item, in_section or key.casefold() in sections)

    visit(profile)
    merged = {}
    for value in [*existing, *collected]:
        if not isinstance(value, str) or not (title := normalize_text(value)):
            continue
        folded = fold_text(title)
        key = aliases.get(folded, folded)
        if key not in merged or (folded != key and fold_text(merged[key]) == key):
            merged[key] = title
    return list(merged.values())


def _text_field(record: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = record.get(key)
        if isinstance(value, str) and (text := normalize_text(value)):
            return text
    return ""


def _records(value: Any):
    if isinstance(value, list):
        for item in value:
            yield from _records(item)
    elif isinstance(value, dict):
        if _text_field(value, "title", "positionTitle"):
            yield value
        else:
            for key in (*_PROFILE_FIELDS, *_SECTION_WRAPPERS):
                if key in value:
                    yield from _records(value[key])


def _date(value: Any) -> tuple[int, int]:
    if not isinstance(value, dict):
        return 0, 0
    year = str(value.get("year") or "")
    month = str(value.get("month") or "")
    if len(year) != 4 or not year.isascii() or not year.isdigit() or int(year) < 1900:
        return 0, 0
    return int(year), int(month) if month.isascii() and month.isdigit() and 1 <= int(
        month
    ) <= 12 else 0


def _current_period(
    role: dict[str, Any], *, listed_as_current: bool
) -> tuple[bool, tuple[int, int]]:
    parsed = role.get("durationParsed")
    parsed = parsed if isinstance(parsed, dict) else {}
    start = _date(role.get("start") or role.get("startDate") or parsed.get("start"))
    now = datetime.now(UTC)
    if start > (now.year, now.month):
        return False, start
    end = role.get("end", role.get("endDate", parsed.get("end")))
    if _date(end)[0]:
        return False, start
    flags = (role.get("isCurrent"), parsed.get("present"))
    if any(flag is False for flag in flags):
        return False, start
    if listed_as_current or any(flag is True for flag in flags):
        return True, start
    # O perfil completo representa a data em aberto com ano, mês e dia zerados.
    open_end = isinstance(end, dict) and all(
        str(end.get(part)) == "0" for part in ("year", "month", "day")
    )
    return bool(start[0] and open_end), start


def current_positions(profile: Any) -> list[dict[str, str]]:
    if not isinstance(profile, dict):
        return []

    sources = [profile]
    sources.extend(profile[key] for key in _PROFILE_WRAPPERS if isinstance(profile.get(key), dict))
    positions = {}
    for source in sources:
        for field in (*_PROFILE_FIELDS, "currentPositions"):
            for role in _records(source.get(field)):
                current, start = _current_period(
                    role, listed_as_current=field == "currentPositions"
                )
                title = _text_field(role, "title", "positionTitle")
                company = _text_field(role, "companyName", "company")
                if not company and isinstance(role.get("company"), dict):
                    company = _text_field(role["company"], "name", "companyName")
                key = (fold_text(title), fold_text(company), start)
                if key in positions:
                    continue
                year, month = start
                date = f"{month:02d}/{year}" if month else str(year)
                positions[key] = (
                    current,
                    {
                        "cargo": title,
                        "empresa": company,
                        "periodo": f"{date} até o presente" if year else "Atual",
                        "campo": field,
                    },
                )

    result = []
    seen = set()
    for (title, company, _), (current, position) in sorted(
        positions.items(), key=lambda item: item[0][2], reverse=True
    ):
        if current and (title, company) not in seen:
            seen.add((title, company))
            result.append(position)
    return result
