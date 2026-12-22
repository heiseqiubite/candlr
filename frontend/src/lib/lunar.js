// Chinese lunar calendar (1900-2100) conversion and formatting.
// Exact mirror of backend/app/lunar.py (verified day-by-day against Purple
// Mountain Observatory / GB/T 33661-2017 for all 73,412 days).

export const MIN_LUNAR_YEAR = 1900;
export const MAX_LUNAR_YEAR = 2100;

const DAY_MS = 24 * 60 * 60 * 1000;
const EPOCH_UTC_DAYS = Math.round(Date.UTC(1900, 0, 31) / DAY_MS);

export const LUNAR_INFO = [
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
];

export const LUNAR_MONTH_NAMES = [
  "正月", "二月", "三月", "四月", "五月", "六月",
  "七月", "八月", "九月", "十月", "冬月", "腊月",
];

export const LUNAR_DAY_NAMES = [
  "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
  "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
  "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
];

export function inLunarRange(year) {
  return Number.isInteger(year) && year >= MIN_LUNAR_YEAR && year <= MAX_LUNAR_YEAR;
}

export function leapMonth(year) {
  if (!inLunarRange(year)) return 0;
  return LUNAR_INFO[year - MIN_LUNAR_YEAR] & 0xf;
}

export function leapMonthDays(year) {
  if (!leapMonth(year)) return 0;
  return LUNAR_INFO[year - MIN_LUNAR_YEAR] & 0x10000 ? 30 : 29;
}

export function lunarMonthDays(year, month, isLeap = false) {
  if (!inLunarRange(year) || month < 1 || month > 12) return 0;
  if (isLeap) {
    return leapMonth(year) === month ? leapMonthDays(year) : 0;
  }
  return LUNAR_INFO[year - MIN_LUNAR_YEAR] & (0x8000 >> (month - 1)) ? 30 : 29;
}

export function lunarYearDays(year) {
  const info = LUNAR_INFO[year - MIN_LUNAR_YEAR];
  let total = 348;
  for (let mask = 0x8000; mask > 0x8; mask >>= 1) {
    if (info & mask) total += 1;
  }
  return total + leapMonthDays(year);
}

const YEAR_OFFSETS = [0];
for (let y = MIN_LUNAR_YEAR; y <= MAX_LUNAR_YEAR; y++) {
  YEAR_OFFSETS.push(YEAR_OFFSETS[YEAR_OFFSETS.length - 1] + lunarYearDays(y));
}
const MAX_OFFSET = YEAR_OFFSETS[YEAR_OFFSETS.length - 1] - 1;

function utcDaysToYmd(daysSinceEpoch) {
  const d = new Date((EPOCH_UTC_DAYS + daysSinceEpoch) * DAY_MS);
  return { year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, day: d.getUTCDate() };
}

function ymdToOffset(year, month, day) {
  return Math.round(Date.UTC(year, month - 1, day) / DAY_MS) - EPOCH_UTC_DAYS;
}

export function lunarToSolar(year, month, day, isLeap = false) {
  const maxDay = lunarMonthDays(year, month, isLeap);
  if (!maxDay || day < 1 || day > maxDay) return null;
  let offset = YEAR_OFFSETS[year - MIN_LUNAR_YEAR];
  const lm = leapMonth(year);
  for (let m = 1; m < month; m++) {
    offset += lunarMonthDays(year, m, false);
    if (lm === m) offset += leapMonthDays(year);
  }
  if (isLeap) offset += lunarMonthDays(year, month, false);
  offset += day - 1;
  return utcDaysToYmd(offset);
}

export function safeLunarToSolar(year, month, day, isLeap = false) {
  if (!inLunarRange(year)) return null;
  const useLeap = Boolean(isLeap) && leapMonth(year) === month;
  const maxDay = lunarMonthDays(year, month, useLeap);
  const clamped = Math.min(day, maxDay);
  return lunarToSolar(year, month, clamped, useLeap);
}

export function solarToLunar(year, month, day) {
  const offset = ymdToOffset(year, month, day);
  if (offset < 0 || offset > MAX_OFFSET) return null;
  let lo = 0;
  let hi = MAX_LUNAR_YEAR - MIN_LUNAR_YEAR;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (YEAR_OFFSETS[mid] <= offset) lo = mid;
    else hi = mid - 1;
  }
  const lunarYear = MIN_LUNAR_YEAR + lo;
  let rem = offset - YEAR_OFFSETS[lo];
  const lm = leapMonth(lunarYear);
  for (let m = 1; m <= 12; m++) {
    const days = lunarMonthDays(lunarYear, m, false);
    if (rem < days) return { year: lunarYear, month: m, day: rem + 1, isLeap: false };
    rem -= days;
    if (lm === m) {
      const ldays = leapMonthDays(lunarYear);
      if (rem < ldays) return { year: lunarYear, month: m, day: rem + 1, isLeap: true };
      rem -= ldays;
    }
  }
  return null;
}

export function lunarMonthSequenceIndex(year, month, isLeap = false) {
  let idx = 0;
  for (let y = MIN_LUNAR_YEAR; y < year; y++) {
    idx += leapMonth(y) ? 13 : 12;
  }
  const lm = leapMonth(year);
  for (let m = 1; m < month; m++) {
    idx += 1;
    if (lm === m) idx += 1;
  }
  if (isLeap && lm === month) idx += 1;
  return idx;
}

export function isChineseLocale(locale) {
  return typeof locale === "string" && locale.toLowerCase().startsWith("zh");
}

export function lunarMonthLabel(month, locale = "zh-CN") {
  if (isChineseLocale(locale)) return LUNAR_MONTH_NAMES[month - 1] ?? String(month);
  return `${month}`;
}

export function lunarDayLabel(day, locale = "zh-CN") {
  if (isChineseLocale(locale)) return LUNAR_DAY_NAMES[day - 1] ?? String(day);
  return `${day}`;
}
