"""dac6.services.xml_validator - RA64, 9 Dec 2026.

Validates a DAC6 file against the EU DAC6 XML Schema v4.04 (dac6/schema/,
unchanged from the Cyprus Tax Department's package) - with ONE change made
in memory: the ArrangementID and DisclosureID may be empty as well as 17
characters, because Cyprus asks for them empty on a first report ("The
schema will be accepted with No tag and Null tag"). Same result shape as
crs.services.xml_validator.
"""
from pathlib import Path

from lxml import etree

from crs.services.xml_validator import XMLValidationError, XMLValidationResult

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schema"
SCHEMA = SCHEMA_DIR / "Dac6XML_v4.04.xsd"
VERSION = "4.04"
_cache = {}

_STRICT_ID = '<xsd:length value="17"/>'
_CYPRUS_ID = '<xsd:pattern value="(.{17})?"/>'


def _schema():
    if "s" not in _cache:
        if not SCHEMA.exists():
            raise FileNotFoundError(f"DAC6 schema not found: {SCHEMA}")
        text = SCHEMA.read_text(encoding="utf-8")
        start = text.index('<xsd:simpleType name="UUID_Type">')
        end = text.index("</xsd:simpleType>", start)
        block = text[start:end]
        if _STRICT_ID not in block:
            raise ValueError("DAC6 schema: UUID_Type is not the expected 17-character type")
        text = text[:start] + block.replace(_STRICT_ID, _CYPRUS_ID) + text[end:]
        doc = etree.fromstring(text.encode("utf-8"), base_url=SCHEMA.as_uri())
        _cache["s"] = etree.XMLSchema(doc)
    return _cache["s"]


def validate(xml_bytes):
    result = XMLValidationResult(is_valid=False)
    try:
        doc = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError as ex:
        result.errors.append(XMLValidationError(ex.lineno or 0, ex.offset or 0, str(ex), "XML"))
        return result
    try:
        schema = _schema()
    except (FileNotFoundError, ValueError) as ex:
        result.errors.append(XMLValidationError(0, 0, str(ex), "SETUP"))
        return result
    if schema.validate(doc):
        result.is_valid = True
        return result
    for err in schema.error_log:
        result.errors.append(XMLValidationError(err.line, err.column, err.message, err.domain_name))
    return result
