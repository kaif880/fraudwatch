"""Parse and validate an uploaded CSV. No web or database code here."""
import csv
import io
from dataclasses import dataclass, field

from .features import FEATURES, validate_features

MAX_REPORTED_ERRORS = 20
MAX_EVENT_ID_LENGTH = 128


class CsvError(ValueError):
    """The file as a whole cannot be processed."""


@dataclass
class ParsedCsv:
    rows: list[tuple[str | None, dict[str, float]]] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    rejected: int = 0


def parse_csv(data: bytes, max_rows: int) -> ParsedCsv:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CsvError("file must be UTF-8 text") from None
    if "\x00" in text:
        raise CsvError("file contains NUL bytes")
    reader = csv.DictReader(io.StringIO(text))
    try:
        header = reader.fieldnames or []
        if len(header) != len(set(header)):
            raise CsvError("duplicate column names")
        missing = [f for f in FEATURES if f not in header]
        if missing:
            raise CsvError(f"missing columns: {', '.join(missing)}")

        result = ParsedCsv()
        for number, row in enumerate(reader, start=1):
            if number > max_rows:
                raise CsvError(f"too many rows (limit {max_rows})")
            try:
                if None in row:
                    raise ValueError("more values than columns")
                event_id = (row.get("event_id") or "").strip() or None
                if event_id and len(event_id) > MAX_EVENT_ID_LENGTH:
                    raise ValueError("event_id is too long")
                # Extra columns such as Time and Class are ignored.
                features = validate_features({f: row[f] for f in FEATURES})
                result.rows.append((event_id, features))
            except ValueError as exc:
                result.rejected += 1
                if len(result.errors) < MAX_REPORTED_ERRORS:
                    result.errors.append({"row": number, "error": str(exc)})
    except csv.Error as exc:
        raise CsvError(f"malformed CSV: {exc}") from None
    if not result.rows and not result.rejected:
        raise CsvError("file has no data rows")
    return result
