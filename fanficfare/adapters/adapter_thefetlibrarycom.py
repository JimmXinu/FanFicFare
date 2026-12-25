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
import json
import re

from .. import exceptions as exceptions
from .base_adapter import BaseSiteAdapter, makeDate

SITE = 'https://thefetlibrary.com'

def getClass():
    return TheFetLibraryComAdapter

HYDRATION_RE = re.compile(r'window\.__staticRouterHydrationData\s*=\s*JSON\.parse\(("(?:[^"\\]|\\.)*")\)')

def page_data(html):
    """
    The data the page's app starts from: the site renders it into
    every page as a JSON string.
    """
    m = HYDRATION_RE.search(html)
    if not m:
        return None
    return json.loads(json.loads(m.group(1)))

def find_key(data, key):
    """The first value with this key in the page's route data."""
    for value in ((data or {}).get('loaderData') or {}).values():
        if isinstance(value, dict) and value.get(key):
            return value[key]
    return None

def parse_date(value):
    ## 2026-07-27T16:23:00.27Z, with varying fractions of a second
    return makeDate(value[:19], '%Y-%m-%dT%H:%M:%S')

class TheFetLibraryComAdapter(BaseSiteAdapter):
    """
    The Fet Library: free stories.  Every story and chapter page has
    the story's data as JSON for its app, the chapter's text included.
    """

    def __init__(self, config, url):
        BaseSiteAdapter.__init__(self, config, url)
        self.story.setMetadata('siteabbrev', 'tfl')
        m = re.match(self.getSiteURLPattern(), url)
        if not m:
            raise exceptions.InvalidStoryURL(url,
                                             self.getSiteDomain(),
                                             self.getSiteExampleURLs())
        self.story.setMetadata('storyId', m.group('id'))
        slug = m.group('slug')
        self._setURL('%s/story/%s%s' % (SITE, m.group('id'), '/'+slug if slug else ''))

    @staticmethod
    def getSiteDomain():
        return 'thefetlibrary.com'

    @classmethod
    def getAcceptDomains(cls):
        return ['thefetlibrary.com', 'www.thefetlibrary.com']

    @classmethod
    def getSiteExampleURLs(cls):
        return ("https://thefetlibrary.com/story/aBcD1234/a-story-title "
                "https://thefetlibrary.com/story/aBcD1234/a-story-title/chapter/2")

    def getSiteURLPattern(self):
        return (r"https?://(?:www\.)?thefetlibrary\.com/story/(?P<id>[A-Za-z0-9]+)"
                r"(?:/(?!chapter/)(?P<slug>[\w-]+))?(?:/chapter/\d+)?/?(?:[?#].*)?$")

    def _getStory(self, url):
        try:
            html = self.get_request(url)
        except exceptions.HTTPErrorFFF as e:
            if e.status_code == 404:
                raise exceptions.StoryDoesNotExist(self.url)
            raise
        story = find_key(page_data(html), 'story')
        if not story:
            raise exceptions.StoryDoesNotExist(self.url)
        return story

    def extractChapterUrlsAndMetadata(self):
        if not (self.is_adult or self.getConfig("is_adult")):
            raise exceptions.AdultCheckRequired(self.url)

        story = self._getStory(self.url)
        storyurl = '%s/story/%s/%s' % (SITE, story['shortId'], story['slug'])
        self._setURL(storyurl)

        self.story.setMetadata('title', story['title'])
        self.story.setMetadata('author', story['authorName'])
        self.story.setMetadata('authorId', story['authorShortId'])
        self.story.setMetadata('authorUrl', '%s/member/%s/%s' % (SITE, story['authorShortId'],
                                                                story.get('authorSlug') or ''))
        if story.get('synopsis'):
            self.setDescription(storyurl, story['synopsis'])
        if story.get('language'):
            self.story.setMetadata('language', story['language'])
        if story.get('type'):
            self.story.setMetadata('storytype', story['type'])
        for tag in story.get('storyCodes') or []:
            self.story.addToList('eroticatags', tag)
        ## "Female Submissive", "Multiple Female Dominants"
        for character in story.get('characterTags') or []:
            self.story.addToList('roles', ' '.join(
                    filter(None, ['Multiple' if character.get('multiple') else None,
                                  character.get('genderIdentity'),
                                  character.get('type') + ('s' if character.get('multiple') else '')
                                  if character.get('type') else None])))
        if story.get('rating') is not None:
            self.story.setMetadata('stars', '%s' % story['rating'])
        self.story.setMetadata('datePublished', parse_date(story['added']))
        self.story.setMetadata('dateUpdated', parse_date(story['updated']))

        ## Chapter URLs count the parts: a story whose parts are
        ## numbered 2 to 10 has chapter/1 to chapter/9.
        words = 0
        parts = [ part for part in sorted(story.get('parts') or [], key=lambda p: p['number'])
                  if part.get('state', 'Published') == 'Published' ]
        for position, part in enumerate(parts, 1):
            self.add_chapter(part.get('title') or 'Chapter %s' % position,
                             '%s/chapter/%s' % (storyurl, position))
            words += part.get('wordCount') or 0
        if words:
            self.story.setMetadata('numWords', words)

        if story.get('seriesId') and story.get('seriesName') and self.getConfig('collect_series'):
            self._setSeries(story)

    def _setSeries(self, story):
        seriesurl = '%s/series/%s' % (SITE, story['seriesId'])
        index = 0
        try:
            series = find_key(page_data(self.get_request(seriesurl)), 'series')
            if series:
                seriesurl = '%s/series/%s' % (SITE, series.get('canonicalKey') or story['seriesId'])
                ids = [ s.get('shortId') for s in series.get('stories') or [] ]
                if series.get('isOrdered') and story['shortId'] in ids:
                    index = ids.index(story['shortId']) + 1
        except exceptions.HTTPErrorFFF as e:
            logger.debug("Series page %s: %s" % (seriesurl, e))
        self.setSeries(story['seriesName'], index)
        self.story.setMetadata('seriesUrl', seriesurl)

    def getChapterText(self, url):
        logger.debug('Getting chapter text from: %s' % url)
        story = self._getStory(url)
        number = int(url.rsplit('/', 1)[-1])
        if story.get('currentPart') != number or story.get('content') is None:
            raise exceptions.FailedToDownload("Error downloading Chapter: %s!  Missing chapter text!" % url)
        soup = self.make_soup('<div>%s</div>' % story['content'])
        return self.utf8FromSoup(url, soup.div)
