"""dac8.services.workbook - RA58, 8 Dec 2026. The DAC8 (CARF) workbook.

One list of columns (COLUMNS) builds the blank workbook, the sample and the
Column Guide - as fatca.services.workbook, in the CRS workbook's look: a title
on row 1, coloured group bands on row 2, headings on row 3, data from row 4,
column A for notes, panes frozen at C4, a Lists sheet behind the drop-downs.

Three data sheets, because CARF reports TRANSACTIONS, not balances:
    Individual   - the crypto-asset users who are people
    Entity       - the users that are entities, with their controlling
                   persons on the rows under them (as CRS's Organisation)
    Transactions - one row per user x crypto-asset x kind of transaction,
                   with the year's totals: number of transactions, fiat amount,
                   currency, number of units. Joined to the user by the
                   User Reference (the provider's own customer number; it is
                   not written into the XML).

OECD CARF XML Schema v1.4: addresses are structured (City is required), and
an individual needs a date of birth and a TIN - or TIN Unknown.
"""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from crs.services import reference_data as ref

TEMPLATE_VERSION = "1"
SCHEMA = "CARF XML Schema v1.4"
FIRST_DATA_ROW = 4
LAST_ROW = 1000
SHEETS = ("Individual", "Entity", "Transactions")

REQUIRED = "Required"
OPTIONAL = "Optional"

# Transaction kinds: workbook words -> the CARF element, and which code list
# the Sub-type column takes for it.
TX_KINDS = [
    ("Acquired against fiat",     "CryptoFiatIn",      "ExchangeTypes"),
    ("Disposed of against fiat",  "CryptoFiatOut",     "ExchangeTypes"),
    ("Acquired against crypto",   "CryptoToCryptoIn",  "ExchangeTypes"),
    ("Disposed of against crypto", "CryptoToCryptoOut", "ExchangeTypes"),
    ("Transfer in",               "CryptoTransferIn",  "TransferInTypes"),
    ("Transfer out",              "CryptoTransferOut", "TransferOutTypes"),
    ("Transfer to unhosted wallet", "TransferWallet",  None),
    ("Retail payment",            "RRPT",              None),
]
EXCHANGE_TYPES = [("CARF401", "Staking"), ("CARF402", "Crypto loan"), ("CARF403", "Wrapping"),
                  ("CARF404", "Collateral")]
TRANSFER_IN_TYPES = [("CARF501", "Airdrop"), ("CARF502", "Staking income"), ("CARF503", "Mining income"),
                     ("CARF504", "Crypto loan"), ("CARF505", "Transfer from another RCASP"),
                     ("CARF506", "Sale of goods or services"), ("CARF507", "Collateral"),
                     ("CARF508", "Other"), ("CARF509", "Unknown")]
TRANSFER_OUT_TYPES = [("CARF601", "Transfer to another RCASP"), ("CARF602", "Crypto loan"),
                      ("CARF603", "Purchase of goods or services"), ("CARF604", "Collateral"),
                      ("CARF605", "Other"), ("CARF606", "Unknown")]
VALUATIONS = [("CARF1001", "Book value"), ("CARF1002", "Third-party value"),
              ("CARF1003", "Recent RCASP valuation"), ("CARF1004", "Reasonable estimate by RCASP")]
CP_TYPES = [("CARF801", "Legal person - ownership"), ("CARF802", "Legal person - other means"),
            ("CARF803", "Legal person - senior managing official"), ("CARF804", "Trust - settlor"),
            ("CARF805", "Trust - trustee"), ("CARF806", "Trust - protector"),
            ("CARF807", "Trust - beneficiary"), ("CARF808", "Trust - other"),
            ("CARF809", "Other arrangement - settlor-equivalent"),
            ("CARF810", "Other arrangement - trustee-equivalent"),
            ("CARF811", "Other arrangement - protector-equivalent"),
            ("CARF812", "Other arrangement - beneficiary-equivalent"),
            ("CARF813", "Other arrangement - other-equivalent")]


def _words(pairs):
    return [w for _c, w in pairs]


BAND = {
    "USER": "FFBDD7EE", "INDIVIDUAL": "FFC6EFCE", "ENTITY": "FFC6EFCE", "TIN INFO": "FFFFE699",
    "BIRTH INFO": "FFFCE4D6", "ADDRESS": "FFE4D9F1", "CONTROLLING PERSON": "FFFFD1DC",
    "CP TIN INFO": "FFFFEB9C", "CP BIRTH": "FFFCE4D6", "CP ADDRESS": "FFE4D9F1",
    "CRYPTO-ASSET": "FFBDD7EE", "TRANSACTION": "FFB4D4D4", "TOTALS FOR THE YEAR": "FFF8CBAD",
}


def _country(what, need=REQUIRED):
    return dict(need=need, what=what + " Two-letter ISO country code.", list="Countries",
                ok=[("cy", "CY")], fail=[("Cyprus", "use the code - CY")])


def _bool(what):
    return dict(need=OPTIONAL, what=what + " TRUE or FALSE; empty means FALSE.", list="Booleans",
                ok=[("yes", "TRUE"), ("(empty)", "FALSE")], fail=[("maybe", "TRUE or FALSE")])


def _text(need, what, ok, fail=()):
    return dict(need=need, what=what, ok=ok, fail=list(fail))


_REF = _text(REQUIRED, "The provider's own reference for the user (customer or account number). It joins "
             "the user to their rows on the Transactions sheet; it is not written into the XML.",
             [("CUST-00017", "unchanged")], [("(empty)", "required"),
                                             ("the same reference twice", "each user once")])
_TIN = _text("Required unless TIN Unknown", "The user's TIN, from the country of residence.",
             [("12345678X", "unchanged")], [("(empty) with TIN Unknown FALSE", "give the TIN or set TIN Unknown")])
_TIN_UNK = _bool("No TIN was issued or could be obtained - written as NOTIN with unknown=\"true\" (OECD).")
_BIRTH = _text(REQUIRED, "Date of birth, yyyy-mm-dd. Other common formats are tidied.",
               [("14/03/1980", "1980-03-14")], [("(empty)", "required for every individual")])


def _addr(prefix=""):
    p = prefix
    return {
        p + "addr_cc": _country("The country of the address."),
        p + "street": _text(OPTIONAL, "Street name.", [("Makariou Avenue", "unchanged")]),
        p + "building": _text(OPTIONAL, "Building number or name.", [("12", "12")]),
        p + "postcode": _text(OPTIONAL, "Post code.", [("1065", "1065")]),
        p + "city": _text(REQUIRED, "Town or city - CARF needs it in every address.",
                          [("Nicosia", "unchanged")], [("(empty)", "required")]),
        p + "addr_more": _text(OPTIONAL, "Anything else in the address (flat, floor, district).",
                               [("Flat 201", "unchanged")]),
    }


GUIDE = {
    "user_ref": _REF,
    "first": _text(REQUIRED, "First name.", [("Μαρία", "Maria")], [("(empty)", "required")]),
    "last": _text(REQUIRED, "Last name.", [("O'Brien", "OBrien")], [("(empty)", "required")]),
    "tax_res": _country("Where the user is resident for tax - decides which country the report goes to."),
    "tin": _TIN, "tin_issuer": _country("Who issued the TIN.", OPTIONAL), "tin_unknown": _TIN_UNK,
    "birth": _BIRTH,
    "birth_city": _text(OPTIONAL, "Town of birth.", [("Limassol", "unchanged")]),
    "birth_cc": _country("Country of birth.", OPTIONAL),
    "nationality": _country("Nationality.", OPTIONAL),
    "name": _text(REQUIRED, "The entity's legal name.", [("Example Holdings Ltd", "unchanged")],
                  [("(empty)", "required")]),
    "cp_first": _text("Required on a controlling person's row", "First name.", [("John", "John")]),
    "cp_last": _text("Required on a controlling person's row", "Last name.", [("Smith", "Smith")]),
    "cp_type1": dict(need="Required on a controlling person's row", what="The controlling person's role, "
                     "from the drop-down.", list="CtrlPersonTypes", choices=_words(CP_TYPES),
                     ok=[("Trust - settlor", "CARF804")], fail=[("Owner", "not on the list")]),
    "cp_type2": dict(need=OPTIONAL, what="A second role, if any.", list="CtrlPersonTypes",
                     ok=[("Legal person - ownership", "CARF801")], fail=[]),
    "cp_tax_res": _country("Where the controlling person is resident for tax."),
    "cp_tin": dict(_TIN, need="Required unless CP TIN Unknown"),
    "cp_tin_issuer": _country("Who issued it.", OPTIONAL),
    "cp_tin_unknown": _TIN_UNK,
    "cp_birth": dict(_BIRTH, need="Required on a controlling person's row"),
    "asset": _text(REQUIRED, "The crypto-asset, as its full name or ticker.",
                   [("Bitcoin", "unchanged"), ("ETH", "unchanged")], [("(empty)", "required")]),
    "kind": dict(need=REQUIRED, what="What the transactions were, from the drop-down. One row per user, "
                 "crypto-asset and kind (and sub-type).", list="TxKinds", choices=[k for k, _e, _l in TX_KINDS],
                 ok=[("transfer in", "Transfer in")], fail=[("Buy", "not on the list - Acquired against fiat")]),
    "subtype": dict(need="Required for Transfer in / Transfer out",
                    what="For a transfer, why it happened (Transfer in: airdrop, staking income, mining "
                         "income, crypto loan, from another provider, sale of goods or services, collateral, "
                         "other, unknown; Transfer out: to another provider, crypto loan, purchase of goods or "
                         "services, collateral, other, unknown). For an exchange, optional: staking, crypto "
                         "loan, wrapping, collateral. Empty for a transfer to an unhosted wallet or a retail payment.",
                    list="SubTypes", ok=[("Airdrop", "CARF501")],
                    fail=[("(empty) on a Transfer in", "required - Unknown if you don't know"),
                          ("Airdrop on a Transfer out", "not a Transfer out reason")]),
    "count": _text("Required, except Transfer to unhosted wallet", "How many transactions of this kind in the year.",
                   [("12", "12")], [("1.5", "a whole number"), ("0", "leave the row out")]),
    "amount": _text(REQUIRED, "The total for the year in fiat money, 2 decimals: for an acquisition or disposal "
                    "against fiat, the amount paid or received; otherwise the fair market value, net of "
                    "transaction fees.",
                    [("10,250.5", "10250.50")], [("about 500", "not a number")]),
    "currency": dict(need=REQUIRED, what="Currency of the amount (ISO 4217).", list="Currencies",
                     ok=[("eur", "EUR")], fail=[("Euro", "use the code - EUR")]),
    "units": _text(REQUIRED, "The total number of units of the crypto-asset, up to 6 decimals.",
                   [("0.53470012", "0.534700")], [("half", "not a number")]),
    "valuation": dict(need=OPTIONAL, what="For a transfer or retail payment valued without a market price: "
                      "how the value was set.", list="Valuations", choices=_words(VALUATIONS),
                      ok=[("Book value", "CARF1001")], fail=[]),
}
GUIDE.update(_addr())
GUIDE.update({("cp_" + k): dict(v, need=(v["need"] if v["need"] == OPTIONAL
                                         else "Required on a controlling person's row"))
              for k, v in _addr().items()})

_A = lambda p="": [  # noqa: E731 - the address block
    (p + "addr_cc", "Country Code", (p.upper() + "ADDRESS").replace("CP_", "CP "), 11),
    (p + "street", "Street", None, 22), (p + "building", "Building No.", None, 10),
    (p + "postcode", "Post Code", None, 10), (p + "city", "City", None, 16),
    (p + "addr_more", "More Address Details", None, 22)]

COLUMNS = {
    "Individual": [
        ("user_ref", "User Reference", "USER", 18),
        ("first", "First Name", "INDIVIDUAL", 16), ("last", "Last Name", None, 16),
        ("tax_res", "Tax Residence", None, 12), ("nationality", "Nationality", None, 12),
        ("tin", "TIN", "TIN INFO", 16), ("tin_issuer", "Issued By", None, 10),
        ("tin_unknown", "TIN Unknown", None, 10),
        ("birth", "Birth Date (yyyy-mm-dd)", "BIRTH INFO", 14), ("birth_city", "Birth City", None, 14),
        ("birth_cc", "Birth Country", None, 11),
    ] + _A(),
    "Entity": [
        ("user_ref", "User Reference", "USER", 18),
        ("name", "Name", "ENTITY", 28), ("tax_res", "Tax Residence", None, 12),
        ("tin", "TIN", "TIN INFO", 16), ("tin_issuer", "Issued By", None, 10),
        ("tin_unknown", "TIN Unknown", None, 10),
    ] + _A() + [
        ("cp_first", "First Name", "CONTROLLING PERSON", 16), ("cp_last", "Last Name", None, 16),
        ("cp_type1", "Ctrl. Person Type", None, 22), ("cp_type2", "Ctrl. Person Type 2", None, 22),
        ("cp_tax_res", "Tax Residence", None, 12),
        ("cp_tin", "TIN", "CP TIN INFO", 16), ("cp_tin_issuer", "Issued By", None, 10),
        ("cp_tin_unknown", "TIN Unknown", None, 10),
        ("cp_birth", "Birth Date (yyyy-mm-dd)", "CP BIRTH", 14),
    ] + _A("cp_"),
    "Transactions": [
        ("user_ref", "User Reference", "USER", 18),
        ("asset", "Crypto-Asset", "CRYPTO-ASSET", 16),
        ("kind", "Kind of Transaction", "TRANSACTION", 24), ("subtype", "Sub-type", None, 26),
        ("count", "Number of Transactions", "TOTALS FOR THE YEAR", 13),
        ("amount", "Amount (fiat)", None, 14), ("currency", "Currency", None, 10),
        ("units", "Number of Units", None, 16), ("valuation", "Valuation Method", None, 24),
    ],
}
TITLES = {"Individual": "Individual Crypto-Asset Users", "Entity": "Entity Crypto-Asset Users",
          "Transactions": "Relevant Transactions (totals for the year)"}
SHEET_NOTES = {
    "Individual": "One row per individual user. The User Reference joins the user to their rows on the "
                  "Transactions sheet. Rows 1-3 are headings; data starts on row 4.",
    "Entity": "One row per entity user. For an entity with controlling persons, put the first on the same "
              "row; for each further one add a row under it: repeat the User Reference, leave the entity "
              "columns empty, and fill only the controlling person columns.",
    "Transactions": "One row per user, crypto-asset and kind of transaction (and sub-type), with the totals "
                    "for the year. A user with Bitcoin bought for euros and Bitcoin transferred in as an "
                    "airdrop has two rows. Every user on the Individual and Entity sheets needs at least one "
                    "row here.",
}
LISTS = [
    ("Countries", "Country Codes (ISO 3166-1 alpha-2)", lambda: sorted(ref.COUNTRIES)),
    ("Currencies", "Currency Codes (ISO 4217)", lambda: sorted(ref.CURRENCIES)),
    ("Booleans", "Booleans", lambda: ["TRUE", "FALSE"]),
    ("CtrlPersonTypes", "Controlling Person Types", lambda: _words(CP_TYPES)),
    ("TxKinds", "Kinds of Transaction", lambda: [k for k, _e, _l in TX_KINDS]),
    ("SubTypes", "Sub-types (exchange / transfer in / transfer out)",
     lambda: _words(EXCHANGE_TYPES) + [w for w in _words(TRANSFER_IN_TYPES)
                                       if w not in _words(EXCHANGE_TYPES)]
     + [w for w in _words(TRANSFER_OUT_TYPES) if w not in _words(EXCHANGE_TYPES) + _words(TRANSFER_IN_TYPES)]),
    ("Valuations", "Valuation Methods", lambda: _words(VALUATIONS)),
]
TEXT_KEYS = ("tin", "cp_tin", "user_ref", "postcode", "cp_postcode")


def col_letter(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def layout(sheet):
    return [(col_letter(i + 2), k, h) for i, (k, h, _b, _w) in enumerate(COLUMNS[sheet])]


_SIDE = Side(style="medium")
_BOX = Border(left=_SIDE, right=_SIDE, top=_SIDE, bottom=_SIDE)
_GREY = PatternFill("solid", fgColor="FFF2F2F2")


def build(sample=False):
    """The workbook as bytes: blank, or with the sample rows."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet in SHEETS:
        ws = wb.create_sheet(sheet)
        cols = COLUMNS[sheet]
        last = col_letter(len(cols) + 1)
        ws.column_dimensions["A"].width = 10
        ws["B1"] = "%s  ·  Template v%s (%s)" % (TITLES[sheet], TEMPLATE_VERSION, SCHEMA)
        ws["B1"].font = Font(name="Calibri", bold=True, size=14)
        ws["B1"].alignment = Alignment(horizontal="center")
        ws.merge_cells("B1:%s1" % last)
        ws.row_dimensions[1].height = 22
        ws.row_dimensions[2].height = 20
        ws.row_dimensions[3].height = 32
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
        for i, (key, _h, _b, _w) in enumerate(cols):
            if key in TEXT_KEYS:
                for r in range(FIRST_DATA_ROW, LAST_ROW + 1):
                    ws.cell(r, i + 2).number_format = "@"
        by_list = {}
        for i, (key, _h, _b, _w) in enumerate(cols):
            name = GUIDE[key].get("list")
            if name:
                by_list.setdefault(name, []).append(col_letter(i + 2))
        for name, letters in by_list.items():
            dv = DataValidation(type="list", formula1=name, allow_blank=True)
            for L in letters:
                dv.add("%s%d:%s%d" % (L, FIRST_DATA_ROW, L, LAST_ROW))
            ws.add_data_validation(dv)
        if sample:
            ws.column_dimensions["A"].width = 50
            keys = [k for k, _h, _b, _w in cols]
            for r, row in enumerate(SAMPLE[sheet]):
                note = ws.cell(FIRST_DATA_ROW + r, 1, SAMPLE_NOTES[sheet][r])
                note.font = Font(name="Calibri", size=9, bold=True, color="FF606060")
                note.alignment = Alignment(horizontal="right")
                for key, value in row.items():
                    c = ws.cell(FIRST_DATA_ROW + r, keys.index(key) + 2, value)
                    if key == "amount":
                        c.number_format = "#,##0.00"
    ls = wb.create_sheet("Lists")
    for j, (name, head, values) in enumerate(LISTS):
        L = col_letter(j + 1)
        ls.cell(1, j + 1, head).font = Font(name="Calibri", bold=True, size=11)
        ls.cell(1, j + 1).fill = PatternFill("solid", fgColor="FFD9D9D9")
        vals = values()
        for i, v in enumerate(vals):
            ls.cell(i + 2, j + 1, v)
        ls.column_dimensions[L].width = max(16, min(40, len(head) + 2))
        wb.defined_names[name] = DefinedName(name, attr_text="Lists!$%s$2:$%s$%d" % (L, L, len(vals) + 1))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def column_guide():
    """The CRS Column Guide's shape: [{sheet, note, groups: [{name, columns}]}]."""
    names = {"USER": "User", "INDIVIDUAL": "User", "ENTITY": "User", "TIN INFO": "User",
             "BIRTH INFO": "User", "ADDRESS": "Address", "CONTROLLING PERSON": "Controlling person",
             "CP TIN INFO": "Controlling person", "CP BIRTH": "Controlling person",
             "CP ADDRESS": "Controlling person", "CRYPTO-ASSET": "Transaction",
             "TRANSACTION": "Transaction", "TOTALS FOR THE YEAR": "Totals for the year"}
    out = []
    for sheet in SHEETS:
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
# Made-up users. TINs and references are invented.
SAMPLE = {
    "Individual": [
        dict(user_ref="CUST-0001", first="Elena", last="Petrou", tax_res="GR", nationality="GR",
             tin="000000001", tin_issuer="GR", birth="1986-02-14", birth_city="Athens", birth_cc="GR",
             addr_cc="GR", street="Sample Street", building="10", postcode="11521", city="Athens"),
        dict(user_ref="CUST-0002", first="Marco", last="Bianchi", tax_res="IT", nationality="IT",
             tin_unknown="TRUE", birth="1979-09-03", addr_cc="IT", street="Via Esempio", building="5",
             postcode="20121", city="Milano"),
        dict(user_ref="CUST-0003", first="Anna", last="Schmidt", tax_res="DE",
             tin="00000000002", tin_issuer="DE", birth="1992-11-27", addr_cc="DE", street="Musterstrasse",
             building="7", postcode="10115", city="Berlin", addr_more="3rd floor"),
    ],
    "Entity": [
        dict(user_ref="CUST-0101", name="Example Trading GmbH", tax_res="DE", tin="DE000000003",
             tin_issuer="DE", addr_cc="DE", street="Beispielweg", building="2", postcode="80331",
             city="Muenchen", cp_first="Lukas", cp_last="Weber", cp_type1="Legal person - ownership",
             cp_tax_res="DE", cp_tin="00000000004", cp_tin_issuer="DE", cp_birth="1970-05-08",
             cp_addr_cc="DE", cp_street="Beispielweg", cp_building="2", cp_postcode="80331",
             cp_city="Muenchen"),
        dict(user_ref="CUST-0101", cp_first="Sofia", cp_last="Weber", cp_type1="Legal person - ownership",
             cp_type2="Legal person - senior managing official", cp_tax_res="AT", cp_tin_unknown="TRUE",
             cp_birth="1973-01-21", cp_addr_cc="AT", cp_city="Wien"),
        dict(user_ref="CUST-0102", name="Example Family Trust", tax_res="FR", tin="0000000000005",
             tin_issuer="FR", addr_cc="FR", street="Rue Exemple", building="4", postcode="75001",
             city="Paris", cp_first="Claire", cp_last="Martin", cp_type1="Trust - settlor",
             cp_tax_res="FR", cp_tin="0000000000006", cp_tin_issuer="FR", cp_birth="1965-03-30",
             cp_addr_cc="FR", cp_city="Paris"),
    ],
    "Transactions": [
        dict(user_ref="CUST-0001", asset="Bitcoin", kind="Acquired against fiat", count=4, amount=18250.00,
             currency="EUR", units="0.315000"),
        dict(user_ref="CUST-0001", asset="Bitcoin", kind="Disposed of against fiat", count=1, amount=6100.00,
             currency="EUR", units="0.090000"),
        dict(user_ref="CUST-0001", asset="Ether", kind="Transfer in", subtype="Staking income", count=12,
             amount=420.35, currency="EUR", units="0.142000"),
        dict(user_ref="CUST-0002", asset="Bitcoin", kind="Acquired against crypto", count=2, amount=3500.00,
             currency="EUR", units="0.055000"),
        dict(user_ref="CUST-0002", asset="Ether", kind="Disposed of against crypto", count=2, amount=3500.00,
             currency="EUR", units="1.250000"),
        dict(user_ref="CUST-0003", asset="USDC", kind="Transfer out", subtype="Transfer to another RCASP",
             count=3, amount=9000.00, currency="EUR", units="9750.000000"),
        dict(user_ref="CUST-0003", asset="Ether", kind="Transfer to unhosted wallet", amount=2100.00, currency="EUR",
             units="0.700000"),
        dict(user_ref="CUST-0101", asset="Bitcoin", kind="Acquired against fiat", subtype="Collateral", count=1,
             amount=250000.00, currency="EUR", units="4.100000"),
        dict(user_ref="CUST-0102", asset="Solana", kind="Transfer in", subtype="Airdrop", count=1, amount=150.00,
             currency="EUR", units="1.000000", valuation="Reasonable estimate by RCASP"),
        dict(user_ref="CUST-0102", asset="Bitcoin", kind="Retail payment", count=3, amount=60500.00,
             currency="EUR", units="1.000000"),
    ],
}
SAMPLE_NOTES = {
    "Individual": ["Greek resident - full details", "Italian resident - TIN could not be obtained",
                   "German resident - extra address details"],
    "Entity": ["German company with 2 controlling persons", "  ... 2nd controlling person (2 roles)",
               "French trust - settlor"],
    "Transactions": ["Bought Bitcoin for euros", "Sold Bitcoin for euros", "Ether staking income (transfer in)",
                     "Swapped Ether for Bitcoin - Bitcoin side", "  ... Ether side",
                     "USDC moved to another provider", "Ether to a wallet not held with a provider",
                     "Company - Bitcoin bought, as collateral", "Trust - Solana airdrop, valued by estimate",
                     "Trust - retail payments over USD 50,000"],
}
