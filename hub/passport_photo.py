# -*- coding: utf-8 -*-
"""hub/passport_photo.py - RA93, 20 Dec 2026. Add a passport or ID from a
photo, on the phone.

Demetri, 20 Dec, asked how the details should be filled in: "AI reads it".
The photo of the data page goes to Claude once, only when "Read the
details" is tapped; the form comes back filled in, to check before
saving. The photo is read in memory here and dropped; it is kept only if
the person then saves the form, as the document's scanned copy - as a scan
added on the computer is. Nothing read is logged: not the name, not the
number.

Never from a test unless a test hands in its own client.
"""
import datetime as dt
import logging
import os
import re
import sys
import unicodedata

from travel import receipt as R          # the same photo preparation

logger = logging.getLogger(__name__)
MODEL = os.environ.get('PASSPORT_READ_MODEL', 'claude-haiku-4-5')

KINDS = ['passport', 'id', 'drivers_license', 'visa', 'arc', 'health',
         'residence', 'car_reg', 'mot', 'insurance', 'tax_id', 'other']


class ReadError(Exception):
    pass


SYSTEM = (
    "You read a photo of an identity or travel document - usually the data "
    "page of a passport, an ID card or a driving licence. Give the kind of "
    "document, the holder's name as it would be written normally (given "
    "names then surname, in ordinary capitals, e.g. 'Alexandra Mania', in "
    "Latin letters as printed on the document), the document number "
    "exactly as printed (no spaces), the issuing country as its usual "
    "English short name (e.g. 'Greece', 'Cyprus', 'United Kingdom'), and "
    "the dates of issue and expiry as YYYY-MM-DD. Use the machine-readable "
    "lines at the bottom to check what you read. If something cannot be "
    "read, leave it empty - never guess a number or a date.")

TOOL = {
    'name': 'record_document',
    'description': 'What the document says.',
    'input_schema': {
        'type': 'object',
        'properties': {
            'kind': {'type': 'string', 'enum': KINDS},
            'holder_name': {'type': 'string'},
            'document_number': {'type': 'string'},
            'country_of_issue': {'type': 'string'},
            'date_of_issue': {'type': 'string', 'description': 'YYYY-MM-DD or empty'},
            'expiry_date': {'type': 'string', 'description': 'YYYY-MM-DD or empty'},
        },
        'required': ['kind', 'holder_name', 'document_number',
                     'country_of_issue', 'date_of_issue', 'expiry_date'],
    },
}


def _client(client):
    if client is not None:
        return client
    if R.off():
        raise ReadError('Not from a test.')
    key = os.environ.get('ANTHROPIC_API_KEY')
    if not key:
        raise ReadError('The Anthropic key is not set on the server.')
    import anthropic
    return anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=1)


def call(media, b64, client=None):
    client = _client(client)
    try:
        msg = client.messages.create(
            model=MODEL, max_tokens=400, system=SYSTEM, tools=[TOOL],
            tool_choice={'type': 'tool', 'name': 'record_document'},
            messages=[{'role': 'user', 'content': [
                {'type': 'image', 'source': {'type': 'base64',
                                             'media_type': media,
                                             'data': b64}},
                {'type': 'text', 'text': 'Read this document.'}]}])
    except Exception as e:                              # noqa: BLE001
        # The type only - never the message, which could quote the photo.
        logger.warning('passport photo: %s', type(e).__name__)
        raise ReadError('Claude could not be reached (%s).' % type(e).__name__)
    for block in getattr(msg, 'content', None) or []:
        if getattr(block, 'type', '') == 'tool_use' and \
                isinstance(getattr(block, 'input', None), dict):
            return block.input
    raise ReadError('Nothing came back.')


def day(s):
    s = (s or '').strip()
    try:
        return dt.date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        return ''


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9 ]+', ' ', s).split()


def same_person(read_name, holders):
    """The holder name already used for this person, if one plainly is.

    'Alexandra Mania' from the photo is 'Alexandra Mania' in the register;
    'ALEXANDRA MARIA MANIA' is too (every word of the register's name is on
    the document). Anything less sure is left as read, to change by hand.
    """
    got = set(fold(read_name))
    if not got:
        return read_name
    hits = [h for h in holders if fold(h) and set(fold(h)) <= got]
    return hits[0] if len(hits) == 1 else read_name


def clean(found, holders=()):
    """What the form is filled with: only known kinds, real dates."""
    kind = (found.get('kind') or '').strip()
    name = ' '.join((found.get('holder_name') or '').split())[:200]
    number = re.sub(r'\s+', '', found.get('document_number') or '')[:50]
    return {
        'document_type': kind if kind in KINDS and kind != 'other' else '',
        'holder_name': same_person(name, holders) if name else '',
        'document_number': number,
        'country_of_issue': ' '.join((found.get('country_of_issue') or '').split())[:100],
        'date_of_issue': day(found.get('date_of_issue')),
        'expiry_date': day(found.get('expiry_date')),
    }


def read(data, content_type='', holders=(), client=None):
    try:
        media, b64 = R.prepare(data, content_type)
    except R.LookupError_ as e:
        raise ReadError(str(e))
    return clean(call(media, b64, client=client), holders)
