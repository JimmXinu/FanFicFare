# -*- coding: utf-8 -*-
"""Offline tests for Royal Road email click-through unwrapping in geturls."""

from unittest.mock import MagicMock, patch

from requests.structures import CaseInsensitiveDict

from fanficfare.adapters.adapter_royalroadcom import RoyalRoadAdapter
from fanficfare.geturls import GetURLs


def _make_response(status_code, location=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.headers = CaseInsensitiveDict({"Location": location} if location is not None else {})
    return resp


def test_click_through_unwraps_via_head_without_login():
    g = GetURLs()
    click_url = "https://email-click.royalroad.com/a9chxm/cfU8EaZ0F3R8XFLq"
    target = "https://www.royalroad.com/fiction/33600/chapter/4032492&index=1"

    with patch("fanficfare.geturls.requests.head", return_value=_make_response(307, target)) as mock_head, \
         patch("fanficfare.geturls.requests.get") as mock_get, \
         patch.object(RoyalRoadAdapter, "performLogin") as mock_login:
        result = g.cleanup_url(click_url, foremail=True)

    assert result == "https://www.royalroad.com/fiction/33600/chapter/4032492"
    mock_head.assert_called_once_with(click_url, allow_redirects=False, timeout=15)
    mock_get.assert_not_called()
    mock_login.assert_not_called()


def test_footer_click_through_excluded_in_html_extraction():
    g = GetURLs()
    chapter_click = "https://email-click.royalroad.com/a9chxm/cfU8EaZ0F3R8XFLq"
    footer_click = "https://email-click.royalroad.com/a9chxm/yhNtXPmtjFOSxiaN"
    html = f"""
    <html><body>
      <a href="{chapter_click}">Read Chapter</a>
      <a href="{footer_click}">Twitter</a>
    </body></html>
    """

    def fake_head(url, allow_redirects=False, timeout=15):
        if url == chapter_click:
            return _make_response(307, "https://www.royalroad.com/fiction/33600/chapter/4032492")
        return _make_response(307, "https://twitter.com/royalroadl")

    with patch("fanficfare.geturls.requests.head", side_effect=fake_head), \
         patch.object(RoyalRoadAdapter, "performLogin") as mock_login:
        urls = g.get_urls_from_html(html, normalize=True, foremail=True)

    assert urls == ["https://www.royalroad.com/fiction/33600"]
    mock_login.assert_not_called()


def test_head_405_falls_back_to_get_no_redirect():
    g = GetURLs()
    click_url = "https://email-click.royalroad.com/a9chxm/cfU8EaZ0F3R8XFLq"
    target = "https://www.royalroad.com/fiction/33600/chapter/4032492"

    with patch("fanficfare.geturls.requests.head", return_value=_make_response(405)) as mock_head, \
         patch("fanficfare.geturls.requests.get", return_value=_make_response(307, target)) as mock_get, \
         patch.object(RoyalRoadAdapter, "performLogin") as mock_login:
        result = g.cleanup_url(click_url, foremail=True)

    assert result == target
    mock_head.assert_called_once_with(click_url, allow_redirects=False, timeout=15)
    mock_get.assert_called_once_with(click_url, allow_redirects=False, timeout=15)
    mock_login.assert_not_called()


def test_short_fiction_chapter_redirect_falls_back_to_adapter():
    g = GetURLs()
    click_url = "https://email-click.royalroad.com/a9chxm/short123"
    short_target = "https://www.royalroad.com/fiction/chapter/4032492"
    resolved_target = "https://www.royalroad.com/fiction/33600/some-story/chapter/4032492/chap-1"

    fake_adapter = MagicMock()
    fake_adapter.get_request_redirected.return_value = ("", resolved_target)

    with patch("fanficfare.geturls.requests.head", return_value=_make_response(307, short_target)), \
         patch("fanficfare.geturls.adapters.getAdapter", return_value=fake_adapter):
        result = g.cleanup_url(click_url, foremail=True)

    assert result == resolved_target
    fake_adapter.performLogin.assert_called_once()
    fake_adapter.get_request_redirected.assert_called_once_with(short_target)
