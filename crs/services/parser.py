"""
crs.services.parser — Parse and validate the uploaded customer-data Excel.

Public surface:
    parse(file_obj) -> ParseResult

ParseResult bundles three lists:
    .accounts    — successfully parsed ParsedAccount objects
    .corrections — auto-fixes applied silently (sheet, row, col, field, original, corrected, reason)
    .errors      — blocking validation failures (sheet, row, col, field, value, reason)
    .is_valid    — True iff errors is empty
    .row_context — (sheet, row) -> short identifying label for UI group headers

A submission can only proceed to XML generation when .is_valid.

Sheet conventions:
    - Row 1: sheet title (skipped)
    - Row 2: section headers (skipped)
    - Row 3: column headers (validated against expected layout)
    - Row 4+: data
    - Column A: visual marker only (the 'sample →' on Individual,
      a CRS101/102/103 indicator on Organisation). Real data starts at column B.

Organisation multi-row Controlling Person pattern:
    A 'new account' row has Account Number (col B) filled AND account-level
    columns (C-X) populated. A 'continuation row' repeats the same Account
    Number in B, leaves C-X blank, and carries one additional Controlling
    Person in Y-AG. Multiple continuation rows can attach to one account.

Account Holder Type — Controlling Person rules (validated post-parse):
    CRS101 — Passive NFE with Reportable CPs:  MUST have >= 1 CP.
    CRS102 — Reportable Entity (not a Passive NFE):  must NOT have CPs.
             If you have reportable CPs as well, use CRS103 instead.
    CRS103 — Passive NFE that is itself Reportable:  CPs allowed, optional.

    These rules are evaluated against an independent per-row observation
    tracker (not against result.accounts), so they fire even when the same
    row has other field-level errors that prevented a ParsedAccount being
    produced. CP count reflects intent (cells populated in Y..AG), not
    successful CP parse, so a CRS102 row with a broken CP still surfaces
    the holder-type mistake instead of hiding it behind the CP errors.

RA41, 3 Dec 2026 - workbook template v3 (CRS XML Schema v3.0).
    Columns are no longer read by fixed position: each sheet has a LAYOUT
    (key -> column) per template version, and the version is told from row
    3 - "Account Number Type" in column C is template v3, "Account Type" is
    the old v2. v3 adds, per account: Financial Account Type, Due Diligence,
    Joint Account + Number of Holders, Self-Certification Obtained and two
    Equity Interest Roles; per controlling person: Ctrl. Person Type 2 and 3
    and CP Self-Certification Obtained. The new columns take plain words
    (reference_data maps them to OECD codes). "Not known" maps to the
    transitional "not reported" code and is listed in .warnings - it does
    not block. parse(f, schema_version="3.0") refuses a v2 workbook.

RA41, 3 Dec 2026 - two more warnings (Demetri), both templates:
    - anyone (account holder or controlling person) under 18 at 31 December
      of the reporting year;
    - a closed account with a balance: the balance is set to 0.00.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional

from openpyxl import load_workbook

from crs.services import reference_data as ref
from crs.services.normalize import (
    normalize_amount, normalize_boolean, normalize_choice, normalize_count,
    normalize_country, normalize_currency, normalize_date, normalize_mapped,
    normalize_string,
)


# ---------------------------------------------------------------------------
# Sheet layouts - (key, row-3 header) per column, column A first.
# ---------------------------------------------------------------------------
_PAYMENT_COLS = [
    ("pay_div", "Dividend"),        ("pay_div_c", "Currency"),
    ("pay_int", "Interest"),        ("pay_int_c", "Currency"),
    ("pay_gp", "Gross Proceeds"),   ("pay_gp_c", "Currency"),
    ("pay_oth", "Other Payment"),   ("pay_oth_c", "Currency"),
]
_ADDRESS_BALANCE = [
    ("addr_cc", "Country Code"), ("addr_free", "Free Address"),
    ("balance", "Account Balance"), ("bal_curr", "Currency"),
] + _PAYMENT_COLS
_CP_TAIL = [
    ("cp_tin", "TIN"), ("cp_tin_issuer", "Issued By"),
    ("cp_birth", "Birth Date (yyyy-mm-dd)"),
    ("cp_addr_cc", "Country Code"), ("cp_addr_free", "Free Address"),
]
_V3_ACCOUNT = [
    ("fin_type", "Financial Account Type"), ("dd", "Due Diligence"),
    ("joint", "Joint Account"), ("joint_n", "Number of Holders"),
]
_V3_HOLDER = [
    ("self_cert", "Self-Certification Obtained"),
    ("eq1", "Equity Interest Role 1"), ("eq2", "Equity Interest Role 2"),
]

LAYOUTS = {
    ("Individual", "2"): [
        (None, None), ("acct_num", "Account Number"), ("acct_num_type", "Account Type"),
        ("closed", "Closed"), ("dormant", "Dormant"), ("undoc", "Undocumented"),
        ("first", "First Name"), ("last", "Last Name"), ("tax_res", "Tax Residence"),
        ("tin", "TIN"), ("tin_issuer", "Issued By"),
        ("birth", "Birth Date (yyyy-mm-dd)"),
    ] + _ADDRESS_BALANCE,
    ("Individual", "3"): [
        (None, None), ("acct_num", "Account Number"), ("acct_num_type", "Account Number Type"),
        ("closed", "Closed"), ("dormant", "Dormant"), ("undoc", "Undocumented"),
    ] + _V3_ACCOUNT + [
        ("first", "First Name"), ("last", "Last Name"), ("tax_res", "Tax Residence"),
    ] + _V3_HOLDER + [
        ("tin", "TIN"), ("tin_issuer", "Issued By"),
        ("birth", "Birth Date (yyyy-mm-dd)"),
    ] + _ADDRESS_BALANCE,
    ("Organisation", "2"): [
        (None, None), ("acct_num", "Account Number"), ("acct_num_type", "Account Type"),
        ("closed", "Closed"), ("dormant", "Dormant"), ("undoc", "Undocumented"),
        ("name", "Name"), ("holder_type", "Account Holder Type"), ("tax_res", "Tax Residence"),
        ("in", "IN"), ("in_issuer", "Issued By"), ("in_type", "IN Type"),
    ] + _ADDRESS_BALANCE + [
        ("cp_first", "First Name"), ("cp_last", "Last Name"),
        ("cp_type1", "Ctrl. Person Type"), ("cp_tax_res", "Tax Residence"),
    ] + _CP_TAIL,
    ("Organisation", "3"): [
        (None, None), ("acct_num", "Account Number"), ("acct_num_type", "Account Number Type"),
        ("closed", "Closed"), ("dormant", "Dormant"), ("undoc", "Undocumented"),
    ] + _V3_ACCOUNT + [
        ("name", "Name"), ("holder_type", "Account Holder Type"), ("tax_res", "Tax Residence"),
    ] + _V3_HOLDER + [
        ("in", "IN"), ("in_issuer", "Issued By"), ("in_type", "IN Type"),
    ] + _ADDRESS_BALANCE + [
        ("cp_first", "First Name"), ("cp_last", "Last Name"),
        ("cp_type1", "Ctrl. Person Type"), ("cp_type2", "Ctrl. Person Type 2"),
        ("cp_type3", "Ctrl. Person Type 3"), ("cp_tax_res", "Tax Residence"),
        ("cp_self_cert", "CP Self-Certification Obtained"),
    ] + _CP_TAIL,
}

# Kept for anything that reads the old v2 header lists.
INDIVIDUAL_HEADERS = [h for _k, h in LAYOUTS[("Individual", "2")]]
ORGANISATION_HEADERS = [h for _k, h in LAYOUTS[("Organisation", "2")]]
INDIVIDUAL_HEADERS_V3 = [h for _k, h in LAYOUTS[("Individual", "3")]]
ORGANISATION_HEADERS_V3 = [h for _k, h in LAYOUTS[("Organisation", "3")]]

# Row 3, column C tells the template version.
V3_MARKER = "Account Number Type"


class Layout:
    """Column positions for one sheet and template version."""
    def __init__(self, sheet, version):
        self.sheet = sheet
        self.version = version
        spec = LAYOUTS[(sheet, version)]
        self.headers = [h for _k, h in spec]
        self.ncols = len(spec)
        self.idx = {k: i for i, (k, _h) in enumerate(spec) if k}
        keys = [k for k, _h in spec]
        # Organisation: account section = acct_num_type .. last payment
        # currency; CP section = every cp_* column.
        self.account_section = [i for i, k in enumerate(keys)
                                if k and k != "acct_num" and not k.startswith("cp_")]
        self.cp_section = [i for i, k in enumerate(keys) if k and k.startswith("cp_")]

    def col(self, key):
        """1-based column number of a key."""
        return self.idx[key] + 1

    def get(self, row, key):
        i = self.idx.get(key)
        return row[i] if i is not None and i < len(row) else None


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------
@dataclass
class ParsedPayment:
    type: str             # 'Dividend' / 'Interest' / 'GrossProceeds' / 'Other'
    amount: Decimal
    currency: str


@dataclass
class ParsedControllingPerson:
    row_number: int
    first_name: str
    last_name: str
    cp_type: str          # CRS801 .. CRS813 (first type; '' when Not known)
    tax_residence: str
    tin: str
    tin_issued_by: str
    birth_date: str       # ISO YYYY-MM-DD
    address_country: str
    address_free: str
    # RA41 - template v3
    cp_types: list = field(default_factory=list)   # every type, OECD codes (CRS800 = not known)
    self_cert: Optional[str] = None                # CRS1001 / CRS1002 / CRS1000


@dataclass
class ParsedAccount:
    sheet: str            # 'Individual' or 'Organisation'
    row_number: int
    account_number: str
    account_number_type: str
    is_closed: bool
    is_dormant: bool
    is_undocumented: bool

    # Individual-only
    holder_first_name: Optional[str] = None
    holder_last_name: Optional[str] = None
    holder_birth_date: Optional[str] = None

    # Organisation-only
    holder_name: Optional[str] = None
    holder_type: Optional[str] = None       # CRS101 / CRS102 / CRS103
    in_type: Optional[str] = None           # TIN / GIIN / EIN / BRN / LEI / Other

    # Shared
    tax_residence: str = ""
    tin: str = ""
    tin_issued_by: str = ""
    address_country: str = ""
    address_free: str = ""

    balance: Optional[Decimal] = None
    balance_currency: str = ""

    payments: list = field(default_factory=list)
    controlling_persons: list = field(default_factory=list)

    # RA41 - template v3 (None / empty on a v2 workbook)
    financial_account_type: Optional[str] = None   # CRS1101 .. CRS1104, CRS1100
    dd_procedure: Optional[str] = None             # CRS1201 / CRS1202 / CRS1200
    is_joint: bool = False
    joint_holders: Optional[int] = None
    self_cert: Optional[str] = None                # CRS901 / CRS902 / CRS900
    equity_interest_types: list = field(default_factory=list)   # CRS401 .. CRS410


@dataclass
class Correction:
    sheet: str
    row: int
    col: str
    field: str
    original: str
    corrected: str
    reason: str


@dataclass
class Error:
    sheet: str
    row: int
    col: str
    field: str
    value: str
    reason: str


@dataclass
class ParseWarning:
    """RA41 - accepted, but worth a look: a "Not known" answer."""
    sheet: str
    row: int
    col: str
    field: str
    value: str
    reason: str


@dataclass
class ParseResult:
    accounts: list = field(default_factory=list)
    corrections: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    # (sheet, row) -> short label like "CY17... — Maria Demetriou". Captured
    # from raw cells for every non-empty row so the UI can group even rows
    # that failed to parse into a ParsedAccount.
    row_context: dict = field(default_factory=dict)
    template_version: Optional[str] = None   # "2" or "3"
    period_end: Optional[date] = None        # ages are measured at this date

    @property
    def is_valid(self):
        return not self.errors

    @property
    def has_corrections(self):
        return bool(self.corrections)

    @property
    def has_warnings(self):
        return bool(self.warnings)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _col_letter(idx):
    """Convert 1-based column index to letter(s): 1->A, 26->Z, 27->AA, 33->AG."""
    s = ""
    while idx > 0:
        idx, r = divmod(idx - 1, 26)
        s = chr(ord("A") + r) + s
    return s


def _is_blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _row_is_empty(row, start_col=2, end_col=None):
    end = end_col if end_col is not None else len(row)
    return all(_is_blank(row[i]) for i in range(start_col - 1, min(end, len(row))))


def _account_section_empty(row, L):
    """Organisation: True if every account-level column is blank."""
    return all(_is_blank(row[i]) for i in L.account_section if i < len(row))


def _has_cp_data(row, L):
    """Organisation: True if any Controlling Person column has data."""
    return any(not _is_blank(row[i]) for i in L.cp_section if i < len(row))


def _disp(v):
    """Render a cell value safely as a short display string for error/correction logs."""
    if v is None:
        return ""
    s = str(v)
    return s if len(s) <= 80 else s[:77] + "..."


def _safe_str(v, maxlen=40):
    if v is None:
        return ""
    s = str(v).strip()
    return s if len(s) <= maxlen else s[:maxlen - 3] + "..."


def _row_label(account_number, *holder_parts):
    """Build '{account} — {holder}' from raw cell values for use as a group label.
    Either side can be missing; if both are blank, returns ''."""
    acct = _safe_str(account_number)
    holder = " ".join(_safe_str(p) for p in holder_parts if not _is_blank(p)).strip()
    parts = [p for p in (acct, holder) if p]
    return " — ".join(parts)


def _make_extractor(result, sheet, row_num):
    """Return a closure that extracts one cell, applies a normalizer, and records
    any error/correction onto `result` with full sheet/row/column context."""
    def extract(col_idx, field_name, raw, normalizer, required=True, **kwargs):
        value, error, correction = normalizer(raw, **kwargs)
        col = _col_letter(col_idx)
        if error:
            result.errors.append(Error(sheet, row_num, col, field_name, _disp(raw), error))
            return None
        if required and value is None:
            result.errors.append(Error(sheet, row_num, col, field_name, "", "required field is missing"))
            return None
        if correction:
            result.corrections.append(Correction(
                sheet, row_num, col, field_name,
                _disp(raw), _disp(value), correction,
            ))
        return value
    return extract


def _ex(e, L, row, key, field_name, normalizer, **kwargs):
    """Extract by layout key."""
    return e(L.col(key), field_name, L.get(row, key), normalizer, **kwargs)


# ---------------------------------------------------------------------------
# Header validation / template version
# ---------------------------------------------------------------------------
def _row3(ws, ncols):
    rows = ws.iter_rows(min_row=3, max_row=3, max_col=ncols, values_only=True)
    try:
        return tuple(next(iter(rows)))
    except StopIteration:
        return ()


def _detect_version(ws):
    """'3' if row 3 column C reads 'Account Number Type', else '2'."""
    row = _row3(ws, 3)
    c = row[2] if len(row) > 2 else None
    return "3" if isinstance(c, str) and c.strip() == V3_MARKER else "2"


def _validate_headers(ws, sheet_name, expected, result):
    """Check row 3 cells against expected headers. Mismatches are errors but
    we still attempt to parse — the user might have only renamed a header."""
    row_values = _row3(ws, len(expected))
    for ci, want in enumerate(expected, 1):
        if want is None:
            continue
        got = row_values[ci - 1] if ci - 1 < len(row_values) else None
        got_str = (got or "").strip() if isinstance(got, str) else (str(got) if got is not None else "")
        if got_str != want:
            result.errors.append(Error(
                sheet_name, 3, _col_letter(ci), "(header)", got_str,
                f"expected header '{want}', got '{got_str}'",
            ))


# ---------------------------------------------------------------------------
# Payment pair extraction (shared between Individual and Organisation)
# ---------------------------------------------------------------------------
def _extract_payments(extract, row, L):
    """Extract the four optional payment pairs. Each pair is (amount,
    currency). Both-blank → skip. One-blank → error on the missing."""
    payments = []
    specs = [
        ("Dividend",      "pay_div", "pay_div_c"),
        ("Interest",      "pay_int", "pay_int_c"),
        ("GrossProceeds", "pay_gp",  "pay_gp_c"),
        ("Other",         "pay_oth", "pay_oth_c"),
    ]
    for ptype, amt_key, curr_key in specs:
        raw_amt = L.get(row, amt_key)
        raw_curr = L.get(row, curr_key)
        if _is_blank(raw_amt) and _is_blank(raw_curr):
            continue  # neither present → not reported, fine
        amt = extract(L.col(amt_key), f"{ptype} Amount", raw_amt, normalize_amount, required=True)
        curr = extract(L.col(curr_key), f"{ptype} Currency", raw_curr, normalize_currency, required=True)
        if amt is not None and curr is not None:
            payments.append(ParsedPayment(type=ptype, amount=amt, currency=curr))
    return payments


# ---------------------------------------------------------------------------
# RA41 - age and closed-account warnings (both templates)
# ---------------------------------------------------------------------------
ADULT_AGE = 18


def _check_age(result, sheet, row_num, col_num, birth_iso, field_name):
    """Warn when the person is under 18 at the end of the reporting year."""
    end = result.period_end or date(date.today().year, 12, 31)
    try:
        born = date.fromisoformat(birth_iso)
    except (TypeError, ValueError):
        return
    age = end.year - born.year - ((end.month, end.day) < (born.month, born.day))
    if born > end:
        reason = f"born after the end of the reporting year ({end.isoformat()})"
    elif age < ADULT_AGE:
        reason = f"under {ADULT_AGE} on {end.isoformat()} (age {age})"
    else:
        return
    result.warnings.append(ParseWarning(sheet, row_num, _col_letter(col_num),
                                        field_name, birth_iso, reason))


def _closed_balance(result, sheet, row_num, col_num, is_closed, balance):
    """A closed account is reported with a zero balance: set it, and warn."""
    if is_closed and balance is not None and balance != 0:
        result.warnings.append(ParseWarning(
            sheet, row_num, _col_letter(col_num), "Account Balance", str(balance),
            f"closed account - balance {balance} set to 0.00",
        ))
        return Decimal("0.00")
    return balance


# ---------------------------------------------------------------------------
# Template v3 account fields (shared)
# ---------------------------------------------------------------------------
_MISSING = object()


def _extract_v3_account(e, L, row, row_num, result, sheet):
    """The v3 account and holder columns. Returns a dict, or _MISSING when a
    required one failed (its error is already logged)."""
    fin = _ex(e, L, row, "fin_type", "Financial Account Type", normalize_mapped,
              mapping=ref.FIN_ACCOUNT_TYPES, label="Financial Account Type")
    dd = _ex(e, L, row, "dd", "Due Diligence", normalize_mapped,
             mapping=ref.DD_PROCEDURES, label="Due Diligence")
    joint = _ex(e, L, row, "joint", "Joint Account", normalize_mapped,
                mapping=ref.JOINT, label="Joint Account", required=False)
    joint_n = _ex(e, L, row, "joint_n", "Number of Holders", normalize_count, required=False)
    self_cert = _ex(e, L, row, "self_cert", "Self-Certification Obtained", normalize_mapped,
                    mapping=ref.SELF_CERT, label="Self-Certification Obtained")
    eq = []
    for key, label in (("eq1", "Equity Interest Role 1"), ("eq2", "Equity Interest Role 2")):
        code = _ex(e, L, row, key, label, normalize_mapped,
                   mapping=ref.EQUITY_ROLES, label="Equity Interest Role", required=False)
        if code:
            eq.append((key, label, code))

    ok = True
    is_joint = bool(joint)
    if is_joint and joint_n is None and _is_blank(L.get(row, "joint_n")):
        result.errors.append(Error(sheet, row_num, _col_letter(L.col("joint_n")),
                                   "Number of Holders", "",
                                   "required when Joint Account is Yes"))
        ok = False
    if not is_joint and not _is_blank(L.get(row, "joint_n")):
        result.errors.append(Error(sheet, row_num, _col_letter(L.col("joint_n")),
                                   "Number of Holders", _disp(L.get(row, "joint_n")),
                                   "only filled in when Joint Account is Yes"))
        ok = False
    if len(eq) == 2 and eq[0][2] == eq[1][2]:
        result.errors.append(Error(sheet, row_num, _col_letter(L.col("eq2")),
                                   "Equity Interest Role 2", _disp(L.get(row, "eq2")),
                                   "same as Equity Interest Role 1"))
        ok = False
    if eq and fin is not None and fin != "CRS1104":
        key, label, _c = eq[0]
        result.errors.append(Error(sheet, row_num, _col_letter(L.col(key)), label,
                                   _disp(L.get(row, key)),
                                   "OECD rule 60019: Equity Interest Roles are only for a "
                                   "Debt or Equity Interest account (Financial Account Type)"))
        ok = False
    if fin is None or dd is None or self_cert is None or not ok:
        return _MISSING
    return {
        "financial_account_type": fin, "dd_procedure": dd,
        "is_joint": is_joint, "joint_holders": joint_n if is_joint else None,
        "self_cert": self_cert,
        "equity_interest_types": [c for _k, _l, c in eq],
    }


# ---------------------------------------------------------------------------
# Individual sheet
# ---------------------------------------------------------------------------
def _parse_individual_sheet(ws, result, L):
    for ri, row_tuple in enumerate(
        ws.iter_rows(min_row=4, max_col=L.ncols, values_only=True), start=4
    ):
        row = list(row_tuple) + [None] * (L.ncols - len(row_tuple))
        if _row_is_empty(row, start_col=2):
            continue
        # Skip the 'sample →' annotation row
        marker = row[0]
        if isinstance(marker, str) and marker.strip().lower().startswith("sample"):
            continue

        # Capture identifying info (Account #, First + Last) for the group label
        result.row_context[("Individual", ri)] = _row_label(
            L.get(row, "acct_num"), L.get(row, "first"), L.get(row, "last"))

        account = _parse_individual_row(row, ri, result, L)
        if account is not None:
            result.accounts.append(account)


def _parse_individual_row(row, row_num, result, L):
    e = _make_extractor(result, "Individual", row_num)
    x = lambda key, name, norm, **kw: _ex(e, L, row, key, name, norm, **kw)  # noqa: E731
    v3 = L.version == "3"

    acct_num    = x("acct_num",      "Account Number",   normalize_string, max_length=200)
    acct_type   = x("acct_num_type", "Account Number Type" if v3 else "Account Type",
                    normalize_choice, valid_set=(ref.ACCOUNT_TYPES_V3 if v3 else ref.ACCOUNT_TYPES),
                    label="Account Number Type" if v3 else "Account Type")
    is_closed   = x("closed",        "Closed",           normalize_boolean)
    is_dormant  = x("dormant",       "Dormant",          normalize_boolean)
    is_undoc    = x("undoc",         "Undocumented",     normalize_boolean)
    extra = _extract_v3_account(e, L, row, row_num, result, "Individual") if v3 else {}
    first_name  = x("first",         "First Name",       normalize_string, restrict_charset=True)
    last_name   = x("last",          "Last Name",        normalize_string, restrict_charset=True)
    tax_res     = x("tax_res",       "Tax Residence",    normalize_country)
    tin         = x("tin",           "TIN",              normalize_string)
    tin_issuer  = x("tin_issuer",    "TIN Issued By",    normalize_country, required=False)
    birth       = x("birth",         "Birth Date",       normalize_date)
    addr_cc     = x("addr_cc",       "Address Country",  normalize_country)
    addr_free   = x("addr_free",     "Free Address",     normalize_string, max_length=4000, restrict_charset=True)
    balance     = x("balance",       "Account Balance",  normalize_amount)
    bal_curr    = x("bal_curr",      "Balance Currency", normalize_currency)

    payments = _extract_payments(e, row, L)

    # Bail if any required field failed (errors already logged by extractor)
    required = [acct_num, acct_type, is_closed, is_dormant, is_undoc,
                first_name, last_name, tax_res, tin, birth,
                addr_cc, addr_free, balance, bal_curr]
    if any(v is None for v in required) or extra is _MISSING:
        return None

    _check_age(result, "Individual", row_num, L.col("birth"), birth, "Birth Date")
    balance = _closed_balance(result, "Individual", row_num, L.col("balance"), is_closed, balance)

    return ParsedAccount(
        sheet="Individual", row_number=row_num,
        account_number=acct_num, account_number_type=acct_type,
        is_closed=is_closed, is_dormant=is_dormant, is_undocumented=is_undoc,
        holder_first_name=first_name, holder_last_name=last_name,
        holder_birth_date=birth,
        tax_residence=tax_res, tin=tin, tin_issued_by=tin_issuer or "",
        address_country=addr_cc, address_free=addr_free,
        balance=balance, balance_currency=bal_curr,
        payments=payments,
        **extra,
    )


# ---------------------------------------------------------------------------
# Organisation sheet
# ---------------------------------------------------------------------------
def _parse_organisation_sheet(ws, result, L):
    # In-progress ParsedAccount; becomes None when the last primary row's
    # required-field parse failed. Field-level errors are still logged by the
    # extractor, but no ParsedAccount makes it into result.accounts for that row.
    current = None

    # Independent observation tracker. Captures (row, acct_num, holder_type,
    # cp_count) for every primary Organisation row processed, regardless of
    # whether the row produces a ParsedAccount. The post-pass CRS101/CRS102
    # holder-type rules iterate this list instead of result.accounts, so they
    # fire even when the same row has other field-level errors.
    #
    # cp_count reflects INTENT (cells populated in the CP columns), not
    # successful CP parse. A CRS102 row with a broken CP should still surface
    # the holder-type mistake — otherwise the user fixes the CP fields only to
    # discover the deeper "wrong holder type" issue on the next round-trip.
    #
    # Each observation: {"row": int, "acct_num": str,
    #                    "holder_type": str|None, "cp_count": int}.
    org_observations = []
    current_obs = None
    hcol = _col_letter(L.col("holder_type"))

    for ri, row_tuple in enumerate(
        ws.iter_rows(min_row=4, max_col=L.ncols, values_only=True), start=4
    ):
        row = list(row_tuple) + [None] * (L.ncols - len(row_tuple))
        if _row_is_empty(row, start_col=2, end_col=L.ncols):
            continue

        # Capture identifying info for the group label BEFORE any branching,
        # so every non-empty row gets the most informative label we can build
        # regardless of which code path it takes:
        #   - primary row → prefer Org Name
        #   - continuation row → prefer CP First+Last
        #   - orphan / partial → fall back to Account Number alone
        acct_raw = L.get(row, "acct_num")
        if not _is_blank(L.get(row, "name")):
            result.row_context[("Organisation", ri)] = _row_label(acct_raw, L.get(row, "name"))
        elif not _is_blank(L.get(row, "cp_first")) or not _is_blank(L.get(row, "cp_last")):
            result.row_context[("Organisation", ri)] = _row_label(
                acct_raw, L.get(row, "cp_first"), L.get(row, "cp_last"))
        else:
            result.row_context[("Organisation", ri)] = _row_label(acct_raw)

        if _is_blank(acct_raw):
            # CP data without an Account Number = orphan row
            if _has_cp_data(row, L):
                result.errors.append(Error(
                    "Organisation", ri, "B", "Account Number", "",
                    "row has Controlling Person data but no Account Number",
                ))
            continue

        acct_num_str = str(acct_raw).strip()

        # Continuation detection runs off current_obs (not current), so a
        # continuation row is still recognized as such even when its primary
        # row's parse failed. Without this, a continuation following a failed
        # primary would be treated as its own primary — cascading account-level
        # "required field missing" errors AND losing the CP from the count.
        is_continuation = (
            current_obs is not None
            and acct_num_str == current_obs["acct_num"]
            and _account_section_empty(row, L)
        )

        if is_continuation:
            if _has_cp_data(row, L):
                current_obs["cp_count"] += 1
                cp = _parse_cp_row(row, ri, result, L)
                # Attach only if both the CP parsed AND the primary survived.
                # If either failed, the cp_count bump above is still enough
                # for the CRS101/102 holder-type rule to fire correctly.
                if cp is not None and current is not None:
                    current.controlling_persons.append(cp)
            continue

        # New primary row: flush previous account + observation, start fresh.
        if current is not None:
            result.accounts.append(current)
        if current_obs is not None:
            org_observations.append(current_obs)

        # Build the observation BEFORE the primary parse attempt so it's
        # captured even when the parse fails. holder_type is taken raw (just
        # uppercased/stripped) — the normalize_choice call inside the primary
        # parser logs its own error if the value is invalid; the post-pass
        # rule check ignores anything outside the three known codes so we
        # don't pile a misleading "needs CPs" message on top of that.
        holder_type_raw = L.get(row, "holder_type")
        if _is_blank(holder_type_raw):
            holder_type_obs = None
        else:
            holder_type_obs = str(holder_type_raw).strip().upper()
        current_obs = {
            "row": ri,
            "acct_num": acct_num_str,
            "holder_type": holder_type_obs,
            # Primary row may carry the first CP inline.
            # Count intent (cells populated), not successful parse.
            "cp_count": 1 if _has_cp_data(row, L) else 0,
        }

        current = _parse_organisation_primary_row(row, ri, result, L)
        if current is not None and _has_cp_data(row, L):
            cp = _parse_cp_row(row, ri, result, L)
            if cp is not None:
                current.controlling_persons.append(cp)

    # End-of-loop flush for both trackers.
    if current is not None:
        result.accounts.append(current)
    if current_obs is not None:
        org_observations.append(current_obs)

    # Account Holder Type — Controlling Person rules per OECD CRS spec:
    #   CRS101 — Passive NFE with Reportable CPs:  MUST have >= 1 CP.
    #   CRS102 — Reportable Entity (not a Passive NFE):  must NOT have CPs.
    #            If you have reportable CPs as well, use CRS103 instead.
    #   CRS103 — Passive NFE that is itself Reportable:  CPs optional.
    for obs in org_observations:
        if obs["holder_type"] not in ("CRS101", "CRS102", "CRS103"):
            # Blank holder_type   → already errored by the required-field check.
            # Invalid (e.g. 'CRS199') → already errored by normalize_choice.
            # Either way, don't cascade a misleading holder-type CP rule on
            # top of the underlying holder-type error.
            continue
        n_cps = obs["cp_count"]
        if obs["holder_type"] == "CRS101" and n_cps == 0:
            result.errors.append(Error(
                "Organisation", obs["row"], hcol, "Account Holder Type", "CRS101",
                "CRS101 (Passive NFE with Reportable Controlling Persons) "
                "requires at least one Controlling Person",
            ))
        elif obs["holder_type"] == "CRS102" and n_cps > 0:
            result.errors.append(Error(
                "Organisation", obs["row"], hcol, "Account Holder Type", "CRS102",
                f"CRS102 (Reportable Entity, not a Passive NFE) should not have "
                f"Controlling Persons (found {n_cps}). If this entity is also a "
                f"Passive NFE with reportable Controlling Persons, use CRS103 instead.",
            ))
        # CRS103: CPs allowed, optional — no constraint either way.


def _parse_organisation_primary_row(row, row_num, result, L):
    e = _make_extractor(result, "Organisation", row_num)
    x = lambda key, name, norm, **kw: _ex(e, L, row, key, name, norm, **kw)  # noqa: E731
    v3 = L.version == "3"

    acct_num    = x("acct_num",      "Account Number",      normalize_string, max_length=200)
    acct_type   = x("acct_num_type", "Account Number Type" if v3 else "Account Type",
                    normalize_choice, valid_set=(ref.ACCOUNT_TYPES_V3 if v3 else ref.ACCOUNT_TYPES),
                    label="Account Number Type" if v3 else "Account Type")
    is_closed   = x("closed",        "Closed",              normalize_boolean)
    is_dormant  = x("dormant",       "Dormant",             normalize_boolean)
    is_undoc    = x("undoc",         "Undocumented",        normalize_boolean)
    extra = _extract_v3_account(e, L, row, row_num, result, "Organisation") if v3 else {}
    name        = x("name",          "Name",                normalize_string, restrict_charset=True)
    holder_type = x("holder_type",   "Account Holder Type", normalize_choice,
                    valid_set=ref.ACCT_HOLDER_TYPES, label="Account Holder Type")
    tax_res     = x("tax_res",       "Tax Residence",       normalize_country)
    in_value    = x("in",            "IN",                  normalize_string)
    in_issuer   = x("in_issuer",     "IN Issued By",        normalize_country, required=False)
    in_type     = x("in_type",       "IN Type",             normalize_choice,
                    valid_set=ref.IN_TYPES, label="IN Type", required=False)
    addr_cc     = x("addr_cc",       "Address Country",     normalize_country)
    addr_free   = x("addr_free",     "Free Address",        normalize_string, max_length=4000, restrict_charset=True)
    balance     = x("balance",       "Account Balance",     normalize_amount)
    bal_curr    = x("bal_curr",      "Balance Currency",    normalize_currency)

    payments = _extract_payments(e, row, L)

    required = [acct_num, acct_type, is_closed, is_dormant, is_undoc,
                name, holder_type, tax_res, in_value,
                addr_cc, addr_free, balance, bal_curr]
    if any(v is None for v in required) or extra is _MISSING:
        return None

    balance = _closed_balance(result, "Organisation", row_num, L.col("balance"), is_closed, balance)

    return ParsedAccount(
        sheet="Organisation", row_number=row_num,
        account_number=acct_num, account_number_type=acct_type,
        is_closed=is_closed, is_dormant=is_dormant, is_undocumented=is_undoc,
        holder_name=name, holder_type=holder_type,
        tax_residence=tax_res, tin=in_value, tin_issued_by=in_issuer or "",
        in_type=in_type,
        address_country=addr_cc, address_free=addr_free,
        balance=balance, balance_currency=bal_curr,
        payments=payments,
        **extra,
    )


def _parse_cp_row(row, row_num, result, L):
    e = _make_extractor(result, "Organisation", row_num)
    x = lambda key, name, norm, **kw: _ex(e, L, row, key, name, norm, **kw)  # noqa: E731
    v3 = L.version == "3"

    first_name  = x("cp_first",      "CP First Name",       normalize_string, restrict_charset=True)
    last_name   = x("cp_last",       "CP Last Name",        normalize_string, restrict_charset=True)
    ok = True
    if v3:
        types = []
        for key, label, req in (("cp_type1", "Ctrl. Person Type", True),
                                ("cp_type2", "Ctrl. Person Type 2", False),
                                ("cp_type3", "Ctrl. Person Type 3", False)):
            code = x(key, label, normalize_mapped, mapping=ref.CTRL_PERSON_TYPES_V3,
                     label="Ctrl. Person Type", required=req)
            if code:
                if code in [c for _k, c in types]:
                    result.errors.append(Error("Organisation", row_num, _col_letter(L.col(key)),
                                               label, _disp(L.get(row, key)),
                                               "the same type is given twice"))
                    ok = False
                types.append((key, code))
            elif req:
                ok = False
        if len(types) > 1 and any(c == "CRS800" for _k, c in types):
            key = [k for k, c in types if c == "CRS800"][0]
            result.errors.append(Error("Organisation", row_num, _col_letter(L.col(key)),
                                       "Ctrl. Person Type", "Not known",
                                       "Not known can't be combined with other types"))
            ok = False
        cp_types = [c for _k, c in types]
        cp_type = next((c for c in cp_types if c != "CRS800"), "")
        self_cert = x("cp_self_cert", "CP Self-Certification Obtained", normalize_mapped,
                      mapping=ref.CP_SELF_CERT, label="CP Self-Certification Obtained")
        if self_cert is None:
            ok = False
    else:
        cp_type = x("cp_type1", "Ctrl. Person Type", normalize_choice,
                    valid_set=ref.CTRL_PERSON_TYPES, label="Ctrl. Person Type")
        cp_types = [cp_type] if cp_type else []
        self_cert = None
        if cp_type is None:
            ok = False
    tax_res     = x("cp_tax_res",    "CP Tax Residence",    normalize_country)
    tin         = x("cp_tin",        "CP TIN",              normalize_string)
    tin_issuer  = x("cp_tin_issuer", "CP TIN Issued By",    normalize_country, required=False)
    birth       = x("cp_birth",      "CP Birth Date",       normalize_date)
    addr_cc     = x("cp_addr_cc",    "CP Address Country",  normalize_country)
    addr_free   = x("cp_addr_free",  "CP Free Address",     normalize_string, max_length=4000, restrict_charset=True)

    required = [first_name, last_name, tax_res, tin, birth, addr_cc, addr_free]
    if any(v is None for v in required) or not ok:
        return None

    _check_age(result, "Organisation", row_num, L.col("cp_birth"), birth, "CP Birth Date")

    return ParsedControllingPerson(
        row_number=row_num,
        first_name=first_name, last_name=last_name, cp_type=cp_type,
        tax_residence=tax_res, tin=tin, tin_issued_by=tin_issuer or "",
        birth_date=birth,
        address_country=addr_cc, address_free=addr_free,
        cp_types=cp_types, self_cert=self_cert,
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
OLD_TEMPLATE_MESSAGE = (
    "this workbook is the old template (v2). This country reports on CRS XML "
    "Schema v3.0, which needs the new columns: download the Blank Workbook "
    "(CRS → Workbooks), copy your data across and upload it again"
)


def parse(file_obj, schema_version=None, reporting_year=None):
    """Parse the uploaded Excel and return a ParseResult.

    `file_obj` can be a path, a file-like object, or a Django FieldFile
    (anything openpyxl.load_workbook accepts). `schema_version` is the
    country's oecd_version; for "3.0" an old (v2) workbook is refused.
    `reporting_year` sets the date ages are measured at (31 December of
    that year; default: this year)."""
    result = ParseResult()
    if reporting_year:
        result.period_end = date(int(reporting_year), 12, 31)

    try:
        wb = load_workbook(file_obj, read_only=True, data_only=True)
    except Exception as ex:
        result.errors.append(Error(
            "(workbook)", 0, "-", "(file)", "",
            f"could not open Excel file: {ex.__class__.__name__}: {ex}",
        ))
        return result

    sheet_names = wb.sheetnames

    if "Individual" not in sheet_names and "Organisation" not in sheet_names:
        result.errors.append(Error(
            "(workbook)", 0, "-", "(sheets)", str(sheet_names),
            "workbook must contain at least one of 'Individual' or 'Organisation' sheets",
        ))
        return result

    versions = {}
    for name in ("Individual", "Organisation"):
        if name in sheet_names:
            versions[name] = _detect_version(wb[name])
    if len(set(versions.values())) > 1:
        result.errors.append(Error(
            "(workbook)", 0, "-", "(template)", str(versions),
            "the Individual and Organisation sheets come from different template "
            "versions - use one workbook (download the Blank Workbook)",
        ))
        return result
    version = next(iter(versions.values()))
    result.template_version = version

    if str(schema_version or "").startswith("3") and version == "2":
        result.errors.append(Error(
            "(workbook)", 0, "-", "(template)", "v2", OLD_TEMPLATE_MESSAGE,
        ))

    if "Individual" in sheet_names:
        ws = wb["Individual"]
        L = Layout("Individual", version)
        _validate_headers(ws, "Individual", L.headers, result)
        _parse_individual_sheet(ws, result, L)

    if "Organisation" in sheet_names:
        ws = wb["Organisation"]
        L = Layout("Organisation", version)
        _validate_headers(ws, "Organisation", L.headers, result)
        _parse_organisation_sheet(ws, result, L)

    if version == "3":
        oecd_cross_checks(result)

    return result


# ---------------------------------------------------------------------------
# RA44, 4 Dec 2026 - the OECD cross-checks (CRS User Guide v3.0 / Status
# Message record errors 60017-60023). An authority rejects the WHOLE file on
# any of them, so they are upload errors here. 60019 is checked with the
# Equity Interest Roles above.
# ---------------------------------------------------------------------------
_FIN_WORDS = {v: k for k, v in ref.FIN_ACCOUNT_TYPES.items()}
_PAY_COLS = {
    "Dividend":      ("pay_div", "Dividend"),
    "Interest":      ("pay_int", "Interest"),
    "GrossProceeds": ("pay_gp",  "Gross Proceeds"),
    "Other":         ("pay_oth", "Other Payment"),
}
# AccountType -> the payment types it may carry (60021, 60022, 60023).
PAYMENTS_ALLOWED = {
    "CRS1101": ("60021", ("Interest",), "Interest"),
    "CRS1104": ("60022", ("GrossProceeds", "Other"), "Gross Proceeds or Other Payment"),
    "CRS1103": ("60023", ("GrossProceeds", "Other"), "Gross Proceeds or Other Payment"),
}


def oecd_cross_checks(result):
    """Add an error for each account that breaks 60017, 60018, 60020-60023."""
    for a in result.accounts:
        fin = a.financial_account_type
        if not fin:
            continue
        L = Layout(a.sheet, "3")
        word = _FIN_WORDS.get(fin, fin)

        def err(key, field_name, value, reason):
            result.errors.append(Error(a.sheet, a.row_number, _col_letter(L.col(key)),
                                       field_name, value, reason))

        ntype = a.account_number_type
        if ntype == "E-money Product" and fin != "CRS1101":
            err("fin_type", "Financial Account Type", word,
                "OECD rule 60017: an E-money Product account must be Depository")
        if ntype == "IBAN" and fin != "CRS1101":
            err("fin_type", "Financial Account Type", word,
                "OECD rule 60018: an IBAN account must be Depository")
        if fin == "CRS1103" and ntype and ntype != "Other":
            err("acct_num_type", "Account Number Type", ntype,
                "OECD rule 60020: an Insurance or Annuity account must use "
                "Account Number Type Other")
        if fin in PAYMENTS_ALLOWED:
            rule, allowed, words = PAYMENTS_ALLOWED[fin]
            for p in a.payments:
                if p.type not in allowed:
                    key, label = _PAY_COLS[p.type]
                    err(key, f"{label} Amount", _disp(p.amount),
                        f"OECD rule {rule}: a {word} account can only report {words}")
