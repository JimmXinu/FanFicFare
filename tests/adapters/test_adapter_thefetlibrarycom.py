import json
from datetime import datetime

import pytest

from fanficfare import adapters, exceptions
from fanficfare.configurable import Configuration
from fanficfare.adapters.adapter_thefetlibrarycom import TheFetLibraryComAdapter

SITE = 'https://thefetlibrary.com'
STORYURL = SITE + '/story/aBcD1234/a-story'


def make_adapter(url):
    config = Configuration(adapters.getConfigSectionsFor(url), 'epub')
    config.read_string('[defaults]\nis_adult:true\ncollect_series:true\n[thefetlibrary.com]\n'
                       'extra_valid_entries:eroticatags,roles,storytype,stars\n')
    adapter = adapters.getAdapter(config, url)
    assert isinstance(adapter, TheFetLibraryComAdapter)
    return adapter


@pytest.mark.parametrize('url,expected', [
    (STORYURL, STORYURL),
    ('http://www.thefetlibrary.com/story/aBcD1234/a-story/', STORYURL),
    ('https://thefetlibrary.com/story/aBcD1234/a-story/chapter/3', STORYURL),
    ('https://thefetlibrary.com/story/aBcD1234', SITE + '/story/aBcD1234'),
    ('https://thefetlibrary.com/story/aBcD1234/chapter/2', SITE + '/story/aBcD1234'),
])
def test_story_urls(url, expected):
    adapter = make_adapter(url)
    assert adapter.url == expected
    assert adapter.story.getMetadata('storyId') == 'aBcD1234'


def page(loader_key, key, value):
    """A page with its app data, escaped the way the site does it."""
    data = json.dumps({'loaderData': {'0': None, loader_key: {key: value}}, 'actionData': None, 'errors': None})
    return ('<html><body><div id="root"></div><script>window.__staticRouterHydrationData = '
            'JSON.parse(%s);</script></body></html>') % json.dumps(data)


def story(current=1, content='<p>One <em>two</em>.</p>', series=False):
    return {
        'shortId': 'aBcD1234', 'slug': 'a-story', 'title': 'A "Story"',
        'added': '2026-12-05T15:21:29.5133333Z', 'updated': '2026-12-22T08:00:01.27Z',
        'synopsis': 'What happens.', 'type': 'Novella', 'language': 'English',
        'authorName': 'Writer', 'authorShortId': 'w1', 'authorSlug': 'writer',
        'rating': 4.9, 'storyCodes': ['Bondage', 'Humiliation'],
        'characterTags': [{'genderIdentity': 'Female', 'type': 'Submissive', 'multiple': False},
                          {'genderIdentity': 'Male', 'type': 'Dominant', 'multiple': True}],
        'seriesId': 'abc-123' if series else None, 'seriesName': 'The Series' if series else None,
        'parts': [
            {'number': 2, 'title': 'Second', 'wordCount': 200, 'state': 'Published'},
            {'number': 1, 'title': 'First', 'wordCount': 100, 'state': 'Published'},
            {'number': 3, 'title': 'Not yet', 'wordCount': 50, 'state': 'Draft'},
        ],
        'currentPart': current, 'content': content,
    }


def fake_site(pages):
    requests = []
    def get_request(url, usecache=True, **kwargs):
        requests.append(url)
        if url in pages:
            return pages[url]
        raise exceptions.HTTPErrorFFF(url, 404, 'Not Found')
    return get_request, requests


def test_metadata(monkeypatch):
    adapter = make_adapter(SITE + '/story/aBcD1234/chapter/2')
    get_request, requests = fake_site({SITE + '/story/aBcD1234': page('0-7', 'story', story())})
    monkeypatch.setattr(adapter, 'get_request', get_request)
    adapter.extractChapterUrlsAndMetadata()
    s = adapter.story

    assert adapter.url == STORYURL
    assert s.getMetadata('title') == 'A "Story"'
    assert s.getMetadata('author') == 'Writer'
    assert s.getMetadata('authorUrl') == SITE + '/member/w1/writer'
    assert s.getMetadata('description') == 'What happens.'
    assert s.getMetadata('storytype') == 'Novella'
    assert s.getMetadata('stars') == '4.9'
    assert s.getList('eroticatags') == ['Bondage', 'Humiliation']
    assert s.getList('roles') == ['Female Submissive', 'Multiple Male Dominants']
    assert s.getMetadataRaw('datePublished') == datetime(2026, 12, 5, 15, 21, 29)
    assert s.getMetadataRaw('dateUpdated') == datetime(2026, 12, 22, 8, 0, 1)
    # in order, without the unpublished part
    assert [ (c['title'], c['url']) for c in adapter.chapterInfos ] == [
        ('First', STORYURL + '/chapter/1'), ('Second', STORYURL + '/chapter/2')]
    assert s.getMetadataRaw('numWords') == 300
    assert not s.getMetadata('series')
    assert requests == [SITE + '/story/aBcD1234']


def test_chapter_urls_count_parts(monkeypatch):
    """Parts numbered 2 and 3 (part 1 deleted) are chapter/1 and chapter/2."""
    data = story()
    data['parts'] = [{'number': 3, 'title': 'Third', 'state': 'Published'},
                     {'number': 2, 'title': 'Second', 'state': 'Published'}]
    adapter = make_adapter(STORYURL)
    get_request, requests = fake_site({STORYURL: page('0-7', 'story', data)})
    monkeypatch.setattr(adapter, 'get_request', get_request)
    adapter.extractChapterUrlsAndMetadata()
    assert [ (c['title'], c['url']) for c in adapter.chapterInfos ] == [
        ('Second', STORYURL + '/chapter/1'), ('Third', STORYURL + '/chapter/2')]


def test_series(monkeypatch):
    series = {'id': 'abc-123', 'canonicalKey': 'abc-123-the-series', 'name': 'The Series', 'isOrdered': True,
              'stories': [{'shortId': 'first111'}, {'shortId': 'aBcD1234'}]}
    get_request, requests = fake_site({
        STORYURL: page('0-7', 'story', story(series=True)),
        SITE + '/series/abc-123': page('0-9', 'series', series),
    })
    adapter = make_adapter(STORYURL)
    monkeypatch.setattr(adapter, 'get_request', get_request)
    adapter.extractChapterUrlsAndMetadata()
    assert adapter.story.getMetadata('series') == 'The Series [2]'
    assert adapter.story.getMetadata('seriesUrl') == SITE + '/series/abc-123-the-series'


def test_chapter_text(monkeypatch):
    get_request, requests = fake_site({
        STORYURL + '/chapter/2': page('0-7', 'story', story(current=2, content='<p>Chapter <strong>two</strong>.</p>')),
        STORYURL + '/chapter/1': page('0-7', 'story', story(current=2)),  # wrong chapter
    })
    adapter = make_adapter(STORYURL)
    monkeypatch.setattr(adapter, 'get_request', get_request)
    text = adapter.getChapterText(STORYURL + '/chapter/2')
    assert '<p>Chapter <strong>two</strong>.</p>' in text
    with pytest.raises(exceptions.FailedToDownload):
        adapter.getChapterText(STORYURL + '/chapter/1')


def test_story_does_not_exist(monkeypatch):
    adapter = make_adapter(STORYURL)
    get_request, requests = fake_site({})
    monkeypatch.setattr(adapter, 'get_request', get_request)
    with pytest.raises(exceptions.StoryDoesNotExist):
        adapter.extractChapterUrlsAndMetadata()


def test_adult_check():
    config = Configuration(adapters.getConfigSectionsFor(STORYURL), 'epub')
    adapter = adapters.getAdapter(config, STORYURL)
    with pytest.raises(exceptions.AdultCheckRequired):
        adapter.extractChapterUrlsAndMetadata()
