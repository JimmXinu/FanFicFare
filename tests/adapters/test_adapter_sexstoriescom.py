from datetime import datetime

import pytest

from fanficfare import adapters, exceptions
from fanficfare.configurable import Configuration
from fanficfare.adapters.adapter_sexstoriescom import SexStoriesComAdapter, parse_part, find_parts

SITE = 'https://www.sexstories.com'
AUTHOR = SITE + '/profile2069255/'


def make_adapter(url, personal=''):
    config = Configuration(adapters.getConfigSectionsFor(url), 'epub')
    config.read_string('[defaults]\nis_adult:true\n'
                       '[www.sexstories.com]\n'
                       'extra_valid_entries:eroticatags,averrating,views\n'
                       'combine_parts:true\n' + personal)
    adapter = adapters.getAdapter(config, url)
    assert isinstance(adapter, SexStoriesComAdapter)
    return adapter


@pytest.mark.parametrize('url,expected,storyid', [
    ('https://www.sexstories.com/story/115968/the_errand_mdash_part_1_of_10', SITE + '/story/115968/', '115968'),
    ('http://sexstories.com/story/115968/', SITE + '/story/115968/', '115968'),
    ('https://www.sexstories.com/story/115968', SITE + '/story/115968/', '115968'),
])
def test_story_urls(url, expected, storyid):
    adapter = make_adapter(url)
    assert adapter.url == expected
    assert adapter.story.getMetadata('storyId') == storyid


def test_not_asexstories():
    asex = 'https://www.asexstories.com/some-story/'
    assert adapters.getConfigSectionsFor(asex) != adapters.getConfigSectionsFor(SITE + '/story/1/')
    assert not isinstance(adapters.getAdapter(Configuration(adapters.getConfigSectionsFor(asex), 'epub'), asex),
                          SexStoriesComAdapter)
    with pytest.raises(exceptions.InvalidStoryURL):
        make_adapter('https://www.sexstories.com/profile2069255/Clara_Montreal')


@pytest.mark.parametrize('title,expected', [
    ('The Errand \u2014 Part 1 of 10', ('The Errand', 1, 10)),
    ('Elise Ch.01', ('Elise', 1, None)),
    ("The Duck's Train Brooke - Ch2.5", ("The Duck's Train Brooke", 2.5, None)),
    ('Lost in Space -  Book 2: Claimed in an Alien Facility', ('Lost in Space', 2, None)),
    ('The Witcher: Geralt and the Gwent Tournament (part 3)', ('The Witcher: Geralt and the Gwent Tournament', 3, None)),
    ('Hannah Montana: Lets Get Crazy Chapter 2', ('Hannah Montana: Lets Get Crazy', 2, None)),
    ('Ghost Boy part seven', ('Ghost Boy', 7, None)),
    ('The Book Club', None),
    ('Deep 2', None),
    ('Chapter 1', None),
])
def test_parse_part(title, expected):
    assert parse_part(title) == expected


def test_find_parts():
    texts = [('20', 'Heist - Part 2'), ('10', 'Heist'), ('30', 'Other'), ('25', 'Heist Ch 1.5'),
             ('40', 'Heists - Part 3')]
    expected = [('10', 'Heist'), ('25', 'Heist Ch 1.5'), ('20', 'Heist - Part 2')]
    assert find_parts('20', texts) == expected
    assert find_parts('10', texts) == expected
    assert find_parts('30', texts) == [('30', 'Other')]


def test_find_parts_same_title_without_numbers():
    ## a text posted twice isn't a story in parts
    texts = [('10', 'My Story'), ('20', 'My Story')]
    assert find_parts('20', texts) == [('20', 'My Story')]
    assert find_parts('10', texts) == [('10', 'My Story')]


## Pages faked.

def story_page(sid, title, posted='Thu 24th of December 2026', info='Diary, Mature, Oral Sex',
               author='<a href="/profile2069255/Clara_Montreal">Clara_Montreal</a>',
               read=6573, rated='86.4'):
    return '''<html><body><h1><a href="/">sexstories.com</a></h1>
<div id="story_center_panel">
 <div id="top_panel">
  <div class="story_info">
   <h2>%(title)s <span class="title_link">by %(author)s</span></h2>
   <div class="top_info">%(info)s</div>
   <div class="top_info"><h3>Author's infos</h3>Gender: N/A</div>
  </div>
  <div class="story_date">Posted %(posted)s <div id="report"><a href="javascript:report(%(sid)s)">Report</a></div></div>
 </div>
 <!-- INTRODUCTION -->
 <div class="block_panel"><h2>Introduction:</h2>Intro of %(title)s.</div>
 <!-- CONTENT -->
 <div class="block_panel">
  Text of %(title)s.<br /><br />Second paragraph.  <!-- VOTES -->
  <hr />
  <div class="story_info">
   Read <span class="color2">%(read)s</span> times |
   Rated <span class="color2">%(rated)s</span> %% |
   (<a href="javascript:showhideVotesDiv()" class="color2">66 votes</a>)
   <div id="rating">Please rate this text:<br />
    <input type="button" class="bouton_vote" value="Negative Rating" onclick="vote(%(sid)s,'NEGATIVE')" /></div>
  </div>
 </div>
 <!-- COMMENTS -->
 <div class="block_panel"><div class="count_comments">2 comments</div><div id="comments">A comment</div></div>
 <div class="title_panel">SUBMIT A COMMENT</div>
</div></body></html>''' % locals()

def profile_row(sid, title, genre, read, rating, themes):
    return ('<tr><td><a href="/story/%s/">%s</a></td><td>%s</td><td>%s times.</td>'
            '<td>%s %%</td><td>%s</td></tr>' % (sid, title, genre, read, rating, themes))

PROFILE = '''<html><body>
<table><thead><tr><th>Title</th><th>Genre</th><th>Read</th><th>Rating</th><th>Themes</th></tr></thead><tbody>
%s</tbody></table><hr/>
<table><thead><tr><th>Title</th></tr></thead><tbody>
<tr><td><a href="/story/900/">The Errand \u2014 Part 5 of 10</a></td><td>Diary</td><td>1 times.</td><td>1 %%</td><td>Anal</td></tr>
</tbody></table></body></html>''' % ''.join([
    profile_row(101, 'The Errand \u2014 Part 2 of 10', 'Diary', 2103, '90', 'Mature, Oral Sex'),
    profile_row(100, 'The Errand \u2014 Part 1 of 10', 'Diary', 6573, '86.4', 'Mature, Romance'),
    profile_row(50, "Dianne's Cottage", 'Fiction', 59082, '88.8', 'Mature'),
])

PAGES = {
    SITE + '/story/100/': story_page(100, 'The Errand \u2014 Part 1 of 10'),
    SITE + '/story/101/': story_page(101, 'The Errand \u2014 Part 2 of 10', posted='2 days ago'),
    SITE + '/story/50/': story_page(50, "Dianne's Cottage", posted='Sun 3rd of March 2013',
                                    info='Fiction, Male / Older Female, Mature', read=59082, rated='88.8'),
    AUTHOR: PROFILE,
}

def site(requests=None):
    def get_request(url, usecache=True, **kwargs):
        if requests is not None:
            requests.append(url)
        if url in PAGES:
            return PAGES[url]
        raise exceptions.HTTPErrorFFF(url, 404, 'Not Found')
    return get_request


def test_parts_combined(monkeypatch):
    adapter = make_adapter(SITE + '/story/101/the_errand')
    requests = []
    monkeypatch.setattr(adapter, 'get_request', site(requests))
    adapter.extractChapterUrlsAndMetadata()
    story = adapter.story

    assert adapter.url == SITE + '/story/100/'
    assert story.getMetadata('storyId') == '100'
    assert story.getMetadata('title') == 'The Errand'
    assert story.getMetadata('author') == 'Clara_Montreal'
    assert story.getMetadata('authorId') == '2069255'
    assert story.getMetadata('authorUrl') == AUTHOR
    assert [ (c['title'], c['url']) for c in adapter.chapterInfos ] == [
        ('The Errand \u2014 Part 1 of 10', SITE + '/story/100/'),
        ('The Errand \u2014 Part 2 of 10', SITE + '/story/101/')]
    assert story.getMetadataRaw('datePublished') == datetime(2026, 12, 24)
    assert story.getMetadataRaw('dateUpdated').date() < datetime.now().date()
    # 2 of 10 parts
    assert story.getMetadata('status') == 'In-Progress'
    assert story.getList('genre') == ['Diary']
    assert story.getList('eroticatags') == ['Mature', 'Oral Sex', 'Romance']
    assert story.getMetadata('views') == str(2103 + 6573)
    assert story.getMetadata('averrating') == '88.2%'
    assert 'Intro of The Errand \u2014 Part 1 of 10.' in story.getMetadata('description')
    assert 'Introduction' not in story.getMetadata('description')
    assert requests == [SITE + '/story/101/', AUTHOR, SITE + '/story/100/']


def test_one_shot(monkeypatch):
    adapter = make_adapter(SITE + '/story/50/dianne_039_s_cottage')
    monkeypatch.setattr(adapter, 'get_request', site())
    adapter.extractChapterUrlsAndMetadata()
    story = adapter.story

    assert adapter.url == SITE + '/story/50/'
    assert story.getMetadata('title') == "Dianne's Cottage"
    assert [ c['title'] for c in adapter.chapterInfos ] == ["Dianne's Cottage"]
    assert story.getMetadata('status') == 'Completed'
    assert story.getMetadataRaw('datePublished') == datetime(2013, 3, 3)
    assert story.getMetadataRaw('dateUpdated') == datetime(2013, 3, 3)
    assert story.getList('genre') == ['Fiction']
    assert story.getList('eroticatags') == ['Male / Older Female', 'Mature']
    assert story.getMetadata('views') == '59082'
    assert story.getMetadata('averrating') == '88.8%'


def test_parts_not_combined(monkeypatch):
    adapter = make_adapter(SITE + '/story/101/', 'combine_parts:false\n')
    requests = []
    monkeypatch.setattr(adapter, 'get_request', site(requests))
    adapter.extractChapterUrlsAndMetadata()
    assert adapter.url == SITE + '/story/101/'
    assert adapter.story.getMetadata('title') == 'The Errand \u2014 Part 2 of 10'
    assert adapter.num_chapters() == 1
    assert requests == [SITE + '/story/101/']


def test_unknown_user(monkeypatch):
    adapter = make_adapter(SITE + '/story/60/')
    page = story_page(60, 'Anonymous', author='<a href="/profile0/Unknown+user">Unknown user</a>')
    requests = []
    def get_request(url, **kwargs):
        requests.append(url)
        return page
    monkeypatch.setattr(adapter, 'get_request', get_request)
    adapter.extractChapterUrlsAndMetadata()
    assert adapter.story.getMetadata('author') == 'Unknown user'
    assert adapter.num_chapters() == 1
    # profile 0 has everyone's texts: not read
    assert requests == [SITE + '/story/60/']


def test_missing_story(monkeypatch):
    adapter = make_adapter(SITE + '/story/7/')
    monkeypatch.setattr(adapter, 'get_request', site())
    with pytest.raises(exceptions.StoryDoesNotExist):
        adapter.extractChapterUrlsAndMetadata()


def test_adult_check():
    url = SITE + '/story/50/'
    config = Configuration(adapters.getConfigSectionsFor(url), 'epub')
    adapter = adapters.getAdapter(config, url)
    with pytest.raises(exceptions.AdultCheckRequired):
        adapter.extractChapterUrlsAndMetadata()


def test_chapter_text(monkeypatch):
    adapter = make_adapter(SITE + '/story/100/')
    monkeypatch.setattr(adapter, 'get_request', site())
    text = adapter.getChapterText(SITE + '/story/100/')
    assert 'Text of The Errand' in text
    assert 'Second paragraph.' in text
    for gone in ('Read', 'Rated', 'Negative Rating', 'VOTES', 'Intro of', 'A comment', '<hr'):
        assert gone not in text
