# -*- coding: utf-8 -*-
from fanficfare.fetchers.base_fetcher import Fetcher, FetcherResponse
from fanficfare.fetchers.cache_basic import BasicCache, BasicCacheDecorator, looks_like_bot_wall

PAGE = b'<html><body>story page</body></html>'
ANUBIS_PAGE = (b"<html><head><title>Making sure you're not a bot!</title>"
               b'</head><body><script id="anubis_challenge">{}</script>'
               b'</body></html>')


class CountingFetcher(Fetcher):
    def __init__(self, pages):
        super(CountingFetcher, self).__init__(lambda key, default='': '',
                                              lambda key, default=None: default)
        self.pages = list(pages)
        self.requests = []

    def request(self, method, url, headers=None, parameters=None, json=None):
        self.requests.append((method, url))
        return FetcherResponse(self.pages.pop(0), url)


def make_decorated(pages):
    fetcher = CountingFetcher(pages)
    cache = BasicCache()
    BasicCacheDecorator(cache).decorate_fetcher(fetcher)
    return fetcher, cache


def test_get_response_is_cached():
    fetcher, cache = make_decorated([PAGE, PAGE])
    fetcher.get_request_redirected('https://example.com/fiction/1')
    fetcher.get_request_redirected('https://example.com/fiction/1')
    assert len(fetcher.requests) == 1
    assert cache.basic_cache


def test_post_response_is_never_cached():
    fetcher, cache = make_decorated([PAGE, PAGE])
    params = {'Email': 'reader@example.com', 'Password': 'secret'}
    fetcher.post_request('https://example.com/account/login', params)
    fetcher.post_request('https://example.com/account/login', params)
    assert len(fetcher.requests) == 2
    assert not cache.basic_cache


def test_bot_wall_page_is_not_cached():
    fetcher, cache = make_decorated([ANUBIS_PAGE, PAGE])
    fetcher.get_request_redirected('https://www.royalroad.com/fiction/1')
    fetcher.get_request_redirected('https://www.royalroad.com/fiction/1')
    assert len(fetcher.requests) == 2
    assert all(ANUBIS_PAGE not in entry[0]
               for entry in cache.basic_cache.values())


def test_looks_like_bot_wall_accepts_str_and_none():
    assert looks_like_bot_wall(ANUBIS_PAGE.decode('utf-8')) is True
    assert looks_like_bot_wall(None) is False
