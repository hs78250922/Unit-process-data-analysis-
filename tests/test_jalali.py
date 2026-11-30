import datetime

from u600.jalali import gregorian_to_jalali, jalali_to_gregorian


def test_jalali_known_dates():
    assert jalali_to_gregorian(1403, 1, 1) == (2024, 3, 20)
    assert gregorian_to_jalali(2024, 3, 20) == (1403, 1, 1)
    assert jalali_to_gregorian(1399, 12, 30) == (2021, 3, 20)
    assert jalali_to_gregorian(1375, 10, 12) == (1997, 1, 1)


def test_jalali_roundtrip_1996_2030():
    d = datetime.date(1996, 1, 1)
    end = datetime.date(2030, 12, 31)
    while d <= end:
        jy, jm, jd = gregorian_to_jalali(d.year, d.month, d.day)
        assert jalali_to_gregorian(jy, jm, jd) == (d.year, d.month, d.day), d
        d += datetime.timedelta(days=1)
