"""
Patient search. Names and MRNs are stored UPPERCASE (see Patient.save), so search is exact or prefix
matching on plain btree indexes; no UPPER()/ILIKE scans.

  term with a digit  -> MRN, exact          (names never contain digits)
  one word           -> last OR first name prefix
  two+ words         -> "LAST FIRST" or "FIRST LAST" prefixes ("Smith, John" works)
"""
import re

from django.db.models import Q

MIN_NAME_CHARS = 2  # a one-letter prefix matches a large share of all patients


def normalise(term):
    return " ".join((term or "").strip().upper().split())


def is_identifier(term):
    return any(c.isdigit() for c in term)


def search(qs, term):
    q = normalise(term)
    if not q:
        return qs
    if is_identifier(q):
        return qs.filter(mrn=q)
    words = [w for w in re.split(r"[,\s]+", q) if w]
    if min(len(w) for w in words) < MIN_NAME_CHARS:
        return qs.none()
    if len(words) == 1:
        w = words[0]
        return qs.filter(Q(last_name__startswith=w) | Q(first_name__startswith=w))
    a, b = words[0], words[1]
    return qs.filter(Q(last_name__startswith=a, first_name__startswith=b) | Q(last_name__startswith=b, first_name__startswith=a))
