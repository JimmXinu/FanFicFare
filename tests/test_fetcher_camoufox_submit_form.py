# -*- coding: utf-8 -*-
import pytest

from fanficfare.fetchers.fetcher_camoufox import CamoufoxFetcher


class FakeTab:
    def __init__(self):
        self.calls = []

    def submit_form(self, url, fields, submit='', timeout=None):
        self.calls.append((url, fields, submit, timeout))

        class Result:
            def read(self):
                return b'<html>ok</html>'

            def close(self):
                pass
        return Result()


def make_fetcher():
    return CamoufoxFetcher(lambda key, default='': default,
                           lambda key, default=None: default)


def test_submit_form_delegates_to_browser(monkeypatch):
    fetcher = make_fetcher()
    tab = FakeTab()
    monkeypatch.setattr(fetcher, 'get_browser', lambda: tab)
    data = fetcher.submit_form('https://x.test/account/login',
                               {'input[name="Email"]': 'a@b.c'})
    assert data == b'<html>ok</html>'
    assert tab.calls[0][0] == 'https://x.test/account/login'
    assert tab.calls[0][1] == {'input[name="Email"]': 'a@b.c'}


def test_submit_form_unsupported_browser_raises(monkeypatch):
    fetcher = make_fetcher()
    monkeypatch.setattr(fetcher, 'get_browser', lambda: object())
    with pytest.raises(NotImplementedError):
        fetcher.submit_form('https://x.test/account/login', {})
