"""fatca.services.xml_validator - RA53, 8 Dec 2026.

Validates a FATCA file against the IRS FATCA XML Schema v2.0.1 (the four
files in fatca/schema/, unchanged from the IRS package). Same result shape
as crs.services.xml_validator, so the submission page shows both the same.
"""
from pathlib import Path

from lxml import etree

from crs.services.xml_validator import XMLValidationError, XMLValidationResult

SCHEMA = Path(__file__).resolve().parent.parent / "schema" / "FatcaXML_v2.0.1.xsd"
VERSION = "2.0.1"
_cache = {}


def _schema():
    if "s" not in _cache:
        if not SCHEMA.exists():
            raise FileNotFoundError(f"FATCA schema not found: {SCHEMA}")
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
