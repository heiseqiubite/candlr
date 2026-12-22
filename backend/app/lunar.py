"""Chinese lunar calendar (1900-2100) conversion and helpers.

Uses the standard 20-bit per-year table verified day-by-day against
Purple Mountain Observatory (GB/T 33661-2017 / lunar-python) for all 73,412 days
from 1900-01-31 through lunar 2100-12-29.

Bit layout of each LUNAR_INFO[year - 1900] entry:
  - bits 0..3  (info & 0xF): leap month number (1..12), or 0 if no leap month
  - bit  16    (info & 0x10000): 1 if leap month has 30 days, 0 if 29 days
  - bits 4..15 (info & (0x8000 >> (m - 1))): 1 if regular month m has 30 days, 0 if 29
"""

from datetime import date, timedelta

MIN_LUNAR_YEAR = 1900
MAX_LUNAR_YEAR = 2100
_LUNAR_EPOCH = date(1900, 1, 31)  # Lunar 1900-01-01

# fmt: off
LUNAR_INFO = (
    0x04bd8, 0x04ae0, 0x0a570, 0x054d5, 0x0d260, 0x0d950, 0x16554, 0x056a0, 0x09ad0, 0x055d2,
    0x04ae0, 0x0a5b6, 0x0a4d0, 0x0d250, 0x1d255, 0x0b540, 0x0d6a0, 0x0ada2, 0x095b0, 0x14977,
    0x04970, 0x0a4b0, 0x0b4b5, 0x06a50, 0x06d40, 0x1ab54, 0x02b60, 0x09570, 0x052f2, 0x04970,
    0x06566, 0x0d4a0, 0x0ea50, 0x16a95, 0x05ad0, 0x02b60, 0x186e3, 0x092e0, 0x1c8d7, 0x0c950,
    0x0d4a0, 0x1d8a6, 0x0b550, 0x056a0, 0x1a5b4, 0x025d0, 0x092d0, 0x0d2b2, 0x0a950, 0x0b557,
    0x06ca0, 0x0b550, 0x15355, 0x04da0, 0x0a5b0, 0x14573, 0x052b0, 0x0a9a8, 0x0e950, 0x06aa0,
    0x0aea6, 0x0ab50, 0x04b60, 0x0aae4, 0x0a570, 0x05260, 0x0f263, 0x0d950, 0x05b57, 0x056a0,
    0x096d0, 0x04dd5, 0x04ad0, 0x0a4d0, 0x0d4d4, 0x0d250, 0x0d558, 0x0b540, 0x0b6a0, 0x195a6,
    0x095b0, 0x049b0, 0x0a974, 0x0a4b0, 0x0b27a, 0x06a50, 0x06d40, 0x0af46, 0x0ab60, 0x09570,
    0x04af5, 0x04970, 0x064b0, 0x074a3, 0x0ea50, 0x06b58, 0x05ac0, 0x0ab60, 0x096d5, 0x092e0,
    0x0c960, 0x0d954, 0x0d4a0, 0x0da50, 0x07552, 0x056a0, 0x0abb7, 0x025d0, 0x092d0, 0x0cab5,
    0x0a950, 0x0b4a0, 0x0baa4, 0x0ad50, 0x055d9, 0x04ba0, 0x0a5b0, 0x15176, 0x052b0, 0x0a930,
    0x07954, 0x06aa0, 0x0ad50, 0x05b52, 0x04b60, 0x0a6e6, 0x0a4e0, 0x0d260, 0x0ea65, 0x0d530,
    0x05aa0, 0x076a3, 0x096d0, 0x04afb, 0x04ad0, 0x0a4d0, 0x1d0b6, 0x0d250, 0x0d520, 0x0dd45,
    0x0b5a0, 0x056d0, 0x055b2, 0x049b0, 0x0a577, 0x0a4b0, 0x0aa50, 0x1b255, 0x06d20, 0x0ada0,
    0x14b63, 0x09370, 0x049f8, 0x04970, 0x064b0, 0x168a6, 0x0ea50, 0x06b20, 0x1a6c4, 0x0aae0,
    0x092e0, 0x0d2e3, 0x0c960, 0x0d557, 0x0d4a0, 0x0da50, 0x05d55, 0x056a0, 0x0a6d0, 0x055d4,
    0x052d0, 0x0a9b8, 0x0a950, 0x0b4a0, 0x0b6a6, 0x0ad50, 0x055a0, 0x0aba4, 0x0a5b0, 0x052b0,
    0x0b273, 0x06930, 0x07337, 0x06aa0, 0x0ad50, 0x14b55, 0x04b60, 0x0a570, 0x054e4, 0x0d160,
    0x0e968, 0x0d520, 0x0daa0, 0x16aa6, 0x056d0, 0x04ae0, 0x0a9d4, 0x0a2d0, 0x0d150, 0x0f252,
    0x0d520,
)
# fmt: on

LUNAR_MONTH_NAMES = ("正月", "二月", "三月", "四月", "五月", "六月", "七月", "八月", "九月", "十月", "冬月", "腊月")
LUNAR_DAY_NAMES = (
    "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
)


def _check_year(year: int) -> None:
    if not (MIN_LUNAR_YEAR <= year <= MAX_LUNAR_YEAR):
        raise ValueError(f"Lunar year must be between {MIN_LUNAR_YEAR} and {MAX_LUNAR_YEAR}")


def leap_month(year: int) -> int:
    """Returns the leap month number (1-12) for `year`, or 0 if none."""
    _check_year(year)
    return LUNAR_INFO[year - MIN_LUNAR_YEAR] & 0xF


def leap_month_days(year: int) -> int:
    """Days in `year`'s leap month (29 or 30), or 0 if it has no leap month."""
    if not leap_month(year):
        return 0
    return 30 if (LUNAR_INFO[year - MIN_LUNAR_YEAR] & 0x10000) else 29


def month_days(year: int, month: int, is_leap: bool = False) -> int:
    """Days in the given lunar month (29 or 30)."""
    _check_year(year)
    if not (1 <= month <= 12):
        raise ValueError("Lunar month must be between 1 and 12")
    if is_leap:
        if leap_month(year) != month:
            raise ValueError(f"Lunar year {year} has no leap month {month}")
        return leap_month_days(year)
    return 30 if (LUNAR_INFO[year - MIN_LUNAR_YEAR] & (0x8000 >> (month - 1))) else 29


def year_days(year: int) -> int:
    """Total days in a lunar year."""
    _check_year(year)
    info = LUNAR_INFO[year - MIN_LUNAR_YEAR]
    total = 348  # 12 * 29
    mask = 0x8000
    while mask > 0x8:
        if info & mask:
            total += 1
        mask >>= 1
    return total + leap_month_days(year)


# Precompute cumulative day offsets for O(1) year lookups.
_YEAR_OFFSETS: list[int] = [0]
for _y in range(MIN_LUNAR_YEAR, MAX_LUNAR_YEAR + 1):
    _YEAR_OFFSETS.append(_YEAR_OFFSETS[-1] + year_days(_y))

_MAX_SOLAR_DATE = _LUNAR_EPOCH + timedelta(days=_YEAR_OFFSETS[-1] - 1)


def validate_lunar_date(year: int | None, month: int, day: int, is_leap: bool = False) -> str | None:
    """Returns an error message if invalid, or None if valid."""
    if not (1 <= month <= 12):
        return "Lunar month must be between 1 and 12"
    if not (1 <= day <= 30):
        return "Lunar day must be between 1 and 30"
    if year is None:
        return None
    if not (MIN_LUNAR_YEAR <= year <= MAX_LUNAR_YEAR):
        return f"Lunar year must be between {MIN_LUNAR_YEAR} and {MAX_LUNAR_YEAR}"
    if is_leap and leap_month(year) != month:
        return f"Lunar year {year} has no leap month {month}"
    max_day = month_days(year, month, is_leap)
    if day > max_day:
        prefix = "leap " if is_leap else ""
        return f"Lunar {year} {prefix}month {month} only has {max_day} days"
    return None


def lunar_to_solar(year: int, month: int, day: int, is_leap: bool = False) -> date:
    """Exact conversion from a valid lunar date to a Gregorian date."""
    error = validate_lunar_date(year, month, day, is_leap)
    if error:
        raise ValueError(error)
    offset = _YEAR_OFFSETS[year - MIN_LUNAR_YEAR]
    lm = leap_month(year)
    for m in range(1, month):
        offset += month_days(year, m, False)
        if lm == m:
            offset += leap_month_days(year)
    if is_leap:
        offset += month_days(year, month, False)
    offset += day - 1
    return _LUNAR_EPOCH + timedelta(days=offset)


def safe_lunar_to_solar(year: int, month: int, day: int, is_leap: bool = False) -> date:
    """Converts a recurring lunar date for `year`:
    - If `is_leap` is True and `year` has no matching leap month, falls back to
      regular month `month`.
    - Clamps day 30 to day 29 if the resolved month only has 29 days.
    """
    _check_year(year)
    use_leap = is_leap and (leap_month(year) == month)
    clamped_day = min(day, month_days(year, month, use_leap))
    return lunar_to_solar(year, month, clamped_day, use_leap)


def solar_to_lunar(solar_date: date) -> tuple[int, int, int, bool]:
    """Converts a Gregorian date (1900-01-31 .. 2101-01-28) to
    `(lunar_year, month, day, is_leap)`."""
    if solar_date < _LUNAR_EPOCH or solar_date > _MAX_SOLAR_DATE:
        raise ValueError(f"Date {solar_date} is outside supported lunar range")
    offset = (solar_date - _LUNAR_EPOCH).days
    # Binary search on _YEAR_OFFSETS
    lo, hi = 0, MAX_LUNAR_YEAR - MIN_LUNAR_YEAR
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _YEAR_OFFSETS[mid] <= offset:
            lo = mid
        else:
            hi = mid - 1
    year = MIN_LUNAR_YEAR + lo
    rem = offset - _YEAR_OFFSETS[lo]
    lm = leap_month(year)
    for m in range(1, 13):
        days = month_days(year, m, False)
        if rem < days:
            return year, m, rem + 1, False
        rem -= days
        if lm == m:
            ldays = leap_month_days(year)
            if rem < ldays:
                return year, m, rem + 1, True
            rem -= ldays
    raise ValueError(f"Failed to convert {solar_date} to lunar date")


def month_sequence_index(year: int, month: int, is_leap: bool = False) -> int:
    """0-based index of a lunar month starting from 1900 month 1."""
    _check_year(year)
    idx = 0
    for y in range(MIN_LUNAR_YEAR, year):
        idx += 13 if leap_month(y) else 12
    lm = leap_month(year)
    for m in range(1, month):
        idx += 1
        if lm == m:
            idx += 1
    if is_leap:
        if lm != month:
            raise ValueError(f"Lunar year {year} has no leap month {month}")
        idx += 1
    return idx


def month_from_sequence_index(index: int) -> tuple[int, int, bool]:
    """Inverse of `month_sequence_index`: returns `(lunar_year, month, is_leap)`."""
    if index < 0:
        raise ValueError("Lunar month sequence index out of range")
    rem = index
    for y in range(MIN_LUNAR_YEAR, MAX_LUNAR_YEAR + 1):
        lm = leap_month(y)
        months_in_year = 13 if lm else 12
        if rem < months_in_year:
            for m in range(1, 13):
                if rem == 0:
                    return y, m, False
                rem -= 1
                if lm == m:
                    if rem == 0:
                        return y, m, True
                    rem -= 1
        rem -= months_in_year
    raise ValueError("Lunar month sequence index exceeds 2100")


def format_lunar_zh(month: int, day: int, year: int | None = None, is_leap: bool = False) -> str:
    """Formats a lunar date in Chinese, e.g. '农历 1990年闰五月初五' or '农历 正月十五'."""
    leap_prefix = "闰" if is_leap else ""
    md = f"{leap_prefix}{LUNAR_MONTH_NAMES[month - 1]}{LUNAR_DAY_NAMES[day - 1]}"
    return f"农历 {year}年{md}" if year is not None else f"农历 {md}"
