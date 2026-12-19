from pkgutil import get_data

import pytest

from fanficfare.adapters import getAdapter
from fanficfare.configurable import Configuration
from fanficfare.htmlcleanup import stripHTML


@pytest.mark.parametrize('container, contents, expected', [
    (
        'div',
        '<div>[<a href="/library/storyInfo.php?id=1234">More Info</a>] / '
        '(<a href="/library/get_review.php?id=1234">Reviews</a>)</div>'
        'A pilot explores a remote planet.<br><b>Premier members only</b>',
        'A pilot explores a remote planet.',
    ),
    (
        'div',
        '<div>[<a href="https://storiesonline.net/library/storyInfo.php?id=1234">More Info</a>]</div>'
        '<p>An <em>unexpected</em> visitor arrives.</p>',
        'An unexpected visitor arrives.',
    ),
    (
        'td',
        '<span class="help">A story in a fictional universe</span><br>'
        'A pilot explores a remote planet.<br><b>Genre:</b> Science Fiction',
        'A pilot explores a remote planet.',
    ),
    (
        'div',
        '<div>Read the <a href="/library/storyInfo.php?id=1234">story notes</a> first.</div>',
        'Read the story notes first.',
    ),
    (
        'div',
        '<div>(<a href="/library/get_review.php?id=1234">Reviews</a>)</div>',
        '',
    ),
])
def test_storiesonline_description(container, contents, expected):
    config = Configuration(['storiesonline.net'], 'epub')
    config.read_string('[storiesonline.net]\nkeep_summary_html:true\n')
    adapter = getAdapter(config, 'https://storiesonline.net/s/1234/test-story')
    listing = adapter.make_soup(f'<table><tr><td>{contents}</td></tr></table>' if container == 'td'
                                else f'<div class="sdesc">{contents}</div>')
    element = listing.select_one('td' if container == 'td' else '.sdesc')

    adapter.parseDescriptionField(element)

    description = adapter.story.getMetadata('description')
    assert stripHTML(description) == expected
    if '<em>' in contents:
        assert '<em>unexpected</em>' in description


@pytest.fixture
def storiesonline_listing_adapter():
    config = Configuration(['storiesonline.net'], 'epub')
    config.read_string(get_data('fanficfare', 'defaults.ini').decode('utf-8'))
    return getAdapter(config, 'https://storiesonline.net/s/1234/test-story')


@pytest.mark.parametrize('markup, expected', [
    ('<b>Votes:</b>&nbsp;1585 | <b>Score:</b>&nbsp;8.39 <span></span>', '8.39'),
    ('<b>Votes:</b>&nbsp;3891 | <b>Score:</b>&nbsp;8.80 <span></span>', '8.80'),
    ('<b>Score:</b><span> 7.25 </span>', '7.25'),
    ('<b>Score:</b> 8.39 | <b>Size:</b> 444 KB', '8.39'),
    ('<b>Score:</b>&nbsp;-', ''),
    ('<b>Score:</b>', ''),
])
def test_storiesonline_listing_score(storiesonline_listing_adapter, markup, expected):
    adapter = storiesonline_listing_adapter
    listing = adapter.make_soup(f'<div class="misc">{markup}</div>')

    adapter.parseOtherAttributes(listing.select_one('.misc'))

    assert (adapter.story.getMetadata('score') or '') == expected


def test_storiesonline_classic_listing_metadata(storiesonline_listing_adapter, monkeypatch):
    adapter = storiesonline_listing_adapter
    listing = adapter.make_soup(
        '<table><tr id="sr1234"><td class="lc2">Test Story</td>'
        '<td class="num">444 KB / 80,141 words</td><th class="ynum">&nbsp;8.39 </th>'
        '<td class="lc4">A pilot explores a remote planet.</td></tr></table>'
    )
    monkeypatch.setattr(adapter, 'findStoryRow', lambda: listing.select_one('#sr1234'))

    adapter.getStoryMetadataFromAuthorPage()

    assert adapter.story.getMetadata('score') == '8.39'
    assert adapter.story.getMetadata('size') == '444 KB'
    assert adapter.story.getMetadata('numWords') == '80,141'


@pytest.mark.parametrize('markup, size, words', [
    ('444KB / 80,141 words | <b>Downloads:</b> 148141', '444 KB', '80,141'),
    ('8525KB / 1,575,711 words | <b>Downloads:</b> 12345', '8525 KB', '1,575,711'),
    ('&nbsp;444 KB | <b>Downloads:</b> 148141', '444 KB', ''),
    ('<span>1.25 MB / 200000 words</span>', '1.25 MB', '200,000'),
    ('&nbsp;- | <b>Downloads:</b> 100', '', ''),
    ('', '', ''),
])
def test_storiesonline_listing_size_and_words(storiesonline_listing_adapter, markup, size, words):
    adapter = storiesonline_listing_adapter
    listing = adapter.make_soup(f'<div class="misc"><b>Size:</b> {markup}</div>')

    adapter.parseOtherAttributes(listing.select_one('.misc'))

    assert (adapter.story.getMetadata('size') or '') == size
    assert (adapter.story.getMetadata('numWords') or '') == words


@pytest.mark.parametrize('markup, votes, downloads', [
    ('<b>Votes:</b>&nbsp;1585 | <b>Score:</b>&nbsp;8.39 <span></span><br>'
     '<b>Size:</b> 444KB / 80,141 words | <b>Downloads:</b> 148141', '1585', '148141'),
    ('<b>Votes:</b>&nbsp;3891 | <b>Score:</b>&nbsp;8.80 <span></span><br>'
     '<b>Size:</b> 8525KB / 1,575,711 words | <b>Downloads:</b> 1524344', '3891', '1524344'),
    ('<b>Votes:</b> <span>3,891</span> | <b>Downloads:</b> 1,524,344 | <b>Weekly:</b>116',
     '3891', '1524344'),
    ('<b>Votes:</b>&nbsp;0 | <b>Downloads:</b> 0', '0', '0'),
    ('<b>Votes:</b>&nbsp;- | <b>Downloads:</b>', '', ''),
    ('<b>Weekly:</b> 44', '', ''),
])
def test_storiesonline_listing_totals(storiesonline_listing_adapter, markup, votes, downloads):
    adapter = storiesonline_listing_adapter
    listing = adapter.make_soup(f'<div class="misc">{markup}</div>')

    adapter.parseOtherAttributes(listing.select_one('.misc'))

    metadata = adapter.story.getAllMetadata(removeallentities=True)
    assert metadata.get('votes', '') == votes
    assert metadata.get('downloads', '') == downloads
