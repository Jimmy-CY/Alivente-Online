"""fatca.services.xml_builder - RA53, 8 Dec 2026. The FATCA XML file.

IRS FATCA XML Schema v2.0.1 (urn:oecd:ties:fatca:v2). One file per
submission: TransmittingCountry is the FI's country, ReceivingCountry is
always US, SendingCompanyIN and the ReportingFI TIN are the FI's GIIN.

    FATCA_OECD
      MessageSpec       SendingCompanyIN, TransmittingCountry, ReceivingCountry,
                        MessageType FATCA, Warning?, MessageRefId,
                        ReportingPeriod, Timestamp
      FATCA
        ReportingFI     ResCountryCode, TIN (GIIN), Name, Address, DocSpec
        ReportingGroup
          AccountReport*   DocSpec, AccountNumber, AccountClosed?,
                           AccountHolder (Individual | Organisation +
                           AcctHolderType), SubstantialOwner*,
                           AccountBalance, Payment*
          or NilReport     DocSpec, NoAccountToReport yes

DocRefIds come from the country's templates ([GIIN].[UUID] for Cyprus);
DocTypeIndic is FATCA1 (new data).
"""
from datetime import datetime, timezone as _tz
from decimal import Decimal, ROUND_HALF_UP

from lxml import etree

from crs.services.tokens import resolve_strict

NS_FTC = "urn:oecd:ties:fatca:v2"
NS_SFA = "urn:oecd:ties:stffatcatypes:v2"
NS_ISO = "urn:oecd:ties:isofatcatypes:v1"
NS_STF = "urn:oecd:ties:stf:v4"
NSMAP = {"ftc": NS_FTC, "sfa": NS_SFA, "iso": NS_ISO, "stf": NS_STF}
_F = "{%s}" % NS_FTC
_S = "{%s}" % NS_SFA

ACCT_NUM_TYPES = {"IBAN": "OECD601", "OBAN": "OECD602", "ISIN": "OECD603",
                  "OSIN": "OECD604", "Other": "OECD605"}
PAYMENT_TYPES = {"Dividend": "FATCA501", "Interest": "FATCA502",
                 "GrossProceeds": "FATCA503", "Other": "FATCA504"}


def giin_of(fi):
    """The FI's GIIN (its IN of type GIIN), or ''."""
    for i in fi.ins.all():
        if i.in_type == "GIIN":
            return i.in_value
    return ""


def tokens(submission):
    return {"GIIN": submission.sending_company_in, "YEAR": submission.year,
            "SENDING_FI_IN": submission.sending_company_in,
            "TRANSMITTING_COUNTRY": submission.transmitting_country,
            "RECEIVING_COUNTRY": "US"}


def _ce(parent, qname, text=None, **attrs):
    el = etree.SubElement(parent, qname, **{k: v for k, v in attrs.items() if v})
    if text is not None:
        el.text = str(text)
    return el


def _amount(value, decimals=2):
    q = Decimal(1) if decimals == 0 else Decimal("0.01")
    return str(Decimal(value or 0).quantize(q, rounding=ROUND_HALF_UP))


def _address(parent, cc, free):
    a = _ce(parent, _S + "Address")
    _ce(a, _S + "CountryCode", cc)
    _ce(a, _S + "AddressFree", free)


def _doc_spec(parent, ref_id, indic="FATCA1"):
    d = _ce(parent, _F + "DocSpec")
    _ce(d, _F + "DocTypeIndic", indic)
    _ce(d, _F + "DocRefId", ref_id)


def _person(parent, tag, *, res, tin, issuer, first, last, address_cc, address_free,
            nationality="", birth=""):
    p = _ce(parent, tag)
    if res:
        _ce(p, _S + "ResCountryCode", res)
    if tin:
        _ce(p, _S + "TIN", tin, issuedBy=issuer or "US")
    n = _ce(p, _S + "Name")
    _ce(n, _S + "FirstName", first)
    _ce(n, _S + "LastName", last)
    _address(p, address_cc, address_free)
    if nationality:
        _ce(p, _S + "Nationality", nationality)
    if birth:
        b = _ce(p, _S + "BirthInfo")
        _ce(b, _S + "BirthDate", birth)
    return p


def _message_spec(root, submission, now):
    ms = _ce(root, _F + "MessageSpec")
    _ce(ms, _S + "SendingCompanyIN", submission.sending_company_in)
    _ce(ms, _S + "TransmittingCountry", submission.transmitting_country)
    _ce(ms, _S + "ReceivingCountry", "US")
    _ce(ms, _S + "MessageType", "FATCA")
    if submission.warning:
        _ce(ms, _S + "Warning", submission.warning)
    _ce(ms, _S + "MessageRefId", submission.message_ref_id)
    _ce(ms, _S + "ReportingPeriod", submission.reporting_period.isoformat())
    _ce(ms, _S + "Timestamp", now.strftime("%Y-%m-%dT%H:%M:%S"))


def _reporting_fi(fatca, submission, cc):
    fi = submission.reporting_fi
    r = _ce(fatca, _F + "ReportingFI")
    _ce(r, _S + "ResCountryCode", fi.res_country_code)
    _ce(r, _S + "TIN", submission.sending_company_in, issuedBy="US")
    _ce(r, _S + "Name", fi.name)
    _address(r, fi.address_country_code or fi.res_country_code, fi.address_free or fi.name)
    _doc_spec(r, resolve_strict(cc.fi_doc_ref_id_template, tokens(submission)))


def _account_report(group, a, submission, cc):
    decimals = cc.amount_decimals
    r = _ce(group, _F + "AccountReport")
    _doc_spec(r, resolve_strict(cc.account_doc_ref_id_template, tokens(submission)))
    _ce(r, _F + "AccountNumber", a.account_number,
        AcctNumberType=ACCT_NUM_TYPES.get(a.account_number_type, ""))
    if a.is_closed:
        _ce(r, _F + "AccountClosed", "true")
    h = _ce(r, _F + "AccountHolder")
    if a.sheet == "Individual":
        _person(h, _F + "Individual", res=a.tax_residence, tin=a.tin, issuer=a.tin_issued_by or "US",
                first=a.holder_first_name, last=a.holder_last_name,
                address_cc=a.address_country, address_free=a.address_free,
                nationality=a.nationality, birth=a.holder_birth_date)
    else:
        o = _ce(h, _F + "Organisation")
        if a.tax_residence:
            _ce(o, _S + "ResCountryCode", a.tax_residence)
        if a.tin:
            _ce(o, _S + "TIN", a.tin, issuedBy=a.tin_issued_by)
        _ce(o, _S + "Name", a.holder_name)
        _address(o, a.address_country, a.address_free)
        _ce(h, _F + "AcctHolderType", a.holder_type)
        for so in a.controlling_persons:
            s = _ce(r, _F + "SubstantialOwner")
            _person(s, _F + "Individual", res=so.tax_residence, tin=so.tin, issuer=so.tin_issued_by or "US",
                    first=so.first_name, last=so.last_name, address_cc=so.address_country,
                    address_free=so.address_free, nationality=so.nationality, birth=so.birth_date)
    _ce(r, _F + "AccountBalance", _amount(a.balance, decimals), currCode=a.balance_currency)
    for p in a.payments:
        pay = _ce(r, _F + "Payment")
        _ce(pay, _F + "Type", PAYMENT_TYPES[p.type])
        _ce(pay, _F + "PaymentAmnt", _amount(p.amount, decimals), currCode=p.currency)


def _document(submission, accounts, now=None):
    now = now or datetime.now(_tz.utc)
    cc = submission.country_config
    root = etree.Element(_F + "FATCA_OECD", nsmap=NSMAP, version="2.0")
    _message_spec(root, submission, now)
    fatca = _ce(root, _F + "FATCA")
    _reporting_fi(fatca, submission, cc)
    group = _ce(fatca, _F + "ReportingGroup")
    if accounts is None:
        nil = _ce(group, _F + "NilReport")
        _doc_spec(nil, resolve_strict(cc.account_doc_ref_id_template, tokens(submission)))
        _ce(nil, _F + "NoAccountToReport", "yes")
    else:
        for a in accounts:
            _account_report(group, a, submission, cc)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def build(submission, parse_result, now=None):
    """The FATCA file for a parsed workbook (bytes)."""
    return _document(submission, list(parse_result.accounts), now)


def build_nil(submission, now=None):
    """A nil report: no US accounts this year."""
    return _document(submission, None, now)


def filename(submission):
    return resolve_strict(submission.country_config.output_filename_template, tokens(submission))
