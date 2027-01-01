# -*- coding: utf-8 -*-

# Copyright 2026 FanFicFare team
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

import logging
logger = logging.getLogger(__name__)
import re

from bs4 import Comment

from .. import exceptions as exceptions
from ..htmlcleanup import stripHTML
from ..dateutils import parse_relative_date_string
from .base_adapter import BaseSiteAdapter, makeDate

SITE = 'https://www.sexstories.com'

## The site's genres.  A story's page lists its genre first, then its
## themes.
GENRES = ['Diary', 'Essay', 'Fantasm', 'Fantastic', 'Fantasy', 'Fiction',
          'Information', 'News', 'Poem', 'Science-Fiction', 'Sex Joke',
          'True Story']

NUMBER_WORDS = ['one', 'two', 'three', 'four', 'five', 'six', 'seven',
                'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen',
                'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen',
                'nineteen', 'twenty']

## "The Errand — Part 1 of 10", "Elise Ch.01", "Lost in Space - Book 2:
## Claimed", "The Witcher: Geralt (part 3)", "The Duck's Train - Ch2.5".
PART_RE = re.compile(
    r'^(?P<base>.*?\w.*?)[\s\-\u2010-\u2015:,.(\[]*'
    r'(?<![^\W\d_])(?:part|pt|chapter|chap|ch|book|episode|ep|volume|vol)(?![^\W\d_])\.?\s*'
    r'(?P<num>\d+(?:\.\d+)?|' + '|'.join(NUMBER_WORDS) + r')(?![^\W_])'
    r'(?:\s*of\s*(?P<total>\d+))?',
    re.I | re.U)

def getClass():
    return SexStoriesComAdapter

def title_key(title):
    '''What two titles must have in common to be the same story.'''
    title = title.replace('\u2019', "'").replace('&', 'and')
    return re.sub(r'[\W_]+', '', title, flags=re.U).lower()

def parse_part(title):
    '''
    (base title, part number, number of parts or None) for the title of
    one part of a story, or None if the title has no part number.
    '''
    m = PART_RE.match(title)
    if not m:
        return None
    num = m.group('num').lower()
    if num in NUMBER_WORDS:
        num = NUMBER_WORDS.index(num) + 1
    else:
        num = float(num)
    total = int(m.group('total')) if m.group('total') else None
    return (m.group('base').strip(' \t-\u2010\u2011\u2012\u2013\u2014\u2015:,.(['), num, total)

def find_parts(story_id, texts):
    '''
    The parts of the story with story_id, in order, from the author's
    texts as [(id, title), ...].  The site doesn't link the parts of a
    story, so they're the author's texts with the same title and a part
    number ("Ch. 2", "Part 3 of 10"...), and the one with just that
    title, which is taken to be the first.
    '''
    titles = dict(texts)
    if story_id not in titles:
        return [(story_id, None)]
    parsed = parse_part(titles[story_id])
    key = title_key(parsed[0] if parsed else titles[story_id])
    if not key:
        return [(story_id, titles[story_id])]
    parts = {}
    for tid, title in texts:
        p = parse_part(title)
        if p and title_key(p[0]) == key:
            parts[tid] = (p[1], int(tid))
        elif title_key(title) == key:
            parts[tid] = (0, int(tid))
    if not any(num for num, tid in parts.values()):
        ## Only texts with the very same title and no part numbers,
        ## like a text posted again: not parts of one story.
        return [(story_id, titles[story_id])]
    return sorted(((tid, titles[tid]) for tid in parts), key=lambda t: parts[t[0]])


class SexStoriesComAdapter(BaseSiteAdapter):

    def __init__(self, config, url):
        BaseSiteAdapter.__init__(self, config, url)
        self.story.setMetadata('siteabbrev', 'sexst')
        m = re.match(self.getSiteURLPattern(), url)
        self._setURL(self.story_url(m.group('id')))

    def story_url(self, story_id):
        return '%s/story/%s/' % (SITE, story_id)

    def _setURL(self, url):
        super(SexStoriesComAdapter, self)._setURL(url)
        m = re.match(self.getSiteURLPattern(), url)
        if m:
            self.story.setMetadata('storyId', m.group('id'))

    @staticmethod
    def getSiteDomain():
        return 'www.sexstories.com'

    @classmethod
    def getAcceptDomains(cls):
        return ['www.sexstories.com', 'sexstories.com']

    @classmethod
    def getSiteExampleURLs(cls):
        return 'https://www.sexstories.com/story/12345/story_title'

    def getSiteURLPattern(self):
        return r'https?://(?:www\.)?sexstories\.com/story/(?P<id>\d+)(?:/|$)'

    def fetch_story(self, url):
        try:
            data = self.get_request(url)
        except exceptions.HTTPErrorFFF as e:
            if e.status_code == 404:
                raise exceptions.StoryDoesNotExist(url)
            raise
        soup = self.make_soup(data)
        if not soup.select_one('div.story_info h2'):
            raise exceptions.StoryDoesNotExist(url)
        return soup

    def story_title(self, soup):
        h2 = soup.select_one('div.story_info h2')
        return stripHTML(''.join(str(c) for c in h2.contents
                                 if getattr(c, 'name', None) != 'span'))

    def story_date(self, soup):
        posted = stripHTML(soup.select_one('div.story_date').find(string=True))
        posted = re.sub(r'^\s*Posted\s*', '', posted)
        m = re.search(r'(\d+)(?:st|nd|rd|th)? of (\w+) (\d{4})', posted)
        if m:
            return makeDate('%s %s %s' % m.groups(), '%d %B %Y')
        ## Recent texts: "Posted 1 days ago".
        if re.search(r'today', posted, re.I):
            posted = '0 days ago'
        return parse_relative_date_string(posted).replace(tzinfo=None)

    def story_content(self, soup):
        ## Introduction, content (with the votes after it), comments.
        for panel in soup.select('#story_center_panel > div.block_panel'):
            if panel.find('h2') or panel.select_one('.count_comments'):
                continue
            return panel
        raise exceptions.FailedToDownload('No story text in %s' % self.url)

    def author_texts(self, author_id):
        '''
        The author's texts, from their profile, as dicts of id, title,
        genre, views, rating and themes.
        '''
        soup = self.make_soup(self.get_request('%s/profile%s/' % (SITE, author_id)))
        ## The first table is their texts, the second their favorites.
        table = soup.select_one('table')
        texts = []
        for row in table.select('tbody tr') if table else []:
            cells = row.find_all('td')
            a = cells[0].find('a', href=True) if cells else None
            m = a and re.match(r'/story/(\d+)', a['href'])
            if not m or len(cells) < 5:
                continue
            texts.append({'id': m.group(1),
                          'title': stripHTML(a),
                          'genre': stripHTML(cells[1]),
                          'views': re.sub(r'\D', '', stripHTML(cells[2])),
                          'rating': re.sub(r'[^\d.]', '', stripHTML(cells[3])),
                          'themes': [ t.strip() for t in stripHTML(cells[4]).split(',') if t.strip() ]})
        return texts

    def extractChapterUrlsAndMetadata(self):
        if not (self.is_adult or self.getConfig('is_adult')):
            raise exceptions.AdultCheckRequired(self.url)

        soup = self.fetch_story(self.url)
        story_id = self.story.getMetadata('storyId')

        author = soup.select_one('div.story_info h2 span.title_link a')
        author_id = re.search(r'/profile(\d+)', author['href']).group(1)
        self.story.setMetadata('author', stripHTML(author))
        self.story.setMetadata('authorId', author_id)
        self.story.setMetadata('authorUrl', '%s/profile%s/' % (SITE, author_id))

        ## Texts by unknown users are all under profile 0.
        parts = [(story_id, self.story_title(soup))]
        texts = {}
        if self.getConfig('combine_parts') and author_id != '0':
            found = self.author_texts(author_id)
            texts = { t['id']: t for t in found }
            if story_id in texts:
                parts = find_parts(story_id, [ (t['id'], t['title']) for t in found ])

        pages = {story_id: soup}
        def page(tid):
            if tid not in pages:
                pages[tid] = self.fetch_story(self.story_url(tid))
            return pages[tid]

        first = page(parts[0][0])
        self._setURL(self.story_url(parts[0][0]))
        for tid, title in parts:
            self.add_chapter(title, self.story_url(tid))

        ## Part numbers are in the order of the story, story ids in the
        ## order the parts were posted.
        ids = sorted(int(tid) for tid, title in parts)
        self.story.setMetadata('datePublished', self.story_date(page(str(ids[0]))))
        self.story.setMetadata('dateUpdated', self.story_date(page(str(ids[-1]))))

        numbered = [ p for p in (parse_part(title) for tid, title in parts) if p ]
        if len(parts) > 1:
            self.story.setMetadata('title', numbered[0][0])
        else:
            self.story.setMetadata('title', parts[0][1])
        totals = [ p[2] for p in numbered if p[2] ]
        if not numbered:
            self.story.setMetadata('status', 'Completed')
        elif totals:
            self.story.setMetadata('status', 'Completed' if len(parts) >= max(totals) else 'In-Progress')

        if len(parts) > 1:
            ## The genres and themes of all parts, their views added up
            ## and the average of their ratings, from the profile.
            infos = [ texts[tid] for tid, title in parts ]
            for info in infos:
                self.story.addToList('genre', info['genre'])
                self.story.extendList('eroticatags', info['themes'])
            self.story.setMetadata('views', str(sum(int(i['views'] or 0) for i in infos)))
            ratings = [ float(i['rating']) for i in infos if i['rating'] ]
            if ratings:
                self.story.setMetadata('averrating', '%.1f%%' % (sum(ratings) / len(ratings)))
        else:
            ## The genre comes first, then the themes.
            info = [ t.strip() for t in soup.select_one('div.story_info div.top_info').get_text().split(',') ]
            for t in info:
                if t in GENRES:
                    self.story.addToList('genre', t)
                elif t:
                    self.story.addToList('eroticatags', t)

            votes = soup.select_one('#story_center_panel div.block_panel div.story_info')
            if votes:
                text = votes.get_text(' ')
                m = re.search(r'Read\s*([\d,]+)\s*times', text)
                if m:
                    self.story.setMetadata('views', m.group(1).replace(',', ''))
                m = re.search(r'Rated\s*([\d.]+)\s*%', text)
                if m:
                    self.story.setMetadata('averrating', '%s%%' % m.group(1))

        ## Last: making the description changes the page.
        intro = first.select_one('#story_center_panel > div.block_panel')
        if intro and intro.find('h2'):
            intro.find('h2').extract()
            self.setDescription(self.url, intro)

    def getChapterText(self, url):
        soup = self.fetch_story(url)
        content = self.story_content(soup)
        for comment in content.find_all(string=lambda t: isinstance(t, Comment)):
            comment.extract()
        ## Votes, the rating buttons and favorites follow the text.
        for tag in content.select('div.story_info'):
            hr = tag.find_previous_sibling('hr')
            if hr:
                hr.extract()
            tag.extract()
        content.name = 'div'
        content.attrs = {}
        return self.utf8FromSoup(url, content)
