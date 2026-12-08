"""dac8.services.xml_builder - RA59, 8 Dec 2026. The CARF XML files.

OECD CARF XML Schema v1.4 (urn:oecd:ties:carf:v1). As CRS: one file per
receiving country when the country is Split by Residence, else one combined
file; a nil report (CARF703) is one file to the provider's own country.

    CARF_OECD
      MessageSpec    SendingEntityIN (the provider's TIN), TransmittingCountry,
                     ReceivingCountry, MessageType CARF, Warning?, Contact?,
                     MessageRefId, MessageTypeIndic, ReportingPeriod, Timestamp
      CARFBody
        RCASP        RCASP_ID/Entity (ResCountryCode, TIN, Name, Address -
                     the DAC8 split address), Nexus, DocSpec
        CryptoUsers* UserID (Individual | Entity), ControllingPerson*,
                     RelevantTransactions+ (one per asset and kind), DocSpec

Who goes in which file (split): an individual by their tax residence; an
entity by its own, with the controlling persons resident there; a
controlling person resident elsewhere also goes to their country's file,
with the entity (as CRS does for a passive entity's controlling persons).
"""
from collections import OrderedDict
from datetime import datetime, timezone as _tz
from decimal import Decimal, ROUND_HALF_UP

from lxml import etree

from crs.services.tokens import resolve_strict

NS_CARF = "urn:oecd:ties:carf:v1"
NS_STF = "urn:oecd:ties:carfstf:v5"
NS_ISO = "urn:oecd:ties:isocarftypes:v1"
NSMAP = {"carf": NS_CARF, "stf": NS_STF, "iso": NS_ISO}
_C = "{%s}" % NS_CARF
_S = "{%s}" % NS_STF
VERSION = "1.4"


class ProviderAddressMissing(ValueError):
    pass


def _ce(parent, qname, text=None, **attrs):
    el = etree.SubElement(parent, qname, **{k: v for k, v in attrs.items() if v not in (None, "")})
    if text is not None:
        el.text = str(text)
    return el


def _amount(v, decimals=2):
    q = Decimal(1) if decimals == 0 else Decimal("0.01")
    return str(Decimal(v or 0).quantize(q, rounding=ROUND_HALF_UP))


def _units(v):
    s = format(Decimal(v).normalize(), "f")
    return s if "." in s or s.isdigit() else s


def _tokens(submission, rc):
    return {"SENDING_FI_IN": submission.sending_company_in, "YEAR": submission.year,
            "TRANSMITTING_COUNTRY": submission.transmitting_country, "RECEIVING_COUNTRY": rc}


def _doc_spec(parent, ref):
    d = _ce(parent, _C + "DocSpec")
    _ce(d, _S + "DocTypeIndic", "OECD1")
    _ce(d, _S + "DocRefId", ref)


def _address(parent, a, legal=None):
    el = _ce(parent, _C + "Address", legalAddressType=legal)
    _ce(el, _C + "CountryCode", a.country)
    fix = _ce(el, _C + "AddressFix")
    if a.street:
        _ce(fix, _C + "Street", a.street)
    if a.building:
        _ce(fix, _C + "BuildingIdentifier", a.building)
    if a.postcode:
        _ce(fix, _C + "PostCode", a.postcode)
    _ce(fix, _C + "City", a.city)
    if getattr(a, "more", ""):
        _ce(el, _C + "AdditionalAddressInfo", a.more)


def _tin(parent, tin, issuer, unknown):
    if unknown or not tin:
        _ce(parent, _C + "TIN", "NOTIN", unknown="true")
    else:
        _ce(parent, _C + "TIN", tin, issuedBy=issuer)


def _person(parent, tag, *, res, tin, issuer, unknown, first, last, address, birth,
            nationality="", birth_city="", birth_country=""):
    p = _ce(parent, tag)
    _ce(p, _C + "ResCountryCode", res)
    _tin(p, tin, issuer, unknown)
    n = _ce(p, _C + "Name")
    _ce(n, _C + "FirstName", first)
    _ce(n, _C + "LastName", last)
    _address(p, address)
    if nationality:
        _ce(p, _C + "Nationality", nationality)
    b = _ce(p, _C + "BirthInfo")
    _ce(b, _C + "BirthDate", birth)
    if birth_city and birth_country:
        bp = _ce(b, _C + "BirthPlace")
        _ce(bp, _C + "City", birth_city)
        ci = _ce(bp, _C + "CountryInfo")
        _ce(ci, _C + "CountryCode", birth_country)
    return p


def _entity(parent, tag, *, res, tin, issuer, unknown, name, address):
    o = _ce(parent, tag)
    _ce(o, _C + "ResCountryCode", res)
    _tin(o, tin, issuer, unknown)
    _ce(o, _C + "Name", name)
    _address(o, address)
    return o


class _ProviderAddress:
    def __init__(self, fi):
        self.country = fi.address_country_code or fi.res_country_code
        self.street = fi.dac8_street
        self.building = fi.dac8_building
        self.postcode = fi.dac8_postcode
        self.city = fi.dac8_city
        self.more = ""


def check_provider(fi):
    """The provider's DAC8 address needs a City (CARF AddressFix)."""
    if not (fi.dac8_city or "").strip():
        raise ProviderAddressMissing(
            f"{fi.name} has no DAC8 address yet - edit the Reporting Crypto-Asset Service Provider, press "
            "'Split address for DAC8 Reporting', check it and save.")


def _rcasp(body, submission, rc):
    fi = submission.reporting_fi
    r = _ce(body, _C + "RCASP")
    rid = _ce(r, _C + "RCASP_ID")
    e = _ce(rid, _C + "Entity")
    _ce(e, _C + "ResCountryCode", fi.res_country_code)
    _ce(e, _C + "TIN", submission.sending_company_in, issuedBy=fi.res_country_code)
    _ce(e, _C + "Name", fi.name)
    _address(e, _ProviderAddress(fi))
    if submission.nexus:
        _ce(r, _C + "Nexus", submission.nexus)
    _doc_spec(r, resolve_strict(submission.country_config.fi_doc_ref_id_template, _tokens(submission, rc)))


def _user(body, submission, rc, u, cps):
    cc = submission.country_config
    cu = _ce(body, _C + "CryptoUsers")
    uid = _ce(cu, _C + "UserID")
    if u.sheet == "Individual":
        _person(uid, _C + "Individual", res=u.tax_residence, tin=u.tin, issuer=u.tin_issued_by,
                unknown=u.tin_unknown, first=u.holder_first_name, last=u.holder_last_name,
                address=u.address, birth=u.holder_birth_date, nationality=u.nationality,
                birth_city=u.birth_city, birth_country=u.birth_country)
    else:
        _entity(uid, _C + "Entity", res=u.tax_residence, tin=u.tin, issuer=u.tin_issued_by,
                unknown=u.tin_unknown, name=u.holder_name, address=u.address)
        for p in cps:
            cp = _ce(cu, _C + "ControllingPerson")
            _person(cp, _C + "Individual", res=p.tax_residence, tin=p.tin, issuer=p.tin_issued_by,
                    unknown=p.tin_unknown, first=p.first_name, last=p.last_name, address=p.address,
                    birth=p.birth_date)
            for code in p.cp_types:
                _ce(cp, _C + "CtrlgPersonType", code)
    groups = OrderedDict()
    for t in u.transactions:
        groups.setdefault((t.asset, t.element), []).append(t)
    for (asset, element), txs in groups.items():
        rt = _ce(cu, _C + "RelevantTransactions")
        _ce(rt, _C + "CryptoAsset", asset)
        for t in txs:
            el = _ce(rt, _C + element)
            if element in ("CryptoTransferIn", "CryptoTransferOut"):
                _ce(el, _C + "TransferType", t.subtype)
            elif t.subtype and element not in ("TransferWallet", "RRPT"):
                _ce(el, _C + "ExchangeType", t.subtype)
            if element != "TransferWallet":
                _ce(el, _C + "NumberofTransactions", t.count)
            _ce(el, _C + "Amount", _amount(t.amount, cc.amount_decimals), currCode=t.currency)
            _ce(el, _C + "NumberofUnits", _units(t.units))
            if t.valuation and element in ("CryptoTransferIn", "CryptoTransferOut", "TransferWallet"):
                _ce(el, _C + "AltValuation", t.valuation)
    _doc_spec(cu, resolve_strict(cc.account_doc_ref_id_template, _tokens(submission, rc)))


def slices(parse_result, strategy, own_country):
    """{receiving country: [(user, [controlling persons])]} - who goes where."""
    out = OrderedDict()
    for u in parse_result.accounts:
        if strategy != "split_by_residence":
            out.setdefault(own_country, []).append((u, list(u.controlling_persons)))
            continue
        if u.sheet == "Individual":
            out.setdefault(u.tax_residence, []).append((u, []))
            continue
        home = [p for p in u.controlling_persons if p.tax_residence == u.tax_residence]
        out.setdefault(u.tax_residence, []).append((u, home))
        by = OrderedDict()
        for p in u.controlling_persons:
            if p.tax_residence != u.tax_residence:
                by.setdefault(p.tax_residence, []).append(p)
        for rc, ps in by.items():
            out.setdefault(rc, []).append((u, ps))
    return out


def _document(submission, rc, items, indic, append_rc, now):
    root = etree.Element(_C + "CARF_OECD", nsmap=NSMAP, version=VERSION)
    ms = _ce(root, _C + "MessageSpec")
    _ce(ms, _C + "SendingEntityIN", submission.sending_company_in)
    _ce(ms, _C + "TransmittingCountry", submission.transmitting_country)
    _ce(ms, _C + "ReceivingCountry", rc)
    _ce(ms, _C + "MessageType", "CARF")
    if submission.warning:
        _ce(ms, _C + "Warning", submission.warning)
    if submission.reporting_fi.contact:
        _ce(ms, _C + "Contact", submission.reporting_fi.contact)
    _ce(ms, _C + "MessageRefId", f"{submission.message_ref_id}_{rc}" if append_rc else submission.message_ref_id)
    _ce(ms, _C + "MessageTypeIndic", indic)
    _ce(ms, _C + "ReportingPeriod", submission.reporting_period.isoformat())
    _ce(ms, _C + "Timestamp", now.strftime("%Y-%m-%dT%H:%M:%S"))
    body = _ce(root, _C + "CARFBody")
    _rcasp(body, submission, rc)
    for u, cps in items:
        _user(body, submission, rc, u, cps)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def build_all(submission, parse_result, now=None):
    """{receiving country: bytes}."""
    check_provider(submission.reporting_fi)
    now = now or datetime.now(_tz.utc)
    cc = submission.country_config
    groups = slices(parse_result, cc.receiving_country_strategy, submission.transmitting_country)
    split = cc.receiving_country_strategy == "split_by_residence"
    return OrderedDict((rc, _document(submission, rc, items, "CARF701", split, now))
                       for rc, items in groups.items())


def build_nil(submission, now=None):
    check_provider(submission.reporting_fi)
    now = now or datetime.now(_tz.utc)
    rc = submission.transmitting_country
    return {rc: _document(submission, rc, [], "CARF703", False, now)}


def filename(submission, rc):
    template = submission.country_config.output_filename_template
    if submission.country_config.receiving_country_strategy == "split_by_residence" \
            and "[RECEIVING_COUNTRY]" not in template:
        template = "[RECEIVING_COUNTRY]_" + template
    return resolve_strict(template, _tokens(submission, rc))
