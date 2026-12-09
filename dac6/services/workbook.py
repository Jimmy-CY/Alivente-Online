"""dac6.services.workbook - RA63, 9 Dec 2026. The DAC6 workbook.

ONE WORKBOOK PER ARRANGEMENT. The intermediary (the Reporting FI chosen when
the disclosure is started) fills it in and uploads it; the app writes the
EU DAC6 XML Schema v4.04 file from it (RA64).

One list of columns (COLUMNS) builds the blank workbook, the sample and the
Column Guide - as dac8.services.workbook, in the CRS workbook's look: a title
on row 1, coloured group bands on row 2, headings on row 3, data from row 4,
column A for notes, panes frozen at C4, a Lists sheet behind the drop-downs.

Sheets:
    Arrangement           - ONE row (row 4): the arrangement, the reason, the
                            value, the Member States, the description and
                            national provisions, the main benefit test, and
                            the intermediary's link to the country and role.
    Hallmarks             - one row per hallmark that applies.
    Taxpayers             - one row per relevant taxpayer (individual or
                            organisation). The Taxpayer Reference joins
                            associated enterprises to it.
    Associated Enterprises- one row each, naming its taxpayer.
    Intermediaries        - the OTHER intermediaries involved.
    Affected Persons      - anyone else likely to be affected.
    Ownership Chart       - optional: one row per entity or person, with the
                            Node Reference of the one above it (empty = top).

Where the schema allows it, "Unknown" is accepted for a person's first name,
date and place of birth, tax residence and TIN (EU rule BR_UI_025), and for
the implementing date and the value.
"""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from crs.services import reference_data as ref

TEMPLATE_VERSION = "1"
SCHEMA = "EU DAC6 XML Schema v4.04"
FIRST_DATA_ROW = 4
LAST_ROW = 500
SHEETS = ("Arrangement", "Hallmarks", "Taxpayers", "Associated Enterprises", "Intermediaries",
          "Affected Persons", "Ownership Chart")
SINGLE_ROW = ("Arrangement",)

REQUIRED = "Required"
OPTIONAL = "Optional"
UNKNOWN = "Unknown"

# Workbook words -> schema codes.
REASONS = [("DAC6701", "Made available for implementation"), ("DAC6702", "Ready for implementation"),
           ("DAC6703", "First step in implementation"), ("DAC6704", "Aid, assistance or advice given")]
NEXUS = [("INEXa", "Tax resident there"), ("INEXb", "Permanent establishment there"),
         ("INEXc", "Incorporated or governed by its law"),
         ("INEXd", "Registered with a professional association there")]
CAPACITIES = [("DAC61101", "Designer / promoter / implementer"), ("DAC61102", "Service provider / assistant")]
PERSON_TYPES = ["Individual", "Organisation"]
CHART_TYPES = PERSON_TYPES + ["Void"]
EU_STATES = ["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE",
             "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"]
LANGUAGES = ["EN", "EL", "DE", "FR", "IT", "ES", "NL", "PT", "PL", "RO", "BG", "CS", "DA", "ET", "FI",
             "HR", "HU", "LT", "LV", "MT", "SK", "SL", "SV", "GA"]

# The 26 hallmarks the schema codes, as fallback when the table is empty
# (dac6_seed not run yet). Normally the Lists sheet takes the ACTIVE ones
# from dac6.models.Dac6Hallmark.
HALLMARK_LABELS = ["A1", "A2a", "A2b", "A3", "B1", "B2", "B3", "C1a", "C1b(i)", "C1b(ii)", "C1c", "C1d",
                   "C2", "C3", "C4", "D1a", "D1b", "D1c", "D1d", "D1e", "D1f", "D1 Other", "D2", "E1",
                   "E2", "E3"]


def _words(pairs):
    return [w for _c, w in pairs]


def hallmark_labels():
    try:
        from dac6.models import Dac6Hallmark
        labels = list(Dac6Hallmark.objects.filter(is_active=True).values_list("label", flat=True))
    except Exception:  # no table yet (first migrate) - the schema's own list
        labels = []
    return labels or list(HALLMARK_LABELS)


BAND = {
    "ARRANGEMENT": "FFBDD7EE", "VALUE": "FFF8CBAD", "OUR DISCLOSURE": "FFC6EFCE", "TEXT": "FFFFE699",
    "HALLMARK": "FFBDD7EE", "REFERENCE": "FFBDD7EE", "WHO": "FFC6EFCE", "BIRTH": "FFFCE4D6",
    "TAX": "FFFFE699", "ADDRESS": "FFE4D9F1", "CONTACT": "FFE2EFDA", "MARKETABLE": "FFF8CBAD",
    "ROLE": "FFFFD1DC", "CHART": "FFBDD7EE", "INVESTMENT": "FFF8CBAD",
}


def _text(need, what, ok, fail=()):
    return dict(need=need, what=what, ok=list(ok), fail=list(fail))


def _country(what, need=REQUIRED, unknown=False):
    return dict(need=need, what=what + " Two-letter ISO country code." + (" Or Unknown." if unknown else ""),
                list="CountriesUnknown" if unknown else "Countries",
                ok=[("cy", "CY")] + ([("unknown", "Unknown")] if unknown else []),
                fail=[("Cyprus", "use the code - CY")])


def _bool(what):
    return dict(need=OPTIONAL, what=what + " TRUE or FALSE; empty means FALSE.", list="Booleans",
                ok=[("yes", "TRUE"), ("(empty)", "FALSE")], fail=[("maybe", "TRUE or FALSE")])


def _date(need, what, unknown=True):
    return _text(need, what + " yyyy-mm-dd; other common formats are tidied." + (" Or Unknown." if unknown else ""),
                 [("14/03/2026", "2026-03-14")] + ([("unknown", "Unknown")] if unknown else []),
                 [("March 2026", "a full date")])


_IF_IND = "Required for an individual"
_IF_ORG = "Required for an organisation"

PERSON_GUIDE = {
    "ptype": dict(need=REQUIRED, what="Individual or Organisation.", list="PersonTypes", choices=PERSON_TYPES,
                  ok=[("organisation", "Organisation")], fail=[("Company", "Individual or Organisation")]),
    "org_name": _text(_IF_ORG, "Full legal name, with its legal form (Ltd, GmbH...).",
                      [("Example Holdings Ltd", "unchanged")], [("(empty) for an organisation", "required")]),
    "first": _text(_IF_IND, "First name - or Unknown.", [("Μαρία", "Maria"), ("unknown", "Unknown")],
                   [("(empty) for an individual", "required, or Unknown")]),
    "last": _text(_IF_IND, "Last name.", [("O'Brien", "OBrien")], [("(empty) for an individual", "required")]),
    "birth_date": _date(_IF_IND, "Date of birth."),
    "birth_place": _text(_IF_IND, "Town of birth - or Unknown.", [("Limassol", "unchanged")],
                         [("(empty) for an individual", "required, or Unknown")]),
    "res_cc": _country("Where resident for tax. Several: separate with commas (CY, GR).", unknown=True),
    "tin": _text(OPTIONAL, "Tax Identification Number - or Unknown.", [("12345678X", "unchanged")]),
    "tin_issuer": _country("Country that issued the TIN.", OPTIONAL),
    "addr_cc": _country("Country of the address - required when any address part is given.", OPTIONAL),
    "street": _text(OPTIONAL, "Street.", [("Makariou Avenue", "unchanged")]),
    "building": _text(OPTIONAL, "Building number.", [("12", "12")]),
    "suite": _text(OPTIONAL, "Building name, office or suite.", [("Q Merito Building, Office 601", "unchanged")]),
    "floor": _text(OPTIONAL, "Floor.", [("6th", "unchanged")]),
    "district": _text(OPTIONAL, "District.", [("Engomi", "unchanged")]),
    "pob": _text(OPTIONAL, "P.O. Box.", [("1234", "unchanged")]),
    "postcode": _text(OPTIONAL, "Post code.", [("1065", "1065")]),
    "city": _text("Required when any address part is given", "Town or city - every address needs one "
                  "(EU rule BR_UI_011).", [("Nicosia", "unchanged")], [("a street but no city", "give the city")]),
    "email": _text(OPTIONAL, "Email address.", [("info@example.com", "unchanged")], [("info@", "not an email")]),
}

GUIDE = {
    # Arrangement
    "arr_name": _text(REQUIRED, "A short name for the arrangement (up to 400 characters).",
                      [("Intra-group financing via Cyprus", "unchanged")], [("(empty)", "required")]),
    "marketable": _bool("A marketable arrangement - designed and marketed ready for use, without "
                        "substantial customisation. Can't change later (EU rule BR_IMP_016)."),
    "initial_ma": _bool("The first report of a marketable arrangement - the structure only, taxpayers "
                        "optional. Only with Marketable TRUE (EU rule BR_IMP_017)."),
    "implementing_date": _date(REQUIRED, "The date the first step in implementing it was (or will be) made."),
    "reason": dict(need=REQUIRED, what="What started the 30 days.", list="Reasons", choices=_words(REASONS),
                   ok=[("ready for implementation", "Ready for implementation")], fail=[("Signed", "not on the list")]),
    "amount": _text(REQUIRED, "The value of the arrangement in whole units - or Unknown.",
                    [("2,500,000", "2500000"), ("unknown", "Unknown")], [("2.5m", "not a number")]),
    "currency": dict(need="Required with an amount", what="Currency of the value (ISO 4217) - EU rule BR_UI_029.",
                     list="Currencies", ok=[("eur", "EUR")], fail=[("Euro", "use the code - EUR")]),
    "member_states": _text(REQUIRED, "Every EU Member State concerned: the taxpayers' and any other likely to be "
                           "affected. Codes, separated by commas.", [("cy, de", "CY, DE")],
                           [("US", "EU Member States only"), ("CY, CY", "each once")]),
    "main_benefit": _bool("The main benefit test is met: a main benefit of the arrangement is a tax advantage. "
                          "Hallmarks A, B, C1b(i), C1c and C1d need it (EU rule BR_UI_005)."),
    "language": dict(need=OPTIONAL, what="Language of the text (ISO 639-1). Empty: the country's default (EN).",
                     list="Languages", ok=[("el", "EL")], fail=[("Greek", "use the code - EL")]),
    "nexus": dict(need=REQUIRED, what="Our link to the country we report to - why we file there.", list="Nexus",
                  choices=_words(NEXUS), ok=[("Tax resident there", "INEXa")], fail=[("Cyprus", "not on the list")]),
    "our_capacity": dict(need=OPTIONAL, what="Our role in the arrangement.", list="Capacities",
                         choices=_words(CAPACITIES), ok=[("Service provider / assistant", "DAC61102")], fail=[]),
    "description": _text(REQUIRED, "What the arrangement is and how it works, in plain text (up to 4,000 "
                         "characters).", [("(text)", "unchanged")], [("(empty)", "required"),
                                                                    ("over 4,000 characters", "continue it in the next column")]),
    "description_2": _text(OPTIONAL, "The description, continued (up to 4,000 more).", [("(text)", "unchanged")]),
    "provisions": _text(REQUIRED, "The national tax provisions the arrangement is based on (up to 4,000 "
                        "characters).", [("Cyprus Income Tax Law, s.9(1)(l) (NID)", "unchanged")],
                        [("(empty)", "required")]),
    "provisions_2": _text(OPTIONAL, "The national provisions, continued.", [("(text)", "unchanged")]),
    "d1_other": _text("Required with hallmark D1 Other", "Why D1 Other applies. Only with D1 Other "
                      "(EU rule BR_UI_007).", [("(text)", "unchanged")],
                      [("text without D1 Other", "remove it, or add the hallmark")]),
    # Hallmarks
    "hallmark": dict(need=REQUIRED, what="A hallmark that applies - one per row, each once.", list="Hallmarks",
                     ok=[("c1d", "C1d")], fail=[("C1", "pick the exact one - C1a, C1b(i)...")]),
    # Taxpayers, associated enterprises
    "tp_ref": _text(REQUIRED, "Your own short reference for the taxpayer (T1, T2...). Associated enterprises "
                    "name their taxpayer with it.", [("T1", "unchanged")],
                    [("(empty)", "required"), ("T1 twice", "each taxpayer once")]),
    "tp_impl_date": _date("Required for a marketable arrangement", "For a marketable arrangement: the date this "
                          "taxpayer's first step was (or will be) made (EU rule BR_MA_007)."),
    "ae_of": _text(REQUIRED, "The Taxpayer Reference of the taxpayer it's associated with.", [("T1", "unchanged")],
                   [("T9", "no such taxpayer on the Taxpayers sheet")]),
    "ae_affected": _bool("It is also an affected person."),
    # Intermediaries
    "im_capacity": dict(need=OPTIONAL, what="Its role.", list="Capacities", choices=_words(CAPACITIES),
                        ok=[("Designer / promoter / implementer", "DAC61101")], fail=[]),
    "im_exempt": _bool("Exempt from reporting (e.g. legal professional privilege)."),
    "im_exempt_states": _text("Required when Exempt", "Where it is exempt - Member State codes, with commas.",
                              [("de, fr", "DE, FR")], [("US", "EU Member States only")]),
    # Ownership chart
    "node_ref": _text(REQUIRED, "Your own reference for this box of the chart (N1, N2...).", [("N1", "unchanged")],
                      [("N1 twice", "each once")]),
    "parent_ref": _text(OPTIONAL, "The Node Reference of the box above it. Empty for the top - the relevant "
                        "taxpayer, or Void when two boxes share the top. Up to 5 levels (EU rule BR_AC_007).",
                        [("N1", "unchanged")], [("N9", "no such node"), ("a loop", "a box can't be above itself")]),
    "ownership": _text(OPTIONAL, "Percentage owned by the box above, a whole number 0-100. Not for the top box.",
                       [("100", "100"), ("33.3", "33")], [("120", "0 to 100")]),
    "invest_amount": _text(OPTIONAL, "Amount invested in it, whole units. Not for the top box.",
                           [("1,000,000", "1000000")], [("1m", "not a number")]),
    "invest_currency": dict(need="Required with an amount", what="Currency of the investment.", list="Currencies",
                            ok=[("eur", "EUR")], fail=[]),
    "other_info": _text(OPTIONAL, "Its role and the link to the box above (shareholder, lender, trustee...).",
                        [("(text)", "unchanged")]),
}
GUIDE.update(PERSON_GUIDE)
CHART_TYPE = dict(PERSON_GUIDE["ptype"], what="Individual, Organisation - or Void for an empty top box "
                  "when two boxes share the top (EU rule BR_AC_008). No intermediaries in the chart.",
                  list="ChartTypes", choices=CHART_TYPES)


def _person(band="WHO"):
    return [
        ("ptype", "Individual or Organisation", band, 14),
        ("org_name", "Organisation Name", None, 28), ("first", "First Name", None, 14),
        ("last", "Last Name", None, 14),
        ("birth_date", "Birth Date (yyyy-mm-dd)", "BIRTH", 13), ("birth_place", "Birth Place", None, 14),
        ("res_cc", "Tax Residence", "TAX", 12), ("tin", "TIN", None, 16), ("tin_issuer", "TIN Issued By", None, 10),
        ("addr_cc", "Country", "ADDRESS", 10), ("street", "Street", None, 20), ("building", "Building No.", None, 9),
        ("suite", "Building Name / Office", None, 22), ("floor", "Floor", None, 8), ("district", "District", None, 12),
        ("pob", "P.O. Box", None, 9), ("postcode", "Post Code", None, 9), ("city", "City", None, 14),
        ("email", "Email", "CONTACT", 22),
    ]


COLUMNS = {
    "Arrangement": [
        ("arr_name", "Arrangement Name", "ARRANGEMENT", 30), ("marketable", "Marketable", None, 11),
        ("initial_ma", "First Report of a Marketable Arrangement", None, 15),
        ("implementing_date", "Implementing Date (yyyy-mm-dd)", None, 14), ("reason", "Reason for Reporting", None, 28),
        ("member_states", "Member States Concerned", None, 16), ("main_benefit", "Main Benefit Test Met", None, 12),
        ("amount", "Value", "VALUE", 14), ("currency", "Currency", None, 9),
        ("nexus", "Our Link to the Reporting Country", "OUR DISCLOSURE", 28),
        ("our_capacity", "Our Role", None, 28), ("language", "Language", None, 9),
        ("description", "Description", "TEXT", 60), ("description_2", "Description (continued)", None, 30),
        ("provisions", "National Provisions", None, 40), ("provisions_2", "National Provisions (continued)", None, 30),
        ("d1_other", "D1 Other Information", None, 30),
    ],
    "Hallmarks": [("hallmark", "Hallmark", "HALLMARK", 16)],
    "Taxpayers": [("tp_ref", "Taxpayer Reference", "REFERENCE", 12)] + _person()
    + [("tp_impl_date", "Implementing Date for this Taxpayer", "MARKETABLE", 16)],
    "Associated Enterprises": [("ae_of", "Associated With (Taxpayer Ref.)", "REFERENCE", 14)] + _person()
    + [("ae_affected", "Also Affected", "ROLE", 10)],
    "Intermediaries": _person() + [("im_capacity", "Role", "ROLE", 28), ("im_exempt", "Exempt", None, 9),
                                   ("im_exempt_states", "Exempt In", None, 12)],
    "Affected Persons": _person(),
    "Ownership Chart": [("node_ref", "Node Reference", "CHART", 11), ("parent_ref", "Above It (Node Ref.)", None, 12)]
    + [(k, h, b, w) if k != "ptype" else ("chart_type", "Individual, Organisation or Void", b, 16)
       for k, h, b, w in _person()]
    + [("ownership", "Ownership %", "INVESTMENT", 10), ("invest_amount", "Amount Invested", None, 14),
       ("invest_currency", "Currency", None, 9), ("other_info", "Role and Link", None, 36)],
}
GUIDE["chart_type"] = CHART_TYPE

TITLES = {
    "Arrangement": "The Arrangement", "Hallmarks": "Hallmarks", "Taxpayers": "Relevant Taxpayers",
    "Associated Enterprises": "Associated Enterprises", "Intermediaries": "Other Intermediaries",
    "Affected Persons": "Other Affected Persons", "Ownership Chart": "Arrangement Chart (optional)",
}
SHEET_NOTES = {
    "Arrangement": "ONE arrangement per workbook: fill row 4 only. We (the intermediary filing) are the Reporting "
                   "FI picked when the disclosure is started - we are not entered here.",
    "Hallmarks": "One row per hallmark that applies, each once. Hallmarks A, B, C1b(i), C1c and C1d need "
                 "'Main Benefit Test Met' TRUE on the Arrangement sheet; D1 Other needs 'D1 Other Information'.",
    "Taxpayers": "One row per relevant taxpayer. At least one is required, except in the first report of a "
                 "marketable arrangement. Give each a Taxpayer Reference (T1, T2...).",
    "Associated Enterprises": "One row per associated enterprise of a taxpayer - in Cyprus, its direct "
                              "shareholders. Name the taxpayer by its Taxpayer Reference.",
    "Intermediaries": "The OTHER intermediaries involved in the arrangement - not us.",
    "Affected Persons": "Anyone else likely to be affected by the arrangement.",
    "Ownership Chart": "Optional, and not used for a marketable arrangement. One row per box: the top is the "
                       "relevant taxpayer (Above It empty), or Void when two boxes share the top; each other box "
                       "names the box above it. Up to 5 levels; no intermediaries; nobody twice in one branch.",
}


def lists():
    return [
        ("Countries", "Country Codes (ISO 3166-1 alpha-2)", sorted(ref.COUNTRIES)),
        ("CountriesUnknown", "Country Codes, or Unknown", sorted(ref.COUNTRIES) + [UNKNOWN]),
        ("Currencies", "Currency Codes (ISO 4217)", sorted(ref.CURRENCIES)),
        ("Booleans", "Booleans", ["TRUE", "FALSE"]),
        ("Reasons", "Reasons for Reporting", _words(REASONS)),
        ("Nexus", "Links to the Reporting Country", _words(NEXUS)),
        ("Capacities", "Roles", _words(CAPACITIES)),
        ("Languages", "Languages (ISO 639-1)", LANGUAGES),
        ("Hallmarks", "Hallmarks", hallmark_labels()),
        ("PersonTypes", "Individual or Organisation", PERSON_TYPES),
        ("ChartTypes", "Chart Box Types", CHART_TYPES),
    ]


TEXT_KEYS = ("tin", "postcode", "pob", "building", "tp_ref", "ae_of", "node_ref", "parent_ref")
LONG_KEYS = ("arr_name", "description", "description_2", "provisions", "provisions_2", "d1_other", "other_info")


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
    """The workbook as bytes: blank, or with the sample arrangement."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet in SHEETS:
        ws = wb.create_sheet(sheet)
        cols = COLUMNS[sheet]
        last = col_letter(len(cols) + 1)
        ws.column_dimensions["A"].width = 10
        ws["B1"] = "%s  ·  DAC6 Template v%s (%s)" % (TITLES[sheet], TEMPLATE_VERSION, SCHEMA)
        ws["B1"].font = Font(name="Calibri", bold=True, size=14)
        ws["B1"].alignment = Alignment(horizontal="left" if len(cols) < 3 else "center")
        if len(cols) > 1:
            ws.merge_cells("B1:%s1" % last)
        ws.row_dimensions[1].height = 22
        ws.row_dimensions[2].height = 20
        ws.row_dimensions[3].height = 44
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
        ws.freeze_panes = "C4" if len(cols) > 1 else "B4"
        last_row = FIRST_DATA_ROW if sheet in SINGLE_ROW else LAST_ROW
        for i, (key, _h, _b, _w) in enumerate(cols):
            for r in range(FIRST_DATA_ROW, last_row + 1):
                if key in TEXT_KEYS:
                    ws.cell(r, i + 2).number_format = "@"
                if key in LONG_KEYS:
                    ws.cell(r, i + 2).alignment = Alignment(wrap_text=True, vertical="top")
        if sheet in SINGLE_ROW:
            ws.row_dimensions[FIRST_DATA_ROW].height = 150
            for i in range(len(cols)):
                c = ws.cell(FIRST_DATA_ROW, i + 2)
                c.border = Border(bottom=Side(style="thin"))
                if not c.alignment.wrap_text:
                    c.alignment = Alignment(vertical="top")
        by_list = {}
        for i, (key, _h, _b, _w) in enumerate(cols):
            name = GUIDE[key].get("list")
            if name:
                by_list.setdefault(name, []).append(col_letter(i + 2))
        for name, letters in by_list.items():
            dv = DataValidation(type="list", formula1=name, allow_blank=True)
            for L in letters:
                dv.add("%s%d:%s%d" % (L, FIRST_DATA_ROW, L, last_row))
            ws.add_data_validation(dv)
        if sample:
            ws.column_dimensions["A"].width = 40
            keys = [k for k, _h, _b, _w in cols]
            for r, row in enumerate(SAMPLE[sheet]):
                note = ws.cell(FIRST_DATA_ROW + r, 1, SAMPLE_NOTES[sheet][r])
                note.font = Font(name="Calibri", size=9, bold=True, color="FF606060")
                note.alignment = Alignment(horizontal="right", vertical="top", wrap_text=True)
                for key, value in row.items():
                    c = ws.cell(FIRST_DATA_ROW + r, keys.index(key) + 2, value)
                    if key in ("amount", "invest_amount") and isinstance(value, (int, float)):
                        c.number_format = "#,##0"
    ls = wb.create_sheet("Lists")
    for j, (name, head, vals) in enumerate(lists()):
        L = col_letter(j + 1)
        ls.cell(1, j + 1, head).font = Font(name="Calibri", bold=True, size=11)
        ls.cell(1, j + 1).fill = PatternFill("solid", fgColor="FFD9D9D9")
        for i, v in enumerate(vals):
            ls.cell(i + 2, j + 1, v)
        ls.column_dimensions[L].width = max(16, min(40, len(head) + 2))
        wb.defined_names[name] = DefinedName(name, attr_text="Lists!$%s$2:$%s$%d" % (L, L, len(vals) + 1))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


_GROUP_NAMES = {
    "ARRANGEMENT": "The arrangement", "VALUE": "Value", "OUR DISCLOSURE": "Our disclosure",
    "TEXT": "Description and provisions", "HALLMARK": "Hallmark", "REFERENCE": "Reference",
    "WHO": "Who", "BIRTH": "Who", "TAX": "Who", "ADDRESS": "Address", "CONTACT": "Address",
    "MARKETABLE": "Marketable arrangement", "ROLE": "Role", "CHART": "Chart",
    "INVESTMENT": "Investment",
}


def column_guide():
    """The CRS Column Guide's shape: [{sheet, note, groups: [{name, columns}]}]."""
    hl = hallmark_labels()
    out = []
    for sheet in SHEETS:
        groups, band = [], None
        for i, (key, head, b, _w) in enumerate(COLUMNS[sheet]):
            band = b or band
            g = _GROUP_NAMES[band]
            if not groups or groups[-1]["name"] != g:
                groups.append({"name": g, "columns": []})
            entry = {k: v for k, v in GUIDE[key].items() if k != "list"}
            if key == "hallmark":
                entry["choices"] = hl
            entry.update(key=key, letter=col_letter(i + 2), heading=head,
                         required=entry["need"] == REQUIRED)
            groups[-1]["columns"].append(entry)
        out.append({"sheet": sheet, "note": SHEET_NOTES[sheet], "groups": groups,
                    "column_a": "Column A is yours for notes - the system ignores it."})
    return out


# ---------------------------------------------------------------- sample
# A made-up arrangement. Names, TINs and addresses are invented.
_DESC = ("Example Holdings GmbH (Germany) finances its German operating subsidiary through a newly formed Cyprus "
         "subsidiary, Example Finance (Cyprus) Ltd. Example Holdings contributes EUR 2,500,000 of new equity to "
         "Example Finance, which lends the same amount to Example Operations GmbH at 6% a year. Example "
         "Operations deducts the interest in Germany. Example Finance is taxed in Cyprus on the interest but "
         "claims the notional interest deduction on its new equity, so its effective tax on the interest is "
         "low. We, as the Cyprus bank, opened the accounts, arranged the loan transfers and advised on the "
         "documentation.")
SAMPLE = {
    "Arrangement": [dict(
        arr_name="Intra-group financing of a German subsidiary through a Cyprus finance company",
        marketable="FALSE", initial_ma="FALSE", implementing_date="2026-11-02",
        reason="Aid, assistance or advice given", member_states="CY, DE", main_benefit="TRUE",
        amount=2500000, currency="EUR", nexus="Tax resident there", our_capacity="Service provider / assistant",
        language="EN", description=_DESC,
        provisions="Cyprus Income Tax Law 118(I)/2002, section 9B (notional interest deduction); German "
                   "Income Tax Act section 4h and Corporate Income Tax Act section 8a (interest deduction).")],
    "Hallmarks": [dict(hallmark="C1d"), dict(hallmark="E3")],
    "Taxpayers": [
        dict(tp_ref="T1", ptype="Organisation", org_name="Example Holdings GmbH", res_cc="DE", tin="DE000000101",
             tin_issuer="DE", addr_cc="DE", street="Beispielstrasse", building="10", postcode="60311",
             city="Frankfurt am Main", email="tax@example-holdings.test"),
        dict(tp_ref="T2", ptype="Organisation", org_name="Example Finance (Cyprus) Ltd", res_cc="CY",
             tin="12000001X", tin_issuer="CY", addr_cc="CY", street="Sample Avenue", building="5",
             suite="Sample Tower, Office 301", floor="3rd", postcode="1066", city="Nicosia"),
    ],
    "Associated Enterprises": [
        dict(ae_of="T1", ptype="Individual", first="Lukas", last="Beispiel", birth_date="1968-05-08",
             birth_place="Hamburg", res_cc="DE", tin="00000000102", tin_issuer="DE", addr_cc="DE",
             city="Frankfurt am Main", ae_affected="FALSE"),
        dict(ae_of="T2", ptype="Organisation", org_name="Example Holdings GmbH", res_cc="DE", tin="DE000000101",
             tin_issuer="DE", addr_cc="DE", city="Frankfurt am Main", ae_affected="FALSE"),
    ],
    "Intermediaries": [
        dict(ptype="Organisation", org_name="Example Tax Advisers LLC", res_cc="CY", tin="12000002Y", tin_issuer="CY",
             addr_cc="CY", street="Example Street", building="22", postcode="3030", city="Limassol",
             im_capacity="Designer / promoter / implementer", im_exempt="FALSE"),
    ],
    "Affected Persons": [
        dict(ptype="Organisation", org_name="Example Operations GmbH", res_cc="DE", tin="DE000000103",
             tin_issuer="DE", addr_cc="DE", street="Musterweg", building="3", postcode="80331", city="Muenchen"),
    ],
    "Ownership Chart": [
        dict(node_ref="N1", chart_type="Organisation", org_name="Example Holdings GmbH", res_cc="DE",
             tin="DE000000101", tin_issuer="DE", other_info="Parent company - the relevant taxpayer."),
        dict(node_ref="N2", parent_ref="N1", chart_type="Organisation", org_name="Example Finance (Cyprus) Ltd",
             res_cc="CY", tin="12000001X", tin_issuer="CY", ownership=100, invest_amount=2500000,
             invest_currency="EUR", other_info="Wholly owned; funded with new equity; lends to N3."),
        dict(node_ref="N3", parent_ref="N1", chart_type="Organisation", org_name="Example Operations GmbH",
             res_cc="DE", tin="DE000000103", tin_issuer="DE", ownership=100,
             other_info="Wholly owned operating company; borrows EUR 2,500,000 from N2 at 6%."),
    ],
}
SAMPLE_NOTES = {
    "Arrangement": ["Bespoke arrangement - we advised and assisted"],
    "Hallmarks": ["Preferential regime (NID) - needs the main benefit test", "Transfer of functions"],
    "Taxpayers": ["German parent", "Cyprus finance company"],
    "Associated Enterprises": ["T1's shareholder (individual)", "T2's shareholder (its parent)"],
    "Intermediaries": ["The tax advisers who designed it"],
    "Affected Persons": ["The German borrower"],
    "Ownership Chart": ["Top - the relevant taxpayer", "  ... its Cyprus finance company", "  ... its German operating company"],
}
