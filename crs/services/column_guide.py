"""crs.services.column_guide - RA41, 3 Dec 2026. The Column Guide pop-up.

Demetri, 3 Dec 2026: "a pop-up which explains in detail, per Worksheet
column, what is required, Is it mandatory, Is it cleaned (examples of data
that will be accepted and cleaned), examples of data that will fail, etc.
So, a user can review it and they can then plan to see what to change or
leave on the worksheet before uploading it."

One entry per column key of template v3. The column letters and headings
come from parser.LAYOUTS, so the guide can never disagree with the
workbook; test_ra41 checks that every v3 column has an entry, and that
every "tidied" example really is tidied that way and every "fails" example
really fails (it runs them through the same normalizers the upload uses).

Each entry:
    need   - "Required", "Optional" or "Required when ..." (shown as a tag)
    what   - what to enter, in plain words
    ok     - [(you type, it becomes)] - accepted, tidied where it differs
    fail   - [(you type, why it fails)]
    note   - optional extra line (warnings, rules across columns)
"""
from crs.services import reference_data as ref
from crs.services.parser import Layout

REQUIRED = "Required"
OPTIONAL = "Optional"

_NAME_OK = [
    ("José Müller-Øst", "Jose Muller-Ost"),
    ("Γιώργος Παπαδόπουλος",
     "Giorgos Papadopoulos"),
    ("Иван Петров", "Ivan Petrov"),
    ("O’Brien", "OBrien"),
]
_NAME_FAIL = [
    ("(empty)", "required"),
    ("李小龍", "nothing left in Latin letters"),
]
_CHARS = ("Greek and Cyrillic are written in Latin letters (ELOT 743 / ICAO 9303), "
          "accents are removed, & becomes 'and', the characters tax portals refuse "
          "(' \" * # < > and a double dash) are removed for every country, and anything "
          "other than letters, digits, spaces and . , / - ( ) is dropped. Every change "
          "is listed under Tidied for you.")


def _country(what, need=REQUIRED, note=""):
    return dict(need=need, what=what,
                ok=[("CY", "CY"), ("gr", "GR"), (" de ", "DE")],
                fail=[("Cyprus", "the name, not the code"),
                      ("UK", "the code is GB"),
                      ("EL", "the EU code; ISO is GR")],
                note=note)


def _currency(need=REQUIRED, what="Three-letter ISO 4217 currency code."):
    return dict(need=need, what=what,
                ok=[("EUR", "EUR"), ("usd", "USD")],
                fail=[("€", "a symbol, not the code"), ("Euro", "the name, not the code")])


def _amount(need, what):
    return dict(need=need, what=what,
                ok=[("1234.56", "1234.56"), ("1,234.567", "1234.57"),
                    ("10 000", "10000.00"), ("-50", "0.00")],
                fail=[("1.234,56", "comma for decimals - write 1234.56"),
                      ("1,5", "comma for decimals - write 1.5"),
                      ("€100", "currency symbol - the currency has its own column")],
                note="Negative amounts become 0.00 (CRS allows none); amounts are rounded to 2 decimals.")


def _yes_no_bool(what, note=""):
    return dict(need=REQUIRED, what=what + " TRUE or FALSE (Yes/No, Y/N and 1/0 also work).",
                ok=[("TRUE", "TRUE"), ("yes", "TRUE"), ("n", "FALSE"), ("0", "FALSE")],
                fail=[("(empty)", "required"), ("Closed", "not TRUE or FALSE")],
                note=note)


def _mapped(mapping, what, need=REQUIRED, ok=None, fail=None, note=""):
    return dict(need=need, what=what,
                choices=list(mapping),
                ok=ok or [], fail=fail or [], note=note)


_CP_CODES = [
    ("CRS801", "Legal person - control by ownership"),
    ("CRS802", "Legal person - control by other means"),
    ("CRS803", "Legal person - senior managing official"),
    ("CRS804", "Trust - settlor"),
    ("CRS805", "Trust - trustee"),
    ("CRS806", "Trust - protector"),
    ("CRS807", "Trust - beneficiary"),
    ("CRS808", "Trust - other"),
    ("CRS809", "Other arrangement - settlor-equivalent"),
    ("CRS810", "Other arrangement - trustee-equivalent"),
    ("CRS811", "Other arrangement - protector-equivalent"),
    ("CRS812", "Other arrangement - beneficiary-equivalent"),
    ("CRS813", "Other arrangement - other-equivalent"),
]

# RA44 - the words of the "Not known" note.
NK = ' "Not known" isn\'t accepted on a new report (OECD) - ask the client for the answer.'

GUIDE = {
    "acct_num": dict(
        need=REQUIRED,
        what="The account number as you hold it. Kept as entered (spaces at the ends are trimmed). "
             "On the Organisation sheet a further controlling person's row repeats it.",
        ok=[("CY17002001280000001200527600", "unchanged"), ("POL-2024-77812", "unchanged")],
        fail=[("(empty)", "required")]),
    "acct_num_type": dict(
        need=REQUIRED,
        what="The kind of account number, from the drop-down. Capitals matter.",
        choices=sorted(ref.ACCOUNT_TYPES_V3 - {"Other"}) + ["Other"],
        ok=[(" IBAN ", "IBAN")],
        fail=[("iban", "capitals matter - IBAN"), ("Bank account", "not on the list"),
              ("IBAN on a Custodial account", "OECD 60018 - an IBAN is Depository only"),
              ("IBAN on an Insurance or Annuity account", "OECD 60020 - use Other")],
        note="OECD cross-checks: an IBAN or E-money Product account must be Depository "
             "(60018, 60017); an Insurance or Annuity account uses Other (60020)."),
    "closed": _yes_no_bool("Was the account closed during the reporting year?",
                           note="A closed account's balance is reported as 0.00 - a balance entered is "
                                "set to 0.00 with a warning."),
    "dormant": _yes_no_bool("Is the account dormant?"),
    "undoc": _yes_no_bool("Is it an undocumented account (no residence evidence found)?"),
    "fin_type": _mapped(
        ref.FIN_ACCOUNT_TYPES, "The kind of financial account.",
        ok=[("depository", "Depository"), ("INSURANCE OR ANNUITY", "Insurance or Annuity")],
        fail=[("Savings", "not on the list - choose Depository"), ("(empty)", "required"),
              ("Not known", "not accepted on a new report")],
        note="It decides which payments may be filled (OECD 60021-60023): Depository - Interest "
             "only; Debt or Equity Interest and Insurance or Annuity - Gross Proceeds or Other "
             "Payment only; Custodial - any." + NK),
    "dd": _mapped(
        ref.DD_PROCEDURES, "Due-diligence procedure the account went through: New (opened after "
        "CRS began) or Pre-existing.",
        ok=[("pre - existing", "Pre-existing"), ("NEW", "New")],
        fail=[("Preexisting", "needs the dash - Pre-existing"), ("Old", "not on the list"),
              ("Not known", "not accepted on a new report")],
        note=NK.strip()),
    "joint": _mapped(
        ref.JOINT, "Is the account held jointly? Give each holder their own row with the same "
                   "account number.",
        need=OPTIONAL,
        ok=[("yes", "Yes"), ("(empty)", "No")],
        fail=[("Y", "write Yes"), ("TRUE", "write Yes")]),
    "joint_n": dict(
        need="Required when Joint Account is Yes",
        what="How many holders the joint account has - a whole number from 2 to 200. Leave it "
             "empty when Joint Account is No.",
        ok=[("2", "2"), ("3", "3")],
        fail=[("1", "must be 2 or more"), ("201", "200 at most (the schema's limit)"),
              ("2.5", "not a whole number"), ("two", "not a number"),
              ("2 with Joint = No", "only filled in when Joint is Yes")]),
    "first": dict(need=REQUIRED, what="The holder's first name. " + _CHARS,
                  ok=_NAME_OK, fail=_NAME_FAIL),
    "last": dict(need=REQUIRED, what="The holder's last name. Same cleaning as First Name.",
                 ok=[("Papadópoulos", "Papadopoulos"), ("Müller", "Muller")],
                 fail=_NAME_FAIL),
    "name": dict(need=REQUIRED, what="The organisation's registered name. " + _CHARS,
                 ok=[("Smith & Partners Ltd", "Smith and Partners Ltd"),
                     ("Κυριακή Λτδ", "Kyriaki Ltd"),
                     ("Café S.A.", "Cafe S.A.")],
                 fail=_NAME_FAIL),
    "holder_type": dict(
        need=REQUIRED,
        what="CRS101 - passive entity with reportable controlling persons (fill the controlling "
             "person columns). CRS102 - reportable entity, no controlling persons. CRS103 - "
             "passive entity that is itself reportable, with its controlling persons.",
        choices=sorted(ref.ACCT_HOLDER_TYPES),
        ok=[(" CRS101", "CRS101")],
        fail=[("crs101", "capitals matter - CRS101"), ("Passive NFE", "use the code"),
              ("CRS101 with no controlling person", "needs at least one"),
              ("CRS102 with a controlling person", "use CRS103")]),
    "tax_res": _country(
        "The two-letter ISO country code of the one country where the holder is resident for tax.",
        note="US residents (FATCA) and residents of the Reporting FI's own country are not "
             "reported - they are listed under Left out of the XML."),
    "self_cert": _mapped(
        ref.SELF_CERT, "Was a self-certification obtained from the holder?",
        ok=[("yes", "Yes"), ("NO", "No")],
        fail=[("Y", "write Yes"), ("(empty)", "required"),
              ("Not known", "not accepted on a new report")],
        note=NK.strip()),
    "eq1": _mapped(
        ref.EQUITY_ROLES, "The holder's role, only for a Debt or Equity Interest account (an "
        "interest in a trust or similar arrangement). Leave empty otherwise.",
        need=OPTIONAL,
        ok=[("trust - beneficiary", "Trust - Beneficiary"), ("Trust – Settlor", "Trust - Settlor")],
        fail=[("Settlor", "say which: Trust - Settlor"),
              ("any role on a Depository account", "only for Debt or Equity Interest")]),
    "eq2": _mapped(
        ref.EQUITY_ROLES, "A second role, if the holder has two.", need=OPTIONAL,
        ok=[("Trust - Protector", "Trust - Protector")],
        fail=[("the same as Role 1", "give each role once")]),
    "tin": dict(
        need=REQUIRED,
        what="The holder's Tax Identification Number, as issued by their country of residence. "
             "Kept as entered; the format is not checked.",
        ok=[("123456789", "unchanged"), (" 98765432X ", "98765432X")],
        fail=[("(empty)", "required")]),
    "tin_issuer": _country("The country that issued the TIN (two-letter code).", need=OPTIONAL),
    "birth": dict(
        need=REQUIRED,
        what="Date of birth. An Excel date, or text as YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY, "
             "DD.MM.YYYY or YYYY/MM/DD. Text dates are read day first.",
        ok=[("1980-03-05", "1980-03-05"), ("05/03/1980", "1980-03-05"), ("5.3.1980", "1980-03-05")],
        fail=[("March 5 1980", "words"), ("05/03/80", "two-digit year"), ("1980-13-01", "no month 13")],
        note="Anyone under 18 on 31 December of the reporting year (or born after it) is a warning."),
    "in": dict(
        need=REQUIRED,
        what="The organisation's Identification Number (company registration, TIN, LEI...). "
             "Kept as entered; the format is not checked.",
        ok=[("HE123456", "unchanged")],
        fail=[("(empty)", "required")]),
    "in_issuer": _country("The country that issued the IN (two-letter code).", need=OPTIONAL),
    "in_type": dict(
        need=OPTIONAL, what="What kind of number the IN is. Capitals matter.",
        choices=sorted(ref.IN_TYPES - {"Other"}) + ["Other"],
        ok=[("BRN", "BRN"), (" LEI ", "LEI")],
        fail=[("brn", "capitals matter - BRN"), ("VAT", "not on the list - use Other")]),
    "addr_cc": _country("The country of the holder's address (two-letter code)."),
    "addr_free": dict(
        need=REQUIRED,
        what="The full address in one cell, up to 4,000 characters; line breaks become spaces. "
             "Same cleaning as names.",
        ok=[("Λεωφ. Μακαρίου 12, Λευκωσία",
             "Leof. Makariou 12, Lefkosia"),
            ("Flat 3 – 2nd floor", "Flat 3 - 2nd floor")],
        fail=[("(empty)", "required")]),
    "balance": _amount(REQUIRED, "The account balance or value at the end of the reporting year "
                                 "(or just before closure)."),
    "bal_curr": _currency(),
}
for _k, _what in (("pay_div", "Dividends paid in the year."),
                  ("pay_int", "Interest paid in the year."),
                  ("pay_gp", "Gross proceeds from sales or redemptions in the year."),
                  ("pay_oth", "Any other income paid in the year.")):
    GUIDE[_k] = _amount("Optional - with its Currency",
                        _what + " Leave it and its Currency empty if there was none.")
    GUIDE[_k + "_c"] = _currency(need="Required when the amount is filled",
                                 what="Currency of the payment to its left.")

GUIDE.update({
    "cp_first": dict(need="Required on a controlling person's row",
                     what="The controlling person's first name. Only for CRS101 and CRS103 "
                          "organisations; leave every CP column empty for CRS102. " + _CHARS,
                     ok=_NAME_OK, fail=_NAME_FAIL),
    "cp_last": dict(need="Required on a controlling person's row",
                    what="The controlling person's last name. Same cleaning as names.",
                    ok=[("Müller", "Muller")], fail=_NAME_FAIL),
    "cp_type1": dict(need="Required on a controlling person's row",
                     what="How the person controls the entity.",
                     choices=[f"{c} - {d}" for c, d in _CP_CODES],
                     ok=[("CRS804", "CRS804"), ("crs801", "CRS801")],
                     fail=[("CRS899", "not a code"), ("Owner", "use the code"),
                           ("Not known", "not accepted on a new report")],
                     note=NK.strip()),
    "cp_type2": dict(need=OPTIONAL, what="A second way the same person controls the entity.",
                     ok=[("CRS807", "CRS807")],
                     fail=[("the same as Type 1", "give each type once")]),
    "cp_type3": dict(need=OPTIONAL, what="A third way, if any.",
                     ok=[("CRS805", "CRS805")],
                     fail=[("the same as another type", "give each type once")]),
    "cp_tax_res": _country("The controlling person's country of tax residence (two-letter code).",
                           need="Required on a controlling person's row",
                           note="US residents and residents of the FI's own country are left out of "
                                "the XML and listed with the reason."),
    "cp_self_cert": _mapped(ref.CP_SELF_CERT, "Was a self-certification obtained from the controlling person?",
                            need="Required on a controlling person's row",
                            ok=[("YES", "Yes")],
                            fail=[("Y", "write Yes"), ("Not known", "not accepted on a new report")],
                            note=NK.strip()),
    "cp_tin": dict(need="Required on a controlling person's row",
                   what="The controlling person's TIN, as issued. Kept as entered.",
                   ok=[("987654321", "unchanged")], fail=[("(empty)", "required")]),
    "cp_tin_issuer": _country("The country that issued the TIN.", need=OPTIONAL),
    "cp_birth": dict(GUIDE["birth"], need="Required on a controlling person's row",
                     what="The controlling person's date of birth. Same formats as the holder's."),
    "cp_addr_cc": _country("The country of the controlling person's address.",
                           need="Required on a controlling person's row"),
    "cp_addr_free": dict(GUIDE["addr_free"], need="Required on a controlling person's row",
                         what="The controlling person's full address in one cell. Same cleaning as names."),
})

GROUPS = (
    ("Account", ("acct_num", "acct_num_type", "closed", "dormant", "undoc",
                 "fin_type", "dd", "joint", "joint_n")),
    ("Account holder", ("first", "last", "name", "holder_type", "tax_res", "self_cert",
                        "eq1", "eq2", "tin", "tin_issuer", "birth", "in", "in_issuer", "in_type",
                        "addr_cc", "addr_free")),
    ("Balance and payments", ("balance", "bal_curr", "pay_div", "pay_div_c", "pay_int",
                              "pay_int_c", "pay_gp", "pay_gp_c", "pay_oth", "pay_oth_c")),
    ("Controlling person", ("cp_first", "cp_last", "cp_type1", "cp_type2", "cp_type3",
                            "cp_tax_res", "cp_self_cert", "cp_tin", "cp_tin_issuer", "cp_birth",
                            "cp_addr_cc", "cp_addr_free")),
)
_GROUP_OF = {k: g for g, keys in GROUPS for k in keys}

SHEET_NOTES = {
    "Individual": "One row per holder of each reportable account (a joint account has one row "
                  "per holder). Rows 1-3 are headings; data starts on row 4.",
    "Organisation": "One row per account. For a CRS101 or CRS103 entity with more than one "
                    "controlling person, add a row under it for each further person: repeat the "
                    "Account Number, leave the other account columns empty, and fill only the "
                    "controlling person columns.",
}


def _col_letter(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def build():
    """[{sheet, note, groups: [{name, columns: [entry + letter, heading, key]}]}]"""
    out = []
    for sheet in ("Individual", "Organisation"):
        L = Layout(sheet, "3")
        groups = []
        for i, key in enumerate([k for k, _h in _spec(sheet)]):
            if not key:
                continue
            g = _GROUP_OF[key]
            if not groups or groups[-1]["name"] != g:
                groups.append({"name": g, "columns": []})
            entry = dict(GUIDE[key])
            entry.update(key=key, letter=_col_letter(i + 1), heading=L.headers[i],
                         required=entry["need"] == REQUIRED)
            groups[-1]["columns"].append(entry)
        out.append({"sheet": sheet, "note": SHEET_NOTES[sheet], "groups": groups,
                    "column_a": "Column A is yours for notes - the system ignores it."})
    return out


def _spec(sheet):
    from crs.services.parser import LAYOUTS
    return LAYOUTS[(sheet, "3")]
