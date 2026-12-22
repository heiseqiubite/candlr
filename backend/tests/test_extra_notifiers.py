import base64
import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("SECRET_KEY", "extra-notifiers-tests-only-not-a-real-secret")
os.environ.setdefault("DATABASE_URL", "sqlite://")

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.dependencies import get_current_user
from app.models import User
from app.notifiers import bark, dingtalk, dispatch, feishu, serverchan, webhook, wecom
from app.notifiers.errors import NotifierError
from app.routers import notifications


def fake_dns(name_to_ip=None):
    table = name_to_ip or {}

    def getaddrinfo(host, port, *args, **kwargs):
        return [(2, 1, 6, "", (table.get(host, "93.184.216.34"), port or 0))]

    return patch("app.netguard.socket.getaddrinfo", getaddrinfo)


def post_through(handler):
    real_client = httpx.Client

    def client(**kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(**kwargs)

    return patch("app.netguard.httpx.Client", client)


class ExtraNotifiersSendTests(unittest.TestCase):
    def setUp(self):
        dns = fake_dns()
        dns.start()
        self.addCleanup(dns.stop)

    def test_bark_default_and_custom_server_and_error_code(self):
        seen = {}

        def handler(request):
            seen["url"] = str(request.url)
            seen["host"] = request.headers["host"]
            seen["body"] = json.loads(request.read())
            return httpx.Response(200, json={"code": 200, "message": "success"})

        with post_through(handler):
            bark.send("生日提醒", "小明今天过生日", {"device_key": "abc123", "group": "Candlr", "sound": "bell"})
        self.assertEqual(seen["host"], "api.day.app")
        self.assertEqual(seen["url"], "https://93.184.216.34/push")
        self.assertEqual(
            seen["body"],
            {"device_key": "abc123", "title": "生日提醒", "body": "小明今天过生日", "group": "Candlr", "sound": "bell"},
        )

        # Non-200 JSON code raises NotifierError
        with post_through(lambda req: httpx.Response(200, json={"code": 400, "message": "invalid key"})):
            with self.assertRaises(NotifierError) as err:
                bark.send("T", "B", {"device_key": "bad"})
        self.assertIn("invalid key", str(err.exception))

    def test_wecom_payload_and_errcode_check(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.read())
            return httpx.Response(200, json={"errcode": 0, "errmsg": "ok"})

        url = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test-key"
        with post_through(handler):
            wecom.send("Title", "Body", {"webhook_url": url})
        self.assertEqual(seen["body"], {"msgtype": "text", "text": {"content": "Title\nBody"}})

        with post_through(lambda req: httpx.Response(200, json={"errcode": 93000, "errmsg": "invalid webhook"})):
            with self.assertRaises(NotifierError) as err:
                wecom.send("Title", "Body", {"webhook_url": url})
        self.assertIn("invalid webhook", str(err.exception))

    def test_feishu_unsigned_and_signed(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.read())
            return httpx.Response(200, json={"code": 0, "msg": "success"})

        url = "https://open.feishu.cn/open-apis/bot/v2/hook/abc"
        with post_through(handler), patch("app.notifiers.feishu.time.time", return_value=1700000000):
            feishu.send("Title", "Body", {"webhook_url": url, "secret": "mysecret"})
        expected_sign = base64.b64encode(
            hmac.new(b"1700000000\nmysecret", b"", digestmod=hashlib.sha256).digest()
        ).decode("utf-8")
        self.assertEqual(seen["body"]["msg_type"], "text")
        self.assertEqual(seen["body"]["content"], {"text": "Title\nBody"})
        self.assertEqual(seen["body"]["timestamp"], "1700000000")
        self.assertEqual(seen["body"]["sign"], expected_sign)

        with post_through(lambda req: httpx.Response(200, json={"code": 19021, "msg": "sign match fail"})):
            with self.assertRaises(NotifierError) as err:
                feishu.send("Title", "Body", {"webhook_url": url, "secret": "wrong"})
        self.assertIn("sign match fail", str(err.exception))

    def test_dingtalk_signed_url_and_errcode(self):
        seen = {}

        def handler(request):
            seen["url"] = str(request.url)
            seen["body"] = json.loads(request.read())
            return httpx.Response(200, json={"errcode": 0, "errmsg": "ok"})

        url = "https://oapi.dingtalk.com/robot/send?access_token=tok123"
        with post_through(handler), patch("app.notifiers.dingtalk.time.time", return_value=1700000000.0):
            dingtalk.send("Title", "Body", {"webhook_url": url, "secret": "SECsecret"})
        qs = parse_qs(urlparse(seen["url"]).query)
        expected_sign = base64.b64encode(
            hmac.new(b"SECsecret", b"1700000000000\nSECsecret", digestmod=hashlib.sha256).digest()
        ).decode("utf-8")
        self.assertEqual(qs["access_token"], ["tok123"])
        self.assertEqual(qs["timestamp"], ["1700000000000"])
        self.assertEqual(qs["sign"], [expected_sign])
        self.assertEqual(seen["body"], {"msgtype": "text", "text": {"content": "Title\nBody"}})

        with post_through(lambda req: httpx.Response(200, json={"errcode": 310000, "errmsg": "sign not match"})):
            with self.assertRaises(NotifierError) as err:
                dingtalk.send("Title", "Body", {"webhook_url": url, "secret": "SECbad"})
        self.assertIn("sign not match", str(err.exception))

    def test_serverchan_turbo_and_sc3_routing(self):
        seen = []

        def handler(request):
            seen.append((request.headers["host"], request.url.path, json.loads(request.read())))
            return httpx.Response(200, json={"code": 0, "message": ""})

        with post_through(handler):
            serverchan.send("T1", "B1", {"sendkey": "SCT12345abc"})
            serverchan.send("T2", "B2", {"sendkey": "sctp9876tXYZ"})
        self.assertEqual(seen[0], ("sctapi.ftqq.com", "/SCT12345abc.send", {"title": "T1", "desp": "B1"}))
        self.assertEqual(seen[1], ("9876.push.ft07.com", "/send/sctp9876tXYZ.send", {"title": "T2", "desp": "B2"}))

        with self.assertRaises(NotifierError):
            serverchan.send("T", "B", {"sendkey": "../evil"})

    def test_custom_webhook_payload_and_auth_header(self):
        seen = {}

        def handler(request):
            seen["auth"] = request.headers.get("authorization")
            seen["body"] = json.loads(request.read())
            return httpx.Response(200)

        with post_through(handler):
            webhook.send("Title", "Body", {"url": "https://hooks.example.com/candlr", "auth_header": "Bearer xyz"})
        self.assertEqual(seen["auth"], "Bearer xyz")
        self.assertEqual(
            seen["body"],
            {"title": "Title", "body": "Body", "message": "Title\nBody", "source": "candlr"},
        )

        with self.assertRaises(NotifierError):
            webhook.send("T", "B", {"url": "https://hooks.example.com/candlr", "auth_header": "Bearer a\r\nb"})


class ExtraNotifiersApiTests(unittest.TestCase):
    def setUp(self):
        dns = fake_dns()
        dns.start()
        self.addCleanup(dns.stop)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        with self.sessions() as db:
            db.add(User(id=1, username="Tester", email="one@example.com"))
            db.commit()
        app = FastAPI()
        app.include_router(notifications.router)

        def get_test_db():
            with self.sessions() as db:
                yield db

        def get_test_user():
            with self.sessions() as db:
                return db.get(User, 1)

        app.dependency_overrides[get_db] = get_test_db
        app.dependency_overrides[get_current_user] = get_test_user
        self.client = TestClient(app, raise_server_exceptions=False)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_all_new_channels_listed_validated_and_dispatched(self):
        listed = [c["channel"] for c in self.client.get("/notifications/channels").json()]
        for ch in ("bark", "wecom", "feishu", "dingtalk", "serverchan", "webhook"):
            self.assertIn(ch, listed)

        valid_configs = {
            "bark": {"device_key": "k1", "server": ""},
            "wecom": {"webhook_url": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=1"},
            "feishu": {"webhook_url": "https://open.feishu.cn/open-apis/bot/v2/hook/1", "secret": "s"},
            "dingtalk": {"webhook_url": "https://oapi.dingtalk.com/robot/send?access_token=1", "secret": "SEC1"},
            "serverchan": {"sendkey": "SCT12345"},
            "webhook": {"url": "https://hooks.example.com/candlr", "auth_header": "Bearer 123"},
        }
        for ch, cfg in valid_configs.items():
            # Empty config rejected when enabled
            self.assertEqual(
                self.client.put(f"/notifications/channels/{ch}", json={"enabled": True, "config": {}}).status_code,
                400,
                ch,
            )
            # Valid config accepted
            self.assertEqual(
                self.client.put(f"/notifications/channels/{ch}", json={"enabled": True, "config": cfg}).status_code,
                200,
                ch,
            )
            # Test endpoint dispatches cleanly
            payload = {"code": 200} if ch == "bark" else {"code": 0, "errcode": 0}
            with post_through(lambda req, body=payload: httpx.Response(200, json=body)):
                res = self.client.post(f"/notifications/channels/{ch}/test")
            self.assertEqual(res.status_code, 200, (ch, res.text))


if __name__ == "__main__":
    unittest.main()
