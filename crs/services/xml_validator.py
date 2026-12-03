"""
crs.services.xml_validator — XSD validation against the OECD CRS schemas.

Public surface:
    validate(xml_bytes) -> XMLValidationResult
    schema_version_of(xml_bytes) -> "2.0" | "3.0" | None

RA40, 3 Dec 2026 - two schemas are bundled: v2.0 (crs/schema/) and the
amended-CRS v3.0 (crs/schema/v3/, the official OECD ZIP, unchanged). The
file says which one it is: the root element's namespace picks the schema
(urn:oecd:ties:crs:v3 -> v3.0, anything else -> v2.0), so callers do not
change. Two imported files share a name across the versions but not their
content (CommonTypesFatcaCrs_v2.0.xsd adds OECD606 in v3), which is why
v3 sits in its own folder.

Loads the bundled schema (lazily, once per process and version) and
runs lxml's XSD validator against the supplied XML bytes. Returns a
result object with is_valid + per-error details.

The well-formedness check runs first (XML parse). If the document is
malformed, validation short-circuits with a single error tagged
domain_name='XML' — useful for distinguishing "this isn't even valid XML"
from "this is valid XML but breaks the schema."

The schema files must be present at crs/schema/:
    CrsXML_v2.0.xsd            — main schema, lxml resolves the rest as imports
    CommonTypesFatcaCrs_v2.0.xsd
    oecdcrstypes_v5.0.xsd
    isocrstypes_v1.1.xsd
    FatcaTypes_v1.2.xsd        — imported transitively for PoolReport types

If the main schema file is missing, validate() returns a result with one
error tagged domain_name='SETUP' rather than raising — so the caller can
surface the issue in the UI like any other validation failure.
"""
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree


SCHEMA_DIR  = Path(__file__).resolve().parent.parent / "schema"
MAIN_SCHEMA = SCHEMA_DIR / "CrsXML_v2.0.xsd"
MAIN_SCHEMA_V3 = SCHEMA_DIR / "v3" / "CrsXML_v3.0.xsd"

# Root namespace -> schema version -> main schema file.
NAMESPACES = {
    "urn:oecd:ties:crs:v2": "2.0",
    "urn:oecd:ties:crs:v3": "3.0",
}
SCHEMAS = {
    "2.0": MAIN_SCHEMA,
    "3.0": MAIN_SCHEMA_V3,
}


@dataclass
class XMLValidationError:
    line: int
    column: int
    message: str
    domain_name: str   # 'XML' (well-formedness) | 'SCHEMASV' (XSD) | 'SETUP'


@dataclass
class XMLValidationResult:
    is_valid: bool = False
    errors: list = field(default_factory=list)

    @property
    def error_count(self):
        return len(self.errors)


# Cached compiled schemas, one per version; loaded on first use. Safe to
# share across threads (lxml.etree.XMLSchema is read-only after
# construction).
_schema_cache = {}


def _version_of_root(root):
    """'3.0' for a urn:oecd:ties:crs:v3 root, otherwise '2.0'."""
    tag = root.tag if isinstance(root.tag, str) else ""
    ns = tag[1:].split("}", 1)[0] if tag.startswith("{") else ""
    return NAMESPACES.get(ns, "2.0")


def schema_version_of(xml_bytes):
    """The schema version a CRS file is written for, from its root
    namespace; None if the bytes are not well-formed XML."""
    try:
        return _version_of_root(etree.fromstring(xml_bytes))
    except etree.XMLSyntaxError:
        return None


def _get_schema(version="2.0"):
    """Load + cache the compiled XSD for a version. Raises
    FileNotFoundError if its main schema file isn't on disk; caller
    catches and surfaces."""
    if version not in _schema_cache:
        main = SCHEMAS.get(version, MAIN_SCHEMA)
        if not main.exists():
            raise FileNotFoundError(
                f"OECD CRS schema not found at {main}. Extract the "
                f"schema ZIP into {main.parent} — see xml_validator.py "
                f"docstring for the file list."
            )
        _schema_cache[version] = etree.XMLSchema(etree.parse(str(main)))
    return _schema_cache[version]


def validate(xml_bytes):
    """Validate XML bytes against the OECD CRS schema its root namespace
    names (v2.0, or v3.0 for urn:oecd:ties:crs:v3).

    Returns XMLValidationResult; never raises for XML/XSD issues — those go
    into result.errors with appropriate domain_name. Only environment issues
    (missing schema files) produce a 'SETUP' error in the result.
    """
    result = XMLValidationResult(is_valid=False)

    # Stage 1: well-formedness. If the bytes don't parse as XML, no point
    # asking lxml to schema-validate them.
    try:
        doc = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError as ex:
        result.errors.append(XMLValidationError(
            line=ex.lineno or 0,
            column=ex.offset or 0,
            message=str(ex),
            domain_name="XML",
        ))
        return result

    # Stage 2: load schema. Cached after first call.
    try:
        schema = _get_schema(_version_of_root(doc))
    except FileNotFoundError as ex:
        result.errors.append(XMLValidationError(
            line=0, column=0, message=str(ex), domain_name="SETUP",
        ))
        return result

    # Stage 3: validate against schema.
    if schema.validate(doc):
        result.is_valid = True
        return result

    for err in schema.error_log:
        result.errors.append(XMLValidationError(
            line=err.line,
            column=err.column,
            message=err.message,
            domain_name=err.domain_name,
        ))
    return result