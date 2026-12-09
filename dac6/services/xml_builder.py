"""dac6.services.xml_builder - RA64, 9 Dec 2026. Writes one DAC6 file (EU
DAC6 XML Schema v4.04): DAC6_Arrangement with one DAC6Disclosures, from a
dac6.services.parser.ParseResult and the Dac6Disclosure.

    build(disclosure, parsed, now=None) -> bytes

The Disclosing person is the intermediary - the Reporting FI - as an
Organisation: its name, TINs, address in parts (Additional Details as the
Suite, Demetri 9 Dec) and residence, with IntermediaryDiscloser (nexus and
role from the workbook).

ArrangementID and DisclosureID: empty on a new arrangement's first report
(Cyprus accepts <ArrangementID/>); a later disclosure on the same arrangement
carries the ArrangementID; a correction (DAC6UPD) carries both.
"""
import datetime as _dt
import re
from zoneinfo import ZoneInfo

from lxml import etree

from crs.services.tokens import resolve_strict

NS = "urn:eu:taxud:dac6:v1"
_D = "{%s}" % NS
_CET = ZoneInfo("Europe/Brussels")
UNKNOWN = "unknown"


class ProviderAddressMissing(ValueError):
    pass


def _ce(parent, tag, text=None, **attrs):
    el = etree.SubElement(parent, _D + tag, {k: v for k, v in attrs.items() if v not in (None, "")})
    if text is not None:
        el.text = str(text)
    return el


def message_ref_id(country_config, sending_in):
    """The country's template, with the TIN cut to the allowed characters."""
    safe_in = re.sub(r"[^A-Za-z0-9\-_:@.]", "", sending_in or "")
    return resolve_strict(country_config.message_ref_id_template,
                          {"TRANSMITTING_COUNTRY": country_config.country_code, "SENDING_FI_IN": safe_in})


def filename(disclosure):
    safe_in = re.sub(r"[^A-Za-z0-9\-_.]", "", disclosure.sending_company_in or "")
    return resolve_strict(disclosure.country_config.output_filename_template,
                          {"TRANSMITTING_COUNTRY": disclosure.country_config.country_code, "SENDING_FI_IN": safe_in})


def check_provider(fi):
    if not fi.address_is_split:
        raise ProviderAddressMissing(
            f"{fi.name}'s address has no City yet - edit the intermediary, complete the address and save.")


def _address(parent, a):
    el = _ce(parent, "Address")
    for key, tag in (("street", "Street"), ("building", "BuildingIdentifier"), ("suite", "SuiteIdentifier"),
                     ("floor", "FloorIdentifier"), ("district", "DistrictName"), ("pob", "POB"),
                     ("postcode", "PostCode")):
        if a.get(key):
            _ce(el, tag, a[key])
    _ce(el, "City", a["city"])
    _ce(el, "Country", a["country"])


def _date_unknown(parent, tag, value):
    if value == UNKNOWN or value is None:
        return _ce(parent, tag, "", unknown="true")
    return _ce(parent, tag, value.isoformat())


def _person(parent, p, lang=None):
    """PersonOrOrganisationUnknown_Type: <Individual> or <Organisation>."""
    if p["kind"] == "org":
        o = _ce(parent, "Organisation")
        _ce(o, "OrganisationName", p["org_name"])
        _tin(o, p)
        if p.get("address"):
            _address(o, p["address"])
        if p.get("email"):
            _ce(o, "EmailAddress", p["email"])
        _res(o, p)
        return o
    i = _ce(parent, "Individual")
    n = _ce(i, "IndividualName")
    if p["first"] == UNKNOWN:
        _ce(n, "FirstName", "", unknown="true")
    else:
        _ce(n, "FirstName", p["first"])
    _ce(n, "LastName", p["last"])
    _date_unknown(i, "BirthDate", p.get("birth_date"))
    if p.get("birth_place") == UNKNOWN:
        _ce(i, "BirthPlace", "", unknown="true")
    else:
        _ce(i, "BirthPlace", p["birth_place"])
    _tin(i, p)
    if p.get("address"):
        _address(i, p["address"])
    if p.get("email"):
        _ce(i, "EmailAddress", p["email"])
    _res(i, p)
    return i


def _tin(parent, p):
    if p.get("tin") == UNKNOWN:
        _ce(parent, "TIN", "", issuedBy=p.get("tin_issuer"), unknown="true")
    elif p.get("tin"):
        _ce(parent, "TIN", p["tin"], issuedBy=p.get("tin_issuer"))


def _res(parent, p):
    if p.get("res") == UNKNOWN:
        _ce(parent, "ResCountryCodes", unknown="true")
        return
    r = _ce(parent, "ResCountryCodes")
    for code in p.get("res") or []:
        _ce(r, "ResCountryCode", code)


def _disclosing(parent, disclosure, a):
    fi = disclosure.reporting_fi
    d = _ce(parent, "Disclosing")
    idn = _ce(d, "ID")
    o = _ce(idn, "Organisation")
    _ce(o, "OrganisationName", fi.name)
    for row in fi.ins.all():
        if row.in_type == "TIN" and row.in_value:
            _ce(o, "TIN", row.in_value, issuedBy=row.issued_by or fi.res_country_code)
    _address(o, {"street": fi.addr_street, "building": fi.addr_building, "suite": fi.addr_more,
                 "postcode": fi.addr_postcode, "city": fi.addr_city,
                 "country": fi.address_country_code or fi.res_country_code})
    r = _ce(o, "ResCountryCodes")
    _ce(r, "ResCountryCode", fi.res_country_code)
    li = _ce(d, "Liability")
    im = _ce(li, "IntermediaryDiscloser")
    _ce(im, "IntermediaryNexus", a["nexus"])
    if a.get("capacity"):
        _ce(im, "Capacity", a["capacity"])


def _chart(parent, node, lang, root=False):
    el = _ce(parent, "ArrangementChart" if root else "ChildRTP",
             Void="true" if (root and node["person"] and node["person"]["kind"] == "void") else None)
    if not root:
        if node["ownership"] is not None:
            _ce(el, "Ownership", node["ownership"])
        if node["invest"] is not None:
            _ce(el, "InvestAmount", node["invest"], currCode=node["currency"])
    if node["info"]:
        _ce(el, "OtherInfo", node["info"], language=lang)
    if node["children"]:
        lc = _ce(el, "ListChilds")
        for child in node["children"]:
            _chart(lc, child, lang)
    if node["person"] and node["person"]["kind"] != "void":
        _person(_ce(el, "ID"), node["person"])
    return el


def build(disclosure, parsed, now=None):
    check_provider(disclosure.reporting_fi)
    a = parsed.arrangement
    cc = disclosure.country_config
    lang = a.get("language") or cc.default_language
    now = (now or _dt.datetime.now(_dt.timezone.utc)).astimezone(_CET)

    root = etree.Element(_D + "DAC6_Arrangement", nsmap={None: NS}, version=cc.schema_version or "4.04")
    h = _ce(root, "Header")
    _ce(h, "TransmittingCountry", cc.country_code)
    _ce(h, "MessageRefId", disclosure.message_ref_id)
    _ce(h, "Timestamp", now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03d" % (now.microsecond // 1000))
    arr_id = disclosure.arrangement_id if disclosure.kind in ("subsequent", "correction") else ""
    _ce(root, "ArrangementID", arr_id, MarketableArrangement="true" if a.get("marketable") else "false")

    d = _ce(root, "DAC6Disclosures")
    _ce(d, "DisclosureID", disclosure.disclosure_id if disclosure.kind == "correction" else "")
    _ce(d, "DisclosureImportInstruction", disclosure.import_instruction)
    _ce(d, "Language", lang)
    _disclosing(d, disclosure, a)
    _ce(d, "InitialDisclosureMA", "true" if a.get("initial_ma") else "false")
    if parsed.taxpayers:
        tps = _ce(d, "RelevantTaxPayers")
        for tp in parsed.taxpayers:
            t = _ce(tps, "RelevantTaxpayer")
            _person(_ce(t, "ID"), tp["person"])
            if a.get("marketable") and tp.get("impl_date") is not None:
                _date_unknown(t, "TaxpayerImplementingDate", tp["impl_date"])
            if tp["associated"]:
                aes = _ce(t, "AssociatedEnterprises")
                for ae in tp["associated"]:
                    e = _ce(aes, "AssociatedEnterprise")
                    _person(_ce(e, "AssociatedEnterpriseID"), ae["person"])
                    _ce(e, "AffectedPerson", "true" if ae["affected"] else "false")
    if parsed.intermediaries:
        ims = _ce(d, "Intermediaries")
        for im in parsed.intermediaries:
            i = _ce(ims, "Intermediary")
            _person(_ce(i, "ID"), im["person"])
            if im.get("capacity"):
                _ce(i, "Capacity", im["capacity"])
            if im.get("exempt"):
                ne = _ce(i, "NationalExemption")
                _ce(ne, "Exemption", "true")
                ce = _ce(ne, "CountryExemptions")
                for s in im["exempt_states"]:
                    _ce(ce, "CountryExemption", s)
    if parsed.affected:
        aps = _ce(d, "AffectedPersons")
        for ap in parsed.affected:
            _person(_ce(_ce(aps, "AffectedPerson"), "AffectedPersonID"), ap["person"])

    info = _ce(d, "DisclosureInformation")
    _date_unknown(info, "ImplementingDate", a.get("implementing_date"))
    if a.get("reason"):
        _ce(info, "Reason", a["reason"])
    s = _ce(info, "Summary")
    _ce(s, "Disclosure_Name", a["name"])
    for text in a["descriptions"]:
        _ce(s, "Disclosure_Description", text, language=lang)
    for text in a["provisions"]:
        _ce(info, "NationalProvision", text, language=lang)
    if a.get("amount") == UNKNOWN:
        _ce(info, "Amount", "", currCode=a.get("currency") or None, unknown="true")
    else:
        _ce(info, "Amount", a["amount"], currCode=a.get("currency") or cc.default_currency)
    if parsed.chart and not a.get("marketable"):
        top = [n for n in parsed.chart if not n["parent"]]
        if top:
            _chart(info, top[0], lang, root=True)
    ms = _ce(info, "ConcernedMSs")
    for code in a["member_states"]:
        _ce(ms, "ConcernedMS", code)
    _ce(info, "MainBenefitTest1", "true" if a.get("main_benefit") else "false")
    hm = _ce(info, "Hallmarks")
    lh = _ce(hm, "ListHallmarks")
    for _label, code in parsed.hallmarks:
        _ce(lh, "Hallmark", code)
    if a.get("d1_other"):
        _ce(hm, "DAC6D1OtherInfo", a["d1_other"], language=lang)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)
