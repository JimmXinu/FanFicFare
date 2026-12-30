# -*- coding: utf-8 -*-
import pytest

from fanficfare import exceptions
from fanficfare.fetchers.base_fetcher import Fetcher, FetcherResponse
from fanficfare.fetchers.cache_browser import BrowserCacheDecorator

LIVE_PAGE = b'<html><body>live page</body></html>'
CACHED_PAGE = b'<html><body>cached page</body></html>'


class FakeCache:
    def __init__(self, data):
        self.data = data
        self.lookups = []

    def get_data(self, url):
        self.lookups.append(url)
        return self.data


class ConfigurableFetcher(Fetcher):
    def __init__(self, config):
        super(ConfigurableFetcher, self).__init__(
            lambda key, default='': config.get(key, default),
            lambda key, default=None: default)
        self.requests = []

    def request(self, method, url, headers=None, parameters=None, json=None):
        self.requests.append((method, url))
        return FetcherResponse(LIVE_PAGE, url)


def make(config, cache):
    fetcher = ConfigurableFetcher(config)
    BrowserCacheDecorator(cache).decorate_fetcher(fetcher)
    return fetcher


BASE_CONFIG = {'use_browser_cache_only': True,
               'open_pages_in_browser': False,
               'open_pages_in_browser_tries_limit': 6}


def test_usecache_false_bypasses_browser_cache():
    config = dict(BASE_CONFIG)
    cache = FakeCache(None)
    fetcher = make(config, cache)
    data = fetcher.get_request_redirected(
        'https://login-bypass.example.com/account/login', usecache=False)[0]
    assert data == LIVE_PAGE
    assert fetcher.requests == [
        ('GET', 'https://login-bypass.example.com/account/login')]
    assert cache.lookups == []


def test_cached_page_still_served():
    config = dict(BASE_CONFIG)
    cache = FakeCache(CACHED_PAGE)
    fetcher = make(config, cache)
    data = fetcher.get_request_redirected('https://cached.example.com/fiction/1')[0]
    assert data == CACHED_PAGE
    assert fetcher.requests == []


def test_cache_only_miss_still_raises():
    config = dict(BASE_CONFIG)
    cache = FakeCache(None)
    fetcher = make(config, cache)
    with pytest.raises(exceptions.HTTPErrorFFF):
        fetcher.get_request_redirected('https://miss.example.com/fiction/2')
    assert fetcher.requests == []
