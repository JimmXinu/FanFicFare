import json
from datetime import datetime

import pytest

from fanficfare import adapters, exceptions
from fanficfare.configurable import Configuration
from fanficfare.adapters.adapter_lushstoriescom import LushStoriesComAdapter

SITE = 'https://www.lushstories.com'
API = 'https://api.lushstories.com/stories/'


def make_adapter(url):
    config = Configuration(adapters.getConfigSectionsFor(url), 'epub')
    config.read_string('[defaults]\nis_adult:true\n[www.lushstories.com]\nextra_valid_entries:eroticatags\n')
    adapter = adapters.getAdapter(config, url)
    assert isinstance(adapter, LushStoriesComAdapter)
    return adapter


@pytest.mark.parametrize('url,expected,storyid', [
    ('https://www.lushstories.com/stories/hardcore/a-story', SITE + '/stories/hardcore/a-story', 'a-story'),
    ('http://lushstories.com/stories/first-time/a-story-2/', SITE + '/stories/first-time/a-story-2', 'a-story-2'),
    ('https://www.lushstories.com/stories/anal/a-story?page=2', SITE + '/stories/anal/a-story', 'a-story'),
])
def test_story_urls(url, expected, storyid):
    adapter = make_adapter(url)
    assert adapter.url == expected
    assert adapter.story.getMetadata('storyId') == storyid


@pytest.mark.parametrize('url', [
    'https://www.lushstories.com/stories/hardcore',
    'https://www.lushstories.com/profile/someone',
])
def test_not_story_urls(url):
    with pytest.raises(exceptions.InvalidStoryURL):
        make_adapter(url)


## The site's API, faked.

def author(name):
    return {'id': 1, 'username': name, 'links': {'profile': SITE + '/profile/' + name}}

def part(genre, slug, title):
    return {'genre': {'name': genre.title(), 'slug': genre}, 'title': title, 'slug': slug,
            'coverImage': None}

SERIES = {'id': 7, 'title': 'The Series', 'slug': 'the-series', 'stories': [
    part('teen', 'series-one', 'Series One'),
    part('hardcore', 'series-two', 'Series Two'),
]}

def story(slug, title, genre='hardcore', series=None, words=1852, published='2013-01-15T06:22:00.000000Z',
          body='<p>Text of %s.</p>', tags=('anal', 'victorian'), note=None, contributors=()):
    return {
        'showContinueReading': False,
        'genre': {'slug': genre, 'name': genre.title()},
        'id': 28686, 'title': title, 'slug': slug,
        'body': body % title if '%s' in body else body,
        'oneLiner': 'One liner of %s' % title,
        'tags': [{'text': t, 'value': i} for i, t in enumerate(tags)],
        'published': published,
        'author': author('ByronLord'),
        'contributingAuthors': [author(c) for c in contributors],
        'series': series,
        'authorsNote': {'body': note, 'author': author('ByronLord')} if note else None,
        'meta': {'description': 'One liner. Read this {:,}-word {} story on Lush Stories.'.format(words, genre)},
        'wordCount': '1.8k',
    }

def site(pages, requests=None):
    def get_request(url, usecache=True, **kwargs):
        if requests is not None:
            requests.append(url)
        slug = url.rsplit('/', 1)[1]
        if url.startswith(API) and slug in pages:
            return json.dumps({'story': pages[slug]})
        raise exceptions.HTTPErrorFFF(url, 404, 'Not Found')
    return get_request


def test_one_shot(monkeypatch):
    adapter = make_adapter(SITE + '/stories/anal/faith')
    requests = []
    monkeypatch.setattr(adapter, 'get_request', site({'faith': story(
        'faith', 'Faith', contributors=['Helper'],
        note='Thanks\nfor reading', body='<b>Manchester</b><br> <br> The carriage came.')}, requests))
    adapter.getStoryMetadataOnly()
    s = adapter.story

    # the story's real genre replaces the one in the URL
    assert adapter.url == SITE + '/stories/hardcore/faith'
    assert s.getMetadata('storyId') == 'faith'
    assert s.getMetadata('title') == 'Faith'
    assert s.getList('author') == ['ByronLord', 'Helper']
    assert s.getList('authorUrl') == [SITE + '/profile/ByronLord', SITE + '/profile/Helper']
    assert s.getList('category') == ['Hardcore']
    assert s.getList('eroticatags') == ['anal', 'victorian']
    assert s.getMetadataRaw('datePublished') == datetime(2013, 1, 15, 6, 22)
    assert s.getMetadataRaw('dateUpdated') == datetime(2013, 1, 15, 6, 22)
    assert s.getMetadata('status') == 'Completed'
    assert s.getMetadataRaw('numWords') == 1852
    assert 'One liner of Faith' in s.getMetadata('description')
    assert [(c['title'], c['url']) for c in adapter.chapterInfos] == [('Faith', SITE + '/stories/hardcore/faith')]

    text = adapter.getChapterText(SITE + '/stories/hardcore/faith')
    assert "Author's Notes" in text
    assert 'Thanks<br/>for reading' in text
    assert text.index('Thanks') < text.index('Manchester')
    assert 'The carriage came.' in text


def test_series_from_a_later_part(monkeypatch):
    adapter = make_adapter(SITE + '/stories/hardcore/series-two')
    requests = []
    monkeypatch.setattr(adapter, 'get_request', site({
        'series-one': story('series-one', 'Series One', genre='teen', series=SERIES, words=1000,
                            published='2020-01-02T03:04:05.000000Z', tags=('teen', 'anal')),
        'series-two': story('series-two', 'Series Two', series=SERIES, words=2345,
                            published='2021-06-07T08:09:10.000000Z', tags=('anal', 'victorian')),
    }, requests))
    adapter.getStoryMetadataOnly()
    s = adapter.story

    # the whole series, under its first story
    assert adapter.url == SITE + '/stories/teen/series-one'
    assert s.getMetadata('storyId') == 'series-one'
    assert s.getMetadata('title') == 'The Series'
    assert s.getList('author') == ['ByronLord']
    assert s.getList('category') == ['Hardcore', 'Teen']
    assert s.getList('eroticatags') == ['anal', 'teen', 'victorian']
    assert s.getMetadataRaw('datePublished') == datetime(2020, 1, 2, 3, 4, 5)
    assert s.getMetadataRaw('dateUpdated') == datetime(2021, 6, 7, 8, 9, 10)
    assert s.getMetadataRaw('numWords') == 3345
    assert not s.getMetadata('status')
    assert 'One liner of Series One' in s.getMetadata('description')
    assert [(c['title'], c['url']) for c in adapter.chapterInfos] == [
        ('Series One', SITE + '/stories/teen/series-one'),
        ('Series Two', SITE + '/stories/hardcore/series-two')]
    # the given story is read once, then each other one
    assert requests == [API + 'series-two', API + 'series-one']

    assert 'Text of Series One.' in adapter.getChapterText(SITE + '/stories/teen/series-one')


def test_plain_text_body(monkeypatch):
    adapter = make_adapter(SITE + '/stories/hardcore/old')
    monkeypatch.setattr(adapter, 'get_request', site({'old': story('old', 'Old', body='Line one\nLine two')}))
    assert 'Line one<br/>' in adapter.getChapterText(adapter.url)


def test_missing_story(monkeypatch):
    adapter = make_adapter(SITE + '/stories/hardcore/gone')
    monkeypatch.setattr(adapter, 'get_request', site({}))
    with pytest.raises(exceptions.StoryDoesNotExist):
        adapter.getStoryMetadataOnly()


def test_answer_without_story(monkeypatch):
    adapter = make_adapter(SITE + '/stories/hardcore/odd')
    monkeypatch.setattr(adapter, 'get_request', lambda url, **kw: '{"message": "odd"}')
    with pytest.raises(exceptions.FailedToDownload):
        adapter.getStoryMetadataOnly()


def test_adult_check():
    url = 'https://www.lushstories.com/stories/hardcore/a-story'
    config = Configuration(adapters.getConfigSectionsFor(url), 'epub')
    adapter = adapters.getAdapter(config, url)
    with pytest.raises(exceptions.AdultCheckRequired):
        adapter.extractChapterUrlsAndMetadata()
