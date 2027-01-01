"""Offline tests for utf8FromSoup's tag renaming
(replace_tags_with_spans and <center>)."""
from bs4 import BeautifulSoup

from fanficfare import adapters
from fanficfare.configurable import Configuration


def make_adapter(replace_tags):
    config = Configuration(["test1.com"], "epub")
    config.read_string("[defaults]\nreplace_tags_with_spans:%s\n" % replace_tags)
    return adapters.getAdapter(config, "http://test1.com?sid=1")


def clean(adapter, html, root):
    soup = BeautifulSoup(html, 'html5lib')
    return adapter.utf8FromSoup("http://test1.com/", soup.find(root))


def test_nested_tags_replaced():
    adapter = make_adapter("u,pre")
    out = clean(adapter, "<div><pre>a\n  b</pre><p><u>x</u></p></div>", 'div')
    assert '<span class="pre">a\n  b</span>' in out
    assert '<span class="u">x</span>' in out
    assert '<pre>' not in out


def test_root_tag_replaced():
    # Some adapters (e.g. bdsmlibrary.com) pass a <pre> holding the
    # whole chapter as the root of the soup.
    adapter = make_adapter("u,pre")
    out = clean(adapter, "<pre>a\n  <u>x</u> b</pre>", 'pre')
    assert out.startswith('<span class="pre">')
    assert '<span class="u">x</span>' in out
    assert '<pre>' not in out


def test_root_tag_kept_when_not_listed():
    adapter = make_adapter("u")
    out = clean(adapter, "<pre>a\n  b</pre>", 'pre')
    assert out.startswith('<pre>')


def test_root_center_replaced():
    adapter = make_adapter("u")
    out = clean(adapter, "<center><p>x</p></center>", 'center')
    assert out.startswith('<div class="center">')
