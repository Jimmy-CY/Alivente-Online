"""
crs.services.xml_builder — Build OECD CRS XML from a Submission + ParseResult.

RA42, 3 Dec 2026 - TWO SCHEMAS. The country's oecd_version picks the
output: "3.0" writes the amended CRS, XML Schema v3.0
(urn:oecd:ties:crs:v3); anything else writes v2.0 exactly as before, so
no live file changes until a country is switched (RA43). What v3 adds,
in the schema's own order:
    AccountNumber      AcctNumberType OECD606 for an E-money Product
                       (v2 has no OECD606 - it is written OECD605, Other)
    AccountHolder      EquityInterestType (0..n), then SelfCert, then the
                       Individual or Organisation + AcctHolderType
    ControllingPerson  Individual, then EVERY CtrlgPersonType (1..n, CRS800
                       for not known), then SelfCert
    AccountReport      after the payments: DDProcedure, AccountType, and
                       JointAccount/Number for a joint account
    Amounts            two decimals (5000.00), as MonAmnt_Type asks; v2
                       keeps its whole units
Every file is checked against the official schema of its version in
test_ra42_crs_xml_v3.py.

Public surface:
    enumerate_reports(parse_result, fi_residence_country, strategy)
        Returns dict[str, list[_BuildSlice]] — determines which receiving-country
        files to build and which scoped account slices go into each. Pure
        function; no Django dependencies.

    build_all(submission, parse_result) -> dict[str, bytes]
        Top-level entry point. Returns {receiving_country: xml_bytes} —
        exactly one entry for combined_domestic, N entries for
        split_by_residence (or 0 if no reportable accounts).

Per-account fan-out rules (per OECD CRS spec + the in-house compliance brief):
    Individual          → if holder residence reportable, one slice → that RC
    CRS102 organisation → if entity residence reportable, one entity-only slice
                          → that RC (no CPs)
    CRS101 organisation → one slice per reportable CP residence (entity as
                          structural anchor, only CPs matching that RC included).
                          Entity itself NEVER produces a file under CRS101.
    CRS103 organisation → COMBINED CRS103+CRS101 case:
        * if entity residence reportable → entity-only slice
          (AcctHolderType=CRS103, no CPs)
        * PLUS one CP slice per reportable CP residence
          (AcctHolderType=CRS101, anchor + only that RC's CPs)
      So a CRS103 entity in GB with CPs in DE and AT fans out into 3 slices
      (GB entity-only, DE+George, AT+Pete) before the mode-based aggregation.

Reportability rule (uniform across both modes):
    US residents              → never reportable (FATCA, not CRS)
    Domestic (FI's residence) → never reportable (handled outside CRS)
    All other residences      → reportable
    No OECD jurisdictions list is maintained — relies on the user to enter
    sensible tax_residence values at parser stage. Over-inclusion (generating
    a file for a non-CRS jurisdiction) is acceptable; under-inclusion is not.

Mode interaction:
    combined_domestic — fan-out happens identically, but all resulting slices
        collapse to a single key = fi_residence. The output file's
        ReceivingCountry equals TransmittingCountry equals fi_residence.
    split_by_residence — fan-out slices land in different keys based on their
        actual RC. One output file per distinct RC.

Element ordering, child counts, and namespace placement follow the OECD CRS
XML Schema v2.0 (CrsXML_v2.0.xsd + imports). Changes here should be
cross-checked against the schema before landing.

Namespaces (all four schemas use elementFormDefault="qualified"):
    crs (prefixed): urn:oecd:ties:crs:v2 — most elements
    cfc:            urn:oecd:ties:commontypesfatcacrs:v2 — Address children only
    stf:            urn:oecd:ties:crsstf:v5 — DocSpec children only
    ftc:            urn:oecd:ties:fatca:v1 — declared defensively
    xsi:            schemaLocation carrier

Format conventions:
    - Prefixed namespace style throughout (matches Cyprus tax-portal reference)
    - Root carries xsi:schemaLocation
    - AccountNumber status attrs always emitted true/false (never omitted)
    - Monetary amounts always 2 fraction digits (5000.00, not 5000)
    - <Individual> Name carries nameType="OECD202"

Enum mappings (parser/model values → XML schema codes):
    AcctHolderType, MessageTypeIndic, DocTypeIndic, CtrlgPersonType, MessageType
        already match the schema directly — no translation.
    Name nameType:            legal→OECD207, dba→OECD206, alias→OECD203, aka→OECD205
    Address legalAddressType: residentialOrBusiness→OECD301, residential→OECD302,
                              business→OECD303, registeredOffice→OECD304,
                              unspecified→OECD305
    AccountNumber AcctNumberType:
                              IBAN→OECD601, OBAN→OECD602, ISIN→OECD603,
                              OSIN→OECD604, Other→OECD605
    Payment Type:             Dividend→CRS501, Interest→CRS502,
                              GrossProceeds→CRS503, Other→CRS504
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from lxml import etree

from crs.services.tokens import resolve_strict


# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------
NS_CRS = "urn:oecd:ties:crs:v2"
NS_CFC = "urn:oecd:ties:commontypesfatcacrs:v2"
NS_STF = "urn:oecd:ties:crsstf:v5"
NS_ISO = "urn:oecd:ties:isocrstypes:v1"
NS_FTC = "urn:oecd:ties:fatca:v1"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"

NSMAP = {
    "ftc": NS_FTC,
    "stf": NS_STF,
    "cfc": NS_CFC,
    "crs": NS_CRS,
    "xsi": NS_XSI,
}

SCHEMA_LOCATION = "urn:oecd:ties:crs:v2 CrsXML_v2.0.xsd"

# RA42 - the amended CRS. Only the crs namespace moves; cfc, stf, iso and
# ftc are the same namespaces in both versions.
NS_CRS_V3 = "urn:oecd:ties:crs:v3"
NSMAP_V3 = dict(NSMAP, crs=NS_CRS_V3)
SCHEMA_LOCATION_V3 = "urn:oecd:ties:crs:v3 CrsXML_v3.0.xsd"

_CRS = "{%s}" % NS_CRS
_CFC = "{%s}" % NS_CFC
_STF = "{%s}" % NS_STF
_XSI = "{%s}" % NS_XSI


@dataclass(frozen=True)
class _Schema:
    """What differs between the two outputs. Every builder below takes one."""
    version: str            # "2.0" or "3.0"
    crs: str                # Clark prefix of the crs namespace
    nsmap: dict
    location: str

    @property
    def v3(self):
        return self.version == "3.0"


SCHEMA_V2 = _Schema("2.0", _CRS, NSMAP, SCHEMA_LOCATION)
SCHEMA_V3 = _Schema("3.0", "{%s}" % NS_CRS_V3, NSMAP_V3, SCHEMA_LOCATION_V3)


def schema_for(country_config):
    """The output a country gets: v3.0 only when its oecd_version is "3.0"."""
    return SCHEMA_V3 if str(country_config.oecd_version or "").strip() == "3.0" else SCHEMA_V2


# ---------------------------------------------------------------------------
# Enum maps
# ---------------------------------------------------------------------------
_NAMETYPE_MAP = {
    "legal": "OECD207",
    "dba":   "OECD206",
    "alias": "OECD203",
    "aka":   "OECD205",
}

_ADDRTYPE_MAP = {
    "residentialOrBusiness": "OECD301",
    "residential":           "OECD302",
    "business":              "OECD303",
    "registeredOffice":      "OECD304",
    "unspecified":           "OECD305",
}

_ACCTNUM_TYPE_MAP = {
    "IBAN":  "OECD601",
    "OBAN":  "OECD602",
    "ISIN":  "OECD603",
    "OSIN":  "OECD604",
    "Other": "OECD605",
}
# RA42 - v3.0 only. CommonTypesFatcaCrs v2.0 as bundled with the v3.0 schema
# adds OECD606; the v2.0 bundle does not, so v2 writes an E-money Product as
# OECD605 (Other).
_ACCTNUM_TYPE_MAP_V3 = dict(_ACCTNUM_TYPE_MAP, **{"E-money Product": "OECD606"})

_PAYMENT_TYPE_MAP = {
    "Dividend":      "CRS501",
    "Interest":      "CRS502",
    "GrossProceeds": "CRS503",
    "Other":         "CRS504",
}


# ---------------------------------------------------------------------------
# Slice dataclass — what enumerate_reports produces; what the builder consumes
# ---------------------------------------------------------------------------
@dataclass
class _BuildSlice:
    """One scoped slice of an account, destined for exactly one XML file.

    The slice carries the original account (for everything OTHER than CPs)
    plus an explicit list of which CPs to include and which AcctHolderType
    to emit. This lets us handle the CRS103 fan-out where a single
    ParsedAccount produces multiple slices with different scopes and
    different reported holder types.

    For Individual slices, cps_to_include and holder_type_override are unused
    (the builder takes the Individual code path which knows neither concept).
    """
    account: object                       # parser.ParsedAccount
    cps_to_include: list = field(default_factory=list)
    holder_type_override: str = ""        # CRS101 / CRS102 / CRS103 / "" for Individual


# ---------------------------------------------------------------------------
# Reportability — the policy gate at the heart of fan-out
# ---------------------------------------------------------------------------
def _is_reportable(person_residence_country, fi_residence_country):
    """Per current policy:
        - blank residence → not reportable (no destination)
        - USA            → not reportable (FATCA covers US persons)
        - domestic       → not reportable (handled outside CRS)
        - everything else → reportable
    No OECD list lookup — relies on parser-validated residence codes."""
    if not person_residence_country:
        return False
    if person_residence_country == "US":
        return False
    if person_residence_country == fi_residence_country:
        return False
    return True


def exclusion_reason(person_residence_country, fi_residence_country):
    """RA41 - why _is_reportable() said no, in words; None if reportable."""
    if not person_residence_country:
        return "No tax residence given"
    if person_residence_country == "US":
        return "US resident - reported under FATCA, not CRS"
    if person_residence_country == fi_residence_country:
        return (f"Resident in {person_residence_country}, the Reporting FI's "
                f"own country - not reportable under CRS")
    return None


def excluded_people(parse_result, fi_residence_country):
    """RA41, 3 Dec 2026 - everyone the XML leaves out, with the reason.

    Mirrors enumerate_reports(): an Individual or a CRS102/CRS103 entity is
    left out when its residence isn't reportable; a controlling person of a
    CRS101/CRS103 entity likewise. A CRS101 entity is never reported itself
    (only its controlling persons are), so it is not listed. Each row also
    says whether the whole account ends up with nothing in the XML."""
    out = []
    reported_rows = set()
    for slices in enumerate_reports(parse_result, fi_residence_country,
                                    "split_by_residence").values():
        for s in slices:
            reported_rows.add((s.account.sheet, s.account.row_number))
    for acct in parse_result.accounts:
        whole = (acct.sheet, acct.row_number) not in reported_rows
        if acct.sheet == "Individual":
            people = [("Account holder", f"{acct.holder_first_name} {acct.holder_last_name}",
                       acct.tax_residence, acct.row_number)]
        else:
            people = []
            if acct.holder_type in ("CRS102", "CRS103"):
                people.append(("Account holder (entity)", acct.holder_name,
                               acct.tax_residence, acct.row_number))
            if acct.holder_type in ("CRS101", "CRS103"):
                for cp in acct.controlling_persons:
                    people.append(("Controlling person", f"{cp.first_name} {cp.last_name}",
                                   cp.tax_residence, cp.row_number))
        for role, name, res, row in people:
            reason = exclusion_reason(res, fi_residence_country)
            if reason:
                out.append({
                    "sheet": acct.sheet, "row": row,
                    "account_number": acct.account_number,
                    "name": name, "role": role, "residence": res or "",
                    "reason": reason, "account_left_out": whole,
                })
    return out


# ---------------------------------------------------------------------------
# Slice enumeration — pure function, no Django/IO
# ---------------------------------------------------------------------------
def enumerate_reports(parse_result, fi_residence_country, strategy):
    """Build the per-receiving-country slice map for a parse result.

    Returns dict[str, list[_BuildSlice]] keyed by receiving-country code.
    Empty dict if no accounts are reportable (e.g. workbook contains only
    US and domestic holders).

    strategy must be one of 'combined_domestic' or 'split_by_residence'.
    """
    if strategy not in ("combined_domestic", "split_by_residence"):
        raise ValueError(
            f"Unknown receiving_country_strategy: {strategy!r}. "
            f"Expected 'combined_domestic' or 'split_by_residence'."
        )

    reports = defaultdict(list)

    def emit(actual_rc, slice_):
        """Place a slice in the appropriate output bucket per the strategy.
        combined_domestic collapses all slices to the FI's residence;
        split_by_residence keeps them keyed by their actual RC."""
        key = fi_residence_country if strategy == "combined_domestic" else actual_rc
        reports[key].append(slice_)

    for acct in parse_result.accounts:
        if acct.sheet == "Individual":
            if _is_reportable(acct.tax_residence, fi_residence_country):
                emit(acct.tax_residence, _BuildSlice(account=acct))

        elif acct.sheet == "Organisation":
            holder_type = acct.holder_type

            if holder_type == "CRS102":
                # Entity is the reportable person; no CPs in the report.
                if _is_reportable(acct.tax_residence, fi_residence_country):
                    emit(acct.tax_residence, _BuildSlice(
                        account=acct,
                        cps_to_include=[],
                        holder_type_override="CRS102",
                    ))

            elif holder_type == "CRS101":
                # Entity is a Passive NFE, not itself reportable. CPs ARE.
                # One slice per reportable CP residence, grouping CPs by RC
                # so multiple CPs from the same country share a slice.
                cps_by_rc = defaultdict(list)
                for cp in acct.controlling_persons:
                    if _is_reportable(cp.tax_residence, fi_residence_country):
                        cps_by_rc[cp.tax_residence].append(cp)
                for rc, cps in cps_by_rc.items():
                    emit(rc, _BuildSlice(
                        account=acct,
                        cps_to_include=cps,
                        holder_type_override="CRS101",
                    ))

            elif holder_type == "CRS103":
                # Combined CRS103+CRS101 fan-out: the same account can
                # produce up to (1 + N) slices — one CRS103 entity-only
                # slice if the entity is reportable, plus one CRS101 slice
                # per reportable CP residence.
                if _is_reportable(acct.tax_residence, fi_residence_country):
                    emit(acct.tax_residence, _BuildSlice(
                        account=acct,
                        cps_to_include=[],
                        holder_type_override="CRS103",
                    ))
                cps_by_rc = defaultdict(list)
                for cp in acct.controlling_persons:
                    if _is_reportable(cp.tax_residence, fi_residence_country):
                        cps_by_rc[cp.tax_residence].append(cp)
                for rc, cps in cps_by_rc.items():
                    emit(rc, _BuildSlice(
                        account=acct,
                        cps_to_include=cps,
                        holder_type_override="CRS101",
                    ))
            # Unknown holder_type: ignore. Parser-level validation already
            # caught these as invalid, so we shouldn't see them here.

    # In combined_domestic mode, every emit() above collapsed its slice into
    # one bucket keyed on fi_residence_country. That can leave multiple slices
    # in the bucket for the same (account, AcctHolderType) — one per CP
    # residence — because the per-RC grouping above was done before the
    # collapse. Merge them now so the file shows ONE AccountReport per
    # reportable role per account, with all reportable CPs grouped together.
    # This matches conventional combined-domestic layout and avoids
    # duplicate-looking AccountReports with the same AccountNumber.
    # Split mode keeps per-RC granularity because each slice lands in its
    # own bucket — no merge needed.
    if strategy == "combined_domestic":
        for rc in reports:
            merged = {}
            for slice_ in reports[rc]:
                key = (id(slice_.account), slice_.holder_type_override)
                if key in merged:
                    merged[key].cps_to_include.extend(slice_.cps_to_include)
                else:
                    merged[key] = _BuildSlice(
                        account=slice_.account,
                        cps_to_include=list(slice_.cps_to_include),
                        holder_type_override=slice_.holder_type_override,
                    )
            reports[rc] = list(merged.values())

    return dict(reports)


# ---------------------------------------------------------------------------
# Public top-level: build all files for a submission
# ---------------------------------------------------------------------------
def build_all(submission, parse_result):
    """Build all per-RC XML files for a submission.

    Returns dict[str, bytes] keyed by receiving-country code. Empty dict if
    the parse result yields no reportable accounts (caller should treat that
    as an error condition and surface to the user).

    Raises ValueError if parse_result is not valid — caller must check
    parse_result.is_valid before calling.
    """
    if not parse_result.is_valid:
        raise ValueError(
            f"Cannot build XML — ParseResult has {len(parse_result.errors)} "
            f"unresolved errors. Fix and re-parse first."
        )

    fi_residence = submission.reporting_fi.res_country_code
    strategy     = submission.country_config.receiving_country_strategy
    slices_by_rc = enumerate_reports(parse_result, fi_residence, strategy)

    # RA44 - a combined file is the only one, so its MessageRefId stays as
    # minted (Vanuatu's MDES reads it as CC+YEAR+TIN.000001); split files
    # keep the receiving-country suffix that makes each one unique.
    suffix = strategy == "split_by_residence"
    return {
        rc: _build_xml_doc(submission, slices, rc, append_rc_suffix=suffix)
        for rc, slices in slices_by_rc.items()
    }

def build_nil(submission):
    """Build a single OECD CRS703 nil return for a submission.

    A nil return declares the FI has done its due-diligence checks and has no
    reportable accounts. Per the OECD CRS XML User Guide: MessageTypeIndic =
    CRS703, a present CrsBody + ReportingFI, and an empty ReportingGroup (no
    AccountReport). Always one file, addressed to the FI's own residence
    (ReceivingCountry == TransmittingCountry == FI residence). No parse_result
    — there is nothing to ingest.

    Returns {fi_residence: xml_bytes}, mirroring build_all's shape so the view
    can treat both paths uniformly.
    """
    fi_residence = submission.reporting_fi.res_country_code
    xml = _build_xml_doc(
        submission, [], fi_residence,
        message_type_indic_override="CRS703",
        append_rc_suffix=False,
    )
    return {fi_residence: xml}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _ce(parent, qname, text):
    """SubElement + text shortcut. qname must already be Clark-notation."""
    e = etree.SubElement(parent, qname)
    if text is not None:
        e.text = str(text)
    return e


def _format_amount(amount, sch=None, decimals=2):
    """Monetary values. v2.0: whole units (CRS reports rounded whole
    currency units; the parser has already rounded) - unchanged since it
    was accepted in Cyprus. v3.0 (RA42): two decimals, as MonAmnt_Type
    asks ("including two fractional digits")."""
    if amount is None:
        return ""
    if not isinstance(amount, Decimal):
        amount = Decimal(str(amount))
    # RA44 - v3.0 uses the country's Amount Decimals (OECD standard: 2).
    if sch is not None and sch.v3:
        step = Decimal(1).scaleb(-int(decimals)) if int(decimals) > 0 else Decimal("1")
    else:
        step = Decimal("1")
    return format(amount.quantize(step, rounding=ROUND_HALF_UP), "f")


# ---------------------------------------------------------------------------
# Internal: build one XML file from a list of slices
# ---------------------------------------------------------------------------
def _build_xml_doc(submission, slices, receiving_country,
                   message_type_indic_override=None, append_rc_suffix=True):
    """Build a single CRS XML file containing the supplied slices.
    receiving_country is what goes in MessageSpec; TC always = FI residence.
    message_type_indic_override forces MessageTypeIndic — nil returns pass
    CRS703 regardless of submission.message_type."""
    now = datetime.now(timezone.utc)
    sch = schema_for(submission.country_config)

    root = etree.Element(sch.crs + "CRS_OECD", nsmap=sch.nsmap)
    root.set(_XSI + "schemaLocation", sch.location)
    root.set("version", sch.version if sch.v3 else str(submission.country_config.oecd_version))

    _build_message_spec(root, submission, receiving_country, now, sch,
                        message_type_indic_override=message_type_indic_override,
                        append_rc_suffix=append_rc_suffix)
    _build_crs_body(root, submission, slices, sch, _RefContext(submission, receiving_country))

    return etree.tostring(
        root, pretty_print=True, xml_declaration=True, encoding="UTF-8"
    )


# ---------------------------------------------------------------------------
# MessageSpec — RC now comes from the per-file context, not submission directly
# ---------------------------------------------------------------------------
def _build_message_spec(parent, submission, receiving_country, now, sch,
                        message_type_indic_override=None, append_rc_suffix=True):
    C = sch.crs
    spec = etree.SubElement(parent, C + "MessageSpec")

    _ce(spec, C + "SendingCompanyIN",    submission.sending_company_in)
    _ce(spec, C + "TransmittingCountry", submission.transmitting_country)
    _ce(spec, C + "ReceivingCountry",    receiving_country)
    _ce(spec, C + "MessageType",         "CRS")

    if submission.warning:
        _ce(spec, C + "Warning", submission.warning)

    if submission.reporting_fi.contact:
        _ce(spec, C + "Contact", submission.reporting_fi.contact)

    # MessageRefId per OECD spec must be unique in time AND space. For split
    # files the same base submission produces N files, so we append the RC
    # to disambiguate. A nil return is a single file with no disambiguation
    # need, and the accepted Cyprus format carries no suffix — so the nil
    # path passes append_rc_suffix=False and emits the bare minted id.
    if append_rc_suffix:
        ref_id = f"{submission.message_ref_id}_{receiving_country}"
    else:
        ref_id = submission.message_ref_id
    _ce(spec, C + "MessageRefId", ref_id)

    indic = message_type_indic_override or submission.message_type
    _ce(spec, C + "MessageTypeIndic", indic)

    if submission.corr_message_ref_id:
        _ce(spec, C + "CorrMessageRefId", submission.corr_message_ref_id)

    _ce(spec, C + "ReportingPeriod",
        submission.reporting_period.strftime("%Y-%m-%d"))
    _ce(spec, C + "Timestamp",
        now.strftime("%Y-%m-%dT%H:%M:%S"))


# ---------------------------------------------------------------------------
# CrsBody — now iterates slices
# ---------------------------------------------------------------------------
class _RefContext:
    """RA44 - the tokens a file's DocRefIds may use: the sending IN, the
    year, both countries, and [SEQ], a six-digit running number that starts
    at 000002 (000001 is the file's MessageRefId) and only moves when a
    template uses it."""

    def __init__(self, submission, receiving_country):
        self.base = {
            "SENDING_FI_IN": submission.sending_company_in,
            "YEAR": submission.year,
            "TRANSMITTING_COUNTRY": submission.transmitting_country,
            "RECEIVING_COUNTRY": receiving_country,
        }
        self.seq = 1

    def resolve(self, template):
        ctx = dict(self.base)
        if "[SEQ]" in template:
            self.seq += 1
            ctx["SEQ"] = f"{self.seq:06d}"
        return resolve_strict(template, ctx)


def start_context(sending_in, year, fi_country):
    """RA44 - the tokens for the MessageRefId minted when a submission
    starts: both countries are the FI's own (a split file adds its own
    receiving country as a suffix) and [SEQ] is 000001."""
    return {"SENDING_FI_IN": sending_in, "YEAR": year,
            "TRANSMITTING_COUNTRY": fi_country, "RECEIVING_COUNTRY": fi_country,
            "SEQ": "000001"}


def _build_crs_body(parent, submission, slices, sch, refs=None):
    body = etree.SubElement(parent, sch.crs + "CrsBody")
    refs = refs or _RefContext(submission, submission.receiving_country)

    _build_reporting_fi(body, submission, sch, refs)

    group = etree.SubElement(body, sch.crs + "ReportingGroup")
    for slice_ in slices:
        _build_account_report(group, slice_, submission, sch, refs)


def _build_reporting_fi(parent, submission, sch, refs=None):
    C = sch.crs
    fi = submission.reporting_fi
    cc = submission.country_config

    fi_elem = etree.SubElement(parent, C + "ReportingFI")

    _ce(fi_elem, C + "ResCountryCode", fi.res_country_code)

    for fin in fi.ins.all():
        in_elem = _ce(fi_elem, C + "IN", fin.in_value)
        if fin.issued_by:
            in_elem.set("issuedBy", fin.issued_by)
        if fin.in_type:
            in_elem.set("INType", fin.in_type)

    name = _ce(fi_elem, C + "Name", fi.name)
    if fi.name_type in _NAMETYPE_MAP:
        name.set("nameType", _NAMETYPE_MAP[fi.name_type])

    _build_address(fi_elem, fi.address_country_code, fi.address_free, fi.address_type, sch=sch)

    refs = refs or _RefContext(submission, submission.receiving_country)
    fi_doc_ref = refs.resolve(cc.fi_doc_ref_id_template)
    _build_doc_spec(fi_elem, submission.document_type, fi_doc_ref, sch=sch)


def _need(value, what, acct):
    """v3.0 makes these compulsory; the template v3 parser requires them, so
    a gap here means data that never went through it. Say so plainly."""
    if not value:
        raise ValueError(
            f"{acct.sheet} row {acct.row_number}: {what} is missing - "
            f"CRS XML v3.0 requires it. Upload the workbook again on template v3."
        )
    return value


def _build_account_report(parent, slice_, submission, sch, refs=None):
    """Build one AccountReport from a slice. Slice carries the original
    account for everything OTHER than CPs and AcctHolderType, both of which
    come from the slice's per-file scope."""
    C = sch.crs
    acct = slice_.account
    cc   = submission.country_config

    report = etree.SubElement(parent, C + "AccountReport")

    refs = refs or _RefContext(submission, submission.receiving_country)
    acct_doc_ref = refs.resolve(cc.account_doc_ref_id_template)
    _build_doc_spec(report, submission.document_type, acct_doc_ref, sch=sch)

    acct_num = _ce(report, C + "AccountNumber", acct.account_number)
    num_map = _ACCTNUM_TYPE_MAP_V3 if sch.v3 else _ACCTNUM_TYPE_MAP
    if acct.account_number_type in num_map:
        acct_num.set("AcctNumberType", num_map[acct.account_number_type])
    elif acct.account_number_type == "E-money Product":
        # RA42 - v2.0 has no OECD606.
        acct_num.set("AcctNumberType", "OECD605")
    acct_num.set("ClosedAccount",       "true" if acct.is_closed       else "false")
    acct_num.set("UndocumentedAccount", "true" if acct.is_undocumented else "false")
    acct_num.set("DormantAccount",      "true" if acct.is_dormant      else "false")

    holder = etree.SubElement(report, C + "AccountHolder")
    if sch.v3:
        # RA42 - v3.0: the holder's equity-interest roles, then its
        # self-certification, come before the Individual / Organisation.
        for code in acct.equity_interest_types:
            _ce(holder, C + "EquityInterestType", code)
        _ce(holder, C + "SelfCert", _need(acct.self_cert, "Self-Certification", acct))
    if acct.sheet == "Individual":
        ind = etree.SubElement(holder, C + "Individual")
        _build_person_party(
            ind, sch,
            res_country=acct.tax_residence,
            tin=acct.tin, tin_issued_by=acct.tin_issued_by,
            first_name=acct.holder_first_name,
            last_name=acct.holder_last_name,
            address_country=acct.address_country,
            address_free=acct.address_free,
            birth_date=acct.holder_birth_date,
        )
    else:
        org = etree.SubElement(holder, C + "Organisation")
        _build_organisation_party_body(
            org, sch,
            res_country=acct.tax_residence,
            in_value=acct.tin, in_issued_by=acct.tin_issued_by,
            in_type=acct.in_type,
            name=acct.holder_name, name_type="legal",
            address_country=acct.address_country,
            address_free=acct.address_free,
        )
        # AcctHolderType from the slice — for CRS103 entity-only it's CRS103,
        # for derived-from-CRS103 CP slices it's CRS101.
        _ce(holder, C + "AcctHolderType", slice_.holder_type_override)

    # ControllingPersons — from the slice, not the account directly. This is
    # the per-file scoping mechanism: a CRS101 slice for AT only includes the
    # AT CP, not the DE CP that also belongs to this account.
    for cp in slice_.cps_to_include:
        cp_elem = etree.SubElement(report, C + "ControllingPerson")
        ind = etree.SubElement(cp_elem, C + "Individual")
        _build_person_party(
            ind, sch,
            res_country=cp.tax_residence,
            tin=cp.tin, tin_issued_by=cp.tin_issued_by,
            first_name=cp.first_name, last_name=cp.last_name,
            address_country=cp.address_country, address_free=cp.address_free,
            birth_date=cp.birth_date,
        )
        if sch.v3:
            # RA42 - v3.0: every type the person holds (1..n, compulsory;
            # CRS800 when not known), then their self-certification.
            types = cp.cp_types or ([cp.cp_type] if cp.cp_type else [])
            if not types:
                raise ValueError(
                    f"{acct.sheet} row {cp.row_number}: Ctrl. Person Type is missing - "
                    f"CRS XML v3.0 requires it. Upload the workbook again on template v3.")
            for code in types:
                _ce(cp_elem, C + "CtrlgPersonType", code)
            if not cp.self_cert:
                raise ValueError(
                    f"{acct.sheet} row {cp.row_number}: CP Self-Certification is missing - "
                    f"CRS XML v3.0 requires it. Upload the workbook again on template v3.")
            _ce(cp_elem, C + "SelfCert", cp.self_cert)
        elif cp.cp_type:
            _ce(cp_elem, C + "CtrlgPersonType", cp.cp_type)

    balance = _ce(report, C + "AccountBalance", _format_amount(acct.balance, sch, getattr(cc, "amount_decimals", 2)))
    balance.set("currCode", acct.balance_currency)

    for payment in acct.payments:
        p_elem = etree.SubElement(report, C + "Payment")
        _ce(p_elem, C + "Type", _PAYMENT_TYPE_MAP[payment.type])
        amnt = _ce(p_elem, C + "PaymentAmnt", _format_amount(payment.amount, sch, getattr(cc, "amount_decimals", 2)))
        amnt.set("currCode", payment.currency)

    if sch.v3:
        # RA42 - v3.0: due-diligence procedure, account type, and for a joint
        # account how many holders it has. All after the payments.
        _ce(report, C + "DDProcedure", _need(acct.dd_procedure, "Due Diligence", acct))
        _ce(report, C + "AccountType",
            _need(acct.financial_account_type, "Financial Account Type", acct))
        if acct.is_joint:
            joint = etree.SubElement(report, C + "JointAccount")
            _ce(joint, C + "Number", _need(acct.joint_holders, "Number of Holders", acct))


# ---------------------------------------------------------------------------
# Reusable subtree builders
# ---------------------------------------------------------------------------
def _build_person_party(parent, sch, *, res_country, tin, tin_issued_by,
                        first_name, last_name, address_country, address_free,
                        birth_date):
    C = sch.crs
    _ce(parent, C + "ResCountryCode", res_country)

    tin_elem = _ce(parent, C + "TIN", tin)
    if tin_issued_by:
        tin_elem.set("issuedBy", tin_issued_by)

    name = etree.SubElement(parent, C + "Name")
    name.set("nameType", "OECD202")
    _ce(name, C + "FirstName", first_name)
    _ce(name, C + "LastName",  last_name)

    _build_address(parent, address_country, address_free, sch=sch)

    if birth_date:
        bi = etree.SubElement(parent, C + "BirthInfo")
        _ce(bi, C + "BirthDate", str(birth_date))


def _build_organisation_party_body(parent, sch, *, res_country, in_value, in_issued_by,
                                   in_type, name, name_type,
                                   address_country, address_free):
    C = sch.crs
    _ce(parent, C + "ResCountryCode", res_country)

    in_elem = _ce(parent, C + "IN", in_value)
    if in_issued_by:
        in_elem.set("issuedBy", in_issued_by)
    if in_type:
        in_elem.set("INType", in_type)

    name_elem = _ce(parent, C + "Name", name)
    if name_type in _NAMETYPE_MAP:
        name_elem.set("nameType", _NAMETYPE_MAP[name_type])

    _build_address(parent, address_country, address_free, sch=sch)


def _build_address(parent, country_code, address_free, address_type=None, sch=SCHEMA_V2):
    addr = etree.SubElement(parent, sch.crs + "Address")
    if address_type and address_type in _ADDRTYPE_MAP:
        addr.set("legalAddressType", _ADDRTYPE_MAP[address_type])
    _ce(addr, _CFC + "CountryCode", country_code)
    _ce(addr, _CFC + "AddressFree", address_free)


def _build_doc_spec(parent, doc_type_indic, doc_ref_id, corr_msg_ref_id=None,
                    corr_doc_ref_id=None, sch=SCHEMA_V2):
    ds = etree.SubElement(parent, sch.crs + "DocSpec")
    _ce(ds, _STF + "DocTypeIndic", doc_type_indic)
    _ce(ds, _STF + "DocRefId",     doc_ref_id)
    if corr_msg_ref_id:
        _ce(ds, _STF + "CorrMessageRefId", corr_msg_ref_id)
    if corr_doc_ref_id:
        _ce(ds, _STF + "CorrDocRefId", corr_doc_ref_id)