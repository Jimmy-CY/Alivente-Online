"""
crs.services.reference_data — Validation enumerations.

These are exact copies of the picklist values in the Lists sheet of
CRS_Design_v3.xlsx, embedded here as frozensets for fast O(1) membership
checks during parsing. If the template's Lists sheet is ever updated,
re-extract these and update this module to match.

  COUNTRIES         — 249 ISO 3166-1 alpha-2 country codes.
  CURRENCIES        — 178 ISO 4217 currency codes.
  ACCOUNT_TYPES     — IBAN, OBAN, ISIN, OSIN, Other.
  BOOLEANS          — TRUE, FALSE.
  ACCT_HOLDER_TYPES — CRS101, CRS102, CRS103.
  CTRL_PERSON_TYPES — CRS801..CRS813.
  IN_TYPES          — TIN, GIIN, EIN, BRN, LEI, Other.
"""

COUNTRIES = frozenset([
    "AD", "AE", "AF", "AG", "AI", "AL", "AM", "AO", "AQ", "AR",
    "AS", "AT", "AU", "AW", "AX", "AZ", "BA", "BB", "BD", "BE",
    "BF", "BG", "BH", "BI", "BJ", "BL", "BM", "BN", "BO", "BQ",
    "BR", "BS", "BT", "BV", "BW", "BY", "BZ", "CA", "CC", "CD",
    "CF", "CG", "CH", "CI", "CK", "CL", "CM", "CN", "CO", "CR",
    "CU", "CV", "CW", "CX", "CY", "CZ", "DE", "DJ", "DK", "DM",
    "DO", "DZ", "EC", "EE", "EG", "EH", "ER", "ES", "ET", "FI",
    "FJ", "FK", "FM", "FO", "FR", "GA", "GB", "GD", "GE", "GF",
    "GG", "GH", "GI", "GL", "GM", "GN", "GP", "GQ", "GR", "GS",
    "GT", "GU", "GW", "GY", "HK", "HM", "HN", "HR", "HT", "HU",
    "ID", "IE", "IL", "IM", "IN", "IO", "IQ", "IR", "IS", "IT",
    "JE", "JM", "JO", "JP", "KE", "KG", "KH", "KI", "KM", "KN",
    "KP", "KR", "KW", "KY", "KZ", "LA", "LB", "LC", "LI", "LK",
    "LR", "LS", "LT", "LU", "LV", "LY", "MA", "MC", "MD", "ME",
    "MF", "MG", "MH", "MK", "ML", "MM", "MN", "MO", "MP", "MQ",
    "MR", "MS", "MT", "MU", "MV", "MW", "MX", "MY", "MZ", "NA",
    "NC", "NE", "NF", "NG", "NI", "NL", "NO", "NP", "NR", "NU",
    "NZ", "OM", "PA", "PE", "PF", "PG", "PH", "PK", "PL", "PM",
    "PN", "PR", "PS", "PT", "PW", "PY", "QA", "RE", "RO", "RS",
    "RU", "RW", "SA", "SB", "SC", "SD", "SE", "SG", "SH", "SI",
    "SJ", "SK", "SL", "SM", "SN", "SO", "SR", "SS", "ST", "SV",
    "SX", "SY", "SZ", "TC", "TD", "TF", "TG", "TH", "TJ", "TK",
    "TL", "TM", "TN", "TO", "TR", "TT", "TV", "TW", "TZ", "UA",
    "UG", "UM", "US", "UY", "UZ", "VA", "VC", "VE", "VG", "VI",
    "VN", "VU", "WF", "WS", "YE", "YT", "ZA", "ZM", "ZW",
])

CURRENCIES = frozenset([
    "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM",
    "BBD", "BDT", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD",
    "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHE", "CHF", "CHW", "CLF",
    "CLP", "CNY", "COP", "COU", "CRC", "CUP", "CVE", "CZK", "DJF", "DKK",
    "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL",
    "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF",
    "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES",
    "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP",
    "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT",
    "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN", "NAD",
    "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP",
    "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD",
    "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS", "SRD", "SSP", "STN",
    "SVC", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD",
    "TWD", "TZS", "UAH", "UGX", "USD", "USN", "UYI", "UYU", "UYW", "UZS",
    "VED", "VES", "VND", "VUV", "WST", "XAD", "XAF", "XAG", "XAU", "XBA",
    "XBB", "XBC", "XBD", "XCD", "XCG", "XDR", "XOF", "XPD", "XPF", "XPT",
    "XSU", "XTS", "XUA", "XXX", "YER", "ZAR", "ZMW", "ZWG",
])

ACCOUNT_TYPES = frozenset([
    "IBAN", "OBAN", "ISIN", "OSIN", "Other",
])

BOOLEANS = frozenset([
    "TRUE", "FALSE",
])

ACCT_HOLDER_TYPES = frozenset([
    "CRS101",  # Passive NFE with one or more Reportable Controlling Persons
    "CRS102",  # CRS Reportable Person (the entity itself)
    "CRS103",  # Passive NFE that is itself a CRS Reportable Person
])

CTRL_PERSON_TYPES = frozenset([
    "CRS801", "CRS802", "CRS803",                       # legal person: ownership / other / senior managing
    "CRS804", "CRS805", "CRS806", "CRS807", "CRS808",   # legal arrangement — trust
    "CRS809", "CRS810", "CRS811", "CRS812", "CRS813",   # legal arrangement — other
])

IN_TYPES = frozenset([
    "TIN", "GIIN", "EIN", "BRN", "LEI", "Other",
])


# ---------------------------------------------------------------------------
# RA41, 3 Dec 2026 - workbook template v3 (CRS XML Schema v3.0).
# The new columns take plain words in the workbook; each maps to the OECD
# code written in the XML. "Not known" maps to the schema's transitional
# "not reported" code and is listed as a warning on the submission page.
# ---------------------------------------------------------------------------
NOT_KNOWN = "Not known"

# Account Number Type gains the e-money product (v3: OECD606).
ACCOUNT_TYPES_V3 = ACCOUNT_TYPES | frozenset(["E-money Product"])

FIN_ACCOUNT_TYPES = {                      # AccountType
    "Depository":              "CRS1101",
    "Custodial":               "CRS1102",
    "Insurance or Annuity":    "CRS1103",
    "Debt or Equity Interest": "CRS1104",
    NOT_KNOWN:                 "CRS1100",
}
DD_PROCEDURES = {                          # DDProcedure
    "New":          "CRS1201",
    "Pre-existing": "CRS1202",
    NOT_KNOWN:      "CRS1200",
}
SELF_CERT = {                              # AccountHolder/SelfCert
    "Yes":     "CRS901",
    "No":      "CRS902",
    NOT_KNOWN: "CRS900",
}
CP_SELF_CERT = {                           # ControllingPerson/SelfCert
    "Yes":     "CRS1001",
    "No":      "CRS1002",
    NOT_KNOWN: "CRS1000",
}
JOINT = {"Yes": True, "No": False}
EQUITY_ROLES = {                           # EquityInterestType
    "Trust - Settlor":                "CRS401",
    "Trust - Trustee":                "CRS402",
    "Trust - Protector":              "CRS403",
    "Trust - Beneficiary":            "CRS404",
    "Trust - Other":                  "CRS405",
    "Other arrangement - Settlor":    "CRS406",
    "Other arrangement - Trustee":    "CRS407",
    "Other arrangement - Protector":  "CRS408",
    "Other arrangement - Beneficiary": "CRS409",
    "Other arrangement - Other":      "CRS410",
}
# Controlling person types keep their codes; v3 adds "Not known" (CRS800).
CTRL_PERSON_TYPES_V3 = {c: c for c in sorted(CTRL_PERSON_TYPES)}
CTRL_PERSON_TYPES_V3[NOT_KNOWN] = "CRS800"

# The transitional codes - a value mapping to one of these is a warning.
TRANSITIONAL_CODES = frozenset(["CRS1100", "CRS1200", "CRS900", "CRS1000", "CRS800"])