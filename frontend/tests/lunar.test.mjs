import assert from "node:assert/strict";
import { test } from "node:test";
import {
  leapMonth,
  lunarMonthDays,
  lunarToSolar,
  safeLunarToSolar,
  solarToLunar,
} from "../src/lib/lunar.js";
import { ageLabelForOccurrence, formatDate, occursOn } from "../src/lib/dates.js";
import { milestone } from "../src/lib/dashboard.ts";

const yearlyType = { id: 1, name: "Birthday", is_default: true, interval: 1, unit: "year" };
const monthlyType = { id: 2, name: "初一", is_default: false, interval: 1, unit: "month" };

const daysInYear = (ev, year) => {
  const found = [];
  for (let m = 1; m <= 12; m++) {
    for (let d = 1; d <= new Date(year, m, 0).getDate(); d++) {
      if (occursOn(ev, year, m, d)) found.push(`${m}-${d}`);
    }
  }
  return found;
};

test("lunar conversion matches Purple Mountain Observatory dates", () => {
  assert.deepEqual(lunarToSolar(1900, 1, 1), { year: 1900, month: 1, day: 31 });
  assert.deepEqual(lunarToSolar(2024, 1, 1), { year: 2024, month: 2, day: 10 });
  assert.deepEqual(lunarToSolar(2025, 1, 1), { year: 2025, month: 1, day: 29 });
  assert.deepEqual(lunarToSolar(2025, 6, 1, true), { year: 2025, month: 7, day: 25 });
  assert.deepEqual(lunarToSolar(2026, 1, 1), { year: 2026, month: 2, day: 17 });
  assert.deepEqual(lunarToSolar(2027, 1, 1), { year: 2027, month: 2, day: 6 });
  assert.equal(leapMonth(2025), 6);
  assert.equal(leapMonth(2026), 0);
  assert.equal(lunarMonthDays(2024, 12, false), 29);
  assert.deepEqual(solarToLunar(2027, 1, 27), { year: 2026, month: 12, day: 20, isLeap: false });
  assert.deepEqual(safeLunarToSolar(2024, 12, 30, false), { year: 2025, month: 1, day: 28 });
});

test("lunar dates format properly in zh-CN", () => {
  assert.equal(
    formatDate({ month: 6, day: 15, year: 2025, year_known: true, is_lunar: true, is_leap_month: true }),
    "农历 2025年闰六月十五",
  );
  assert.equal(
    formatDate({ month: 1, day: 1, year: null, year_known: false, is_lunar: true, is_leap_month: false }),
    "农历 正月初一",
  );
});

test("lunar events land on the right Gregorian calendar days including leap fallback", () => {
  // Leap 6th month 5th day: lands in leap 6th month in 2025, regular 6th month in 2026.
  const leapEv = {
    month: 6, day: 5, year: 2025, year_known: true, is_lunar: true, is_leap_month: true,
    event_type: yearlyType,
  };
  assert.deepEqual(daysInYear(leapEv, 2025), ["7-29"]);
  assert.deepEqual(daysInYear(leapEv, 2026), ["7-18"]);
  assert.deepEqual(daysInYear(leapEv, 2024), []); // before start lunar year

  // Monthly lunar 1st day includes leap 6th month in 2025 (2025-07-25)
  const monthlyEv = {
    month: 1, day: 1, year: null, year_known: false, is_lunar: true, is_leap_month: false,
    event_type: monthlyType,
  };
  assert.ok(daysInYear(monthlyEv, 2025).includes("7-25"));
});

test("lunar age and milestone handle cross-year 腊月 birthdays accurately", () => {
  // Born lunar 2000-12-20; lunar 2026-12-20 lands on Gregorian 2027-01-27 -> turns 26.
  const ev = {
    id: 1, month: 12, day: 20, year: 2000, year_known: true, is_lunar: true, is_leap_month: false,
    days_until: 7, days_since: 350, notes: null, notify: true,
    event_type: yearlyType,
  };
  assert.equal(
    ageLabelForOccurrence(ev, new Date(2027, 0, 27), new Date(2027, 0, 20)),
    "满 26 岁",
  );
  assert.equal(
    ageLabelForOccurrence(ev, new Date(2027, 0, 27), new Date(2027, 0, 30)),
    "已满 26 岁",
  );
  assert.equal(milestone(ev, new Date(2027, 0, 20), 7), "满 26 岁");
});
