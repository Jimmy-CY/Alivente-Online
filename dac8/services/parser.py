"""dac8.services.parser - RA59, 8 Dec 2026. Read and check a DAC8 (CARF) workbook.

The CRS/FATCA parser's shape (crs.services.parser's ParseResult, Error,
Correction, ParseWarning, row_context) and cell clean-up (crs normalize.py),
so the submission page, its Excel Validation summary and the on-screen fixes
work as they do for CRS and FATCA. Three sheets (dac8/services/workbook.py):

    Individual / Entity - the users, keyed by User Reference. An Entity's
        controlling persons follow it on the rows under it (repeat the User
        Reference, leave the entity columns empty) - as CRS's Organisation.
    Transactions - one row per user x crypto-asset x kind, with the year's
        totals; every row must name a known user, every user needs a row.

CARF's own checks: TIN or TIN Unknown; date of birth for every person; City
in every address; a transfer's Sub-type (and the right list for its kind);
no Sub-type on an unhosted-wallet transfer or retail payment; Valuation
Method only on transfers; units up to 6 decimals.
"""
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

from openpyxl import load_workbook

from crs.services.normalize import (
    normalize_amount, normalize_boolean, normalize_country, normalize_currency,
    normalize_date, normalize_string,
)
from crs.services.parser import (
    Correction, Error, ParseResult, ParseWarning,
    _check_age, _col_letter, _disp, _is_blank, _make_extractor, _row_label,
)
from dac8.services import workbook as W

KIND_ELEMENT = {k: e for k, e, _l in W.TX_KINDS}
KIND_SUBLIST = {k: lst for k, _e, lst in W.TX_KINDS}
SUBLISTS = {"ExchangeTypes": W.EXCHANGE_TYPES, "TransferInTypes": W.TRANSFER_IN_TYPES,
            "TransferOutTypes": W.TRANSFER_OUT_TYPES}
CP_CODES = {w.lower(): c for c, w in W.CP_TYPES}
VALUATION_CODES = {w.lower(): c for c, w in W.VALUATIONS}
VALUATION_KINDS = {"CryptoTransferIn", "CryptoTransferOut", "TransferWallet"}
EU = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV",
      "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"}


class Layout:
    """Column positions of one sheet, from workbook.COLUMNS (A is notes)."""

    def __init__(self, sheet):
        keys = [None] + [k for k, _h, _b, _w in W.COLUMNS[sheet]]
        self.headers = [None] + [h for _k, h, _b, _w in W.COLUMNS[sheet]]
        self.ncols = len(keys)
        self.idx = {k: i for i, k in enumerate(keys) if k}
        self.user_section = [i for i, k in enumerate(keys) if k and k != "user_ref" and not k.startswith("cp_")]
        self.cp_section = [i for i, k in enumerate(keys) if k and k.startswith("cp_")]

    def col(self, key):
        return self.idx[key] + 1

    def get(self, row, key):
        i = self.idx.get(key)
        return row[i] if i is not None and i < len(row) else None


@dataclass
class Address:
    country: str
    street: str = ""
    building: str = ""
    postcode: str = ""
    city: str = ""
    more: str = ""


@dataclass
class Person:
    row_number: int
    first_name: str
    last_name: str
    tax_residence: str
    tin: str
    tin_issued_by: str
    tin_unknown: bool
    birth_date: str
    address: Address
    nationality: str = ""
    birth_city: str = ""
    birth_country: str = ""
    cp_types: list = field(default_factory=list)


@dataclass
class Transaction:
    row_number: int
    asset: str
    kind: str          # workbook words
    element: str       # CARF element
    subtype: str       # CARF code or ""
    count: Optional[int]
    amount: Decimal
    currency: str
    units: Decimal
    valuation: str     # CARF code or ""


@dataclass
class ParsedUser:
    """A crypto-asset user. Named as CRS's ParsedAccount where the shared
    page code reads it (account_number, holder_*, controlling_persons)."""
    sheet: str
    row_number: int
    account_number: str                 # the User Reference
    tax_residence: str
    tin: str = ""
    tin_issued_by: str = ""
    tin_unknown: bool = False
    address: Optional[Address] = None
    holder_first_name: Optional[str] = None
    holder_last_name: Optional[str] = None
    holder_birth_date: Optional[str] = None
    nationality: str = ""
    birth_city: str = ""
    birth_country: str = ""
    holder_name: Optional[str] = None
    holder_type: Optional[str] = None
    controlling_persons: list = field(default_factory=list)
    transactions: list = field(default_factory=list)

    @property
    def balance(self):              # the shared accounts table shows this
        return len(self.transactions)

    balance_currency = "rows"


def _extract_cp_types(e, L, row, row_num, result):
    codes = []
    ok = True
    for key, label, req in (("cp_type1", "Ctrl. Person Type", True), ("cp_type2", "Ctrl. Person Type 2", False)):
        raw = L.get(row, key)
        if _is_blank(raw):
            if req:
                result.errors.append(Error("Entity", row_num, _col_letter(L.col(key)), label, "",
                                           "required field is missing"))
                ok = False
            continue
        code = CP_CODES.get(str(raw).strip().lower()) or (str(raw).strip().upper()
                                                          if str(raw).strip().upper() in dict(W.CP_TYPES) else None)
        if not code:
            result.errors.append(Error("Entity", row_num, _col_letter(L.col(key)), label, _disp(raw),
                                       "not on the list (see the drop-down)"))
            ok = False
            continue
        if code in codes:
            result.errors.append(Error("Entity", row_num, _col_letter(L.col(key)), label, _disp(raw),
                                       "the same role is given twice"))
            ok = False
            continue
        codes.append(code)
    return codes, ok


def _tin_block(e, L, row, row_num, result, sheet, p=""):
    """TIN / Issued By / TIN Unknown. Returns (tin, issuer, unknown, ok)."""
    x = lambda key, name, norm, **kw: e(L.col(p + key), name, L.get(row, p + key), norm, **kw)  # noqa: E731
    raw_tin = L.get(row, p + "tin")
    tin = ""
    if not _is_blank(raw_tin):
        tin = str(int(raw_tin)) if isinstance(raw_tin, (int, float)) and not isinstance(raw_tin, bool) \
            else str(raw_tin).strip()
    issuer = x("tin_issuer", ("CP " if p else "") + "TIN Issued By", normalize_country, required=False) or ""
    unknown = bool(x("tin_unknown", ("CP " if p else "") + "TIN Unknown", normalize_boolean, required=False))
    if not tin and not unknown:
        result.errors.append(Error(sheet, row_num, _col_letter(L.col(p + "tin")), ("CP " if p else "") + "TIN",
                                   "", "give the TIN, or set TIN Unknown to TRUE if none was issued "
                                       "or could be obtained"))
        return "", issuer, unknown, False
    if tin and unknown:
        result.errors.append(Error(sheet, row_num, _col_letter(L.col(p + "tin_unknown")),
                                   ("CP " if p else "") + "TIN Unknown", "TRUE",
                                   "a TIN is given - TIN Unknown must be FALSE or empty"))
        return tin, issuer, unknown, False
    return tin, issuer, unknown, True


def _address(e, L, row, p=""):
    x = lambda key, name, norm, **kw: e(L.col(p + key), name, L.get(row, p + key), norm, **kw)  # noqa: E731
    lab = "CP " if p else ""
    cc = x("addr_cc", lab + "Address Country", normalize_country)
    street = x("street", lab + "Street", normalize_string, required=False, restrict_charset=True) or ""
    building = x("building", lab + "Building No.", normalize_string, required=False, restrict_charset=True) or ""
    post = x("postcode", lab + "Post Code", normalize_string, required=False) or ""
    city = x("city", lab + "City", normalize_string, restrict_charset=True)
    more = x("addr_more", lab + "More Address Details", normalize_string, required=False, max_length=4000,
             restrict_charset=True) or ""
    if cc is None or city is None:
        return None
    return Address(cc, street, str(building), str(post), city, more)


def _birth(e, L, row, row_num, result, sheet, key, label):
    b = e(L.col(key), label, L.get(row, key), normalize_date)
    if b:
        _check_age(result, sheet, row_num, L.col(key), b, label)
    return b


def _parse_individual(row, ri, result, L):
    sheet = "Individual"
    e = _make_extractor(result, sheet, ri)
    x = lambda key, name, norm, **kw: e(L.col(key), name, L.get(row, key), norm, **kw)  # noqa: E731
    ref = x("user_ref", "User Reference", normalize_string)
    first = x("first", "First Name", normalize_string, restrict_charset=True)
    last = x("last", "Last Name", normalize_string, restrict_charset=True)
    res = x("tax_res", "Tax Residence", normalize_country)
    nat = x("nationality", "Nationality", normalize_country, required=False) or ""
    tin, issuer, unknown, ok = _tin_block(e, L, row, ri, result, sheet)
    birth = _birth(e, L, row, ri, result, sheet, "birth", "Birth Date")
    bcity = x("birth_city", "Birth City", normalize_string, required=False, restrict_charset=True) or ""
    bcc = x("birth_cc", "Birth Country", normalize_country, required=False) or ""
    addr = _address(e, L, row)
    if None in (ref, first, last, res, birth, addr) or not ok:
        return None
    return ParsedUser(sheet=sheet, row_number=ri, account_number=ref, tax_residence=res, tin=tin,
                      tin_issued_by=issuer, tin_unknown=unknown, address=addr, holder_first_name=first,
                      holder_last_name=last, holder_birth_date=birth, nationality=nat,
                      birth_city=bcity, birth_country=bcc)


def _parse_entity(row, ri, result, L):
    sheet = "Entity"
    e = _make_extractor(result, sheet, ri)
    x = lambda key, name, norm, **kw: e(L.col(key), name, L.get(row, key), norm, **kw)  # noqa: E731
    ref = x("user_ref", "User Reference", normalize_string)
    name = x("name", "Name", normalize_string, restrict_charset=True)
    res = x("tax_res", "Tax Residence", normalize_country)
    tin, issuer, unknown, ok = _tin_block(e, L, row, ri, result, sheet)
    addr = _address(e, L, row)
    if None in (ref, name, res, addr) or not ok:
        return None
    return ParsedUser(sheet=sheet, row_number=ri, account_number=ref, tax_residence=res, tin=tin,
                      tin_issued_by=issuer, tin_unknown=unknown, address=addr, holder_name=name,
                      holder_type="Entity")


def _parse_cp(row, ri, result, L):
    sheet = "Entity"
    e = _make_extractor(result, sheet, ri)
    x = lambda key, name, norm, **kw: e(L.col(key), name, L.get(row, key), norm, **kw)  # noqa: E731
    first = x("cp_first", "CP First Name", normalize_string, restrict_charset=True)
    last = x("cp_last", "CP Last Name", normalize_string, restrict_charset=True)
    codes, ok1 = _extract_cp_types(e, L, row, ri, result)
    res = x("cp_tax_res", "CP Tax Residence", normalize_country)
    tin, issuer, unknown, ok2 = _tin_block(e, L, row, ri, result, sheet, "cp_")
    birth = _birth(e, L, row, ri, result, sheet, "cp_birth", "CP Birth Date")
    addr = _address(e, L, row, "cp_")
    if None in (first, last, res, birth, addr) or not (ok1 and ok2):
        return None
    return Person(row_number=ri, first_name=first, last_name=last, tax_residence=res, tin=tin,
                  tin_issued_by=issuer, tin_unknown=unknown, birth_date=birth, address=addr, cp_types=codes)


def _has(row, idxs):
    return any(not _is_blank(row[i]) for i in idxs if i < len(row))


def _rows(ws, L):
    for ri, t in enumerate(ws.iter_rows(min_row=4, max_col=L.ncols, values_only=True), start=4):
        row = list(t) + [None] * (L.ncols - len(t))
        if _has(row, range(1, L.ncols)):
            yield ri, row


def _units(raw):
    """(value, error, correction) - a number of units, up to 6 decimals."""
    if _is_blank(raw):
        return None, None, None
    s = str(raw).strip().replace(",", "") if not isinstance(raw, (int, float)) else repr(raw)
    try:
        v = Decimal(s)
    except InvalidOperation:
        return None, "not a number", None
    if v < 0:
        return None, "can't be negative", None
    q = v.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    return q, None, ("rounded to 6 decimals" if q != v else None)


def _count(raw):
    if _is_blank(raw):
        return None, None, None
    try:
        f = float(str(raw).strip())
    except ValueError:
        return None, "not a number", None
    if f != int(f) or f < 1:
        return None, "a whole number, 1 or more", None
    return int(f), None, None


def _parse_tx(row, ri, result, L, users):
    sheet = "Transactions"
    e = _make_extractor(result, sheet, ri)
    x = lambda key, name, norm, **kw: e(L.col(key), name, L.get(row, key), norm, **kw)  # noqa: E731
    ref = x("user_ref", "User Reference", normalize_string)
    if ref and ref not in users:
        result.errors.append(Error(sheet, ri, _col_letter(L.col("user_ref")), "User Reference", ref,
                                   "no user with this reference on the Individual or Entity sheet"))
        ref = None
    asset = x("asset", "Crypto-Asset", normalize_string, restrict_charset=True)
    raw_kind = L.get(row, "kind")
    kind = None
    if _is_blank(raw_kind):
        result.errors.append(Error(sheet, ri, _col_letter(L.col("kind")), "Kind of Transaction", "",
                                   "required field is missing"))
    else:
        kind = next((k for k in KIND_ELEMENT if k.lower() == str(raw_kind).strip().lower()), None)
        if not kind:
            result.errors.append(Error(sheet, ri, _col_letter(L.col("kind")), "Kind of Transaction",
                                       _disp(raw_kind), "not on the list (see the drop-down)"))
    subtype = ""
    raw_sub = L.get(row, "subtype")
    sub_ok = True
    if kind:
        lst = KIND_SUBLIST[kind]
        col = _col_letter(L.col("subtype"))
        if lst is None and not _is_blank(raw_sub):
            result.errors.append(Error(sheet, ri, col, "Sub-type", _disp(raw_sub),
                                       f"no sub-type for '{kind}' - leave it empty"))
            sub_ok = False
        elif lst:
            pairs = SUBLISTS[lst]
            if _is_blank(raw_sub):
                if lst != "ExchangeTypes":
                    result.errors.append(Error(sheet, ri, col, "Sub-type", "",
                                               f"required for '{kind}' - choose Unknown if you don't know"))
                    sub_ok = False
            else:
                v = str(raw_sub).strip()
                subtype = next((c for c, w in pairs if w.lower() == v.lower() or c == v.upper()), "")
                if not subtype:
                    words = ", ".join(w for _c, w in pairs)
                    result.errors.append(Error(sheet, ri, col, "Sub-type", _disp(raw_sub),
                                               f"not a sub-type for '{kind}' - one of: {words}"))
                    sub_ok = False
    count = None
    if kind and KIND_ELEMENT[kind] == "TransferWallet":
        if not _is_blank(L.get(row, "count")):
            result.corrections.append(Correction(sheet, ri, _col_letter(L.col("count")),
                                                 "Number of Transactions", _disp(L.get(row, "count")), "",
                                                 "not reported for a transfer to an unhosted wallet - left out"))
    else:
        count = x("count", "Number of Transactions", _count)
    amount = x("amount", "Amount", normalize_amount)
    currency = x("currency", "Currency", normalize_currency)
    units = x("units", "Number of Units", _units)
    valuation = ""
    raw_val = L.get(row, "valuation")
    val_ok = True
    if not _is_blank(raw_val):
        valuation = VALUATION_CODES.get(str(raw_val).strip().lower(), "")
        if not valuation:
            result.errors.append(Error(sheet, ri, _col_letter(L.col("valuation")), "Valuation Method",
                                       _disp(raw_val), "not on the list (see the drop-down)"))
            val_ok = False
        elif kind and KIND_ELEMENT[kind] not in VALUATION_KINDS:
            result.errors.append(Error(sheet, ri, _col_letter(L.col("valuation")), "Valuation Method",
                                       _disp(raw_val), "only for transfers in, out or to an unhosted wallet"))
            val_ok = False
    need_count = kind is None or KIND_ELEMENT.get(kind) != "TransferWallet"
    if None in (ref, asset, kind, amount, currency, units) or (need_count and count is None) \
            or not (sub_ok and val_ok):
        return None, ref
    return Transaction(ri, asset, kind, KIND_ELEMENT[kind], subtype, count, amount, currency, units,
                       valuation), ref


def _validate_headers(ws, sheet, L, result):
    got = next(iter(ws.iter_rows(min_row=3, max_row=3, max_col=L.ncols, values_only=True)), ())
    for ci, want in enumerate(L.headers, 1):
        if want is None:
            continue
        v = got[ci - 1] if ci - 1 < len(got) else None
        s = v.strip() if isinstance(v, str) else ("" if v is None else str(v))
        if s != want:
            result.errors.append(Error(sheet, 3, _col_letter(ci), "(header)", s,
                                       f"expected header '{want}', got '{s}'"))


def parse(file_obj, reporting_year=None):
    """Parse a DAC8 (CARF) workbook."""
    result = ParseResult()
    result.template_version = W.TEMPLATE_VERSION
    if reporting_year:
        result.period_end = date(int(reporting_year), 12, 31)
    try:
        wb = load_workbook(file_obj, read_only=True, data_only=True)
    except Exception as ex:                                           # noqa: BLE001
        result.errors.append(Error("(workbook)", 0, "-", "(file)", "",
                                   f"could not open Excel file: {ex.__class__.__name__}: {ex}"))
        return result
    missing = [s for s in W.SHEETS if s not in wb.sheetnames]
    if "Transactions" in missing or len(missing) == 3:
        result.errors.append(Error("(workbook)", 0, "-", "(sheets)", str(wb.sheetnames),
                                   "this is not a DAC8 (CARF) workbook - it needs the Individual, Entity "
                                   "and Transactions sheets (DAC8 (CARF) Reporting - Workbooks)"))
        return result

    users = OrderedDict()            # ref -> ParsedUser
    seen = {}                        # ref -> (sheet, row) of every user row, parsed or not
    refcol = _col_letter(2)

    def claim(ref, sheet, ri):
        if ref in seen:
            s0, r0 = seen[ref]
            result.errors.append(Error(sheet, ri, refcol, "User Reference", ref,
                                       f"already used on {s0} row {r0} - each user once"))
            return False
        seen[ref] = (sheet, ri)
        return True

    if "Individual" in wb.sheetnames:
        ws, L = wb["Individual"], Layout("Individual")
        _validate_headers(ws, "Individual", L, result)
        for ri, row in _rows(ws, L):
            result.row_context[("Individual", ri)] = _row_label(L.get(row, "user_ref"), L.get(row, "first"),
                                                                L.get(row, "last"))
            ref = None if _is_blank(L.get(row, "user_ref")) else str(L.get(row, "user_ref")).strip()
            if ref and not claim(ref, "Individual", ri):
                continue
            u = _parse_individual(row, ri, result, L)
            if u:
                users[u.account_number] = u
    if "Entity" in wb.sheetnames:
        ws, L = wb["Entity"], Layout("Entity")
        _validate_headers(ws, "Entity", L, result)
        current = None
        for ri, row in _rows(ws, L):
            ref_raw = L.get(row, "user_ref")
            ref = None if _is_blank(ref_raw) else str(ref_raw).strip()
            label_parts = (L.get(row, "name"),) if not _is_blank(L.get(row, "name")) else \
                (L.get(row, "cp_first"), L.get(row, "cp_last"))
            result.row_context[("Entity", ri)] = _row_label(ref_raw, *label_parts)
            if not ref:
                if _has(row, L.cp_section):
                    result.errors.append(Error("Entity", ri, refcol, "User Reference", "",
                                               "row has controlling person data but no User Reference"))
                continue
            continuation = current is not None and ref == current[0] and not _has(row, L.user_section)
            if continuation:
                if _has(row, L.cp_section):
                    cp = _parse_cp(row, ri, result, L)
                    if cp and current[1]:
                        current[1].controlling_persons.append(cp)
                continue
            if not claim(ref, "Entity", ri):
                current = (ref, None)
                continue
            u = _parse_entity(row, ri, result, L)
            current = (ref, u)
            if u:
                users[u.account_number] = u
                if _has(row, L.cp_section):
                    cp = _parse_cp(row, ri, result, L)
                    if cp:
                        u.controlling_persons.append(cp)

    ws, L = wb["Transactions"], Layout("Transactions")
    _validate_headers(ws, "Transactions", L, result)
    with_tx = set()
    for ri, row in _rows(ws, L):
        result.row_context[("Transactions", ri)] = _row_label(L.get(row, "user_ref"), L.get(row, "asset"),
                                                              L.get(row, "kind"))
        tx, ref = _parse_tx(row, ri, result, L, set(seen))
        if ref:
            with_tx.add(ref)
        if tx and ref in users:
            users[ref].transactions.append(tx)

    for ref, (sheet, ri) in seen.items():
        if ref not in with_tx:
            result.errors.append(Error(sheet, ri, refcol, "User Reference", ref,
                                       "no rows on the Transactions sheet - every user needs at least one"))
    for u in users.values():
        people = [(u.sheet, u.row_number, u.tax_residence, "User")] + \
                 [("Entity", p.row_number, p.tax_residence, "Controlling person") for p in u.controlling_persons]
        for sheet, ri, res, who in people:
            if res and res not in EU:
                result.warnings.append(ParseWarning(
                    sheet, ri, _col_letter(Layout(sheet).col("tax_res" if who == "User" else "cp_tax_res")),
                    "Tax Residence", res,
                    f"{who} resident outside the EU ({res}) - DAC8 covers EU residents; report only if the "
                    "country exchanges CARF information with the reporting country"))
    result.accounts = list(users.values())
    return result
