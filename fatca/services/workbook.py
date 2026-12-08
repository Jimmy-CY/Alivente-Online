"""fatca.services.workbook - RA52, 8 Dec 2026.

The FATCA workbook: one list of columns (COLUMNS) that builds the blank
workbook, the sample workbook and the Column Guide, so the three always
agree. Laid out and styled like the CRS workbook (crs/static/crs/templates/
crs_template.xlsx): a title on row 1, coloured group bands on row 2,
headings on row 3, data from row 4, column A for your notes, panes frozen
at C4, and a Lists sheet behind the drop-downs. Columns that exist in both
keep CRS's heading and order, so data can be copied across.

FATCA's own columns (IRS FATCA XML Schema v2.0.1): the US TIN (9 digits, or
a placeholder code the tax authority accepts), Account Holder Type
FATCA101-105 (FATCA106 is "For U.S. Government Use Only - Do Not Use"), and
Substantial Owners in place of CRS's Controlling Persons. Payments are
FATCA501-504.
"""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from crs.services import reference_data as ref

TEMPLATE_VERSION = "1"
SCHEMA = "FATCA XML Schema v2.0.1"
FIRST_DATA_ROW = 4
LAST_ROW = 1000

REQUIRED = "Required"
OPTIONAL = "Optional"

HOLDER_TYPES = [
    ("FATCA101", "Owner-Documented FFI with specified U.S. owner(s)"),
    ("FATCA102", "Passive NFFE with substantial U.S. owner(s)"),
    ("FATCA103", "Non-Participating FFI"),
    ("FATCA104", "Specified U.S. Person"),
    ("FATCA105", "Direct Reporting NFFE"),
]
PAYMENT_TYPES = [("FATCA501", "Dividends"), ("FATCA502", "Interest"),
                 ("FATCA503", "Gross Proceeds/Redemptions"), ("FATCA504", "Other")]
ACCOUNT_NUMBER_TYPES = ["IBAN", "OBAN", "ISIN", "OSIN", "Other"]

# The CRS workbook's band colours, by meaning.
BAND = {
    "ACCOUNT": "FFBDD7EE", "ACCOUNT HOLDER": "FFC6EFCE", "TIN INFO": "FFFFE699",
    "BIRTH INFO": "FFFCE4D6", "ADDRESS": "FFE4D9F1", "ACCOUNT BALANCE": "FFF8CBAD",
    "PAYMENTS": "FFB4D4D4", "SUBSTANTIAL OWNER": "FFFFD1DC", "SO TIN INFO": "FFFFEB9C",
    "SO BIRTH INFO": "FFFCE4D6", "SO ADDRESS": "FFE4D9F1",
}


def _amount(need, what):
    return dict(need=need, what=what + " Up to 2 decimals; thousand separators are tidied away.",
                ok=[("1,250.5", "1250.50"), ("0", "0.00")], fail=[("about 500", "not a number")])


def _currency(need=REQUIRED):
    return dict(need=need, what="Three-letter ISO 4217 currency code.", list="Currencies",
                ok=[("eur", "EUR"), ("USD", "USD")], fail=[("Euro", "use the code - EUR")])


def _country(what, need=REQUIRED, note=""):
    d = dict(need=need, what=what + " Two-letter ISO country code.", list="Countries",
             ok=[("cy", "CY"), ("US", "US")], fail=[("Cyprus", "use the code - CY")])
    if note:
        d["note"] = note
    return d


def _yes_no(what):
    return dict(need=OPTIONAL, what=what + " TRUE or FALSE; empty means FALSE.", list="Booleans",
                ok=[("TRUE", "TRUE"), ("yes", "TRUE"), ("(empty)", "FALSE")], fail=[("maybe", "TRUE or FALSE")])


_US_TIN = dict(
    need=REQUIRED,
    what="The holder's US TIN (SSN, ITIN or EIN): 9 digits. Dashes and spaces are tidied away. "
         "If it could not be obtained, one of the placeholder codes the country accepts "
         "(Cyprus - IRS Notice 2023-11): 000222111 pre-existing depository account, only US "
         "indicia a US place of birth; 222222222 pre-existing, only US indicia a US place of "
         "birth; 333333333 new account, US place of birth, no valid self-certification; "
         "444444444 pre-existing, other US indicia, no valid documentation; 555555555 new "
         "account, other US indicia, no valid documentation; 666666666 pre-existing passive "
         "NFFE, no self-certification and no US indicia for its controlling persons; 777777777 "
         "dormant account; 999999999 none of the others applies.",
    choices=["000222111", "222222222", "333333333", "444444444", "555555555", "666666666",
             "777777777", "999999999"],
    ok=[("123-45-6789", "123456789"), ("222222222", "unchanged - a placeholder code")],
    fail=[("(empty)", "a US account holder needs a US TIN or a placeholder code"),
          ("12345678", "a US TIN has 9 digits - this has 8"), ("AB1234567", "digits only"),
          ("888888888", "not a code the country accepts"),
          ("222222222 with no Birth Date", "a placeholder code needs the date of birth")],
    note="A placeholder code is only for pre-existing accounts (a new account without a US TIN "
         "uses 999999999) and needs the Birth Date filled in. A wrong TIN cannot be corrected "
         "later: the record has to be voided and filed again as new.")

GUIDE = {
    "acct_num": dict(need=REQUIRED, what="The account number as you hold it. Kept as entered. On the "
                     "Organisation sheet a further substantial owner's row repeats it.",
                     ok=[("CY17002001280000001200527600", "unchanged")], fail=[("(empty)", "required")]),
    "acct_num_type": dict(need=OPTIONAL, what="The kind of account number, from the drop-down.",
                          list="AccountTypes", choices=ACCOUNT_NUMBER_TYPES,
                          ok=[(" IBAN ", "IBAN")], fail=[("Bank account", "not on the list")]),
    "closed": _yes_no("Was the account closed during the reporting year? Written as AccountClosed."),
    "joint": dict(need=OPTIONAL, what="Is it a joint account? Yes or No; empty means No. Each US holder gets "
                  "a row of their own, with the whole balance.", list="YesNo",
                  ok=[("yes", "Yes"), ("(empty)", "No")], fail=[("J", "Yes or No")]),
    "joint_n": dict(need=OPTIONAL, what="How many holders the joint account has, for your own check.",
                    ok=[("2", "2")], fail=[("two", "a number")]),
    "first": dict(need=REQUIRED, what="The holder's first name.", ok=[("Μαρία", "Maria")],
                  fail=[("(empty)", "required")]),
    "last": dict(need=REQUIRED, what="The holder's last name.", ok=[("O'Brien", "OBrien")],
                 fail=[("(empty)", "required")]),
    "name": dict(need=REQUIRED, what="The entity's legal name.", ok=[("Acme Holdings LLC", "unchanged")],
                 fail=[("(empty)", "required")]),
    "holder_type": dict(need=REQUIRED, what="The kind of entity, from the drop-down.",
                        list="AcctHolderTypes", choices=[c for c, _d in HOLDER_TYPES],
                        ok=[("fatca102", "FATCA102")],
                        fail=[("FATCA106", "for U.S. Government use only - not accepted"),
                              ("CRS101", "a CRS code - use FATCA101 to FATCA105")],
                        note="FATCA101 and FATCA102 need at least one substantial owner (rows under it)."),
    "tax_res": _country("Where the holder is resident for tax.", need=OPTIONAL,
                        note="US for a US resident. A US citizen living elsewhere keeps that country here; "
                             "the US TIN and Nationality show they are a US person."),
    "nationality": _country("Nationality - US for a US citizen.", need=OPTIONAL),
    "tin": _US_TIN,
    "tin_issuer": _country("Who issued the TIN - US.", need=OPTIONAL),
    "in": dict(need=OPTIONAL, what="The entity's TIN: a US EIN (9 digits) for a FATCA104 Specified "
               "U.S. Person, otherwise its own TIN or GIIN if it has one.",
               ok=[("12-3456789", "123456789")], fail=[]),
    "in_issuer": _country("Who issued it.", need=OPTIONAL),
    "birth": dict(need="Required with a placeholder TIN code", what="Date of birth, yyyy-mm-dd. Other common formats are tidied.",
                  ok=[("1980-03-14", "1980-03-14"), ("14/03/1980", "1980-03-14")],
                  fail=[("2091-01-01", "in the future")]),
    "addr_cc": _country("The country of the address."),
    "addr_free": dict(need=REQUIRED, what="The full address in one cell.",
                      ok=[("12 Makariou Ave, 1065 Nicosia", "unchanged")], fail=[("(empty)", "required")]),
    "balance": _amount(REQUIRED, "The balance or value at the end of the year (or just before closing)."),
    "bal_curr": _currency(),
    "pay_div": _amount(OPTIONAL, "Dividends paid in the year - FATCA501."),
    "pay_div_c": _currency(OPTIONAL),
    "pay_int": _amount(OPTIONAL, "Interest paid in the year - FATCA502."),
    "pay_int_c": _currency(OPTIONAL),
    "pay_gp": _amount(OPTIONAL, "Gross proceeds or redemptions paid in the year - FATCA503."),
    "pay_gp_c": _currency(OPTIONAL),
    "pay_oth": _amount(OPTIONAL, "Any other payment in the year - FATCA504."),
    "pay_oth_c": _currency(OPTIONAL),
    "so_first": dict(need="Required on a substantial owner's row", what="The substantial owner's first name.",
                     ok=[("John", "John")], fail=[]),
    "so_last": dict(need="Required on a substantial owner's row", what="The substantial owner's last name.",
                    ok=[("Smith", "Smith")], fail=[]),
    "so_tax_res": _country("Where the owner is resident for tax.", need=OPTIONAL),
    "so_nationality": _country("The owner's nationality - US for a US citizen.", need=OPTIONAL),
    "so_tin": dict(_US_TIN, need="Required on a substantial owner's row", what="The owner's US TIN: 9 digits, "
                   "or a placeholder code the tax authority accepts."),
    "so_tin_issuer": _country("Who issued it - US.", need=OPTIONAL),
    "so_addr_cc": _country("The country of the owner's address.", need="Required on a substantial owner's row"),
    "so_addr_free": dict(need="Required on a substantial owner's row", what="The owner's full address in one cell.",
                         ok=[("1 Main St, Austin TX 78701", "unchanged")], fail=[]),
}
GUIDE["so_birth"] = dict(GUIDE["birth"], what="The owner's date of birth, yyyy-mm-dd.")

#   (key, heading, band, width)  - band starts a new coloured group on row 2.
_ACCOUNT = [("acct_num", "Account Number", "ACCOUNT", 30), ("acct_num_type", "Account Number Type", None, 15),
            ("closed", "Closed", None, 9), ("joint", "Joint Account", None, 11), ("joint_n", "Number of Holders", None, 11)]
_BALANCE = [("balance", "Account Balance", "ACCOUNT BALANCE", 16), ("bal_curr", "Currency", None, 10),
            ("pay_div", "Dividend", "PAYMENTS", 13), ("pay_div_c", "Currency", None, 10),
            ("pay_int", "Interest", None, 13), ("pay_int_c", "Currency", None, 10),
            ("pay_gp", "Gross Proceeds", None, 14), ("pay_gp_c", "Currency", None, 10),
            ("pay_oth", "Other Payment", None, 14), ("pay_oth_c", "Currency", None, 10)]
COLUMNS = {
    "Individual": _ACCOUNT + [
        ("first", "First Name", "ACCOUNT HOLDER", 16), ("last", "Last Name", None, 16),
        ("tax_res", "Tax Residence", None, 12), ("nationality", "Nationality", None, 12),
        ("tin", "US TIN", "TIN INFO", 14), ("tin_issuer", "Issued By", None, 10),
        ("birth", "Birth Date (yyyy-mm-dd)", "BIRTH INFO", 14),
        ("addr_cc", "Country Code", "ADDRESS", 11), ("addr_free", "Free Address", None, 40),
    ] + _BALANCE,
    "Organisation": _ACCOUNT + [
        ("name", "Name", "ACCOUNT HOLDER", 28), ("holder_type", "Account Holder Type", None, 16),
        ("tax_res", "Tax Residence", None, 12),
        ("in", "TIN", "TIN INFO", 14), ("in_issuer", "Issued By", None, 10),
        ("addr_cc", "Country Code", "ADDRESS", 11), ("addr_free", "Free Address", None, 40),
    ] + _BALANCE + [
        ("so_first", "First Name", "SUBSTANTIAL OWNER", 16), ("so_last", "Last Name", None, 16),
        ("so_tax_res", "Tax Residence", None, 12), ("so_nationality", "Nationality", None, 12),
        ("so_tin", "US TIN", "SO TIN INFO", 14), ("so_tin_issuer", "Issued By", None, 10),
        ("so_birth", "Birth Date (yyyy-mm-dd)", "SO BIRTH INFO", 14),
        ("so_addr_cc", "Country Code", "SO ADDRESS", 11), ("so_addr_free", "Free Address", None, 40),
    ],
}
TITLES = {"Individual": "Individual / Natural Person", "Organisation": "Organisation / Entity"}

SHEET_NOTES = {
    "Individual": "One row per US holder of each reportable account (a joint account has one row per US "
                  "holder, each with the whole balance). Rows 1-3 are headings; data starts on row 4.",
    "Organisation": "One row per account. For a FATCA101 or FATCA102 entity, put its first substantial "
                    "owner on the same row; for each further owner add a row under it: repeat the Account "
                    "Number, leave the other account columns empty, and fill only the substantial owner "
                    "columns.",
}

LISTS = [
    ("Countries", "Country Codes (ISO 3166-1 alpha-2)", lambda: sorted(ref.COUNTRIES)),
    ("Currencies", "Currency Codes (ISO 4217)", lambda: sorted(ref.CURRENCIES)),
    ("AccountTypes", "Account Number Types", lambda: ACCOUNT_NUMBER_TYPES),
    ("Booleans", "Booleans", lambda: ["TRUE", "FALSE"]),
    ("AcctHolderTypes", "Account Holder Types", lambda: [c for c, _d in HOLDER_TYPES]),
    ("YesNo", "Yes / No", lambda: ["Yes", "No"]),
]


def col_letter(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def layout(sheet):
    """[(letter, key, heading)] - column A is the notes column."""
    return [(col_letter(i + 2), k, h) for i, (k, h, _b, _w) in enumerate(COLUMNS[sheet])]


# ---------------------------------------------------------------- styles
_THIN = Side(style="medium")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_GREY = PatternFill("solid", fgColor="FFF2F2F2")


def build(sample=False):
    """The workbook as bytes: blank, or with the sample rows."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet in ("Individual", "Organisation"):
        ws = wb.create_sheet(sheet)
        cols = COLUMNS[sheet]
        last = col_letter(len(cols) + 1)
        ws.column_dimensions["A"].width = 8 if sheet == "Individual" else 11
        ws["B1"] = "%s  ·  Template v%s (%s)" % (TITLES[sheet], TEMPLATE_VERSION, SCHEMA)
        ws["B1"].font = Font(name="Calibri", bold=True, size=14)
        ws["B1"].alignment = Alignment(horizontal="center")
        ws.merge_cells("B1:%s1" % last)
        ws.row_dimensions[1].height = 22
        ws.row_dimensions[2].height = 20
        ws.row_dimensions[3].height = 32
        # bands
        starts = [(i, b) for i, (_k, _h, b, _w) in enumerate(cols) if b]
        for n, (i, band) in enumerate(starts):
            end = (starts[n + 1][0] if n + 1 < len(starts) else len(cols)) - 1
            a, z = col_letter(i + 2), col_letter(end + 2)
            for j in range(i, end + 1):
                c = ws.cell(2, j + 2)
                c.fill = PatternFill("solid", fgColor=BAND[band])
                c.border = _BOX
            ws.cell(2, i + 2, band).font = Font(name="Calibri", bold=True, size=11)
            ws.cell(2, i + 2).alignment = Alignment(horizontal="center", vertical="center")
            if z != a:
                ws.merge_cells("%s2:%s2" % (a, z))
        for i, (_k, head, _b, width) in enumerate(cols):
            c = ws.cell(3, i + 2, head)
            c.font = Font(name="Calibri", bold=True, size=11)
            c.fill = _GREY
            c.border = _BOX
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[col_letter(i + 2)].width = width
        ws.freeze_panes = "C4"
        # RA56 - TIN cells are Text, so a TIN that starts with 0 keeps its 0.
        for i, (key, _h, _b, _w) in enumerate(cols):
            if key in ("tin", "in", "so_tin"):
                for r in range(FIRST_DATA_ROW, LAST_ROW + 1):
                    ws.cell(r, i + 2).number_format = "@"
        # drop-downs
        by_list = {}
        for i, (key, _h, _b, _w) in enumerate(cols):
            name = (GUIDE[key] or {}).get("list")
            if name:
                by_list.setdefault(name, []).append(col_letter(i + 2))
        for name, letters in by_list.items():
            dv = DataValidation(type="list", formula1=name, allow_blank=True)
            for L in letters:
                dv.add("%s%d:%s%d" % (L, FIRST_DATA_ROW, L, LAST_ROW))
            ws.add_data_validation(dv)
        if sample:
            ws.column_dimensions["A"].width = 56 if sheet == "Individual" else 60
            for r, row in enumerate(SAMPLE[sheet]):
                note = ws.cell(FIRST_DATA_ROW + r, 1, SAMPLE_NOTES[sheet][r])
                note.font = Font(name="Calibri", size=9, bold=True, color="FF606060")
                note.alignment = Alignment(horizontal="right")
                for key, value in row.items():
                    j = [k for k, _h, _b, _w in cols].index(key)
                    ws.cell(FIRST_DATA_ROW + r, j + 2, value)
    ls = wb.create_sheet("Lists")
    for j, (name, head, values) in enumerate(LISTS):
        L = col_letter(j + 1)
        ls.cell(1, j + 1, head).font = Font(name="Calibri", bold=True, size=11)
        ls.cell(1, j + 1).fill = PatternFill("solid", fgColor="FFD9D9D9")
        vals = values()
        for i, v in enumerate(vals):
            ls.cell(i + 2, j + 1, v)
        ls.column_dimensions[L].width = max(16, len(head) + 2)
        wb.defined_names[name] = DefinedName(name, attr_text="Lists!$%s$2:$%s$%d" % (L, L, len(vals) + 1))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def column_guide():
    """The CRS Column Guide's shape: [{sheet, note, groups: [{name, columns}]}]."""
    out = []
    names = {"ACCOUNT": "Account", "ACCOUNT HOLDER": "Account holder", "TIN INFO": "Account holder",
             "BIRTH INFO": "Account holder", "ADDRESS": "Account holder", "ACCOUNT BALANCE": "Balance and payments",
             "PAYMENTS": "Balance and payments", "SUBSTANTIAL OWNER": "Substantial owner",
             "SO TIN INFO": "Substantial owner", "SO BIRTH INFO": "Substantial owner", "SO ADDRESS": "Substantial owner"}
    for sheet in ("Individual", "Organisation"):
        groups, band = [], None
        for i, (key, head, b, _w) in enumerate(COLUMNS[sheet]):
            band = b or band
            g = names[band]
            if not groups or groups[-1]["name"] != g:
                groups.append({"name": g, "columns": []})
            entry = {k: v for k, v in GUIDE[key].items() if k != "list"}
            entry.update(key=key, letter=col_letter(i + 2), heading=head,
                         required=entry["need"] == REQUIRED)
            groups[-1]["columns"].append(entry)
        out.append({"sheet": sheet, "note": SHEET_NOTES[sheet], "groups": groups,
                    "column_a": "Column A is yours for notes - the system ignores it."})
    return out


# ---------------------------------------------------------------- sample
# Made-up people and entities. The TINs start 000, which no real SSN does.
SAMPLE = {
    "Individual": [
        dict(acct_num="SAMPLE-ACC-0001", acct_num_type="Other", first="Emily", last="Carter", tax_res="CY",
             nationality="US", tin="000000101", tin_issuer="US", birth="1979-04-12", addr_cc="CY",
             addr_free="14 Sample Street, 1066 Nicosia", balance=152340.55, bal_curr="EUR",
             pay_int=1820.40, pay_int_c="EUR", pay_div=640.00, pay_div_c="EUR"),
        dict(acct_num="SAMPLE-ACC-0002", acct_num_type="Other", joint="Yes", joint_n=2, first="Daniel",
             last="Brooks", tax_res="US", nationality="US", tin="000000102", tin_issuer="US", birth="1968-11-02",
             addr_cc="US", addr_free="200 Example Avenue, Austin TX 78701", balance=48210.00, bal_curr="USD",
             pay_int=96.10, pay_int_c="USD"),
        dict(acct_num="SAMPLE-ACC-0002", acct_num_type="Other", joint="Yes", joint_n=2, first="Laura",
             last="Brooks", tax_res="US", nationality="US", tin="000000103", tin_issuer="US", birth="1970-06-21",
             addr_cc="US", addr_free="200 Example Avenue, Austin TX 78701", balance=48210.00, bal_curr="USD",
             pay_int=96.10, pay_int_c="USD"),
        dict(acct_num="SAMPLE-ACC-0003", acct_num_type="Other", closed="TRUE", first="Michael", last="Reyes",
             tax_res="CY", nationality="US", tin="000000104", tin_issuer="US", birth="1985-01-30", addr_cc="CY",
             addr_free="3 Specimen Road, 3025 Limassol", balance=0, bal_curr="EUR", pay_gp=25000.00,
             pay_gp_c="EUR"),
        dict(acct_num="SAMPLE-ACC-0004", acct_num_type="Other", first="Sophia", last="Lane",
             tax_res="CY", tin="222222222", tin_issuer="US", birth="1958-07-19", addr_cc="CY",
             addr_free="6 Example Lane, 2002 Nicosia", balance=21400.00, bal_curr="EUR"),
    ],
    "Organisation": [
        dict(acct_num="SAMPLE-ACC-0101", acct_num_type="Other", name="Example Passive Holdings Ltd",
             holder_type="FATCA102", tax_res="CY", in_="", addr_cc="CY",
             addr_free="9 Placeholder Street, 1075 Nicosia", balance=310500.00, bal_curr="EUR",
             pay_div=4100.00, pay_div_c="EUR", so_first="Robert", so_last="Hale", so_tax_res="US",
             so_nationality="US", so_tin="000000201", so_tin_issuer="US", so_birth="1961-09-09",
             so_addr_cc="US", so_addr_free="77 Sample Lane, Denver CO 80202"),
        dict(acct_num="SAMPLE-ACC-0101", so_first="Anna", so_last="Hale", so_tax_res="CY", so_nationality="US",
             so_tin="000000202", so_tin_issuer="US", so_birth="1964-02-17", so_addr_cc="CY",
             so_addr_free="9 Placeholder Street, 1075 Nicosia"),
        dict(acct_num="SAMPLE-ACC-0102", acct_num_type="Other", name="Example US Corporation Inc",
             holder_type="FATCA104", tax_res="US", in_="000000301", in_issuer="US", addr_cc="US",
             addr_free="500 Demo Boulevard, Wilmington DE 19801", balance=1250000.00, bal_curr="USD",
             pay_int=15200.00, pay_int_c="USD"),
        dict(acct_num="SAMPLE-ACC-0103", acct_num_type="Other", name="Example Family Investment Fund",
             holder_type="FATCA101", tax_res="CY", addr_cc="CY", addr_free="21 Model Street, 6015 Larnaca",
             balance=87400.00, bal_curr="EUR", so_first="Sarah", so_last="Collins", so_tax_res="US",
             so_nationality="US", so_tin="000000203", so_tin_issuer="US", so_birth="1975-12-05",
             so_addr_cc="US", so_addr_free="8 Illustration Way, Boston MA 02108"),
        dict(acct_num="SAMPLE-ACC-0104", acct_num_type="Other", name="Example Offshore Bank Ltd",
             holder_type="FATCA103", tax_res="KY", addr_cc="KY", addr_free="1 Harbour Drive, George Town",
             balance=0, bal_curr="USD", pay_oth=12000.00, pay_oth_c="USD"),
    ],
}
SAMPLE_NOTES = {
    "Individual": [
        "US citizen living in Cyprus - interest and dividends",
        "Joint account - US holder 1 of 2 (whole balance on each row)",
        "Joint account - US holder 2 of 2",
        "Closed in the year (balance 0, sale proceeds)",
        "Pre-existing account, US TIN not obtained - placeholder 222222222 (birth date required)",
    ],
    "Organisation": [
        "FATCA102 - passive NFFE, 2 substantial US owners",
        "  ... 2nd substantial owner (same account, account columns left blank)",
        "FATCA104 - Specified U.S. Person (US EIN as its TIN)",
        "FATCA101 - owner-documented FFI, 1 specified US owner",
        "FATCA103 - non-participating FFI (balance 0, other payment)",
    ],
}
for _row in SAMPLE["Organisation"]:
    if "in_" in _row:
        v = _row.pop("in_")
        if v:
            _row["in"] = v
