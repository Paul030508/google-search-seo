#!/usr/bin/env python3
"""Compare two local Search Console CSV or ZIP exports on one dimension without guessing missing rows."""
import argparse
import csv
import io
import json
import re
import signal
import sys
import unicodedata
import zipfile
import zlib
from pathlib import Path

KEYS = {
    "page": ("page", "pages", "top pages", "seite", "seiten", "die häufigsten seiten", "häufigste seiten", "top-seiten"),
    "query": ("query", "queries", "top queries", "suchanfrage", "suchanfragen",
              "häufigste suchanfragen", "die häufigsten suchanfragen", "top-suchanfragen",
              "requêtes les plus fréquentes"),
    "device": ("device", "devices", "gerät", "geräte"),
    "country": ("country", "countries", "land", "länder"),
}
COUNTS = {"clicks": ("clicks", "klicks", "clics"), "impressions": ("impressions", "impressionen")}
OPTIONAL = {
    "ctr": ("ctr", "click-through rate", "klickrate"),
    "position": ("position", "average position", "durchschnittliche position"),
}


def csv_header(text):
    stream = io.StringIO(text, newline="")
    first = stream.readline()
    stream.seek(0)
    delimiter = max((",", ";", "\t"), key=first.count)
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    # Only normalize header spelling. Query strings and URL paths are evidence.
    return [unicodedata.normalize("NFC", s.strip().casefold()) for s in next(reader, [])], reader


# Only compare a small set of explicit, single-value report filters.
# Absence of a row never proves the reports used identical scope.
FILTER_FIELDS = {
    "search type": "surface", "suchtyp": "surface", "suchtyp der suche": "surface",
    "property": "property", "site": "property", "website": "property",
    "query": "query", "suchanfrage": "query", "search query": "query",
    "page": "page", "seite": "page", "url": "page",
    "search appearance": "appearance", "darstellung in der suche": "appearance",
    "darstellung in den suchergebnissen": "appearance", "darstellung der suche": "appearance",
    "type": "surface", "typ": "surface", "suchart": "surface",
    "country": "country", "land": "country", "device": "device", "gerät": "device",
}
SURFACES = {"web":"web", "image":"image", "images":"image", "bild":"image", "bilder":"image",
            "video":"video", "videos":"video", "news":"news", "nachrichten":"news", "discover":"discover"}


PERIOD_FIELDS = {"date", "dates", "datum", "zeitraum", "date range", "datumsbereich", "time range", "period"}


def filter_scope(text):
    _, rows = csv_header(text)
    result = {}
    unknown = 0
    period = False
    for row in rows:
        if not row:
            continue
        if len(row) != 2 or not all(cell.strip() for cell in row):
            raise ValueError(f"Incomplete or ambiguous filter row {rows.line_num}. Verify the filter table before comparing.")
        label, value = row[0].strip().casefold(), row[1].strip()
        if label in PERIOD_FIELDS:
            period = True
            continue
        key = FILTER_FIELDS.get(label)
        if key is None:
            unknown += 1
            continue
        if key == "surface":
            value = SURFACES.get(value.casefold(), value)
        # Preserve case in paths, property prefixes and query expressions.
        if key in result and result[key] != value:
            raise ValueError(f"Multiple {key} filters. Check these files manually before comparing.")
        result[key] = value
    return result, dict(filter_table=True, period_label=period, unknown_rows=unknown)


def no_filters():
    return {}, dict(filter_table=False, period_label=False, unknown_rows=0)


def read_export(path, dimension):
    """Select by header. Read one table in memory without unpacking sibling files."""
    if not zipfile.is_zipfile(path):
        if path.suffix.casefold() == ".zip":
            raise ValueError(f"{path.name}: incomplete ZIP. Use a fresh download or a single CSV.")
        return path.name, path.read_text(encoding="utf-8-sig"), no_filters()
    with zipfile.ZipFile(path) as archive:
        files = [f for f in archive.infolist() if f.filename.casefold().endswith(".csv")
                 and "__MACOSX" not in f.filename.split("/") and not Path(f.filename).name.startswith("._")]
        if len(files) > 100:
            raise ValueError(f"{path.name}: too many CSVs to select reliably. Supply one table.")
        choices, filters = [], []
        for f in files:
            with archive.open(f) as stream:
                first = stream.readline(65537)
            if len(first) > 65536:
                raise ValueError(f"{path.name}: header exceeds 64 KiB. Check the export.")
            columns, _ = csv_header(first.decode("utf-8-sig"))
            if columns and columns[0] in {"filter", "filters", "filtre", "filtres"}:
                if columns[1:] not in (["value"], ["wert"], ["valeur"]):
                    raise ValueError(f"{path.name}: unknown filter table layout. Verify the export manually.")
                filters.append(f)
                continue
            keys = [key for key, names in KEYS.items() if any(col in names for col in columns)]
            if keys and (not dimension or dimension in keys):
                choices.append((f, keys))
        if len(choices) != 1:
            found = ", ".join(sorted(k for _, keys in choices for k in keys)) or "none"
            raise ValueError(f"{path.name}: need one matching table (found {found}). "
                             "Select --dimension page, query, device or country, or supply one CSV.")
        if len(filters) > 1 or (filters and filters[0].file_size > 256 * 1024):
            raise ValueError(f"{path.name}: ambiguous or oversized filter data. Verify the scope and supply one CSV.")
        if filters:
            with archive.open(filters[0]) as fstream:
                fraw = fstream.read(256 * 1024 + 1)
            if len(fraw) > 256 * 1024:
                raise ValueError(f"{path.name}: oversized filter data. Verify the scope and supply one CSV.")
            scope = filter_scope(fraw.decode("utf-8-sig"))
        else:
            scope = no_filters()
        selected = choices[0][0]
        if selected.file_size > 32 * 1024 * 1024:
            raise ValueError(f"{path.name}: selected CSV exceeds 32 MiB. Supply it directly.")
        with archive.open(selected) as sstream:
            sraw = sstream.read(32 * 1024 * 1024 + 1)
        if len(sraw) > 32 * 1024 * 1024:
            raise ValueError(f"{path.name}: selected CSV exceeds 32 MiB. Supply it directly.")
        return selected.filename, sraw.decode("utf-8-sig"), scope


def load_table(path, dimension=None):
    source, text, scope = read_export(path, dimension)
    header, reader = csv_header(text)
    def fields(mapping):
        return [(field, i) for field, names in mapping.items() for i, col in enumerate(header) if col in names]
    dims, metrics = fields(KEYS), fields(COUNTS)
    if len(dims) != 1 or len(metrics) != 2 or len(dict(metrics)) != 2:
        raise ValueError(f"{path.name}: expected one dimension and one clicks/impressions pair. Use separate period exports.")
    key, index = dims[0]
    if dimension and key != dimension:
        raise ValueError(f"{path.name}: expected {dimension}, found {key}.")
    optional = fields(OPTIONAL)
    if len(dict(optional)) != len(optional):
        raise ValueError(f"{path.name}: repeated CTR or position column. Use separate period exports.")
    if len(dims) + len(metrics) + len(optional) != len(header):
        raise ValueError(f"{path.name}: extra columns. Verify the dimension and period first.")
    data = {}
    for row in reader:
        if not row:
            continue
        if len(row) != len(header):
            raise ValueError(f"{path.name}: inconsistent width at row {reader.line_num}")
        label = row[index].strip()
        if not label or label in data:
            raise ValueError(f"{path.name}: empty or repeated key at row {reader.line_num}")
        values = {}
        for field, i in metrics:
            raw = row[i].strip()
            if not re.fullmatch(r"[0-9]+", raw):
                raise ValueError(f"{path.name}: missing or ambiguous {field} at row {reader.line_num}. Use plain integer counts.")
            values[field] = int(raw)
        data[label] = values
    if not data:
        raise ValueError(f"{path.name}: no rows. Check scope, access and availability.")
    return key, data, source, scope


def totals(table, keys):
    clicks = sum(table[k]["clicks"] for k in keys)
    impressions = sum(table[k]["impressions"] for k in keys)
    return dict(rows=len(keys), clicks=clicks, impressions=impressions,
                ctr_percent=round(100 * clicks / impressions, 6) if impressions else None)


def delta(a, b):
    x, y = a["ctr_percent"], b["ctr_percent"]
    return dict(click_change=b["clicks"] - a["clicks"], impression_change=b["impressions"] - a["impressions"],
                ctr_points=round(y - x, 6) if None not in (x, y) else None)


def compare(before_path, after_path, limit=10, dimension=None):
    dim, before, first_table, (first_scope, first_meta) = load_table(before_path, dimension)
    dim2, after, second_table, (second_scope, second_meta) = load_table(after_path, dimension)
    if dim != dim2:
        raise ValueError("Different export dimensions cannot be paired.")
    common = first_scope.keys() & second_scope.keys()
    unpaired = first_scope.keys() ^ second_scope.keys()
    for field in sorted(common):
        if first_scope[field] != second_scope[field]:
            raise ValueError(f"Different {field} filter labels. Verify the same scope and language before comparing.")
    reasons = []
    if unpaired:
        reasons.append("unpaired_filters")
    if first_meta["unknown_rows"] or second_meta["unknown_rows"]:
        reasons.append("unknown_filters")
    if not first_meta["filter_table"] or not second_meta["filter_table"]:
        reasons.append("missing_filter_table")
    if "surface" not in common:
        reasons.append("unverified_surface")
    if "property" not in common:
        reasons.append("unverified_property")
    review = dict(before=first_meta, after=second_meta, reasons=reasons,
                  check_periods=True, interpretation="descriptive_only" if reasons else "check_dates_and_scope")
    matched = before.keys() & after.keys()
    if not matched:
        raise ValueError("No matching keys. Check date ranges, filters and URL migrations.")
    def row(k):
        a, b = totals(before, [k]), totals(after, [k])
        return dict(key=k, before=a, after=b, **delta(a, b))
    old, new = totals(before, matched), totals(after, matched)
    all_a, all_b = totals(before, before.keys()), totals(after, after.keys())
    cross = delta(old, new)["click_change"] * delta(all_a, all_b)["click_change"] < 0
    losses_ordered = sorted((k for k in matched if after[k]["clicks"] < before[k]["clicks"]),
                            key=lambda k: (after[k]["clicks"] - before[k]["clicks"], k))[:limit]
    gains_ordered = sorted((k for k in matched if after[k]["clicks"] > before[k]["clicks"]),
                           key=lambda k: (-(after[k]["clicks"] - before[k]["clicks"]), k))[:limit]
    def one_sided(table):
        keys = table.keys() - matched
        top = sorted(keys, key=lambda k: (-table[k]["clicks"], k))[:limit]
        return dict(observed=totals(table, keys),
                    sample=[dict(key=k, **table[k]) for k in top])

    return dict(dimension=dim, tables=[first_table, second_table],
                scope_review=review, shared_filter_fields=sorted(common), unpaired_filter_fields=sorted(unpaired),
                scope="Verify periods and any scope_review gaps before interpreting a trend. Exported rows may be incomplete. Compare shared keys separately. Unmatched rows are observations in one export, never inferred zeros. Check property totals and filters.",
                exported=dict(before=all_a, after=all_b, **delta(all_a, all_b)),
                opposite_click_directions=cross,
                one_sided=dict(before=one_sided(before), after=one_sided(after)),
                before_only=len(before)-len(matched), after_only=len(after)-len(matched),
                matched=dict(before=old, after=new, **delta(old, new)),
                losses=[row(k) for k in losses_ordered],
                gains=[row(k) for k in gains_ordered])


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8" if stream is sys.stdout else stream.encoding,
                               errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    cli.add_argument("--limit", type=int, default=10)
    cli.add_argument("--dimension", choices=tuple(KEYS), help="Choose the same dimension in both files")
    args = cli.parse_args()
    if args.limit < 1:
        cli.error("--limit must be positive")
    try:
        print(json.dumps(compare(args.before, args.after, args.limit, args.dimension), indent=2))
    except UnicodeDecodeError:
        cli.error("Use a UTF-8 CSV or a ZIP of UTF-8 tables. Check the file format and encoding.")
    except (OSError, ValueError, csv.Error, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    main()
