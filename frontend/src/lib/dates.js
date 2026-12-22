// Shared date/age formatting for events, used by Events and the
// calendar. Both read event.days_until, which the API always computes
// server-side (next occurrence from today), so age math never needs to know
// what "today" is on its own.
import * as m from "../paraglide/messages.js";
import { getLocale } from "../paraglide/runtime.js";
import {
  isChineseLocale,
  lunarDayLabel,
  lunarMonthDays,
  lunarMonthLabel,
  lunarMonthSequenceIndex,
  safeLunarToSolar,
  solarToLunar,
} from "./lunar.js";

// Localized full month name (month is 1-12).
export function monthName(month) {
  return new Intl.DateTimeFormat(getLocale(), { month: "long" }).format(new Date(2000, month - 1, 1));
}

// Array-like view over monthName() so existing MONTH_NAMES[i] callers keep
// working while evaluating lazily in the current locale.
export const MONTH_NAMES = new Proxy([], {
  get: (target, key) => (typeof key === "string" && /^\d+$/.test(key) ? monthName(Number(key) + 1) : target[key]),
});

// "March 5" / "March 5, 2024" in the current locale.
export function monthDay(month, day) {
  return new Intl.DateTimeFormat(getLocale(), { month: "long", day: "numeric" }).format(new Date(2000, month - 1, day));
}

export function formatLunarMonthDay(month, day, isLeap = false) {
  const locale = getLocale();
  if (isChineseLocale(locale)) {
    const leap = isLeap ? m.dates_lunar_leap_prefix() : "";
    return `${m.dates_lunar_prefix()} ${leap}${lunarMonthLabel(month, locale)}${lunarDayLabel(day, locale)}`;
  }
  const leap = isLeap ? m.dates_lunar_leap_prefix() : "";
  return `${m.dates_lunar_prefix()} ${leap}${month}/${day}`;
}

export function formatDate(event) {
  if (!event) return "";
  if (event.is_lunar) {
    const locale = getLocale();
    const isLeap = Boolean(event.is_leap_month);
    if (isChineseLocale(locale)) {
      const leap = isLeap ? m.dates_lunar_leap_prefix() : "";
      const md = `${leap}${lunarMonthLabel(event.month, locale)}${lunarDayLabel(event.day, locale)}`;
      return event.year_known && event.year
        ? `${m.dates_lunar_prefix()} ${event.year}年${md}`
        : `${m.dates_lunar_prefix()} ${md}`;
    }
    const base = formatLunarMonthDay(event.month, event.day, isLeap);
    return event.year_known && event.year ? `${base}, ${event.year}` : base;
  }
  if (!(event.year_known && event.year)) return monthDay(event.month, event.day);
  const date = new Date(2000, event.month - 1, event.day);
  date.setFullYear(event.year);
  return new Intl.DateTimeFormat(getLocale(), { year: "numeric", month: "long", day: "numeric" }).format(date);
}

// "3 days", "1 year": a count of the given unit (day/week/month/year).
export function unitCount(count, unit) {
  const one = count === 1;
  const key = `dates_count_${unit}_${one ? "one" : "other"}`;
  return m[key]({ count });
}

// Wraps the digits in an age/milestone string (e.g. "Turns 36") in a bold,
// accent-colored span so the number stands out. Purely presentational, so
// it's applied at render time rather than baked into the label functions
// themselves - those stay plain text for callers (like tests) that don't
// want markup. Safe to inject as-is: the input is always our own generated
// "Word N" text, never user-controlled. Browser-only call sites (built as
// innerHTML strings); server-rendered Astro components should use
// splitNumber instead so JSX handles escaping.
export function highlightNumber(text) {
  return text.replace(/\d+/, (n) => `<strong class="font-semibold text-accent dark:text-accent-light">${n}</strong>`);
}

// Same idea as highlightNumber, but splits the string into parts instead of
// building an HTML string - for Astro frontmatter (runs server-side, no DOM,
// so the innerHTML-based escapeHtml in avatar.js isn't available there).
export function splitNumber(text) {
  const match = text.match(/\d+/);
  if (!match) return { before: text, number: "", after: "" };
  return {
    before: text.slice(0, match.index),
    number: match[0],
    after: text.slice(match.index + match[0].length),
  };
}

export function dueLabel(daysUntil) {
  if (daysUntil === 0) return m.dates_today();
  if (daysUntil === 1) return m.dates_tomorrow();
  return m.dates_in_days({ days: daysUntil });
}

// ── Cadence ──
// An event type repeats "every `interval` `unit`s" (day, week, month, year;
// default every 1 year). Mirrors backend/app/events_logic.py: the date's
// month/day/year is where the cadence starts, and every cadence except
// "every 1 year" and "every 1 month" counts from that start, so it needs a
// known year.
export function isYearly(type) {
  return type.interval === 1 && type.unit === "year";
}

export function needsStartYear(type) {
  return !(type.interval === 1 && (type.unit === "month" || type.unit === "year"));
}

export function cadenceLabel(type) {
  return type.interval === 1
    ? m[`dates_every_${type.unit}`]()
    : m[`dates_every_n_${type.unit}s`]({ interval: type.interval });
}

const DAY_MS = 24 * 60 * 60 * 1000;

function daysInMonth(year, month) {
  return new Date(year, month, 0).getDate();
}

// Feb 29 in a non-leap year is Feb 28, like the backend.
function safeDate(year, month, day) {
  return new Date(year, month - 1, Math.min(day, month === 2 ? daysInMonth(year, 2) : day));
}

function utcDays(date) {
  return Math.round(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / DAY_MS);
}

function ymdUtcDays(y, m, d) {
  return Math.round(Date.UTC(y, m - 1, d) / DAY_MS);
}

// Whole `unit`s (the type's unit) from an event's start date to a date.
export function elapsedUnits(event, date) {
  const { unit } = event.event_type;
  if (event.is_lunar) {
    if (unit === "day" || unit === "week") {
      const start = safeLunarToSolar(event.year, event.month, event.day, Boolean(event.is_leap_month));
      if (!start) return 0;
      const days = utcDays(date) - ymdUtcDays(start.year, start.month, start.day);
      return unit === "week" ? Math.floor(days / 7) : days;
    }
    const target = solarToLunar(date.getFullYear(), date.getMonth() + 1, date.getDate());
    if (!target) return 0;
    if (unit === "month") {
      return (
        lunarMonthSequenceIndex(target.year, target.month, target.isLeap) -
        lunarMonthSequenceIndex(event.year, event.month, Boolean(event.is_leap_month))
      );
    }
    return target.year - event.year;
  }
  if (unit === "day" || unit === "week") {
    const days = utcDays(date) - utcDays(safeDate(event.year, event.month, event.day));
    return unit === "week" ? Math.floor(days / 7) : days;
  }
  if (unit === "month") return (date.getFullYear() - event.year) * 12 + date.getMonth() + 1 - event.month;
  return date.getFullYear() - event.year;
}

// "7 months", for a date on a non-yearly cadence; "" before it has started
// or when the start year isn't known.
function countLabel(event, date) {
  if (!event.year_known || !event.year) return "";
  const count = elapsedUnits(event, date);
  return count > 0 ? unitCount(count, event.event_type.unit) : "";
}

function lunarOccursOn(event, year, month, day) {
  const type = event.event_type;
  const known = Boolean(event.year_known && event.year);
  const isLeap = Boolean(event.is_leap_month);
  const cellLunar = solarToLunar(year, month, day);
  if (!cellLunar) return false;

  if (known && needsStartYear(type)) {
    const start = safeLunarToSolar(event.year, event.month, event.day, isLeap);
    if (!start) return false;
    const diffDays = ymdUtcDays(year, month, day) - ymdUtcDays(start.year, start.month, start.day);
    if (diffDays < 0) return false;
    if (type.unit === "day" || type.unit === "week") {
      const period = type.interval * (type.unit === "week" ? 7 : 1);
      return diffDays % period === 0;
    }
    if (type.unit === "month") {
      const months =
        lunarMonthSequenceIndex(cellLunar.year, cellLunar.month, cellLunar.isLeap) -
        lunarMonthSequenceIndex(event.year, event.month, isLeap);
      if (months < 0 || months % type.interval !== 0) return false;
      return cellLunar.day === Math.min(event.day, lunarMonthDays(cellLunar.year, cellLunar.month, cellLunar.isLeap));
    }
    const years = cellLunar.year - event.year;
    if (years < 0 || years % type.interval !== 0) return false;
    const target = safeLunarToSolar(cellLunar.year, event.month, event.day, isLeap);
    return Boolean(target && target.year === year && target.month === month && target.day === day);
  }

  if (type.unit === "month") {
    if (known) {
      const months =
        lunarMonthSequenceIndex(cellLunar.year, cellLunar.month, cellLunar.isLeap) -
        lunarMonthSequenceIndex(event.year, event.month, isLeap);
      if (months < 0) return false;
    }
    return cellLunar.day === Math.min(event.day, lunarMonthDays(cellLunar.year, cellLunar.month, cellLunar.isLeap));
  }

  if (known && cellLunar.year < event.year) return false;
  const target = safeLunarToSolar(cellLunar.year, event.month, event.day, isLeap);
  return Boolean(target && target.year === year && target.month === month && target.day === day);
}

// Whether the event lands on this calendar day (month is 1-12). Used to
// place dates on the calendar page for whichever month/year is in view.
export function occursOn(event, year, month, day) {
  if (event.is_lunar) return lunarOccursOn(event, year, month, day);
  const type = event.event_type;
  const known = event.year_known && event.year;
  if (known && needsStartYear(type)) {
    const cell = new Date(year, month - 1, day);
    if (cell < safeDate(event.year, event.month, event.day)) return false;
    if (type.unit === "day" || type.unit === "week") {
      const period = type.interval * (type.unit === "week" ? 7 : 1);
      return (utcDays(cell) - utcDays(safeDate(event.year, event.month, event.day))) % period === 0;
    }
    if (type.unit === "month") {
      const months = (year - event.year) * 12 + month - event.month;
      return months % type.interval === 0 && day === Math.min(event.day, daysInMonth(year, month));
    }
    const years = year - event.year;
    return years % type.interval === 0 && month === event.month && day === (event.month === 2 && event.day === 29 ? daysInMonth(year, 2) : event.day);
  }
  // Every month or every year on the same day, which need no start year.
  // Not shown before the year it started in, when that is known.
  if (type.unit === "month") {
    if (known && (year - event.year) * 12 + month - event.month < 0) return false;
    return day === Math.min(event.day, daysInMonth(year, month));
  }
  if (known && year < event.year) return false;
  return month === event.month && day === event.day;
}

export function ageLabel(event, standalone = false) {
  if (!event) return "";
  if (!event.year_known || !event.year) return "";
  const nextOccurrence = new Date();
  nextOccurrence.setDate(nextOccurrence.getDate() + event.days_until);
  if (!isYearly(event.event_type)) {
    const label = countLabel(event, nextOccurrence);
    return label && !standalone ? ` · ${label}` : label;
  }
  let turns;
  if (event.is_lunar) {
    const lunar = solarToLunar(
      nextOccurrence.getFullYear(),
      nextOccurrence.getMonth() + 1,
      nextOccurrence.getDate(),
    );
    if (!lunar) return "";
    turns = lunar.year - event.year;
  } else {
    // Age turned = the calendar year of the next occurrence, minus the birth year.
    turns = nextOccurrence.getFullYear() - event.year;
  }
  if (turns < 0) return "";
  return standalone ? m.dates_turns({ years: turns }) : ` · ${m.dates_turns_lower({ years: turns })}`;
}

// Like ageLabel, but for a specific occurrence date (e.g. a day the user
// clicked on in the calendar while browsing a past or future year) rather
// than the next upcoming one. Returns "" for a date before the event
// happened at all (the person/anniversary didn't exist yet). Yearly dates:
// past occurrences read "Turned X", today's and future ones "Turns X".
// Other cadences read "7 months".
export function ageLabelForOccurrence(event, occurrence, today = new Date()) {
  if (!event) return "";
  if (!event.year_known || !event.year) return "";
  if (!isYearly(event.event_type)) return countLabel(event, occurrence);
  const todayDate = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  if (event.is_lunar) {
    const lunar = solarToLunar(occurrence.getFullYear(), occurrence.getMonth() + 1, occurrence.getDate());
    if (!lunar || lunar.year < event.year) return "";
    const turns = lunar.year - event.year;
    const occurrenceDate = new Date(occurrence.getFullYear(), occurrence.getMonth(), occurrence.getDate());
    return occurrenceDate < todayDate ? m.dates_turned({ years: turns }) : m.dates_turns({ years: turns });
  }
  const occurrenceYear = occurrence.getFullYear();
  if (occurrenceYear < event.year) return "";
  const turns = occurrenceYear - event.year;
  const occurrenceDate = new Date(occurrenceYear, event.month - 1, event.day);
  return occurrenceDate < todayDate ? m.dates_turned({ years: turns }) : m.dates_turns({ years: turns });
}
