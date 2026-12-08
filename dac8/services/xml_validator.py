"""dac8.services.xml_validator - RA59, 8 Dec 2026.

Validates a CARF file against the OECD CARF XML Schema v1.4 (the three
files in dac8/schema/, unchanged from the OECD package). Same result shape
as crs.services.xml_validator, so the submission page shows both the same.
"""
from pathlib import Path

from lxml import etree

from crs.services.xml_validator import XMLValidationError, XMLValidationResult

SCHEMA = Path(__file__).resolve().parent.parent / "schema" / "CARFXML_v1.4.xsd"
VERSION = "1.4"
_cache = {}


def _schema():
    if "s" not in _cache:
        if not SCHEMA.exists():
            raise FileNotFoundError(f"CARF schema not found: {SCHEMA}")
        _cache["s"] = etree.XMLSchema(etree.parse(str(SCHEMA)))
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
    except FileNotFoundError as ex:
        result.errors.append(XMLValidationError(0, 0, str(ex), "SETUP"))
        return result
    if schema.validate(doc):
        result.is_valid = True
        return result
    for err in schema.error_log:
        result.errors.append(XMLValidationError(err.line, err.column, err.message, err.domain_name))
    return result
