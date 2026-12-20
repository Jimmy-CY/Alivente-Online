# -*- coding: utf-8 -*-
"""hub/namedays.py - RA95, 20 Dec 2026. Greek Orthodox name days, built in.

Demetri, 20 Dec, asked how a new person's name day should be filled in:
"Built-in list". A first name, typed in Greek or in Latin letters (Giorgos,
George, Yiorgos, Γιώργος, Γεωργία), gives its day; Easter-linked days are
worked out for the year. The date is only a suggestion on the form - it can
always be changed, and nothing is filled in for a name not on the list.

    for_name('Demetri')  -> Day(name='Δημήτριος', month=10, day=26, ...)
    on(day, year)        -> the date in that year
"""
import datetime as dt
import unicodedata
from collections import namedtuple

Day = namedtuple('Day', 'saint month day easter note')
# month/day for a fixed day; easter = days after Orthodox Easter Sunday
# for a moving one (month/day None); note = said on the form.

GEORGE = 'On Easter Monday when 23 April falls before Easter.'


def F(saint, md, names, note=''):
    return (saint, md, None, names, note)


def E(saint, offset, names, note='Moves with Easter.'):
    return (saint, None, offset, names, note)


# Each: the saint's name, the day, every spelling that means it (Greek
# forms, short forms, and the usual Latin ones), lower case.
TABLE = [
    F('Βασίλειος', (1, 1), 'βασίλειος βασίλης βασιλική βασιλεία βάσω vasilis vasileios basil vassilis vasiliki vaso'),
    F('Θεοφάνης', (1, 6), 'θεοφάνης φάνης θεοφανία φανή ιορδάνης φώτης φωτεινή φώτω theofanis fanis iordanis fotis'),
    F('Ιωάννης', (1, 7), 'ιωάννης γιάννης γιάννος ιωάννα γιάννα γιαννούλα ioannis giannis yiannis john ioanna gianna joanna jane'),
    F('Θεοδόσιος', (1, 11), 'θεοδόσιος θεοδοσία theodosis theodosia'),
    F('Αντώνιος', (1, 17), 'αντώνιος αντώνης αντωνία τόνια antonis antonios antonia anthony'),
    F('Αθανάσιος', (1, 18), 'αθανάσιος θανάσης αθανασία νάσος athanasios thanasis athanasia'),
    F('Ευθύμιος', (1, 20), 'ευθύμιος θύμιος ευθυμία efthimios thimios efthymia'),
    F('Αναστάσιος', (1, 22), 'αναστάσιος τάσος anastasios tasos'),
    F('Τιμόθεος', (1, 22), 'τιμόθεος timotheos timothy'),
    F('Νεόφυτος', (1, 24), 'νεόφυτος neophytos neofytos'),
    F('Ξένη', (1, 24), 'ξένια ξένη xenia'),
    F('Γρηγόριος', (1, 25), 'γρηγόριος γρηγόρης γρηγορία grigoris gregory grigorios'),
    F('Τρύφων', (2, 1), 'τρύφων τρύφωνας tryfon'),
    F('Φώτιος', (2, 6), 'φώτιος fotios'),
    F('Χαράλαμπος', (2, 10), 'χαράλαμπος χαράλαμπος μπάμπης χαρά χαραλαμπία charalambos babis charalampos haris'),
    F('Βλάσιος', (2, 11), 'βλάσιος βλάσης vlasis'),
    F('Φωτεινή', (2, 26), 'φωτεινή φωτεινη φωτούλα fotini'),
    F('Ευδοκία', (3, 1), 'ευδοκία evdokia'),
    F('Αλέξιος', (3, 17), 'αλέξιος αλέξης alexis alexios'),
    F('Ευάγγελος', (3, 25), 'ευάγγελος βαγγέλης ευαγγελία βαγγελιώ λίτσα evangelos vangelis evangelia evagelia'),
    F('Γεώργιος', (4, 23), 'γεώργιος γιώργος γιωργος γεωργία γωγώ γιώργης george georgios giorgos yiorgos yorgos georgia', GEORGE),
    F('Μάρκος', (4, 25), 'μάρκος mark markos marcos', 'On Easter Tuesday when 25 April falls before Easter.'),
    F('Ειρήνη', (5, 5), 'ειρήνη ρένα ρένια irene irini erene rena'),
    F('Χριστόφορος', (5, 9), 'χριστόφορος christoforos christopher'),
    F('Κωνσταντίνος', (5, 21), 'κωνσταντίνος κώστας κωστής ντίνος κωνσταντίνα ντίνα κωνσταντία konstantinos kostas costas constantine konstantina dina'),
    F('Ελένη', (5, 21), 'ελένη έλενα λένα eleni elena helen lena'),
    F('Βαρνάβας', (6, 11), 'βαρνάβας varnavas barnabas'),
    F('Δαυίδ', (6, 26), 'δαυίδ δαβίδ david'),
    F('Πέτρος', (6, 29), 'πέτρος πετρούλα πέτρα petros peter petroula'),
    F('Παύλος', (6, 29), 'παύλος παυλίνα παύλα pavlos paul pavlina'),
    F('Απόστολος', (6, 30), 'απόστολος τόλης αποστολία apostolos tolis apostolia'),
    F('Κοσμάς', (7, 1), 'κοσμάς δαμιανός anargyros ανάργυρος kosmas damianos'),
    F('Κυριακή', (7, 7), 'κυριακή κική kyriaki kiki'),
    F('Μαρίνα', (7, 17), 'μαρίνα μαργαρίτα marina margarita'),
    F('Ηλίας', (7, 20), 'ηλίας λίας ηλιάνα ilias elias iliana'),
    F('Μαγδαληνή', (7, 22), 'μαγδαληνή μαρκέλλα magdalini markella'),
    F('Χριστίνα', (7, 24), 'χριστίνα christina xristina', 'Some Christinas celebrate on Christmas Day.'),
    F('Παρασκευή', (7, 26), 'παρασκευή βούλα βιβή paraskevi voula vivi'),
    F('Παντελεήμων', (7, 27), 'παντελεήμων παντελής pantelis panteleimon'),
    F('Σωτήριος', (8, 6), 'σωτήριος σωτήρης σωτηρία sotiris sotiria'),
    F('Μαρία', (8, 15), 'μαρία μαίρη μαρούλα μαριάννα μάρω δέσποινα παναγιώτης παναγιώτα γιώτα πάνος μαριλένα maria mary panagiotis panayiotis panos giota despina'),
    F('Φανούριος', (8, 27), 'φανούριος φανούρης fanourios'),
    F('Αλέξανδρος', (8, 30), 'αλέξανδρος αλέκος αλεξάνδρα αλέκα αλεξία alexandros alexander alexandra aleka alex'),
    F('Αριστείδης', (8, 31), 'αριστείδης aristidis'),
    F('Ζαχαρίας', (9, 5), 'ζαχαρίας zacharias'),
    F('Σταύρος', (9, 14), 'σταύρος σταυρούλα σταυριανή stavros stavroula'),
    F('Σοφία', (9, 17), 'σοφία πίστη ελπίδα αγάπη sofia sophia pisti elpida agapi'),
    F('Ευστάθιος', (9, 20), 'ευστάθιος στάθης ευσταθία efstathios stathis'),
    F('Θέκλα', (9, 24), 'θέκλα thekla'),
    F('Ευφροσύνη', (9, 25), 'ευφροσύνη effrosyni'),
    F('Κυριάκος', (9, 29), 'κυριάκος kyriakos'),
    F('Διονύσιος', (10, 3), 'διονύσιος διονύσης διονυσία dionysis dionysios'),
    F('Κλεοπάτρα', (10, 19), 'κλεοπάτρα kleopatra cleopatra'),
    F('Γεράσιμος', (10, 20), 'γεράσιμος gerasimos'),
    F('Ιάκωβος', (10, 23), 'ιάκωβος iakovos james jacob'),
    F('Δημήτριος', (10, 26), 'δημήτριος δημήτρης μήτσος τάκης δήμος δήμητρα μίμης dimitrios dimitris demetris demetri demetrios jimmy dimitra demetra mimis'),
    F('Νέστωρ', (10, 27), 'νέστωρ νέστορας nestor'),
    F('Ορέστης', (11, 10), 'ορέστης orestis'),
    F('Μιχαήλ', (11, 8), 'μιχαήλ μιχάλης μιχαέλα γαβριήλ γαβριέλα άγγελος αγγελική αγγελικη άντζελα αντζελική ταξιάρχης μιχαλία michail michalis michael gavriil gabriel angelos angeliki angela angie angy taxiarchis'),
    F('Νεκτάριος', (11, 9), 'νεκτάριος νεκταρία nektarios'),
    F('Μηνάς', (11, 11), 'μηνάς minas'),
    F('Φίλιππος', (11, 14), 'φίλιππος φιλίππα filippos philip'),
    F('Ματθαίος', (11, 16), 'ματθαίος ματθαιος matthaios matthew'),
    F('Αικατερίνη', (11, 25), 'αικατερίνη κατερίνα καίτη κατίνα ekaterini katerina catherine katie kaiti'),
    F('Στυλιανός', (11, 26), 'στυλιανός στέλιος στέλλα στυλιανή stylianos stelios stella styliani'),
    F('Ανδρέας', (11, 30), 'ανδρέας αντρέας ανδρούλα αντρούλα ανδριανή andreas andrew androulla'),
    F('Βαρβάρα', (12, 4), 'βαρβάρα barbara varvara'),
    F('Σάββας', (12, 5), 'σάββας σαββίνα savvas sabbas'),
    F('Νικόλαος', (12, 6), 'νικόλαος νίκος νικολέτα νικολίτσα νικόλας nikolaos nikos nicholas nicolas nikoletta niko'),
    F('Σπυρίδων', (12, 12), 'σπυρίδων σπύρος σπυριδούλα spyros spiros spyridon'),
    F('Ελευθέριος', (12, 15), 'ελευθέριος λευτέρης ελευθερία eleftherios lefteris eleftheria'),
    F('Δανιήλ', (12, 17), 'δανιήλ daniel'),
    F('Αναστασία', (12, 22), 'αναστασία natasha anastasia'),
    F('Ευγενία', (12, 24), 'ευγενία ευγένιος jenny evgenia eugenia'),
    F('Χρήστος', (12, 25), 'χρήστος χριστόδουλος χριστάκης χρυσούλα εμμανουήλ μανώλης μανόλης εμμανουέλα christos chris christodoulos manolis emmanouil emmanuel'),
    F('Στέφανος', (12, 27), 'στέφανος στεφανία stefanos stephen stefania'),
    # Easter-linked (offsets from Orthodox Easter Sunday).
    E('Θεόδωρος', -43, 'θεόδωρος θοδωρής θεοδώρα δώρα theodoros thodoris theodore theodora dora',
      'The first Saturday of Lent; moves with Easter.'),
    E('Λάζαρος', -8, 'λάζαρος lazaros', 'The Saturday before Palm Sunday; moves with Easter.'),
    E('Λάμπρος', 0, 'λάμπρος πασχάλης ανέστης λαμπρινή αναστάσης lambros paschalis anestis', 'Easter Sunday.'),
    E('Ραφαήλ', 2, 'ραφαήλ raphael rafail', 'Easter Tuesday.'),
    E('Ζωή', 5, 'ζωή ζήσης ζωής zoe zoi zisis', 'The Friday after Easter.'),
    E('Θωμάς', 7, 'θωμάς θωμαΐς thomas tomas', 'The Sunday after Easter.'),
]


def fold(s):
    s = unicodedata.normalize('NFKD', (s or '').strip().lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return s.replace('ς', 'σ')


INDEX = {}
for saint, md, easter, names, note in TABLE:
    d = Day(saint, md[0] if md else None, md[1] if md else None, easter, note)
    for n in names.split():
        INDEX.setdefault(fold(n), d)


def easter(year):
    """Orthodox Easter Sunday (Gregorian date), 1900-2099."""
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    return dt.date(year, month, day + 1) + dt.timedelta(days=13)


def on(d, year):
    """The date of this name day in `year`."""
    if d.easter is not None:
        return easter(year) + dt.timedelta(days=d.easter)
    when = dt.date(year, d.month, d.day)
    if d.month == 4 and d.day in (23, 25):              # George, Mark
        e = easter(year)
        if when < e:
            return e + dt.timedelta(days=1 if d.day == 23 else 2)
    return when


def for_name(name):
    """The name day for the first name in `name`, or None."""
    for w in (name or '').replace('-', ' ').split():
        hit = INDEX.get(fold(w))
        if hit:
            return hit
        break                                           # the first name only
    return None


def next_on(d, today):
    when = on(d, today.year)
    return when if when >= today else on(d, today.year + 1)
