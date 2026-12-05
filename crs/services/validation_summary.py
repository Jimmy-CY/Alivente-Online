"""
crs.services.validation_summary - the Excel Validation section, summarised.

RA41, 3 Dec 2026 - Demetri: "I would like this section easier to read and
more intuitive" (1040 auto-corrections in 225 groups). The section now
leads with one status line and five counts, then lists each kind of issue
ONCE with a count and an example; the cell-by-cell rows open under it.

Public surface:
    summarise(parse_result, excluded) -> dict

Pure: no Django, no I/O. Errors keep their .fixable flag (set by the view)
so the on-screen Apply fix still works under each kind.
"""
from collections import OrderedDict


def _who(parse_result, item):
    """The name part of a row's label ('acct — name' -> 'name'), with the row."""
    ctx = parse_result.row_context.get((item.sheet, item.row), "")
    name = ctx.split(" — ", 1)[1] if " — " in ctx else ctx
    if item.row <= 0:
        return name or "Workbook"
    return f"{name}, row {item.row}" if name else f"{item.sheet} row {item.row}"


def _row_label(parse_result, item):
    ctx = parse_result.row_context.get((item.sheet, item.row), "")
    where = f"{item.sheet} row {item.row}" if item.row > 0 else "Workbook"
    return f"{where} - {ctx}" if ctx else where


def _group(items, kind_of, example_of, parse_result):
    kinds = OrderedDict()
    for it in items:
        k = kind_of(it)
        kinds.setdefault(k, []).append(it)
    out = []
    for label, its in kinds.items():
        out.append({
            "label": label,
            "count": len(its),
            "example": example_of(its[0], parse_result),
            "items": [{"item": i, "where": _row_label(parse_result, i)} for i in its],
        })
    return out


# --- errors -----------------------------------------------------------------
def _error_kind(e):
    r = e.reason or ""
    if e.sheet == "(workbook)":
        return "The workbook itself"
    if r.startswith("expected header"):
        return "Column headings don't match the template"
    if r == "required field is missing" or r.startswith("required when"):
        return "Required cells left empty"
    if r.startswith("Not known isn't accepted"):
        return "Not known answers - not accepted on a new report"
    if r.startswith("OECD rule"):
        return "OECD cross-checks - account type, number type and payments don't fit"
    if " is not a valid " in r:
        return "Values not on the allowed list"
    if r.startswith("nothing is left once"):
        return "Names or addresses with no Latin letters left (e.g. Chinese script, emoji)"
    if (r.startswith("could not parse") or "not a whole number" in r
            or "use a point for decimals" in r):
        return "Values that can't be read"
    if e.field == "Account Holder Type":
        return "Account Holder Type and controlling persons don't match"
    return f"{e.field}: {r}"


def _error_example(e, pr):
    v = f" '{e.value}'" if e.value else ""
    return f"{e.field}{v} - {_who(pr, e)}"


# --- warnings ---------------------------------------------------------------
def _warning_kind(w):
    r = w.reason or ""
    if r.startswith("under ") or r.startswith("born after"):
        return "Under 18 at the end of the reporting year"
    if r.startswith("closed account"):
        return "Closed account - balance set to 0.00"
    return f"{w.field}: {r}"


def _warning_example(w, pr):
    return _who(pr, w)


# --- corrections ------------------------------------------------------------
_CORRECTION_KINDS = (   # first match wins
    ("negative amount", "Negative amounts set to 0"),
    ("thousand separators", "Amounts: separators removed, rounded to 2 decimals"),
    ("rounded to", "Amounts: separators removed, rounded to 2 decimals"),
    ("reformatted from", "Dates rewritten as YYYY-MM-DD"),
    ("Greek letters", "Greek written in Latin letters (ELOT 743)"),
    ("Cyrillic letters", "Cyrillic written in Latin letters (ICAO 9303)"),
    ("'&' written", "'&' written as 'and'"),
    ("tax portals refuse", "Characters tax portals refuse removed (' \" * # < > --)"),
    ("accents", "Accents and special characters in names and addresses"),
    ("XML-invalid", "Accents and special characters in names and addresses"),
    ("matched to", "Drop-down answers matched (capitals, spaces, dashes)"),
)
SPACES_KIND = "Spaces trimmed, codes put in capitals"


def _correction_kind(c):
    r = c.reason or ""
    for needle, label in _CORRECTION_KINDS:
        if needle in r:
            return label
    return SPACES_KIND


def _correction_example(c, pr):
    return f"{c.original} -> {c.corrected}"


# --- people left out ----------------------------------------------------------
def _excluded_groups(excluded):
    kinds = OrderedDict()
    for x in excluded:
        kinds.setdefault(x["reason"], []).append(x)
    out = []
    for reason, xs in kinds.items():
        names = [x["name"] for x in xs[:2]]
        out.append({
            "label": reason,
            "count": len(xs),
            "example": ", ".join(names) + (" ..." if len(xs) > 2 else ""),
            "items": xs,
        })
    return out


def _accounts_line(accounts):
    ind = sum(1 for a in accounts if a.sheet == "Individual")
    org = [a for a in accounts if a.sheet == "Organisation"]
    by_type = OrderedDict()
    for t in ("CRS101", "CRS102", "CRS103"):
        n = sum(1 for a in org if a.holder_type == t)
        if n:
            by_type[t] = n
    cps = sum(len(a.controlling_persons) for a in org)
    parts = [f"Individuals {ind}", f"Organisations {len(org)}"]
    if by_type:
        parts[-1] += " (" + ", ".join(f"{t} {n}" for t, n in by_type.items()) + ")"
    parts.append(f"controlling persons {cps}")
    return " · ".join(parts)


def summarise(parse_result, excluded=()):
    """Everything the Excel Validation section shows, ready to render."""
    pr = parse_result
    excluded = list(excluded or ())
    n_err, n_warn = len(pr.errors), len(pr.warnings)
    if n_err:
        status = ("error", f"Fix {n_err} error{'s' if n_err != 1 else ''} before the XML can be built", "")
    else:
        note = (f"{n_warn} warning{'s' if n_warn != 1 else ''} to look at before you close."
                if n_warn else "")
        status = ("ready", "Ready to build the XML - no errors.", note)
    return {
        "status": status[0], "headline": status[1], "note": status[2],
        "counts": {
            "accounts": len(pr.accounts), "errors": n_err, "warnings": n_warn,
            "corrections": len(pr.corrections), "excluded": len(excluded),
        },
        "errors": _group(pr.errors, _error_kind, _error_example, pr),
        "warnings": _group(pr.warnings, _warning_kind, _warning_example, pr),
        "corrections": _group(pr.corrections, _correction_kind, _correction_example, pr),
        "excluded": _excluded_groups(excluded),
        "accounts_line": _accounts_line(pr.accounts),
    }
