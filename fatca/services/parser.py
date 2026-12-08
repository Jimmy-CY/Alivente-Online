"""fatca.services.parser - RA53, 8 Dec 2026. Read and check a FATCA workbook.

The CRS parser (crs/services/parser.py) pointed at FATCA's columns
(fatca/services/workbook.py): the same result shape (accounts, errors,
corrections, warnings, row_context), the same cell clean-up (crs
normalize.py) and the same "one row per account, further owners on the
rows under it" pattern - so the submission page, its Excel Validation
summary and the on-screen fixes work as they do for CRS.

FATCA's own checks:
    - US TIN: 9 digits (dashes and spaces are tidied away), or one of the
      placeholder codes the country accepts (FatcaCountryConfiguration.
      placeholder_tins - for Cyprus the IRS Notice 2023-11 codes).
    - A placeholder code needs a date of birth (IRS Notice 2023-11/2024-78).
    - Account Holder Type FATCA101-105 (FATCA106 is for the US Government).
    - FATCA101 and FATCA102 need at least one substantial owner; the other
      types have none.
    - FATCA104 (a Specified U.S. Person) needs its US TIN (EIN).
    - Warning: a holder with no sign of being a US person (Tax Residence,
      Nationality and TIN Issued By all not US).
    - Warning: under 18 at the end of the reporting year (as CRS).
A closed account keeps the balance entered (FATCA reports the balance just
before closing) - unlike CRS, it is not set to 0.
"""
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional

from openpyxl import load_workbook

from crs.services.normalize import (
    normalize_amount, normalize_boolean, normalize_choice, normalize_count,
    normalize_country, normalize_currency, normalize_date, normalize_string,
)
from crs.services.parser import (
    Error, ParseResult, ParseWarning, ParsedPayment,
    _check_age, _col_letter, _disp, _is_blank, _make_extractor, _row_label,
)
from fatca.services import workbook as W

HOLDER_TYPES = {c for c, _d in W.HOLDER_TYPES}
OWNER_TYPES = {"FATCA101", "FATCA102"}          # these need substantial owners
FATCA_PAYMENT = {"Dividend": "FATCA501", "Interest": "FATCA502",
                 "GrossProceeds": "FATCA503", "Other": "FATCA504"}
_DIGITS = re.compile(r"^[0-9]{9}$")


class Layout:
    """Column positions of one sheet, from workbook.COLUMNS (A is notes)."""

    def __init__(self, sheet):
        self.sheet = sheet
        keys = [None] + [k for k, _h, _b, _w in W.COLUMNS[sheet]]
        self.headers = [None] + [h for _k, h, _b, _w in W.COLUMNS[sheet]]
        self.ncols = len(keys)
        self.idx = {k: i for i, k in enumerate(keys) if k}
        self.account_section = [i for i, k in enumerate(keys)
                                if k and k != "acct_num" and not k.startswith("so_")]
        self.owner_section = [i for i, k in enumerate(keys) if k and k.startswith("so_")]

    def col(self, key):
        return self.idx[key] + 1

    def get(self, row, key):
        i = self.idx.get(key)
        return row[i] if i is not None and i < len(row) else None


@dataclass
class ParsedOwner:
    row_number: int
    first_name: str
    last_name: str
    tax_residence: str
    nationality: str
    tin: str
    tin_issued_by: str
    birth_date: str
    address_country: str
    address_free: str
    is_placeholder: bool = False


@dataclass
class ParsedAccount:
    sheet: str
    row_number: int
    account_number: str
    account_number_type: str = ""
    is_closed: bool = False
    is_joint: bool = False
    joint_holders: Optional[int] = None
    holder_first_name: Optional[str] = None
    holder_last_name: Optional[str] = None
    holder_birth_date: Optional[str] = None
    nationality: str = ""
    holder_name: Optional[str] = None
    holder_type: Optional[str] = None
    tax_residence: str = ""
    tin: str = ""
    tin_issued_by: str = ""
    is_placeholder: bool = False
    address_country: str = ""
    address_free: str = ""
    balance: Optional[Decimal] = None
    balance_currency: str = ""
    payments: list = field(default_factory=list)
    # Named as CRS's so the shared page code groups an owner's rows under
    # its account.
    controlling_persons: list = field(default_factory=list)

    @property
    def substantial_owners(self):
        return self.controlling_persons


def normalize_us_tin(raw):
    """(value, error, correction): 9 digits, dashes and spaces tidied away.
    Returns the digits. Placeholder codes are 9 digits too - _tin() decides
    whether the country accepts them."""
    if _is_blank(raw):
        return None, None, None
    # RA56 - a number cell is read as it is: no zeros are added in front.
    # 12345678 is 8 digits and fails. If a real TIN starts with 0, Excel
    # drops that 0 from a number cell - the message says so.
    numeric = isinstance(raw, (int, float)) and not isinstance(raw, bool)
    s = str(int(raw)) if numeric else str(raw).strip()
    digits = re.sub(r"[\s\-]", "", s)
    if _DIGITS.match(digits):
        return digits, None, ("dashes and spaces removed" if digits != s else None)
    if re.fullmatch(r"[0-9\s\-]+", s):
        hint = (" (if it starts with 0, Excel dropped the 0 - format the cell as Text and "
                "type it again)" if numeric and len(digits) < 9 else "")
        return None, f"a US TIN has 9 digits - this has {len(digits)}{hint}", None
    return None, "a US TIN is 9 digits (SSN, ITIN or EIN), or a placeholder code", None


def _tin(e, L, row, key, field_name, placeholders, result, sheet, row_num, required=True):
    """Extract a US TIN; returns (tin, is_placeholder) or (None, False)."""
    tin = e(L.col(key), field_name, L.get(row, key), normalize_us_tin, required=required)
    if not tin:
        return None, False
    if tin in placeholders:
        return tin, True
    if tin in _KNOWN_CODES:
        result.errors.append(Error(sheet, row_num, _col_letter(L.col(key)), field_name, tin,
                                   "this placeholder code is not one the country accepts "
                                   "(FATCA Country Configuration - Placeholder TIN codes)"))
        return None, False
    return tin, False


# The IRS placeholder codes (Notice 2023-11); a country accepts the ones
# listed on its FATCA configuration.
_KNOWN_CODES = {"000222111", "222222222", "333333333", "444444444", "555555555",
                "666666666", "777777777", "999999999", "000000000", "111111111",
                "888888888"}


def _extract_payments(e, row, L):
    payments = []
    for ptype, amt_key, curr_key in (("Dividend", "pay_div", "pay_div_c"),
                                     ("Interest", "pay_int", "pay_int_c"),
                                     ("GrossProceeds", "pay_gp", "pay_gp_c"),
                                     ("Other", "pay_oth", "pay_oth_c")):
        raw_amt, raw_curr = L.get(row, amt_key), L.get(row, curr_key)
        if _is_blank(raw_amt) and _is_blank(raw_curr):
            continue
        amt = e(L.col(amt_key), f"{ptype} Amount", raw_amt, normalize_amount, required=True)
        curr = e(L.col(curr_key), f"{ptype} Currency", raw_curr, normalize_currency, required=True)
        if amt is not None and curr is not None:
            payments.append(ParsedPayment(type=ptype, amount=amt, currency=curr))
    return payments


def _joint(e, L, row, row_num, result, sheet):
    """Joint Account (Yes/No) and Number of Holders. Returns (is_joint, n, ok)."""
    raw = L.get(row, "joint")
    is_joint, ok = False, True
    if not _is_blank(raw):
        v = str(raw).strip().lower()
        if v in ("yes", "y", "true", "1"):
            is_joint = True
        elif v not in ("no", "n", "false", "0"):
            result.errors.append(Error(sheet, row_num, _col_letter(L.col("joint")),
                                       "Joint Account", _disp(raw), "Yes or No"))
            ok = False
    n = e(L.col("joint_n"), "Number of Holders", L.get(row, "joint_n"), normalize_count, required=False)
    if not is_joint and not _is_blank(L.get(row, "joint_n")):
        result.errors.append(Error(sheet, row_num, _col_letter(L.col("joint_n")), "Number of Holders",
                                   _disp(L.get(row, "joint_n")), "only filled in when Joint Account is Yes"))
        ok = False
    return is_joint, (n if is_joint else None), ok


def _not_us_warning(result, sheet, row_num, L, key, who, tax_res, nationality, issuer, tin_is_code):
    if tin_is_code:
        return
    if "US" in (tax_res, nationality, issuer):
        return
    result.warnings.append(ParseWarning(
        sheet, row_num, _col_letter(L.col(key)), "US person?", who,
        "nothing shows a US person (Tax Residence, Nationality and Issued By are not US) - "
        "check they belong in a FATCA report"))


def _needs_birth(result, sheet, row_num, L, key, birth, field_name):
    if not birth:
        result.errors.append(Error(sheet, row_num, _col_letter(L.col(key)), field_name, "",
                                   "required when a placeholder code is given instead of a "
                                   "US TIN (IRS Notice 2023-11)"))
        return False
    return True


# --------------------------------------------------------------- Individual
def _parse_individual_row(row, row_num, result, L, placeholders):
    sheet = "Individual"
    e = _make_extractor(result, sheet, row_num)
    x = lambda key, name, norm, **kw: e(L.col(key), name, L.get(row, key), norm, **kw)  # noqa: E731

    acct_num = x("acct_num", "Account Number", normalize_string, max_length=200)
    acct_type = x("acct_num_type", "Account Number Type", normalize_choice,
                  valid_set=set(W.ACCOUNT_NUMBER_TYPES), label="Account Number Type", required=False)
    closed = x("closed", "Closed", normalize_boolean, required=False)
    is_joint, joint_n, ok = _joint(e, L, row, row_num, result, sheet)
    first = x("first", "First Name", normalize_string, restrict_charset=True)
    last = x("last", "Last Name", normalize_string, restrict_charset=True)
    tax_res = x("tax_res", "Tax Residence", normalize_country, required=False)
    nat = x("nationality", "Nationality", normalize_country, required=False)
    tin, is_code = _tin(e, L, row, "tin", "US TIN", placeholders, result, sheet, row_num)
    issuer = x("tin_issuer", "TIN Issued By", normalize_country, required=False)
    birth = x("birth", "Birth Date", normalize_date, required=False)
    addr_cc = x("addr_cc", "Address Country", normalize_country)
    addr_free = x("addr_free", "Free Address", normalize_string, max_length=4000, restrict_charset=True)
    balance = x("balance", "Account Balance", normalize_amount)
    bal_curr = x("bal_curr", "Balance Currency", normalize_currency)
    payments = _extract_payments(e, row, L)

    if is_code and not _needs_birth(result, sheet, row_num, L, "birth", birth, "Birth Date"):
        ok = False
    if any(v is None for v in (acct_num, first, last, tin, addr_cc, addr_free, balance, bal_curr)) or not ok:
        return None
    if birth:
        _check_age(result, sheet, row_num, L.col("birth"), birth, "Birth Date")
    _not_us_warning(result, sheet, row_num, L, "tin", f"{first} {last}", tax_res, nat, issuer, is_code)
    return ParsedAccount(
        sheet=sheet, row_number=row_num, account_number=acct_num, account_number_type=acct_type or "",
        is_closed=bool(closed), is_joint=is_joint, joint_holders=joint_n,
        holder_first_name=first, holder_last_name=last, holder_birth_date=birth,
        nationality=nat or "", tax_residence=tax_res or "", tin=tin, tin_issued_by=issuer or "",
        is_placeholder=is_code, address_country=addr_cc, address_free=addr_free,
        balance=balance, balance_currency=bal_curr, payments=payments)


# ------------------------------------------------------------- Organisation
def _parse_org_primary(row, row_num, result, L, placeholders):
    sheet = "Organisation"
    e = _make_extractor(result, sheet, row_num)
    x = lambda key, name, norm, **kw: e(L.col(key), name, L.get(row, key), norm, **kw)  # noqa: E731

    acct_num = x("acct_num", "Account Number", normalize_string, max_length=200)
    acct_type = x("acct_num_type", "Account Number Type", normalize_choice,
                  valid_set=set(W.ACCOUNT_NUMBER_TYPES), label="Account Number Type", required=False)
    closed = x("closed", "Closed", normalize_boolean, required=False)
    is_joint, joint_n, ok = _joint(e, L, row, row_num, result, sheet)
    name = x("name", "Name", normalize_string, restrict_charset=True)
    raw_type = L.get(row, "holder_type")
    holder_type = None
    if not _is_blank(raw_type) and str(raw_type).strip().upper() == "FATCA106":
        result.errors.append(Error(sheet, row_num, _col_letter(L.col("holder_type")),
                                   "Account Holder Type", "FATCA106",
                                   "FATCA106 is for U.S. Government use only - use FATCA101 to FATCA105"))
        ok = False
    else:
        holder_type = x("holder_type", "Account Holder Type", normalize_choice,
                        valid_set=HOLDER_TYPES, label="Account Holder Type")
    tax_res = x("tax_res", "Tax Residence", normalize_country, required=False)
    issuer = x("in_issuer", "TIN Issued By", normalize_country, required=False)
    tin, is_code = "", False
    if holder_type == "FATCA104" or (issuer == "US" and not _is_blank(L.get(row, "in"))):
        tin, is_code = _tin(e, L, row, "in", "TIN", placeholders, result, sheet, row_num,
                            required=(holder_type == "FATCA104"))
        if holder_type == "FATCA104" and tin is None:
            ok = False
        tin = tin or ""
    else:
        tin = x("in", "TIN", normalize_string, required=False) or ""
    addr_cc = x("addr_cc", "Address Country", normalize_country)
    addr_free = x("addr_free", "Free Address", normalize_string, max_length=4000, restrict_charset=True)
    balance = x("balance", "Account Balance", normalize_amount)
    bal_curr = x("bal_curr", "Balance Currency", normalize_currency)
    payments = _extract_payments(e, row, L)

    if any(v is None for v in (acct_num, name, holder_type, addr_cc, addr_free, balance, bal_curr)) or not ok:
        return None
    return ParsedAccount(
        sheet=sheet, row_number=row_num, account_number=acct_num, account_number_type=acct_type or "",
        is_closed=bool(closed), is_joint=is_joint, joint_holders=joint_n,
        holder_name=name, holder_type=holder_type, tax_residence=tax_res or "",
        tin=tin, tin_issued_by=issuer or "", is_placeholder=is_code,
        address_country=addr_cc, address_free=addr_free,
        balance=balance, balance_currency=bal_curr, payments=payments)


def _parse_owner(row, row_num, result, L, placeholders):
    sheet = "Organisation"
    e = _make_extractor(result, sheet, row_num)
    x = lambda key, name, norm, **kw: e(L.col(key), name, L.get(row, key), norm, **kw)  # noqa: E731
    first = x("so_first", "Owner First Name", normalize_string, restrict_charset=True)
    last = x("so_last", "Owner Last Name", normalize_string, restrict_charset=True)
    tax_res = x("so_tax_res", "Owner Tax Residence", normalize_country, required=False)
    nat = x("so_nationality", "Owner Nationality", normalize_country, required=False)
    tin, is_code = _tin(e, L, row, "so_tin", "Owner US TIN", placeholders, result, sheet, row_num)
    issuer = x("so_tin_issuer", "Owner TIN Issued By", normalize_country, required=False)
    birth = x("so_birth", "Owner Birth Date", normalize_date, required=False)
    addr_cc = x("so_addr_cc", "Owner Address Country", normalize_country)
    addr_free = x("so_addr_free", "Owner Free Address", normalize_string, max_length=4000,
                  restrict_charset=True)
    ok = True
    if is_code and not _needs_birth(result, sheet, row_num, L, "so_birth", birth, "Owner Birth Date"):
        ok = False
    if any(v is None for v in (first, last, tin, addr_cc, addr_free)) or not ok:
        return None
    if birth:
        _check_age(result, sheet, row_num, L.col("so_birth"), birth, "Owner Birth Date")
    _not_us_warning(result, sheet, row_num, L, "so_tin", f"{first} {last}", tax_res, nat, issuer, is_code)
    return ParsedOwner(row_number=row_num, first_name=first, last_name=last, tax_residence=tax_res or "",
                       nationality=nat or "", tin=tin, tin_issued_by=issuer or "", birth_date=birth or "",
                       address_country=addr_cc, address_free=addr_free, is_placeholder=is_code)


def _has(row, idxs):
    return any(not _is_blank(row[i]) for i in idxs if i < len(row))


def _parse_organisation_sheet(ws, result, L, placeholders):
    current, obs, all_obs = None, None, []
    hcol = _col_letter(L.col("holder_type"))
    for ri, row_tuple in enumerate(ws.iter_rows(min_row=4, max_col=L.ncols, values_only=True), start=4):
        row = list(row_tuple) + [None] * (L.ncols - len(row_tuple))
        if not _has(row, range(1, L.ncols)):
            continue
        acct_raw = L.get(row, "acct_num")
        if not _is_blank(L.get(row, "name")):
            result.row_context[("Organisation", ri)] = _row_label(acct_raw, L.get(row, "name"))
        else:
            result.row_context[("Organisation", ri)] = _row_label(
                acct_raw, L.get(row, "so_first"), L.get(row, "so_last"))
        if _is_blank(acct_raw):
            if _has(row, L.owner_section):
                result.errors.append(Error("Organisation", ri, "B", "Account Number", "",
                                           "row has substantial owner data but no Account Number"))
            continue
        acct = str(acct_raw).strip()
        if obs is not None and acct == obs["acct"] and not _has(row, L.account_section):
            if _has(row, L.owner_section):
                obs["owners"] += 1
                so = _parse_owner(row, ri, result, L, placeholders)
                if so is not None and current is not None:
                    current.controlling_persons.append(so)
            continue
        if current is not None:
            result.accounts.append(current)
        if obs is not None:
            all_obs.append(obs)
        raw_type = L.get(row, "holder_type")
        obs = {"row": ri, "acct": acct, "owners": 1 if _has(row, L.owner_section) else 0,
               "type": None if _is_blank(raw_type) else str(raw_type).strip().upper()}
        current = _parse_org_primary(row, ri, result, L, placeholders)
        if current is not None and _has(row, L.owner_section):
            so = _parse_owner(row, ri, result, L, placeholders)
            if so is not None:
                current.controlling_persons.append(so)
    if current is not None:
        result.accounts.append(current)
    if obs is not None:
        all_obs.append(obs)
    for o in all_obs:
        if o["type"] not in HOLDER_TYPES:
            continue
        if o["type"] in OWNER_TYPES and o["owners"] == 0:
            result.errors.append(Error("Organisation", o["row"], hcol, "Account Holder Type", o["type"],
                                       f"{o['type']} needs at least one substantial owner "
                                       "(the Substantial Owner columns)"))
        elif o["type"] not in OWNER_TYPES and o["owners"]:
            result.errors.append(Error("Organisation", o["row"], hcol, "Account Holder Type", o["type"],
                                       f"{o['type']} has no substantial owners (found {o['owners']}) - "
                                       "only FATCA101 and FATCA102 report them"))


def _validate_headers(ws, sheet, L, result):
    rows = ws.iter_rows(min_row=3, max_row=3, max_col=L.ncols, values_only=True)
    got = next(iter(rows), ())
    for ci, want in enumerate(L.headers, 1):
        if want is None:
            continue
        v = got[ci - 1] if ci - 1 < len(got) else None
        s = v.strip() if isinstance(v, str) else ("" if v is None else str(v))
        if s != want:
            result.errors.append(Error(sheet, 3, _col_letter(ci), "(header)", s,
                                       f"expected header '{want}', got '{s}'"))


def parse(file_obj, reporting_year=None, placeholders=()):
    """Parse a FATCA workbook. `placeholders`: the codes the country accepts."""
    result = ParseResult()
    result.template_version = W.TEMPLATE_VERSION
    if reporting_year:
        result.period_end = date(int(reporting_year), 12, 31)
    placeholders = set(placeholders or ())
    try:
        wb = load_workbook(file_obj, read_only=True, data_only=True)
    except Exception as ex:                                            # noqa: BLE001
        result.errors.append(Error("(workbook)", 0, "-", "(file)", "",
                                   f"could not open Excel file: {ex.__class__.__name__}: {ex}"))
        return result
    names = wb.sheetnames
    if "Individual" not in names and "Organisation" not in names:
        result.errors.append(Error("(workbook)", 0, "-", "(sheets)", str(names),
                                   "workbook must contain an 'Individual' or 'Organisation' sheet "
                                   "(download the FATCA Blank Workbook)"))
        return result
    if "Individual" in names:
        ws, L = wb["Individual"], Layout("Individual")
        third = next(iter(ws.iter_rows(min_row=3, max_row=3, max_col=L.ncols, values_only=True)), ())
        if "Dormant" in [str(v).strip() for v in third if v] or "Due Diligence" in [str(v).strip() for v in third if v]:
            result.errors.append(Error("(workbook)", 0, "-", "(template)", "CRS",
                                       "this is a CRS workbook - FATCA needs the FATCA Blank Workbook "
                                       "(FATCA Reporting - Workbooks)"))
            return result
        _validate_headers(ws, "Individual", L, result)
        for ri, row_tuple in enumerate(ws.iter_rows(min_row=4, max_col=L.ncols, values_only=True), start=4):
            row = list(row_tuple) + [None] * (L.ncols - len(row_tuple))
            if not _has(row, range(1, L.ncols)):
                continue
            result.row_context[("Individual", ri)] = _row_label(
                L.get(row, "acct_num"), L.get(row, "first"), L.get(row, "last"))
            a = _parse_individual_row(row, ri, result, L, placeholders)
            if a is not None:
                result.accounts.append(a)
    if "Organisation" in names:
        ws, L = wb["Organisation"], Layout("Organisation")
        _validate_headers(ws, "Organisation", L, result)
        _parse_organisation_sheet(ws, result, L, placeholders)
    return result
