import os
import unittest
from datetime import date, datetime, timezone
from unittest import mock

os.environ.setdefault("SECRET_KEY", "lunar-tests-only-not-a-real-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite://")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import hash_password
from app.data_transfer import apply_import, export_csv, export_json, load_user_people, parse_csv, parse_json
from app.database import Base, get_db
from app.events_logic import days_since, days_until, elapsed, next_occurrence, occurs_on, previous_occurrence
from app.ical import build_calendar
from app.limiter import limiter
from app.lunar import (
    MAX_LUNAR_YEAR,
    MIN_LUNAR_YEAR,
    leap_month,
    lunar_to_solar,
    month_days,
    safe_lunar_to_solar,
    solar_to_lunar,
)
from app.main import app
from app.models import Event, EventType, NotificationChannel, Person, User
from app.reminders import message as reminder_message, run_once
from app.routers import card_shares
from app.seed import seed_default_event_types


class LunarEngineTests(unittest.TestCase):
    def test_known_spring_festivals_and_leap_months(self):
        # Verified against Hong Kong Observatory / GB/T 33661-2017
        self.assertEqual(lunar_to_solar(1900, 1, 1), date(1900, 1, 31))
        self.assertEqual(lunar_to_solar(2020, 4, 1, is_leap=True), date(2020, 5, 23))
        self.assertEqual(lunar_to_solar(2023, 2, 1, is_leap=True), date(2023, 3, 22))
        self.assertEqual(lunar_to_solar(2024, 1, 1), date(2024, 2, 10))
        self.assertEqual(lunar_to_solar(2025, 1, 1), date(2025, 1, 29))
        self.assertEqual(lunar_to_solar(2025, 6, 1, is_leap=True), date(2025, 7, 25))
        self.assertEqual(lunar_to_solar(2026, 1, 1), date(2026, 2, 17))
        self.assertEqual(lunar_to_solar(2027, 1, 1), date(2027, 2, 6))
        self.assertEqual(leap_month(2025), 6)
        self.assertEqual(leap_month(2026), 0)
        self.assertEqual(leap_month(2033), 11)

    def test_roundtrip_solar_lunar_samples_across_full_range(self):
        for y in range(MIN_LUNAR_YEAR, MAX_LUNAR_YEAR + 1):
            cny = lunar_to_solar(y, 1, 1)
            self.assertEqual(solar_to_lunar(cny), (y, 1, 1, False))
            lm = leap_month(y)
            if lm:
                d = lunar_to_solar(y, lm, month_days(y, lm, True), is_leap=True)
                self.assertEqual(solar_to_lunar(d), (y, lm, month_days(y, lm, True), True))

    def test_leap_month_and_30th_day_fallbacks(self):
        # 2025 has leap 6th month; 2026 does not -> falls back to regular 6th month.
        self.assertEqual(safe_lunar_to_solar(2025, 6, 5, is_leap=True), lunar_to_solar(2025, 6, 5, is_leap=True))
        self.assertEqual(safe_lunar_to_solar(2026, 6, 5, is_leap=True), lunar_to_solar(2026, 6, 5, is_leap=False))
        # Lunar 2024-12 has 29 days (2025-01-28 is 除夕廿九), so day 30 clamps to 29.
        self.assertEqual(month_days(2024, 12, False), 29)
        self.assertEqual(safe_lunar_to_solar(2024, 12, 30), date(2025, 1, 28))

    def test_events_logic_lunar_recurrence_and_cross_year_age(self):
        # Born lunar 2000-12-20 (Gregorian 2001-01-14).
        # Lunar 2026-12-20 falls on Gregorian 2027-01-27.
        occ_2026 = lunar_to_solar(2026, 12, 20)
        self.assertEqual(occ_2026, date(2027, 1, 27))
        self.assertEqual(
            next_occurrence(12, 20, today=date(2027, 1, 20), year=2000, is_lunar=True),
            date(2027, 1, 27),
        )
        self.assertEqual(
            days_until(12, 20, today=date(2027, 1, 20), year=2000, is_lunar=True),
            7,
        )
        self.assertTrue(occurs_on(12, 20, date(2027, 1, 27), year=2000, is_lunar=True))
        # Must turn 26 (lunar 2026 - 2000), NOT 27 (Gregorian 2027 - 2000).
        self.assertEqual(elapsed(12, 20, 2000, "year", date(2027, 1, 27), is_lunar=True), 26)
        self.assertEqual(
            previous_occurrence(12, 20, today=date(2027, 1, 30), year=2000, is_lunar=True),
            date(2027, 1, 27),
        )
        self.assertEqual(days_since(12, 20, today=date(2027, 1, 30), year=2000, is_lunar=True), 3)

    def test_lunar_monthly_includes_leap_month(self):
        # Lunar 2025 has a leap 6th month starting 2025-07-25.
        self.assertTrue(occurs_on(1, 1, date(2025, 7, 25), unit="month", is_lunar=True))
        self.assertEqual(
            next_occurrence(1, 1, today=date(2025, 7, 1), unit="month", is_lunar=True),
            date(2025, 7, 25),
        )


class LunarIntegrationTests(unittest.TestCase):
    def setUp(self):
        limiter.reset()
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        self.sessions = sessionmaker(bind=engine)
        with self.sessions() as db:
            for name in ("alice", "bob"):
                user = User(username=name, email=f"{name}@example.com", hashed_password=hash_password("password123"))
                db.add(user)
                db.commit()
                db.refresh(user)
                seed_default_event_types(db, user.id)

        def test_db():
            with self.sessions() as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app, base_url="https://testserver")
        self.addCleanup(self.client.close)
        self.assertEqual(
            self.client.post("/auth/login", json={"username": "alice", "password": "password123"}).status_code, 200
        )
        types = self.client.get("/event-types").json()
        self.birthday_id = next(t["id"] for t in types if t["name"] == "Birthday")

    def test_api_validation_and_crud_for_lunar_events(self):
        # Valid lunar leap date (2025 leap 6th month)
        res = self.client.post(
            "/people",
            json={
                "name": "小明",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 6,
                    "day": 15,
                    "year": 2025,
                    "year_known": True,
                    "is_lunar": True,
                    "is_leap_month": True,
                    "notify": True,
                },
            },
        )
        self.assertEqual(res.status_code, 201, res.text)
        ev = res.json()["events"][0]
        self.assertTrue(ev["is_lunar"])
        self.assertTrue(ev["is_leap_month"])

        # Invalid leap month for 2026 (no leap month)
        bad_leap = self.client.post(
            "/people",
            json={
                "name": "Bad",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 6,
                    "day": 15,
                    "year": 2026,
                    "year_known": True,
                    "is_lunar": True,
                    "is_leap_month": True,
                },
            },
        )
        self.assertEqual(bad_leap.status_code, 422)

        # Invalid day 30 in a 29-day lunar month (2024-12 has 29 days)
        bad_day = self.client.post(
            "/people",
            json={
                "name": "Bad30",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 12,
                    "day": 30,
                    "year": 2024,
                    "year_known": True,
                    "is_lunar": True,
                    "is_leap_month": False,
                },
            },
        )
        self.assertEqual(bad_day.status_code, 422)

        # Unknown year allows day 30 and leap month
        unknown_yr = self.client.post(
            "/people",
            json={
                "name": "无年份",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 12,
                    "day": 30,
                    "year_known": False,
                    "is_lunar": True,
                    "is_leap_month": False,
                },
            },
        )
        self.assertEqual(unknown_yr.status_code, 201, unknown_yr.text)

        # Gregorian event silently clears is_leap_month
        solar = self.client.post(
            "/people",
            json={
                "name": "公历",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 5,
                    "day": 1,
                    "year": 2000,
                    "year_known": True,
                    "is_lunar": False,
                    "is_leap_month": True,
                },
            },
        )
        self.assertEqual(solar.status_code, 201)
        self.assertFalse(solar.json()["events"][0]["is_leap_month"])

    def test_reminder_fires_on_lunar_date_with_exact_lunar_age(self):
        # Lunar 2000-12-20 falls on Gregorian 2027-01-27 -> turns 26
        with self.sessions() as db:
            alice = db.query(User).filter_by(username="alice").one()
            alice.notify_time = "08:00"
            bday = db.query(EventType).filter_by(user_id=alice.id, name="Birthday").one()
            person = Person(user_id=alice.id, name="小华")
            db.add(person)
            db.flush()
            ev = Event(
                person_id=person.id,
                event_type_id=bday.id,
                month=12,
                day=20,
                year=2000,
                year_known=True,
                is_lunar=True,
                is_leap_month=False,
                notify=True,
            )
            db.add(ev)
            db.add(NotificationChannel(user_id=alice.id, channel="email", enabled=True, config={}))
            db.commit()
            title, body = reminder_message(ev, date(2027, 1, 27))
            self.assertEqual(title, "Birthday reminder")
            self.assertEqual(body, "小华 turns 26 today.")

        sent = []
        run_once(
            session_factory=self.sessions,
            now=datetime(2027, 1, 27, 9, 0, tzinfo=timezone.utc),
            sender=lambda db, user, ch, cfg, title, body, **kw: sent.append((title, body)),
        )
        self.assertEqual(len(sent), 1)
        self.assertIn("turns 26 today", sent[0][1])

    def test_ical_expands_lunar_event_to_concrete_gregorian_dates(self):
        self.client.post(
            "/people",
            json={
                "name": "农历好友",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 1,
                    "day": 1,
                    "year": 2000,
                    "year_known": True,
                    "is_lunar": True,
                    "is_leap_month": False,
                },
            },
        )
        with self.sessions() as db:
            alice = db.query(User).filter_by(username="alice").one()
            ics = build_calendar(load_user_people(db, alice.id), alice.id, today=date(2026, 6, 1))
        # 2025 CNY = 2025-01-29, 2026 CNY = 2026-02-17, 2027 CNY = 2027-02-06
        self.assertIn("DTSTART;VALUE=DATE:20250129", ics)
        self.assertIn("DTSTART;VALUE=DATE:20260217", ics)
        self.assertIn("DTSTART;VALUE=DATE:20270206", ics)
        self.assertIn("农历 正月初一", ics)

    def test_csv_and_json_roundtrip_and_deduplication(self):
        # Add both Gregorian 5-1 and Lunar 5-1 on the same card
        person = self.client.post(
            "/people",
            json={
                "name": "双历测试",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 5,
                    "day": 1,
                    "year": 1995,
                    "year_known": True,
                    "is_lunar": False,
                },
            },
        ).json()
        self.client.post(
            f"/people/{person['id']}/events",
            json={
                "event_type_id": self.birthday_id,
                "month": 5,
                "day": 1,
                "year": 1995,
                "year_known": True,
                "is_lunar": True,
                "is_leap_month": False,
            },
        )

        with self.sessions() as db:
            alice = db.query(User).filter_by(username="alice").one()
            bob = db.query(User).filter_by(username="bob").one()
            people = load_user_people(db, alice.id)
            types = db.query(EventType).filter_by(user_id=alice.id).all()
            csv_text = export_csv(people)
            json_text = export_json(people, types)

            res_csv = apply_import(db, bob.id, parse_csv(csv_text.lstrip("\ufeff")))
            self.assertEqual(res_csv.events_added, 2)
            # Re-importing JSON is a no-op
            res_json = apply_import(db, bob.id, parse_json(json_text))
            self.assertEqual(res_json.events_added, 0)
            self.assertEqual(res_json.events_skipped, 2)

            bob_events = load_user_people(db, bob.id)[0].events
            self.assertEqual(sorted(bool(e.is_lunar) for e in bob_events), [False, True])

    def test_shares_and_card_shares_preserve_lunar_flags(self):
        card = self.client.post(
            "/people",
            json={
                "name": "共享农历",
                "event": {
                    "event_type_id": self.birthday_id,
                    "month": 6,
                    "day": 8,
                    "year": 2025,
                    "year_known": True,
                    "is_lunar": True,
                    "is_leap_month": True,
                },
            },
        ).json()

        # Public calendar share
        share = self.client.post(
            "/shares",
            json={"name": "Family", "event_type_ids": [self.birthday_id], "show_ages": True},
        ).json()
        shared_cal = self.client.get(f"/share/{share['token']}").json()
        shared_ev = shared_cal["people"][0]["events"][0]
        self.assertTrue(shared_ev["is_lunar"])
        self.assertTrue(shared_ev["is_leap_month"])

        # User-to-user card share
        with mock.patch.object(card_shares, "_notify"):
            self.assertEqual(
                self.client.post(f"/people/{card['id']}/share", json={"email": "bob@example.com"}).status_code, 200
            )
        bob_client = TestClient(app, base_url="https://testserver")
        self.addCleanup(bob_client.close)
        bob_client.post("/auth/login", json={"username": "bob", "password": "password123"})
        incoming = bob_client.get("/card-shares").json()
        self.assertTrue(incoming[0]["events"][0]["is_lunar"])
        self.assertTrue(incoming[0]["events"][0]["is_leap_month"])
        accepted = bob_client.post(f"/card-shares/{incoming[0]['id']}/accept").json()
        self.assertTrue(accepted["events"][0]["is_lunar"])
        self.assertTrue(accepted["events"][0]["is_leap_month"])


if __name__ == "__main__":
    unittest.main()
