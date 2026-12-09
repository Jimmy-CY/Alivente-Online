"""dac6.services.parser - RA64, 9 Dec 2026. Reads one DAC6 workbook (one
arrangement) into plain dicts for the XML builder, and checks it: the
columns' own rules (dac6.services.workbook.GUIDE) and the EU Central
Directory's business rules (BR_UI_*, BR_MA_*, BR_AC_*, BR_IMP_017).

    parse(file_obj) -> ParseResult(arrangement, hallmarks, taxpayers,
                                   intermediaries, affected, chart, errors, warnings)

A person is {"kind": "ind"|"org"|"void", "org_name", "first", "last",
"birth_date", "birth_place", "res": [codes] | "unknown", "tin", "tin_issuer",
"address": {...} | None, "email"}. Unknown values are the string "unknown".
"""
import datetime as _dt
import re
from dataclasses import dataclass, field

from openpyxl import load_workbook

from crs.services import reference_data as ref
from dac6.services import workbook as wb

UNKNOWN = "unknown"
MAX_TEXT = 4000
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MS_CODES = set(wb.EU_STATES) | {"GB"}
MBT_LABELS = {"A1", "A2a", "A2b", "A3", "B1", "B2", "B3", "C1b(i)", "C1c", "C1d"}


@dataclass
class Issue:
    sheet: str
    row: int
    letter: str
    heading: str
    message: str

    def __str__(self):
        where = self.sheet + (f" row {self.row}" if self.row else "") + (f", {self.letter} ({self.heading})"
                                                                          if self.letter else "")
        return f"{where}: {self.message}"


@dataclass
class ParseResult:
    arrangement: dict = field(default_factory=dict)
    hallmarks: list = field(default_factory=list)       # [(label, code)]
    taxpayers: list = field(default_factory=list)       # [{ref, person, impl_date, associated: [..]}]
    intermediaries: list = field(default_factory=list)
    affected: list = field(default_factory=list)
    chart: list = field(default_factory=list)           # [{ref, parent, person, ownership, invest, currency, info}]
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors


def _hallmark_codes():
    try:
        from dac6.models import Dac6Hallmark
        rows = {h.label: (h.code, h.needs_main_benefit, h.needs_explanation, h.is_active)
                for h in Dac6Hallmark.objects.all()}
    except Exception:
        rows = {}
    if not rows:
        from dac6.management.commands.dac6_seed import HALLMARKS
        rows = {label: (code, mbt, expl, True) for code, label, _c, mbt, expl, _d in HALLMARKS}
    return rows


class _Reader:
    def __init__(self, ws, sheet, result):
        self.sheet, self.res = sheet, result
        self.cols = {k: (letter, head) for letter, k, head in wb.layout(sheet)}
        self.ws = ws

    def check_headings(self):
        for key, (letter, head) in self.cols.items():
            got = self.ws[f"{letter}3"].value
            if str(got or "").strip() != head:
                self.res.errors.append(Issue(self.sheet, 3, letter, head,
                                             f"the heading should be '{head}' (found '{got or ''}') - use the "
                                             f"DAC6 template v{wb.TEMPLATE_VERSION} without moving columns"))
                return False
        return True

    def rows(self, single=False):
        last = wb.FIRST_DATA_ROW if single else self.ws.max_row
        for r in range(wb.FIRST_DATA_ROW, last + 1):
            vals = {k: self.ws[f"{letter}{r}"].value for k, (letter, _h) in self.cols.items()}
            if any(v not in (None, "") and str(v).strip() for v in vals.values()):
                yield r, vals

    def err(self, r, key, msg):
        letter, head = self.cols.get(key, ("", ""))
        self.res.errors.append(Issue(self.sheet, r, letter, head, msg))

    def warn(self, r, key, msg):
        letter, head = self.cols.get(key, ("", ""))
        self.res.warnings.append(Issue(self.sheet, r, letter, head, msg))


# ---------------------------------------------------------------- values
def _s(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v)).strip() if not isinstance(v, str) or "\n" not in v else str(v).strip()


def _is_unknown(v):
    return _s(v).lower() == UNKNOWN


def _bool(rd, r, key, v):
    t = _s(v).lower()
    if t in ("", "false", "no", "n", "0"):
        return False
    if t in ("true", "yes", "y", "1"):
        return True
    rd.err(r, key, f"'{_s(v)}' - enter TRUE or FALSE")
    return False


def _date(rd, r, key, v, unknown_ok=True, required=True):
    if isinstance(v, _dt.datetime):
        return v.date()
    if isinstance(v, _dt.date):
        return v
    t = _s(v)
    if not t:
        if required:
            rd.err(r, key, "required" + (" - a date, or Unknown" if unknown_ok else ""))
        return None
    if unknown_ok and t.lower() == UNKNOWN:
        return UNKNOWN
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return _dt.datetime.strptime(t, fmt).date()
        except ValueError:
            pass
    rd.err(r, key, f"'{t}' is not a date - use yyyy-mm-dd")
    return None


def _country(rd, r, key, v, required=True, unknown_ok=False):
    t = _s(v).upper()
    if not t:
        if required:
            rd.err(r, key, "required")
        return ""
    if unknown_ok and t == "UNKNOWN":
        return UNKNOWN
    if t not in ref.COUNTRIES:
        rd.err(r, key, f"'{_s(v)}' is not a two-letter country code")
        return ""
    return t


def _codes(rd, r, key, v, allowed, what):
    t = _s(v)
    out = []
    for part in re.split(r"[,;/\s]+", t.upper()):
        if not part:
            continue
        if part not in allowed:
            rd.err(r, key, f"'{part}' is not {what}")
        elif part in out:
            rd.err(r, key, f"{part} is listed twice - each once")
        else:
            out.append(part)
    return out


def _choice(rd, r, key, v, pairs, required=True):
    t = _s(v)
    if not t:
        if required:
            rd.err(r, key, "required - pick from the drop-down")
        return ""
    for code, word in pairs:
        if t.lower() in (word.lower(), code.lower()):
            return code
    rd.err(r, key, f"'{t}' is not on the list")
    return ""


def _whole(rd, r, key, v, unknown_ok=False, lo=None, hi=None):
    t = _s(v).replace(",", "")
    if not t:
        return None
    if unknown_ok and t.lower() == UNKNOWN:
        return UNKNOWN
    try:
        n = float(t)
    except ValueError:
        rd.err(r, key, f"'{_s(v)}' is not a number")
        return None
    if lo is not None and not (lo <= n <= hi):
        rd.err(r, key, f"{t} - must be {lo} to {hi}")
        return None
    return int(round(n))


def _long_text(rd, r, key, v, required=False):
    t = _s(v)
    if not t:
        if required:
            rd.err(r, key, "required")
        return ""
    if len(t) > MAX_TEXT:
        rd.err(r, key, f"{len(t)} characters - up to {MAX_TEXT}; continue it in the next column")
    return t


def _person(rd, r, vals, chart=False):
    tkey = "chart_type" if chart else "ptype"
    kind_word = _s(vals.get(tkey)).lower()
    kinds = {"individual": "ind", "organisation": "org", "organization": "org"}
    if chart:
        kinds["void"] = "void"
    kind = kinds.get(kind_word)
    if not kind:
        rd.err(r, tkey, "required - " + ("Individual, Organisation or Void" if chart else "Individual or Organisation")
               if not kind_word else f"'{_s(vals.get(tkey))}' - " + ("Individual, Organisation or Void" if chart
                                                                     else "Individual or Organisation"))
        return None
    p = {"kind": kind}
    if kind == "void":
        return p
    if kind == "org":
        p["org_name"] = _s(vals.get("org_name"))
        if not p["org_name"]:
            rd.err(r, "org_name", "required for an organisation")
        elif len(p["org_name"]) > 200:
            rd.err(r, "org_name", "up to 200 characters")
    else:
        first, last = _s(vals.get("first")), _s(vals.get("last"))
        p["first"] = UNKNOWN if first.lower() == UNKNOWN else first
        p["last"] = last
        if not first:
            rd.err(r, "first", "required for an individual - or Unknown")
        if not last:
            rd.err(r, "last", "required for an individual")
        p["birth_date"] = _date(rd, r, "birth_date", vals.get("birth_date"))
        bp = _s(vals.get("birth_place"))
        if not bp:
            rd.err(r, "birth_place", "required for an individual - or Unknown")
        p["birth_place"] = UNKNOWN if bp.lower() == UNKNOWN else bp
    res = _s(vals.get("res_cc"))
    if not res:
        rd.err(r, "res_cc", "required - a country code, or Unknown")
        p["res"] = []
    elif res.lower() == UNKNOWN:
        p["res"] = UNKNOWN
    else:
        p["res"] = _codes(rd, r, "res_cc", res, ref.COUNTRIES, "a country code")
    tin = _s(vals.get("tin"))
    p["tin"] = UNKNOWN if tin.lower() == UNKNOWN else tin
    p["tin_issuer"] = _country(rd, r, "tin_issuer", vals.get("tin_issuer"), required=False)
    parts = {k: _s(vals.get(k)) for k in ("street", "building", "suite", "floor", "district", "pob", "postcode", "city")}
    cc = _s(vals.get("addr_cc"))
    if cc or any(parts.values()):
        country = _country(rd, r, "addr_cc", cc, required=True)
        if not parts["city"]:
            rd.err(r, "city", "an address needs a city (EU rule BR_UI_011)")
        p["address"] = dict(parts, country=country)
    else:
        p["address"] = None
    email = _s(vals.get("email"))
    if email and not _EMAIL.match(email):
        rd.err(r, "email", f"'{email}' is not an email address")
    p["email"] = email
    return p


def _person_key(p):
    if not p or p["kind"] == "void":
        return None
    name = p.get("org_name") or "%s %s" % (p.get("first", ""), p.get("last", ""))
    return (p["kind"], name.lower().strip(), (p.get("tin") or "").lower())


# ---------------------------------------------------------------- parse
def parse(file_obj):
    res = ParseResult()
    try:
        book = load_workbook(file_obj, data_only=True)
    except Exception as ex:  # noqa: BLE001 - any unreadable file
        res.errors.append(Issue("Workbook", 0, "", "", f"can't be opened as an Excel workbook ({ex.__class__.__name__})"))
        return res
    missing = [s for s in wb.SHEETS if s not in book.sheetnames]
    if missing:
        res.errors.append(Issue("Workbook", 0, "", "", "missing sheet(s): %s - use the DAC6 template v%s"
                                % (", ".join(missing), wb.TEMPLATE_VERSION)))
        return res
    readers = {s: _Reader(book[s], s, res) for s in wb.SHEETS}
    if not all(rd.check_headings() for rd in readers.values()):
        return res

    # Arrangement - row 4
    rd = readers["Arrangement"]
    rows = list(rd.rows(single=True))
    extra = [r for r, _v in rd.rows() if r > wb.FIRST_DATA_ROW]
    if extra:
        rd.warn(extra[0], "arr_name", "only row 4 is read - one arrangement per workbook")
    if not rows:
        rd.err(wb.FIRST_DATA_ROW, "arr_name", "the Arrangement sheet is empty - fill row 4")
        return res
    r, v = rows[0]
    a = {}
    a["name"] = _s(v["arr_name"])
    if not a["name"]:
        rd.err(r, "arr_name", "required")
    elif len(a["name"]) > 400:
        rd.err(r, "arr_name", "up to 400 characters")
    a["marketable"] = _bool(rd, r, "marketable", v["marketable"])
    a["initial_ma"] = _bool(rd, r, "initial_ma", v["initial_ma"])
    if a["initial_ma"] and not a["marketable"]:
        rd.err(r, "initial_ma", "only for a marketable arrangement - set Marketable TRUE (EU rule BR_IMP_017)")
    a["implementing_date"] = _date(rd, r, "implementing_date", v["implementing_date"])
    a["reason"] = _choice(rd, r, "reason", v["reason"], wb.REASONS)
    a["member_states"] = _codes(rd, r, "member_states", v["member_states"], MS_CODES, "an EU Member State code")
    if not _s(v["member_states"]):
        rd.err(r, "member_states", "required - at least one Member State")
    a["main_benefit"] = _bool(rd, r, "main_benefit", v["main_benefit"])
    a["amount"] = _whole(rd, r, "amount", v["amount"], unknown_ok=True)
    if not _s(v["amount"]):
        rd.err(r, "amount", "required - a whole number, or Unknown")
    cur = _s(v["currency"]).upper()
    if cur and cur not in ref.CURRENCIES:
        rd.err(r, "currency", f"'{_s(v['currency'])}' is not a currency code")
    if isinstance(a["amount"], int) and not cur:
        rd.err(r, "currency", "an amount needs a currency (EU rule BR_UI_029)")
    a["currency"] = cur
    a["nexus"] = _choice(rd, r, "nexus", v["nexus"], wb.NEXUS)
    a["capacity"] = _choice(rd, r, "our_capacity", v["our_capacity"], wb.CAPACITIES, required=False)
    lang = _s(v["language"]).upper()
    if lang and lang not in wb.LANGUAGES:
        rd.err(r, "language", f"'{lang}' is not a language code on the list")
    a["language"] = lang
    a["descriptions"] = [t for t in (_long_text(rd, r, "description", v["description"], required=True),
                                     _long_text(rd, r, "description_2", v["description_2"])) if t]
    a["provisions"] = [t for t in (_long_text(rd, r, "provisions", v["provisions"], required=True),
                                   _long_text(rd, r, "provisions_2", v["provisions_2"])) if t]
    a["d1_other"] = _long_text(rd, r, "d1_other", v["d1_other"])
    res.arrangement = a

    # Hallmarks
    rd = readers["Hallmarks"]
    table = _hallmark_codes()
    by_lower = {k.lower(): k for k in table}
    seen = set()
    for r, v in rd.rows():
        t = _s(v["hallmark"])
        label = by_lower.get(t.lower()) or by_lower.get(t.lower().replace("dac6", "", 1))
        if not label:
            code_match = [k for k, row in table.items() if row[0].lower() == t.lower()]
            label = code_match[0] if code_match else None
        if not label:
            rd.err(r, "hallmark", f"'{t}' is not a hallmark - pick from the drop-down")
            continue
        code, mbt, expl, active = table[label]
        if label in seen:
            rd.err(r, "hallmark", f"{label} is listed twice - each once")
            continue
        seen.add(label)
        if not active:
            rd.warn(r, "hallmark", f"{label} is switched off on the Hallmarks page - check it still applies")
        if (mbt or label in MBT_LABELS) and not a.get("main_benefit"):
            rd.err(r, "hallmark", f"{label} needs the main benefit test - set 'Main Benefit Test Met' TRUE on the "
                                  "Arrangement sheet, or remove it (EU rule BR_UI_005)")
        res.hallmarks.append((label, code))
    if not res.hallmarks:
        rd.err(wb.FIRST_DATA_ROW, "hallmark", "at least one hallmark is required")
    has_d1o = any(c == "DAC6D1Other" for _l, c in res.hallmarks)
    if has_d1o and not a.get("d1_other"):
        readers["Arrangement"].err(wb.FIRST_DATA_ROW, "d1_other", "required with hallmark D1 Other (EU rule BR_UI_007)")
    if a.get("d1_other") and not has_d1o:
        readers["Arrangement"].err(wb.FIRST_DATA_ROW, "d1_other",
                                   "only with hallmark D1 Other - remove it, or add the hallmark (EU rule BR_UI_007)")

    # Taxpayers
    rd = readers["Taxpayers"]
    refs = {}
    for r, v in rd.rows():
        ref_ = _s(v["tp_ref"])
        if not ref_:
            rd.err(r, "tp_ref", "required")
        elif ref_.lower() in refs:
            rd.err(r, "tp_ref", f"{ref_} is used twice - each taxpayer once")
        person = _person(rd, r, v)
        impl = _date(rd, r, "tp_impl_date", v["tp_impl_date"], required=a.get("marketable"))
        if a.get("marketable") and impl is None and not _s(v["tp_impl_date"]):
            pass  # the required error is already recorded (EU rule BR_MA_007)
        tp = {"ref": ref_, "person": person, "impl_date": impl if a.get("marketable") else None, "associated": []}
        if ref_:
            refs[ref_.lower()] = tp
        res.taxpayers.append(tp)
    if not res.taxpayers and not a.get("initial_ma"):
        rd.err(wb.FIRST_DATA_ROW, "tp_ref", "at least one taxpayer is required (EU rules BR_UI_024, BR_MA_001) - "
                                            "only the first report of a marketable arrangement may have none")

    # Associated enterprises
    rd = readers["Associated Enterprises"]
    for r, v in rd.rows():
        of = _s(v["ae_of"])
        tp = refs.get(of.lower())
        if not of:
            rd.err(r, "ae_of", "required - the taxpayer's reference")
        elif not tp:
            rd.err(r, "ae_of", f"'{of}' is not a Taxpayer Reference on the Taxpayers sheet")
        person = _person(rd, r, v)
        if tp is not None:
            tp["associated"].append({"person": person, "affected": _bool(rd, r, "ae_affected", v["ae_affected"])})

    # Other intermediaries
    rd = readers["Intermediaries"]
    for r, v in rd.rows():
        person = _person(rd, r, v)
        exempt = _bool(rd, r, "im_exempt", v["im_exempt"])
        states = _codes(rd, r, "im_exempt_states", v["im_exempt_states"], MS_CODES, "an EU Member State code")
        if exempt and not states:
            rd.err(r, "im_exempt_states", "required when Exempt is TRUE")
        if states and not exempt:
            rd.warn(r, "im_exempt_states", "ignored - Exempt is not TRUE")
        res.intermediaries.append({"person": person, "exempt": exempt, "exempt_states": states if exempt else [],
                                   "capacity": _choice(rd, r, "im_capacity", v["im_capacity"], wb.CAPACITIES,
                                                       required=False)})

    # Affected persons
    rd = readers["Affected Persons"]
    for r, v in rd.rows():
        res.affected.append({"person": _person(rd, r, v)})

    # Ownership chart
    rd = readers["Ownership Chart"]
    nodes = {}
    for r, v in rd.rows():
        ref_ = _s(v["node_ref"])
        if not ref_:
            rd.err(r, "node_ref", "required")
            continue
        if ref_.lower() in nodes:
            rd.err(r, "node_ref", f"{ref_} is used twice - each once")
            continue
        person = _person(rd, r, v, chart=True)
        inv = _whole(rd, r, "invest_amount", v["invest_amount"])
        icur = _s(v["invest_currency"]).upper()
        if inv is not None and not icur:
            rd.err(r, "invest_currency", "an amount needs a currency (EU rule BR_UI_029)")
        if icur and icur not in ref.CURRENCIES:
            rd.err(r, "invest_currency", f"'{icur}' is not a currency code")
        node = {"ref": ref_, "parent": _s(v["parent_ref"]), "person": person, "row": r,
                "ownership": _whole(rd, r, "ownership", v["ownership"], lo=0, hi=100),
                "invest": inv, "currency": icur, "info": _long_text(rd, r, "other_info", v["other_info"]),
                "children": []}
        nodes[ref_.lower()] = node
        res.chart.append(node)
    if res.chart:
        _check_chart(rd, res, nodes, a, readers)
    return res


def _check_chart(rd, res, nodes, a, readers):
    if a.get("marketable"):
        rd.warn(res.chart[0]["row"], "node_ref", "not used for a marketable arrangement - the EU ignores it")
    roots = [n for n in res.chart if not n["parent"]]
    if len(roots) != 1:
        rd.err(res.chart[0]["row"], "parent_ref", f"{len(roots)} boxes have nothing above them - exactly one top; "
                                                  "use a Void box when two share the top (EU rule BR_AC_008)")
    for n in res.chart:
        if n["parent"]:
            p = nodes.get(n["parent"].lower())
            if not p:
                rd.err(n["row"], "parent_ref", f"'{n['parent']}' is not a Node Reference on this sheet")
            else:
                p["children"].append(n)
                if n["person"] and n["person"]["kind"] == "void":
                    rd.err(n["row"], "chart_type", "only the top box can be Void (EU rule BR_AC_008)")
        else:
            if n["ownership"] is not None or n["invest"] is not None:
                rd.err(n["row"], "ownership", "not for the top box - leave Ownership and Amount Invested empty")
    # loops and depth (BR_AC_007: 5 levels including Void)
    for n in res.chart:
        seen, cur, depth = set(), n, 1
        while cur and cur["parent"]:
            if cur["ref"].lower() in seen:
                rd.err(n["row"], "parent_ref", "the boxes go round in a loop")
                break
            seen.add(cur["ref"].lower())
            cur = nodes.get(cur["parent"].lower())
            depth += 1
        if depth > 5:
            rd.err(n["row"], "parent_ref", "more than 5 levels (EU rule BR_AC_007)")
    # nobody twice in one branch (BR_AC_004); no intermediaries (BR_AC_001)
    im_keys = {_person_key(i["person"]) for i in res.intermediaries} - {None}
    for n in res.chart:
        k = _person_key(n["person"])
        if k and k in im_keys:
            rd.err(n["row"], "org_name" if n["person"]["kind"] == "org" else "last",
                   "an intermediary can't be in the chart (EU rule BR_AC_001)")
        cur, seen_keys = n, set()
        while cur:
            ck = _person_key(cur["person"])
            if ck and ck in seen_keys:
                rd.err(n["row"], "node_ref", "the same person appears twice in this branch (EU rule BR_AC_004)")
                break
            if ck:
                seen_keys.add(ck)
            cur = nodes.get(cur["parent"].lower()) if cur["parent"] else None
