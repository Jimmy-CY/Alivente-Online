"""
crs.services.normalize - Atomic field normalization for the Excel parser.

Each normalize_* function follows the same contract:

    Returns (value, error, correction):
        value      - the normalized value (None if missing or unparseable)
        error      - error message string if invalid, else None
        correction - human-readable note if the value was auto-corrected,
                     else None

The parser uses these to extract one cell at a time, log corrections
silently, and surface errors with sheet/row/column context.

Cleaning policy has two tiers:
  - Default fields (TINs, account numbers, codes): minimal cleanup - only
    remove characters that would make the XML invalid (XML 1.0 control
    characters, surrogates, noncharacters). Accents and punctuation kept.
  - Name / address fields (restrict_charset=True): additionally write Greek
    and Cyrillic in Latin letters (RA41), '&' as 'and' (RA41), transliterate
    accents and special Latin letters to ASCII, drop anything outside
    [A-Za-z0-9 plus space ' . , / - ( ) #], and collapse repeated spaces.
    A value with nothing left after that is an error, not a blank cell.

Amounts are coerced to Decimals with two decimal places: thousand separators
stripped, negatives clamped to zero (CRS forbids negative amounts), value
rounded to the cent. (RA41, 3 Dec 2026: was whole units; the OECD v3.0
guide shows 1000.00. The v2.0 builder still writes whole units.)
"""
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from crs.services import reference_data as ref


# XML 1.0 forbids most control characters (except tab 0x09, LF 0x0A, CR 0x0D),
# surrogate code points (0xD800-0xDFFF), and the two noncharacters
# (0xFFFE, 0xFFFF). Anything matched here gets stripped.
_XML_INVALID_RE = re.compile(
    "[\x00-\x08\x0B\x0C\x0E-\x1F\uD800-\uDFFF\uFFFE\uFFFF]"
)

# Restricted set for names/addresses: alphanumeric plus space, apostrophe,
# period, comma, slash, hyphen, parentheses, hash. Accents are transliterated
# to base Latin (via the map below + NFKD) first; anything still outside this
# set is removed.
_ALLOWED_RESTRICTED_RE = re.compile(r"[^A-Za-z0-9 ().,/\-]")

# RA44, 4 Dec 2026 - characters tax portals refuse (Mauritius lists
# ' * -- # & " < >; others filter the same ones), removed for every country.
# '&' is written as 'and' in names and addresses (RA41).
_REFUSED_CHARS = "'\"*#<>&"
_REFUSED_RE = re.compile("[" + re.escape(_REFUSED_CHARS) + "]")
REFUSED_NOTE = "removed characters tax portals refuse (' \" * # < > & --)"


def _strip_refused(s):
    """RA44 - drop the refused characters and turn '--' into '-'.
    Returns (new, changed)."""
    out = re.sub(r"-{2,}", "-", _REFUSED_RE.sub("", s))
    return out, out != s

# Non-decomposing Latin letters and common typographic characters mapped to
# ASCII. Applied before NFKD accent-stripping; anything still outside the
# allowed set after this is dropped. \u escapes keep this source pure-ASCII.
_TRANSLITERATE = {
    "\u00f8": "o",  "\u00d8": "O",    # o with stroke (lower / upper)
    "\u00df": "ss",                    # eszett / sharp s
    "\u00e6": "ae", "\u00c6": "AE",   # ae ligature
    "\u0153": "oe", "\u0152": "OE",   # oe ligature
    "\u0142": "l",  "\u0141": "L",    # l with stroke
    "\u0111": "d",  "\u0110": "D",    # d with stroke
    "\u00f0": "d",  "\u00d0": "D",    # eth
    "\u00fe": "th", "\u00de": "TH",   # thorn
    "\u0131": "i",  "\u0130": "I",    # dotless i / dotted I
    "\u2018": "'",  "\u2019": "'",    # smart single quotes
    "\u201c": "",   "\u201d": "",     # smart double quotes (dropped)
    "\u2013": "-",  "\u2014": "-",    # en dash / em dash
    "\u2026": "...",                   # ellipsis
}

# --- RA41, 3 Dec 2026 - Greek and Cyrillic in Latin letters ----------------
# Before RA41 every Greek or Cyrillic letter was simply dropped, so
# "Γιώργος" arrived as an empty cell and was reported as a missing value.
# Greek follows ELOT 743 (the Greek passport standard): the digraphs ου, αυ,
# ευ, μπ, ντ, γγ, γκ are read as pairs, a diaeresis (ϊ, ϋ) breaks a pair,
# and αυ/ευ become af/ef before a voiceless consonant or at a word's end.
# Cyrillic follows ICAO 9303 (the passport standard). Upper case stays upper
# case: ΘΕΟΔΩΡΟΣ -> THEODOROS, Θεόδωρος -> Theodoros.
_GREEK = {
    "α": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "i",
    "θ": "th", "ι": "i", "κ": "k", "λ": "l", "μ": "m", "ν": "n", "ξ": "x",
    "ο": "o", "π": "p", "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "υ": "y",
    "φ": "f", "χ": "ch", "ψ": "ps", "ω": "o",
}
_GREEK_VOICELESS = set("θκξπστφχψ")
_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ґ": "g", "д": "d", "е": "e",
    "ё": "e", "є": "ie", "ж": "zh", "з": "z", "и": "i", "і": "i", "ї": "i",
    "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p",
    "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "ie", "ы": "y", "ь": "", "э": "e",
    "ю": "iu", "я": "ia", "ў": "u",
}


def _cased(latin, src, word_caps):
    """Give `latin` the case of its source letters (src: 1 or 2 chars).
    A capital in an all-capitals word stays all capitals (TH); a capital
    starting a word in lower case becomes Th."""
    if not latin or not src[0].isupper():
        return latin
    if word_caps or (len(src) > 1 and src[1].isupper()):
        return latin.upper()
    return latin[0].upper() + latin[1:]


def _greek_to_latin(text):
    """Greek letters -> Latin (ELOT 743). Other characters untouched."""
    # Split each letter from its marks, remembering a diaeresis.
    letters = []
    for ch in unicodedata.normalize("NFD", text):
        if unicodedata.combining(ch):
            if ch == "\u0308" and letters:
                letters[-1][1] = True
            continue
        letters.append([ch, False])
    out, i, n = [], 0, len(letters)

    def low(k):
        return letters[k][0].lower() if 0 <= k < n else ""

    def is_greek(k):
        return low(k) in _GREEK

    while i < n:
        ch = letters[i][0]
        lo = ch.lower()
        if lo not in _GREEK:
            out.append(ch)
            i += 1
            continue
        word = []
        j = i
        while j < n and is_greek(j):
            word.append(letters[j][0])
            j += 1
        caps = len(word) > 1 and all(c.isupper() for c in word)
        k = i
        while k < j:
            a, b = low(k), low(k + 1) if k + 1 < j else ""
            pair = letters[k][0] + (letters[k + 1][0] if b else "")
            b_split = b and letters[k + 1][1]
            start = k == i
            if b and not b_split and a + b == "ου":
                out.append(_cased("ou", pair, caps)); k += 2; continue
            if b and not b_split and a in "αε" and b == "υ":
                nxt = low(k + 2) if k + 2 < j else ""
                tail = "f" if (not nxt or nxt in _GREEK_VOICELESS) else "v"
                out.append(_cased(("a" if a == "α" else "e") + tail, pair, caps)); k += 2; continue
            if b and a + b == "μπ":
                out.append(_cased("b" if start else "mp", pair, caps)); k += 2; continue
            if b and a + b == "ντ":
                out.append(_cased("d" if start else "nt", pair, caps)); k += 2; continue
            if b and a + b == "γγ":
                out.append(_cased("ng", pair, caps)); k += 2; continue
            if b and a + b == "γκ":
                out.append(_cased("g" if start else "gk", pair, caps)); k += 2; continue
            out.append(_cased(_GREEK[a], letters[k][0], caps))
            k += 1
        i = j
    return unicodedata.normalize("NFC", "".join(out))


def _cyrillic_to_latin(text):
    """Cyrillic letters -> Latin (ICAO 9303). Other characters untouched."""
    out = []
    chars = list(text)
    for idx, ch in enumerate(chars):
        lat = _CYRILLIC.get(ch.lower())
        if lat is None:
            out.append(ch)
            continue
        if ch.isupper() and lat:
            nb = chars[idx + 1] if idx + 1 < len(chars) else ""
            pb = chars[idx - 1] if idx else ""
            caps = (nb.isupper() and nb.lower() in _CYRILLIC) or (pb.isupper() and pb.lower() in _CYRILLIC)
            lat = lat.upper() if caps else lat[0].upper() + lat[1:]
        out.append(lat)
    return "".join(out)


def _has_greek(s):
    return any("\u0370" <= c <= "\u03ff" or "\u1f00" <= c <= "\u1fff" for c in s)


def _has_cyrillic(s):
    return any("\u0400" <= c <= "\u04ff" for c in s)


_DATE_FORMATS = [
    ("%Y-%m-%d", "YYYY-MM-DD"),
    ("%d/%m/%Y", "DD/MM/YYYY"),
    ("%d-%m-%Y", "DD-MM-YYYY"),
    ("%d.%m.%Y", "DD.MM.YYYY"),
    ("%Y/%m/%d", "YYYY/MM/DD"),
]


def _is_blank(raw):
    """True if raw is None or whitespace-only string."""
    return raw is None or (isinstance(raw, str) and not raw.strip())


# ---------------------------------------------------------------------------
# String - minimal cleanup, or restricted charset for names/addresses
# ---------------------------------------------------------------------------
def normalize_string(raw, max_length=200, restrict_charset=False):
    """Strip XML-invalid chars, trim, length-check. When restrict_charset is
    True (names + addresses), transliterate special Latin letters and
    typographic characters to ASCII, strip remaining accents via NFKD, drop
    anything still outside [A-Za-z0-9 plus space ' . , / - ( ) #], and
    collapse repeated spaces left behind by removed characters."""
    if _is_blank(raw):
        return None, None, None

    s = str(raw)
    corrections = []

    work = _XML_INVALID_RE.sub("", s)
    if work != s:
        corrections.append("removed XML-invalid characters")

    if restrict_charset:
        before = work
        if _has_greek(work):
            work = _greek_to_latin(work)
            corrections.append("Greek letters written in Latin (ELOT 743)")
        if _has_cyrillic(work):
            work = _cyrillic_to_latin(work)
            corrections.append("Cyrillic letters written in Latin (ICAO 9303)")
        if "&" in work:
            work = re.sub(r"\s*&\s*", " and ", work)
            corrections.append("'&' written as 'and'")
        mapped = "".join(_TRANSLITERATE.get(c, c) for c in work)
        decomposed = unicodedata.normalize("NFKD", mapped)
        no_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
        # Turn any surviving whitespace (newlines, tabs) into spaces so word
        # boundaries survive the character filter, drop disallowed chars, then
        # collapse runs of spaces left behind by removed characters.
        spaced = re.sub(r"\s", " ", no_accents)
        spaced, refused = _strip_refused(spaced)
        if refused:
            corrections.append(REFUSED_NOTE)
        filtered = _ALLOWED_RESTRICTED_RE.sub("", spaced)
        collapsed = re.sub(r" {2,}", " ", filtered)
        if collapsed != re.sub(r" {2,}", " ", _strip_refused(work)[0]):
            corrections.append("normalized accents / removed disallowed characters")
        work = collapsed
        if not work.strip() and before.strip():
            return None, ("nothing is left once the characters CRS doesn't allow are "
                          "removed - write it in Latin letters"), None

    else:
        work, refused = _strip_refused(work)
        if refused:
            corrections.append(REFUSED_NOTE)
            work = re.sub(r" {2,}", " ", work)
        if not work.strip() and s.strip():
            return None, "nothing is left once the characters tax portals refuse are removed", None

    trimmed = work.strip()
    if trimmed != work and not corrections:
        corrections.append("trimmed whitespace")

    if not trimmed:
        return None, None, None

    if len(trimmed) > max_length:
        return trimmed, f"value exceeds max length of {max_length} characters (got {len(trimmed)})", None

    return trimmed, None, ("; ".join(corrections) if corrections else None)


# ---------------------------------------------------------------------------
# Amount - strip thousand separators, clamp negatives to zero, round to cents
# ---------------------------------------------------------------------------
def normalize_amount(raw):
    """Parse to a Decimal with two decimal places. Strips thousand
    separators, clamps negatives to zero (CRS forbids negative amounts), and
    rounds to the cent (the OECD guide: 1000.00)."""
    if _is_blank(raw):
        return None, None, None

    corrections = []

    if isinstance(raw, bool):
        # bool is a subclass of int - reject explicitly to avoid TRUE->1
        return None, f"'{raw}' is not a valid amount (boolean given)", None

    if isinstance(raw, (int, float, Decimal)):
        try:
            d = Decimal(str(raw))
        except InvalidOperation:
            return None, f"could not parse '{raw}' as a number", None
    else:
        s = str(raw).strip()
        original = s
        # RA41, 3 Dec 2026 - a comma is only ever a thousands separator
        # (1,234.56). Before, "1,5" became 15.00 and "1.234,56" 1.23,
        # quietly. Now anything else with a comma is refused.
        if "," in s and not re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
            return None, (f"'{raw}' - use a point for decimals and commas only for "
                          f"thousands (1,234.56)"), None
        # Strip common thousand separators: comma, apostrophe, NBSP, regular space
        cleaned = s.replace(",", "").replace("'", "").replace("\u00A0", "").replace(" ", "")
        try:
            d = Decimal(cleaned)
        except InvalidOperation:
            return None, f"could not parse '{raw}' as a number", None
        if cleaned != original:
            corrections.append("removed thousand separators")

    if d < 0:
        d = Decimal("0")
        corrections.append("negative amount set to zero")

    rounded = d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded != d:
        corrections.append("rounded to 2 decimal places")

    return rounded, None, ("; ".join(corrections) if corrections else None)


# ---------------------------------------------------------------------------
# Date - to ISO YYYY-MM-DD
# ---------------------------------------------------------------------------
def normalize_date(raw):
    """Parse to ISO YYYY-MM-DD string (the xsd:date format)."""
    if _is_blank(raw):
        return None, None, None

    # openpyxl returns datetime for date-typed cells
    if isinstance(raw, datetime):
        return raw.date().isoformat(), None, None
    if isinstance(raw, date):
        return raw.isoformat(), None, None

    s = str(raw).strip()

    for fmt, label in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(s, fmt).date()
        except ValueError:
            continue
        iso = parsed.isoformat()
        if label != "YYYY-MM-DD":
            return iso, None, f"reformatted from {label} to YYYY-MM-DD"
        return iso, None, None

    tried = ", ".join(label for _, label in _DATE_FORMATS)
    return None, f"could not parse '{raw}' as a date (tried: {tried})", None


# ---------------------------------------------------------------------------
# Country code - ISO 3166-1 alpha-2
# ---------------------------------------------------------------------------
def normalize_country(raw):
    """Normalize and validate against the Countries list."""
    if _is_blank(raw):
        return None, None, None

    s_raw = str(raw)
    s = s_raw.strip().upper()
    correction = "uppercased / trimmed" if s != s_raw else None

    if s not in ref.COUNTRIES:
        return None, f"'{raw}' is not a valid ISO 3166-1 alpha-2 country code", None
    return s, None, correction


# ---------------------------------------------------------------------------
# Currency code - ISO 4217
# ---------------------------------------------------------------------------
def normalize_currency(raw):
    """Normalize and validate against the Currencies list."""
    if _is_blank(raw):
        return None, None, None

    s_raw = str(raw)
    s = s_raw.strip().upper()
    correction = "uppercased / trimmed" if s != s_raw else None

    if s not in ref.CURRENCIES:
        return None, f"'{raw}' is not a valid ISO 4217 currency code", None
    return s, None, correction


# ---------------------------------------------------------------------------
# Boolean - TRUE / FALSE -> Python bool
# ---------------------------------------------------------------------------
def normalize_boolean(raw):
    """Parse TRUE/FALSE (case-insensitive) to a Python bool."""
    if _is_blank(raw):
        return None, None, None

    if isinstance(raw, bool):
        return raw, None, None

    s_raw = str(raw)
    s = s_raw.strip().upper()
    correction = "normalized whitespace/case" if s != s_raw else None

    if s in ("TRUE", "1", "Y", "YES"):
        return True, None, correction
    if s in ("FALSE", "0", "N", "NO"):
        return False, None, correction

    return None, f"'{raw}' is not a valid boolean (expected TRUE or FALSE)", None


# ---------------------------------------------------------------------------
# Generic picklist - for Account Type / IN Type / Holder Type / CP Type
# ---------------------------------------------------------------------------
NOT_KNOWN_MESSAGE = ("Not known isn't accepted on a new report - "
                     "ask the client for the answer")


def normalize_mapped(raw, mapping, label):
    """RA41 - a plain-words picklist (template v3). Matches a key of
    `mapping` ignoring case, spaces and the dash style, and returns the
    mapped value (the OECD code). A match that needed tidying is a
    correction."""
    if _is_blank(raw):
        return None, None, None
    s_raw = str(raw)

    def key(s):
        s = s.replace("\u2013", "-").replace("\u2014", "-")
        return re.sub(r"\s+", " ", re.sub(r"\s*-\s*", " - ", s)).strip().lower()

    want = key(s_raw)
    # RA44 - "Not known" (the transitional code) is only for correcting a
    # report first filed in v2.0; a new report needs the real answer.
    if want == "not known":
        return None, NOT_KNOWN_MESSAGE, None
    for k, v in mapping.items():
        if key(k) == want:
            return v, None, (None if s_raw == k else f"matched to '{k}'")
    allowed = ", ".join(k for k in mapping if key(k) != "not known")
    return None, f"'{raw}' is not a valid {label} (allowed: {allowed})", None


def normalize_count(raw, minimum=2, maximum=200):
    """RA41 - a whole number of at least `minimum` (Number of Holders).
    RA42 - and at most `maximum`: the v3.0 schema caps JointAccount/Number
    at 200."""
    if _is_blank(raw):
        return None, None, None
    if isinstance(raw, bool):
        return None, f"'{raw}' is not a whole number", None
    try:
        d = Decimal(str(raw).strip())
    except InvalidOperation:
        return None, f"'{raw}' is not a whole number", None
    if d != d.to_integral_value():
        return None, f"'{raw}' is not a whole number", None
    n = int(d)
    if n < minimum:
        return None, f"must be {minimum} or more (got {n})", None
    if maximum is not None and n > maximum:
        return None, f"must be {maximum} or fewer (got {n})", None
    return n, None, None


def normalize_choice(raw, valid_set, label):
    """Trim and validate against an allowed set. Case-sensitive match
    (the Excel picklists are case-specific: 'IBAN' not 'iban', 'CRS101' not 'crs101')."""
    if _is_blank(raw):
        return None, None, None

    s_raw = str(raw)
    s = s_raw.strip()
    correction = "trimmed whitespace" if s != s_raw else None

    if s not in valid_set:
        allowed = ", ".join(sorted(valid_set))
        return None, f"'{raw}' is not a valid {label} (allowed: {allowed})", None
    return s, None, correction