# -*- coding: utf-8 -*-
"""Regression tests for RoyalRoadAdapter.performLogin.

Covers the late-2026 Royal Road login breakage (upstream #1444):

* the login GET can return an Anubis/Cloudflare bot-wall page instead
  of the login form -- the old code crashed with
  ``TypeError: 'NoneType' object is not subscriptable`` on the missing
  ``__RequestVerificationToken`` input;
* with a shared browser (Camoufox) session the login page can be an
  already-logged-in page with no login form at all;
* the old failure test, ``"Sign in" in <POST response>``, falsely
  reported "RoyalRoad requires Email not name" for successful logins
  whose landing page merely contains those words.

No network: the adapter's get/post are stubbed with canned pages.
"""

import pytest
from bs4 import BeautifulSoup

from fanficfare import exceptions
from fanficfare.adapters.adapter_royalroadcom import RoyalRoadAdapter
from fanficfare.fetchers.base_fetcher import Fetcher, FetcherResponse
from fanficfare.fetchers.cache_basic import BasicCache, BasicCacheDecorator


LOGIN_FORM = """
<html><head><title>Sign In | Royal Road</title></head><body>
<form method="post" action="/account/login">
  <input type="hidden" name="__RequestVerificationToken" value="TOK">
  <input type="hidden" name="ReturnUrl" value="/home">
  <input name="Email" type="email">
  <input name="Password" type="password">
  <input type="checkbox" name="RememberMe" value="true">
  <button type="submit">Sign In</button>
</form>
</body></html>
"""

# a successful login landing page that happens to contain "Sign in"
HOME_PAGE = """
<html><body>Welcome back
<a href="/user/profile/123">Profile</a> Sign out
<script>var s = 'Sign in to sync your library';</script>
</body></html>
"""

ANUBIS_PAGE = """
<html><head><title>Making sure you're not a bot!</title></head>
<body><script id="anubis_challenge">{}</script></body></html>
"""

ALREADY_LOGGED_IN_PAGE = """
<html><body>
<a href="/user/profile/123">My Profile</a>
<a href="/account/logout">Sign out</a>
</body></html>
"""


LOGIN_FORM_CAPTCHA = """
<html><head><title>Sign In | Royal Road</title></head><body>
<form method="post" action="/account/login">
  <input type="hidden" name="__RequestVerificationToken" value="TOK">
  <input name="Email" type="email">
  <input name="Password" type="password">
  <input type="hidden" name="cf-turnstile-response" value="">
  <input type="hidden" name="g-recaptcha-response" value="">
</form></body></html>
"""


def make_adapter(get_page, post_page, password='secret'):
    adapter = RoyalRoadAdapter.__new__(RoyalRoadAdapter)
    adapter.username = 'NoneGiven'
    adapter.password = ''
    adapter.url = 'https://www.royalroad.com/fiction/84749'
    adapter._get_page = get_page
    adapter._post_page = post_page
    adapter.posted = None
    config = {'username': 'reader@example.com', 'password': password}

    adapter.getConfig = lambda key, default='': config.get(key, default)
    adapter.get_request = lambda url, usecache=True: adapter._get_page
    def post_request(url, params, usecache=True):
        adapter.posted = (url, params)
        return adapter._post_page
    adapter.post_request = post_request
    adapter.make_soup = lambda data: BeautifulSoup(data or '', 'html.parser')
    return adapter


def test_bot_wall_on_get_is_failed_to_login_not_a_crash():
    adapter = make_adapter(ANUBIS_PAGE, '')
    with pytest.raises(exceptions.FailedToLogin) as excinfo:
        adapter.performLogin()
    assert 'bot-check' in str(excinfo.value)
    assert adapter.posted is None


def test_already_logged_in_skips_post():
    adapter = make_adapter(ALREADY_LOGGED_IN_PAGE, '')
    assert adapter.performLogin() is True
    assert adapter.posted is None


def test_successful_login_with_sign_in_text_on_landing_page():
    adapter = make_adapter(LOGIN_FORM, HOME_PAGE)
    assert adapter.performLogin() is True
    url, params = adapter.posted
    assert url == 'https://www.royalroad.com/account/login'
    # form-driven: hidden fields copied as sent, fields filled by
    # their real names (Password, not a hardcoded 'password')
    assert params['__RequestVerificationToken'] == 'TOK'
    assert params['ReturnUrl'] == '/home'
    assert params['Email'] == 'reader@example.com'
    assert params['Password'] == 'secret'


def test_login_form_returned_after_post_is_a_failure():
    adapter = make_adapter(LOGIN_FORM, LOGIN_FORM)
    with pytest.raises(exceptions.FailedToLogin) as excinfo:
        adapter.performLogin()
    assert 'login form again' in str(excinfo.value)


def test_captcha_form_refailure_explains_turnstile():
    adapter = make_adapter(LOGIN_FORM_CAPTCHA, LOGIN_FORM_CAPTCHA)
    with pytest.raises(exceptions.FailedToLogin) as excinfo:
        adapter.performLogin()
    assert 'login form again' in str(excinfo.value)
    assert 'CAPTCHA' in str(excinfo.value)
    assert 'camoufox' in str(excinfo.value)


def test_bot_wall_on_post_is_failed_to_login():
    adapter = make_adapter(LOGIN_FORM, ANUBIS_PAGE)
    with pytest.raises(exceptions.FailedToLogin) as excinfo:
        adapter.performLogin()
    assert 'bot-check' in str(excinfo.value)


def test_no_password_configured_skips_login():
    adapter = make_adapter(LOGIN_FORM, '', password='')
    assert adapter.performLogin() is None
    assert adapter.posted is None


class CountingFetcher(Fetcher):
    def __init__(self):
        super(CountingFetcher, self).__init__(lambda key, default='': '',
                                              lambda key, default=None: default)
        self.requests = []

    def request(self, method, url, headers=None, parameters=None, json=None):
        self.requests.append(method)
        body = LOGIN_FORM if method == 'GET' else HOME_PAGE
        return FetcherResponse(body.encode('utf8'), url)


def test_login_requests_bypass_basic_cache():
    fetcher = CountingFetcher()
    BasicCacheDecorator(BasicCache()).decorate_fetcher(fetcher)

    class FakeConfiguration:
        def get_fetcher(self, url=None, make_new=False):
            return fetcher

    config = {'username': 'reader@example.com', 'password': 'secret'}
    adapter = RoyalRoadAdapter.__new__(RoyalRoadAdapter)
    adapter.username = 'NoneGiven'
    adapter.password = ''
    adapter.url = 'https://www.royalroad.com/fiction/84749'
    adapter.configuration = FakeConfiguration()
    adapter.getConfig = lambda key, default='': config.get(key, default)
    adapter.getConfigList = lambda key, default=None: \
        (default if default is not None else config.get(key, []))
    adapter.make_soup = lambda data: BeautifulSoup(data or '', 'html.parser')

    assert adapter.performLogin() is True
    assert adapter.performLogin() is True
    assert fetcher.requests == ['GET', 'GET', 'POST', 'GET', 'GET', 'POST']


def make_captcha_adapter(fetcher, get_page=LOGIN_FORM_CAPTCHA):
    class FakeConfiguration:
        def get_fetcher(self, url=None, make_new=False):
            return fetcher

    config = {'username': 'reader@example.com', 'password': 'secret'}
    adapter = RoyalRoadAdapter.__new__(RoyalRoadAdapter)
    adapter.username = 'NoneGiven'
    adapter.password = ''
    adapter.url = 'https://www.royalroad.com/fiction/84749'
    adapter.configuration = FakeConfiguration()
    adapter.getConfig = lambda key, default='': config.get(key, default)
    adapter.getConfigList = lambda key, default=None: \
        (default if default is not None else config.get(key, []))
    adapter.make_soup = lambda data: BeautifulSoup(data or '', 'html.parser')
    adapter.get_request = lambda url, usecache=True: get_page
    return adapter


def test_captcha_form_uses_form_submit_when_supported():
    calls = []

    class FakeFetcher:
        def submit_form(self, url, fields, submit=''):
            calls.append((url, fields))
            return HOME_PAGE.encode('utf8')

    adapter = make_captcha_adapter(FakeFetcher())

    def fail_post(url, params, usecache=True):
        raise AssertionError('post_request must not run when form submit works')
    adapter.post_request = fail_post

    assert adapter.performLogin() is True
    url, fields = calls[0]
    assert url == 'https://www.royalroad.com/account/login'
    assert fields == {'input[name="Email"]': 'reader@example.com',
                      'input[name="Password"]': 'secret'}


def test_captcha_form_falls_back_to_post_when_form_submit_unsupported():
    class UnsupportedFetcher:
        def submit_form(self, url, fields, submit=''):
            raise NotImplementedError

    adapter = make_captcha_adapter(UnsupportedFetcher())
    adapter.post_request = lambda url, params, usecache=True: HOME_PAGE

    assert adapter.performLogin() is True
    assert adapter.post_request is not None


def test_captcha_form_submit_refailure_is_failed_to_login():
    class FakeFetcher:
        def submit_form(self, url, fields, submit=''):
            return LOGIN_FORM_CAPTCHA.encode('utf8')

    adapter = make_captcha_adapter(FakeFetcher())
    adapter.post_request = lambda url, params, usecache=True: HOME_PAGE

    with pytest.raises(exceptions.FailedToLogin) as excinfo:
        adapter.performLogin()
    assert 'login form again' in str(excinfo.value)


ALREADY_LOGGED_IN_FORM = """
<html><body>
<form method="post" action="/account/login">
  <input type="hidden" name="__RequestVerificationToken" value="TOK">
  <input name="Email" type="email">
  <input name="Password" type="password">
  <input type="hidden" name="cf-turnstile-response" value="">
</form>
<span>already logged in as someone</span>
</body></html>
"""


def test_already_logged_in_refailure_is_success():
    """RR answers a duplicate login with the form plus an 'already
    logged in' notice; the session is authenticated, so this must not
    be reported as a login failure."""
    class FakeFetcher:
        def submit_form(self, url, fields, submit=''):
            return ALREADY_LOGGED_IN_FORM.encode('utf8')

    adapter = make_captcha_adapter(FakeFetcher())

    def fail_post(url, params, usecache=True):
        raise AssertionError('post_request must not run when form submit works')
    adapter.post_request = fail_post

    assert adapter.performLogin() is True


LOGGED_IN_HOME = """
<html><body>
<form method="post" class="inline" action="/account/logout">
<button type="submit">Log Out</button>
</form>
</body></html>
"""

ANON_HOME = """
<html><body>Welcome to Royal Road</body></html>
"""


def make_probe_adapter(home_page, home_raises=False):
    get_urls = []
    submit_calls = []

    class FakeFetcher:
        def submit_form(self, url, fields, submit=''):
            submit_calls.append((url, fields))
            return HOME_PAGE.encode('utf8')

    class FakeConfiguration:
        def get_fetcher(self, url=None, make_new=False):
            return FakeFetcher()

    def fake_get_request(url, referer=None, usecache=True):
        get_urls.append(url)
        if url.endswith('/home'):
            if home_raises:
                raise exceptions.HTTPErrorFFF(url, 500, 'boom', None)
            return home_page
        return LOGIN_FORM_CAPTCHA

    config = {'username': 'reader@example.com', 'password': 'secret'}
    adapter = RoyalRoadAdapter.__new__(RoyalRoadAdapter)
    adapter.username = 'NoneGiven'
    adapter.password = ''
    adapter.url = 'https://www.royalroad.com/fiction/84749'
    adapter.configuration = FakeConfiguration()
    adapter.getConfig = lambda key, default='': config.get(key, default)
    adapter.getConfigList = lambda key, default=None: \
        (default if default is not None else config.get(key, []))
    adapter.make_soup = lambda data: BeautifulSoup(data or '', 'html.parser')
    adapter.get_request = fake_get_request
    return adapter, get_urls, submit_calls


def test_session_probe_skips_login_when_authenticated():
    adapter, get_urls, submit_calls = make_probe_adapter(LOGGED_IN_HOME)
    assert adapter.performLogin() is True
    assert submit_calls == []
    assert 'https://www.royalroad.com/account/login' not in get_urls


def test_session_probe_anonymous_proceeds_to_login():
    adapter, get_urls, submit_calls = make_probe_adapter(ANON_HOME)
    assert adapter.performLogin() is True
    assert len(submit_calls) == 1
    assert 'https://www.royalroad.com/account/login' in get_urls


def test_session_probe_error_proceeds_to_login():
    adapter, get_urls, submit_calls = make_probe_adapter(ANON_HOME,
                                                         home_raises=True)
    assert adapter.performLogin() is True
    assert len(submit_calls) == 1
