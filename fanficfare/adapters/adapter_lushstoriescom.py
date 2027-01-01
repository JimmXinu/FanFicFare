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

import json
import logging
import re

from .base_adapter import BaseSiteAdapter, makeDate
from .. import exceptions as exceptions
from ..htmlcleanup import stripHTML

logger = logging.getLogger(__name__)


def getClass():
    return LushStoriesComAdapter


## The site's pages are made from its JSON API, which gives a story,
## with the stories of its series, by the story's slug.
API = 'https://api.lushstories.com/stories/%s'


def body_html(story):
    '''The story's text, with its author's note first, as the site
    shows it.'''
    body = story.get('body') or ''
    ## Older stories may be plain text shown with white-space:
    ## pre-line.
    if '\n' in body and '<p' not in body and '<br' not in body:
        body = body.replace('\n', '<br />\n')
    note = story.get('authorsNote')
    if isinstance(note, dict) and note.get('body'):
        body = ('<div class="authorsnote"><p><b>Author\'s Notes</b></p><p>%s</p></div><hr />'
                % note['body'].replace('\n', '<br />')) + body
    return body


def word_count(story):
    '''The story's exact word count, from its page's description
    ("Read this 1,852-word hardcore story"), or counted.'''
    meta = story.get('meta') or {}
    m = re.search(r'([\d,]+)-word', meta.get('description') or '')
    if m:
        return int(m.group(1).replace(',', ''))
    return len(stripHTML(story.get('body') or '').split())


class LushStoriesComAdapter(BaseSiteAdapter):

    def __init__(self, config, url):
        BaseSiteAdapter.__init__(self, config, url)
        self.story.setMetadata('siteabbrev', 'lush')

        m = re.match(self.getSiteURLPattern(), url)
        ## The site finds a story by its slug alone, whatever the genre
        ## in the URL.
        self.story.setMetadata('storyId', m.group('slug'))
        self._setURL(self.story_url(m.group('genre'), m.group('slug')))

    @staticmethod
    def getSiteDomain():
        return 'www.lushstories.com'

    @classmethod
    def getAcceptDomains(cls):
        return ['www.lushstories.com', 'lushstories.com']

    @classmethod
    def getSiteExampleURLs(cls):
        return 'https://www.lushstories.com/stories/hardcore/a-story-title'

    def getSiteURLPattern(self):
        return (r'https?://(?:www\.)?lushstories\.com/stories/'
                r'(?P<genre>[\w-]+)/(?P<slug>[\w-]+)/?(?:[?#].*)?$')

    def story_url(self, genre, slug):
        return 'https://%s/stories/%s/%s' % (self.getSiteDomain(), genre, slug)

    def get_story(self, url):
        slug = re.match(self.getSiteURLPattern(), url).group('slug')
        try:
            data = json.loads(self.get_request(API % slug))
        except exceptions.HTTPErrorFFF as e:
            if e.status_code == 404:
                raise exceptions.StoryDoesNotExist(url)
            raise
        story = data.get('story') if isinstance(data, dict) else None
        if not isinstance(story, dict):
            raise exceptions.FailedToDownload("No story found at %s" % url)
        if story.get('showContinueReading'):
            logger.warning('%s is only shown in part to visitors', url)
        return story

    def extractChapterUrlsAndMetadata(self):
        logger.debug('URL: %s', self.url)
        if not (self.is_adult or self.getConfig('is_adult')):
            raise exceptions.AdultCheckRequired(self.url)
        story = self.get_story(self.url)

        series = story.get('series')
        if isinstance(series, dict) and series.get('stories'):
            ## A story in a series is downloaded as the whole series,
            ## one chapter per story, under its first story's URL.
            parts = [ (p['title'], self.story_url(p['genre']['slug'], p['slug']))
                      for p in series['stories'] ]
            self.story.setMetadata('title', series['title'])
            first = series['stories'][0]
            self.story.setMetadata('storyId', first['slug'])
            self._setURL(parts[0][1])
        else:
            parts = [ (story['title'], self.story_url(story['genre']['slug'], story['slug'])) ]
            self.story.setMetadata('title', story['title'])
            self._setURL(parts[0][1])
            self.story.setMetadata('status', 'Completed')

        ## Read every story of the series for its details; with
        ## use_basic_cache its page is not fetched again for its text.
        stories = []
        for title, url in parts:
            if url.rsplit('/', 1)[1] == story['slug']:
                stories.append(story)
            else:
                stories.append(self.get_story(url))

        words = 0
        published = []
        for s in stories:
            for author in [s.get('author')] + (s.get('contributingAuthors') or []):
                if isinstance(author, dict) and author.get('username'):
                    name = author['username']
                    if name not in self.story.getList('author'):
                        self.story.addToList('author', name)
                        self.story.addToList('authorId', name)
                        self.story.addToList('authorUrl', 'https://%s/profile/%s'
                                             % (self.getSiteDomain(), name))
            genre = s.get('genre') or {}
            if genre.get('name'):
                self.story.addToList('category', genre['name'])
            for tag in s.get('tags') or []:
                name = tag.get('text') or tag.get('name') if isinstance(tag, dict) else tag
                if name:
                    self.story.addToList('eroticatags', name)
            if s.get('published'):
                published.append(makeDate(s['published'][:19], '%Y-%m-%dT%H:%M:%S'))
            words += word_count(s)

        if published:
            self.story.setMetadata('datePublished', min(published))
            self.story.setMetadata('dateUpdated', max(published))
        self.story.setMetadata('numWords', words)
        if stories[0].get('oneLiner'):
            self.setDescription(self.url, stories[0]['oneLiner'])

        for title, url in parts:
            self.add_chapter(title, url)

    def getChapterText(self, url):
        logger.debug('Getting chapter text from: %s', url)
        story = self.get_story(url)
        soup = self.make_soup('<div class="lushstory">%s</div>' % body_html(story))
        return self.utf8FromSoup(url, soup.find('div', class_='lushstory'))
