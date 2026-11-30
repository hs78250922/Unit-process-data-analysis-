"""Jalali (Persian) <-> Gregorian calendar conversion, pure Python.

Used for LAB / FORMULA / equipment Excel files named and dated with
Persian years 1401-1405 (approx. 2022-2026 Gregorian).

Algorithm ported from the widely used jalaali-js implementation.
"""
from __future__ import annotations

import datetime as _dt
import re

_BREAKS = [-61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635,
           2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178]

_JALALI_MONTHS = {
    "farvardin": 1, "ordibehesht": 2, "khordad": 3, "tir": 4,
    "mordad": 5, "shahrivar": 6, "mehr": 7, "aban": 8,
    "azar": 9, "dey": 10, "bahman": 11, "esfand": 12,
}

_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _div(a: int, b: int) -> int:
    return int(a / b)


def _jal_cal(jy: int):
    bl = len(_BREAKS)
    gy = jy + 621
    leap_j = -14
    jp = _BREAKS[0]
    jump = 0
    for i in range(1, bl):
        jm = _BREAKS[i]
        jump = jm - jp
        if jy < jm:
            break
        leap_j += _div(jump, 33) * 8 + _div(jump % 33, 4)
        jp = jm
    n = jy - jp
    leap_j += _div(n, 33) * 8 + _div((n % 33) + 3, 4)
    if (jump % 33) == 4 and jump - n == 4:
        leap_j += 1
    leap_g = _div(gy, 4) - _div((_div(gy, 100) + 1) * 3, 4) - 150
    march = 20 + leap_j - leap_g
    if jump - n < 6:
        n = n - jump + _div(jump + 4, 33) * 33
    leap = (((n + 1) % 33) - 1) % 4
    if leap == -1:
        leap = 4
    return leap, gy, march


def _g2d(gy: int, gm: int, gd: int) -> int:
    d = _div((gy + _div(gm - 8, 6) + 100100) * 1461, 4)
    d += _div(153 * ((gm + 9) % 12) + 2, 5) + gd - 34840408
    d = d - _div(_div(gy + 100100 + _div(gm - 8, 6), 100) * 3, 4) + 752
    return d


def _d2g(jdn: int):
    j = 4 * jdn + 139361631
    j += _div(_div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908
    i = _div((j % 1461), 4) * 5 + 308
    gd = _div((i % 153), 5) + 1
    gm = (i // 153) % 12 + 1
    gy = _div(j, 1461) - 100100 + _div(8 - gm, 6)
    return gy, gm, gd


def jalali_to_gregorian(jy: int, jm: int, jd: int):
    """Convert a Jalali date to a (year, month, day) Gregorian tuple."""
    leap, gy, march = _jal_cal(jy)
    jdn = _g2d(gy, 3, march) + (jm - 1) * 31 - _div(jm, 7) * (jm - 7) + jd - 1
    return _d2g(jdn)


def gregorian_to_jalali(gy: int, gm: int, gd: int):
    """Convert a Gregorian date to a (jy, jm, jd) Jalali tuple."""
    jdn = _g2d(gy, gm, gd)
    return jalali_day_number_to_jalali(jdn)


def jalali_day_number_to_jalali(jdn: int):
    gy = _d2g(jdn)[0]
    jy = gy - 621
    leap, _gy, march = _jal_cal(jy)
    jdn1f = _g2d(gy, 3, march)
    k = jdn - jdn1f
    if k >= 0:
        if k <= 185:
            return jy, 1 + _div(k, 31), (k % 31) + 1
        k -= 186
    else:
        jy -= 1
        k += 179
        if _jal_cal(jy)[0] == 1:
            k += 1
    return jy, 7 + _div(k, 30), (k % 30) + 1


def jalali_to_datetime(jy: int, jm: int, jd: int, hour: int = 0, minute: int = 0,
                       second: int = 0) -> _dt.datetime:
    gy, gm, gd = jalali_to_gregorian(jy, jm, jd)
    return _dt.datetime(gy, gm, gd, hour, minute, second)


def datetime_to_jalali(dt: _dt.datetime):
    jdn = _g2d(dt.year, dt.month, dt.day)
    jy, jm, jd = jalali_day_number_to_jalali(jdn)
    return jy, jm, jd


def format_jalali(dt: _dt.datetime) -> str:
    jy, jm, jd = datetime_to_jalali(dt)
    return f"{jy:04d}/{jm:02d}/{jd:02d}"


def parse_jalali(text: str, hour: int = 0, minute: int = 0, second: int = 0):
    """Parse a Jalali date string like '1402/05/12', '12-05-1402', '۱۴۰۲.۵.۱۲'.

    Accepts ``/``, ``-``, ``.`` and space separators, Persian digits, and
    year-first or day-first ordering (year is always >= 1300).
    Returns a Gregorian datetime, or None when parsing fails.
    """
    if text is None:
        return None
    if isinstance(text, _dt.datetime):
        return text
    s = str(text).strip().translate(_PERSIAN_DIGITS)
    m = re.search(r"(\d{3,4})\s*[/\-.،]\s*(\d{1,2})\s*[/\-.،]\s*(\d{1,2})", s)
    if not m:
        m = re.search(r"(\d{1,2})\s*[/\-.،]\s*(\d{1,2})\s*[/\-.،]\s*(\d{3,4})", s)
        if not m:
            return None
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        y, a, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 1300:
        return None
    try:
        # year-first: 1402/05/12 ; day-first: 12/05/1402
        if m.re.pattern.startswith(r"(\d{1,2})"):
            jd, jm, jyy = a, b, y
        else:
            jyy, jm, jd = y, a, b
        if jd > 31 >= jm:
            jd, jm = jm, jd
        return jalali_to_datetime(jyy, jm, jd, hour, minute, second)
    except (ValueError, IndexError):
        return None
