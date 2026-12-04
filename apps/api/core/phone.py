import re
_AR = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
E164 = re.compile(r"^\+20(10|11|12|15)\d{8}$")
def normalize_egyptian_phone(raw):
    """Accepts 010xxxxxxxx, +2010xxxxxxxx, 002010xxxxxxxx, 2010xxxxxxxx (Arabic digits ok). Returns +20... or None."""
    if raw is None: return None
    s = re.sub(r"[\s\-().]", "", str(raw).translate(_AR))
    if s.startswith("00"): s = "+" + s[2:]
    if s.startswith("+20"): n = s
    elif s.startswith("20") and len(s) == 12: n = "+" + s
    elif s.startswith("0") and len(s) == 11: n = "+20" + s[1:]
    else: return None
    return n if E164.match(n) else None
def wa_me_number(e164): return e164.lstrip("+")
