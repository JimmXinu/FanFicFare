# -*- coding: utf-8 -*-
"""Offline tests for the flaresolverr_send_cookies configuration option."""

from http.cookiejar import Cookie, CookieJar
from io import StringIO
from unittest.mock import MagicMock

from fanficfare import adapters, configurable
from fanficfare.configurable import Configuration
from fanficfare.fetchers.fetcher_flaresolverr_proxy import FlareSolverr_ProxyFetcher


def _make_cookiejar(domain="www.royalroad.com", name="cf_clearance", value="abc123"):
    jar = CookieJar()
    jar.set_cookie(
        Cookie(
            version=0,
            name=name,
            value=value,
            port=None,
            port_specified=False,
            domain=domain,
            domain_specified=True,
            domain_initial_dot=domain.startswith("."),
            path="/",
            path_specified=True,
            secure=True,
            expires=None,
            discard=True,
            comment=None,
            comment_url=None,
            rest={},
        )
    )
    return jar


def _make_fetcher(config_values, jar):
    fetcher = FlareSolverr_ProxyFetcher(
        lambda key, default="": config_values.get(key, default),
        lambda key, default=None: default or [],
    )
    fetcher.get_cookiejar = lambda: jar
    calls = []

    def fake_super_request(method, url, headers=None, parameters=None, json=None):
        calls.append({"method": method, "url": url, "json": json})
        resp = MagicMock()
        if json and json.get("cmd") == "sessions.create":
            resp.json = {"status": "ok", "session": json["session"]}
        else:
            resp.json = {
                "status": "ok",
                "solution": {"status": 200, "url": "https://www.royalroad.com/fiction/84675", "cookies": [], "response": "ok"},
            }
        return resp

    fetcher.super_request = fake_super_request
    return fetcher, calls


def test_default_sends_filtered_cookies():
    jar = _make_cookiejar()
    fetcher, calls = _make_fetcher({}, jar)
    fetcher.do_fs_request("request.get", "https://www.royalroad.com/fiction/84675")
    assert len(calls) == 1
    assert "cookies" in calls[0]["json"]
    assert calls[0]["json"]["cookies"][0]["name"] == "cf_clearance"


def test_send_cookies_true_sends_filtered_cookies():
    jar = _make_cookiejar()
    fetcher, calls = _make_fetcher({"flaresolverr_send_cookies": "true"}, jar)
    fetcher.do_fs_request("request.get", "https://www.royalroad.com/fiction/84675")
    assert len(calls) == 1
    assert "cookies" in calls[0]["json"]
    assert calls[0]["json"]["cookies"][0]["name"] == "cf_clearance"


def test_send_cookies_false_omits_cookies_with_and_without_session():
    jar = _make_cookiejar()
    for use_session in (False, "true"):
        cfg = {"flaresolverr_send_cookies": False, "use_flaresolverr_session": use_session}
        fetcher, calls = _make_fetcher(cfg, jar)
        fetcher.do_fs_request("request.get", "https://www.royalroad.com/fiction/84675")
        req_calls = [c for c in calls if c["json"].get("cmd") == "request.get"]
        assert len(req_calls) == 1
        assert "cookies" not in req_calls[0]["json"]


def test_config_validation_accepts_bool_and_rejects_invalid():
    if not hasattr(configurable, "adapters"):
        configurable.adapters = adapters
    valid_cfg = Configuration(["www.royalroad.com"], "EPUB", lightweight=True)
    valid_cfg.read_file(StringIO("[www.royalroad.com]\nflaresolverr_send_cookies:false\n"))
    assert valid_cfg.test_config() == []

    valid_true_cfg = Configuration(["www.royalroad.com"], "EPUB", lightweight=True)
    valid_true_cfg.read_file(StringIO("[www.royalroad.com]\nflaresolverr_send_cookies:true\n"))
    assert valid_true_cfg.test_config() == []

    invalid_cfg = Configuration(["www.royalroad.com"], "EPUB", lightweight=True)
    invalid_cfg.read_file(StringIO("[www.royalroad.com]\nflaresolverr_send_cookies:maybe\n"))
    errors = invalid_cfg.test_config()
    assert len(errors) == 1
    assert "flaresolverr_send_cookies" in errors[0][1]
