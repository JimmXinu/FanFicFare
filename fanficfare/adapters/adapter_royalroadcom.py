# -*- coding: utf-8 -*-

# Copyright 2011 Fanficdownloader team, 2018 FanFicFare team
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

import contextlib
from datetime import datetime
import logging
import re
import json
from .. import exceptions as exceptions
from ..dateutils import parse_relative_date_string
from ..htmlcleanup import stripHTML

from .base_adapter import BaseSiteAdapter

logger = logging.getLogger(__name__)


def getClass():
    return RoyalRoadAdapter

# Class name has to be unique.  Our convention is camel case the
# sitename with Adapter at the end.  www is skipped.
class RoyalRoadAdapter(BaseSiteAdapter):

    def __init__(self, config, url):
        BaseSiteAdapter.__init__(self, config, url)

        self.username = "NoneGiven" # if left empty, site doesn't return any message at all.
        self.password = ""
        self.is_adult=False

        # get storyId from url--url validation guarantees query is only fiction/1234
        self.story.setMetadata('storyId',re.match(r'/fiction/(\d+)(/.*)?$',self.parsedUrl.path).groups()[0])


        # normalized story URL.
        self._setURL('https://' + self.getSiteDomain() + '/fiction/'+self.story.getMetadata('storyId'))

        # Each adapter needs to have a unique site abbreviation.
        self.story.setMetadata('siteabbrev','rylrdl')

        # The date format will vary from site to site.
        # http://docs.python.org/library/datetime.html#strftime-strptime-behavior
        self.dateformat = '%d/%m/%Y %H:%M:%S %p'

        # RR has globally unique ID for each chapter which can be used for fast lookup
        self.chapterURLIndex = {}

    def make_date(self, parenttag):
        # locale dates differ but the timestamp is easily converted
        timetag = parenttag.find('time')
        if timetag.has_attr('unixtime'):
            ts = timetag['unixtime']
            return datetime.fromtimestamp(float(ts))
        else:
            ## site has gone to crappy resolution "XX
            ## (min/day/month/year/etc) ago" dating
            return parse_relative_date_string(timetag.text)

    @staticmethod # must be @staticmethod, don't remove it.
    def getSiteDomain():
        # The site domain.  Does have www here, if it uses it.
        # changed from royalroadl.com
        return 'www.royalroad.com'

    @classmethod
    def getAcceptDomains(cls):
        return ['royalroad.com','royalroadl.com','www.royalroadl.com']

    @classmethod
    def getConfigSections(cls):
        "Only needs to be overriden if has additional ini sections."
        return ['royalroadl.com',cls.getSiteDomain()]

    @classmethod
    def getSiteExampleURLs(cls):
        return "https://www.royalroad.com/fiction/3056"

    @classmethod
    def get_section_url(cls,url):
        ## minimal URL used for section names in INI and reject list
        ## for comparison
        # logger.debug("pre--url:%s"%url)
        # https://www.royalroad.com/fiction/36051/memories-of-the-fall
        # https://www.royalroad.com/fiction/36051
        url = re.sub(r'^https?://(.*/fiction/\d+).*$',r'https://\1',url)
        # logger.debug("post-url:%s"%url)
        return url

    def getSiteURLPattern(self):
        return "https?"+re.escape("://")+r"(www\.|)royalroadl?\.com/fiction/\d+(/.*)?$"


    # rr won't send you future updates if you aren't 'caught up'
    # on the story.  Login isn't required but logging in will
    # mark stories you've downloaded as 'read' on rr.
    #
    # Patched 2026-11-10 (Kaleaon fork): the previous version assumed
    # the login GET always returns a form containing
    # __RequestVerificationToken and that a successful POST never
    # contains the words "Sign in".  Both assumptions broke in late
    # 2026:
    #  * RoyalRoad now serves an Anubis proof-of-work page (and, on
    #    some networks, a Cloudflare challenge) instead of the login
    #    form to non-browser clients.  The old code crashed with
    #    TypeError: 'NoneType' object is not subscriptable instead of
    #    saying so.  Those pages can only be passed with a real
    #    browser engine -- in the Calibre plugin that is Camoufox:
    #        [www.royalroad.com]
    #        use_browser_cache:false
    #        use_camoufox:true
    #  * With Camoufox, the browser session stays logged in between
    #    stories, so a later performLogin() GET may be redirected to
    #    an already-logged-in page with no login form at all.  The
    #    old code crashed the same way.  (Upstream #1444 reports
    #    exactly this: login works for the first story after starting
    #    Calibre, then fails for the rest.)
    #  * "Sign in" appears in page scripts/footers on pages that are
    #    not the login form, so it is not a reliable failure test.
    # This version is form-driven instead: it copies every hidden
    # field the site actually sent, fills the email/password fields
    # by their real names, treats "still looking at a password field
    # after POST" as failure, and reports a bot-wall page as a
    # bot-wall -- not as bad credentials.
    def _session_is_authenticated(self):
        try:
            data = self.get_request('https://' + self.getSiteDomain() +
                                    '/home', usecache=False)
        except Exception as e:
            logger.debug("session probe failed (%s); logging in" % e)
            return False
        soup = self.make_soup(data)
        return bool(soup.find('a', href=re.compile(r'/account/(logout|signout)'))
                    or soup.find('form',
                                 {'action': re.compile(r'/account/(logout|signout)')})
                    or soup.find('a', href=re.compile(r'/user/profile/'))
                    or "Sign out" in data)

    def performLogin(self):
        if self.password:
            email = self.username
            password = self.password
        else:
            email = self.getConfig("username")
            password = self.getConfig("password")

        if not password:
            return

        # RR serves the login form to authenticated sessions, so the
        # login page cannot tell us whether we are already logged in;
        # probe a page that reveals session state instead.
        if self._session_is_authenticated():
            logger.debug("RR session already authenticated; skipping login")
            return True

        loginUrl = 'https://' + self.getSiteDomain() + '/account/login'
        logger.debug("Will now login to URL (%s) as (%s)" % (loginUrl,
                                                              email))

        ## need to pull empty login page first to get request token
        login_data = self.get_request(loginUrl, usecache=False)
        soup = self.make_soup(login_data)

        def is_bot_wall(data, sp):
            if data and ("Making sure you're not a bot" in data
                         or 'id="anubis_challenge"' in data
                         or "Just a moment..." in data):
                return True
            title = sp.find('title')
            return bool(title and title.string
                        and ("not a bot" in title.string
                             or "Just a moment" in title.string))

        def find_login_form(sp):
            # the form that contains a password field, if any
            for form in sp.find_all('form'):
                if form.find('input', {'type': 'password'}):
                    return form
            return None

        if is_bot_wall(login_data, soup):
            raise exceptions.FailedToLogin(
                self.url,
                "RoyalRoad served a bot-check page (Anubis/Cloudflare) "
                "instead of the login form, so FanFicFare never got to "
                "try your password. Use the Calibre plugin with "
                "use_camoufox:true and use_browser_cache:false under "
                "[www.royalroad.com] in personal.ini, restart Calibre, "
                "and retry -- the first Camoufox download can be slow "
                "while Calibre installs it.")

        form = find_login_form(soup)
        if form is None:
            # No login form: with a shared Camoufox/browser session
            # this normally means we are already logged in and RR
            # redirected us elsewhere.  Only claim that when the page
            # shows logged-in markers; otherwise say what happened.
            if soup.find('a', href=re.compile(r'/account/(logout|signout)')) \
               or soup.find('a', href=re.compile(r'/user/profile/')) \
               or "Sign out" in login_data:
                logger.debug("No login form on login page and page "
                             "looks logged in; skipping login POST.")
                return True
            raise exceptions.FailedToLogin(
                self.url,
                "RoyalRoad did not return a login form at %s, so "
                "FanFicFare could not log in as %s. The site may have "
                "changed its login page or be blocking this client; "
                "if you are not using it already, try "
                "use_camoufox:true (Calibre plugin) under "
                "[www.royalroad.com]." % (loginUrl, email))

        def check_login_result(d):
            if is_bot_wall(d, self.make_soup(d)):
                raise exceptions.FailedToLogin(
                    self.url,
                    "RoyalRoad served a bot-check page (Anubis/Cloudflare) "
                    "when FanFicFare submitted the login for %s, so the "
                    "login did not go through. Use the Calibre plugin "
                    "with use_camoufox:true and use_browser_cache:false "
                    "under [www.royalroad.com] in personal.ini." % email)
            if "already logged in" in d.lower():
                # RR answers a duplicate login with the form plus an
                # 'already logged in' notice; the session is good.
                logger.debug("RR reports already logged in; keeping session")
                return True
            result_soup = self.make_soup(d)
            result_form = find_login_form(result_soup)
            if result_form is not None:
                logger.info("Failed to login to URL %s as %s -- still on "
                            "login form after submit" % (loginUrl, email))
                if result_form.find('input',
                                    {'name': re.compile(r'captcha|turnstile', re.I)}):
                    raise exceptions.FailedToLogin(
                        self.url,
                        "Failed to login as %s -- RoyalRoad returned the "
                        "login form again. The login form requires a "
                        "CAPTCHA (Cloudflare Turnstile/reCAPTCHA) token "
                        "that this fetch path cannot produce. Use "
                        "use_camoufox:true with use_browser_cache:false "
                        "under [www.royalroad.com] in personal.ini." % email)
                raise exceptions.FailedToLogin(
                    self.url,
                    "Failed to login as %s -- RoyalRoad returned the "
                    "login form again. Check that the username in "
                    "personal.ini is your RoyalRoad EMAIL address (not "
                    "your display name) and that the password is correct."
                    % email)
            return True

        # A captcha-protected login form cannot be copied into a plain
        # POST: the widget-resolved token only exists in the live DOM.
        if form.find('input', {'name': re.compile(r'captcha|turnstile', re.I)}):
            fields = {}
            for field in form.find_all('input'):
                name = field.get('name')
                if not name:
                    continue
                ftype = (field.get('type') or 'text').lower()
                if ftype in ('hidden', 'checkbox', 'submit', 'button'):
                    continue
                if ftype == 'password':
                    fields['input[name="%s"]' % name] = password
                elif name.lower() == 'email' or ftype == 'email':
                    fields['input[name="%s"]' % name] = email
            if fields:
                try:
                    d = self.submit_form(loginUrl, fields)
                except NotImplementedError:
                    d = None
                except Exception as e:
                    logger.debug("form submit failed (%s); using POST" % e)
                    d = None
                if d is not None:
                    return check_login_result(d)

        params = {}
        email_field = 'Email'
        password_field = 'password'
        for field in form.find_all('input'):
            name = field.get('name')
            if not name:
                continue
            ftype = (field.get('type') or 'text').lower()
            if ftype == 'password':
                password_field = name
            elif name.lower() == 'email' or ftype == 'email':
                email_field = name
            elif ftype in ('hidden', 'checkbox') or name == '__RequestVerificationToken':
                # copy hidden fields (verification token, ReturnUrl,
                # etc.) and any defaulted checkbox exactly as sent
                params[name] = field.get('value') or ''
        params[email_field] = email
        params[password_field] = password
        # the login form's own action, if it posts somewhere else
        postUrl = loginUrl
        action = form.get('action')
        if action:
            from urllib.parse import urljoin
            postUrl = urljoin(loginUrl, action)

        d = self.post_request(postUrl, params, usecache=False)
        return check_login_result(d)

    ## RR chapter URL only requires the chapter ID number field to be correct, story ID and title values are ignored
    ## URL format after the domain /fiction/ is long form, storyID/storyTitle/chapter/chapterID/chapterTitle
    ##  short form has /fiction/chapter/chapterID    both forms have optional final /
    ## The regex matches both, and is valid if either there are both storyID/storyTitle and chapterTitle fields
    ##    or if there are neither of those two fields
    ## In addition, the chapterID must be found in chapterURLIndex table that is built when the ToC metadata is read.
    def normalize_chapterurl(self,url):
        chap_pattern = r"https?://(?:www\.)?royalroadl?\.com/fiction(/\d+/[^/]+)?/chapter/(\d+)(/[^/]+)?/?$"
        match = re.match(chap_pattern, url)
        if match and ((match.group(1) and match.group(3)) or (not match.group(1) and not match.group(3))):
            chapter_url_index = self.chapterURLIndex.get(match.group(2))
            if chapter_url_index is not None:
                return self.get_chapter(chapter_url_index,'url')
        return url



    def make_soup(self, data):
        soup = super(RoyalRoadAdapter, self).make_soup(data)
    # Parse and store styles in a set
        self.styles_to_ignore = set()
        style_elements = soup.find_all('style')
        for style_element in style_elements:
            class_matches = re.findall(r'\.(\S+)\s*\{[^\}]*display\s*:\s*none\s*;[^\}]*\}', style_element.string, flags=re.IGNORECASE)
            if class_matches:
                self.styles_to_ignore.update(class_matches)
                del class_matches
        self.handle_spoilers(soup)
        return soup

    def handle_spoilers(self,topsoup):
        '''
        Modifies tag given as required to do spoiler changes.
        '''
        if self.getConfig('remove_spoilers'):
            for div in topsoup.find_all('div',class_='spoiler'):
                div.extract()
        elif self.getConfig('legend_spoilers'):
            for div in topsoup.find_all('div',class_='spoiler'):
                div.name='fieldset'
                legend = topsoup.new_tag('legend')
                smalltext = div.find('div',class_='smalltext')
                if smalltext:
                    legend.string = stripHTML(smalltext)
                    smalltext.extract()
                div.insert(0,legend)
                for inner in div.find_all('div',class_='spoiler-inner'):
                    del inner['style']
                #div.button.extract()

    ## Getting the chapter list and the meta data, plus 'is adult' checking.
    def extractChapterUrlsAndMetadata(self):

        url = self.url
        logger.debug("URL: "+url)

        # Log in so site will mark the chapers as read
        self.performLogin()

        data = self.get_request(url)
        # logger.debug(data)
        soup = self.make_soup(data)

        if soup.select_one('a[href^="/home/reverttolegacyui"]'):
            logger.debug("USING NEW RR DESIGN")
            self.extractChapterUrlsAndMetadataRedesign(url,data,soup)
        else:
            logger.debug("USING LEGACY RR DESIGN")
            self.extractChapterUrlsAndMetadataLegacy(url,data,soup)

    def extractChapterUrlsAndMetadataRedesign(self,url,data,soup):
        ## redesign in testing in Sept 2026.

        story_json_tag = soup.select_one('script[type="application/ld+json"]')
        # logger.debug(story_json_tag.string)
        story_json = json.loads(story_json_tag.string)
        # logger.debug(json.dumps(story_json, sort_keys=True,
        #                         indent=2, separators=(',', ':')))

        self.story.setMetadata('title',story_json['name'])

        self.story.setMetadata('author',story_json['author']['name'])
        self.story.setMetadata('authorUrl',story_json['author']['url'])
        self.story.setMetadata('authorId', story_json['author']['url'].rsplit('/', 1)[1])

        # window.chapters = [{"id":654078,"volumeId":null,"title":"CH1 Prologue",
        # "slug":"ch1-prologue","date":"2021-03-28T16:13:23Z",# "order":0,
        # "visible":1,"subscriptionTiers":null,"doesNotRollOver":false,"isUnlocked":true,
        # "url":"/fiction/41656/chaotic-craftsman-worships-the-cube/chapter/654078/ch1-prologue"}, ...
        chapters_js = re.search(r'^ *window.chapters *= *(.*) *; *$',data,flags=re.MULTILINE)
        # logger.debug(chapters_js)
        last_chapter_date = None
        if chapters_js:
            chapters_info = json.loads(chapters_js.group(1))
            # logger.debug(json.dumps(chapters_info, sort_keys=True,
            #                         indent=2, separators=(',', ':')))
            for chap in chapters_info:
                # isUnlocked isn't accurate, but null or empty
                # subscriptionTiers is?
                if not chap['subscriptionTiers']:
                    chapterUrl = 'https://' + self.getSiteDomain() + chap['url']
                    ## replace 'Z' - doesn't work in earlier py3 versions.
                    chapterDate = datetime.fromisoformat(chap['date'].replace('Z','+00:00'))
                    if last_chapter_date is None or chapterDate > last_chapter_date:
                        last_chapter_date = chapterDate
                    date_format = self.getConfig("datechapter_format", self.getConfig("datePublished_format", self.dateformat))
                    if self.add_chapter(chap['title'], chapterUrl, {'date': chapterDate.strftime(date_format)}):
                    ## str to match lookup.
                        self.chapterURLIndex[str(chap['id'])] = self.num_chapters() - 1
        if self.num_chapters() < 1:
            raise exceptions.FailedToDownload("Story has no chapters: %s" % url)

        self.setDescription(url,story_json['description'])

        dateUpdated = datetime.fromisoformat(story_json['dateModified'])
        # RR's JSON-LD dateModified is sometimes stale (== datePublished
        # even when newer chapters exist). Fall back to last chapter date.
        if last_chapter_date is not None:
            if dateUpdated.tzinfo is None and last_chapter_date.tzinfo is not None:
                dateUpdated = dateUpdated.replace(tzinfo=last_chapter_date.tzinfo)
            if last_chapter_date > dateUpdated:
                logger.debug("dateModified(%s) older than last chapter date(%s), using chapter date"%(dateUpdated,last_chapter_date))
                dateUpdated = last_chapter_date
        self.story.setMetadata('dateUpdated', dateUpdated)
        self.story.setMetadata('datePublished', datetime.fromisoformat(story_json['datePublished']))

        for a in soup.select('div#chapterHeroData a[href^="/fictions/search?tagsAdd="]'):
            genre = stripHTML(a)
            if not "Unspecified" in genre:
                self.story.addToList('genre',genre)

        # logger.debug(soup.select('div#chapterHeroData span.bg-accent'))
        for label in [stripHTML(a) for a in soup.select('div#chapterHeroData span.bg-accent')]:
            if 'COMPLETED' == label:
                self.story.setMetadata('status', 'Completed')
            elif 'ONGOING' == label:
                self.story.setMetadata('status', 'In-Progress')
            elif 'HIATUS' == label:
                self.story.setMetadata('status', 'Hiatus')
            elif 'STUB' == label:
                self.story.setMetadata('status', 'Stub')
            elif 'DROPPED' == label:
                self.story.setMetadata('status', 'Dropped')
            elif 'INACTIVE' == label:
                self.story.setMetadata('status', 'Inactive')
            elif 'Fan Fiction' == label:
                self.story.addToList('category', 'FanFiction')
            elif 'Original' == label:
                self.story.addToList('category', 'Original')

        # 'rating' in FFF speak means G, PG, Teen, Restricted, etc.
        # 'stars' is used instead for RR's 1-5 stars rating.
        stars=soup.find(attrs=dict(property="books:rating:value"))['content']
        self.story.setMetadata('stars',stars)
        # logger.debug("stars:(%s)"%self.story.getMetadata('stars'))

        warning = soup.select_one('div#chapterHeroData').find('span',string='Warning |')
        # logger.debug(warning)
        if warning != None:
            for span in warning.parent.find_next('div').find_all('span'):
                self.story.addToList('warnings',stripHTML(span))

        if 'image' in story_json:
            self.setCoverImage(url,story_json['image'])

        # completely brute force by string.
        # "words per page, calculated from 935,524 words."
        m = re.search(r"words per page, calculated from (?P<words>[0-9,]+) words",data)
        if m:
            self.story.setMetadata('numWords',m.group('words'))


    def extractChapterUrlsAndMetadataLegacy(self,url,data,soup):

        # site has taken to presenting a *page* that says 404 while
        # still returning an HTTP 200 code.
        div404 = soup.find('div',{'class':'number'})
        if div404 and stripHTML(div404) == '404':
            raise exceptions.StoryDoesNotExist(self.url)

        ## Title
        title = soup.select_one('.fic-header h1')
        self.story.setMetadata('title',title.text)

        # Find authorid and URL from... author url.
        mt_card_social = soup.find(None,{'class':'mt-card-social'})
        author_link = mt_card_social('a')[-1]
        if author_link:
            authorId = author_link['href'].rsplit('/', 1)[1]
            self.story.setMetadata('authorId', authorId)
            self.story.setMetadata('authorUrl','https://'+self.host+'/user/profile/'+authorId)

        self.story.setMetadata('author',soup.find(attrs=dict(property="books:author"))['content'])


        chapters = soup.find('table',{'id':'chapters'}).find('tbody')
        tds = [tr.find_all('td') for tr in chapters.find_all('tr')]

        if not tds:
            raise exceptions.FailedToDownload(
                "Story has no chapters: %s" % url)

        # window.chapters = [{"id":654078,"volumeId":null,"title":"CH1 Prologue",
        # "slug":"ch1-prologue","date":"2021-03-28T16:13:23Z",# "order":0,
        # "visible":1,"subscriptionTiers":null,"doesNotRollOver":false,"isUnlocked":true,
        # "url":"/fiction/41656/chaotic-craftsman-worships-the-cube/chapter/654078/ch1-prologue"}, ...
        chapters_js = re.search(r'^ *window.chapters *= *(.*) *; *$',data,flags=re.MULTILINE)
        # logger.debug(chapters_js)
        first_chapter_date = None
        last_chapter_date = None
        if chapters_js:
            chapters_info = json.loads(chapters_js.group(1))
            # logger.debug(json.dumps(chapters_info, sort_keys=True,
            #                         indent=2, separators=(',', ':')))
            for chap in chapters_info:
                # isUnlocked isn't accurate, but null or empty
                # subscriptionTiers is?
                if not chap['subscriptionTiers']:
                    chapterUrl = 'https://' + self.getSiteDomain() + chap['url']
                    ## replace 'Z' - doesn't work in earlier py3 versions.
                    chapterDate = datetime.fromisoformat(chap['date'].replace('Z','+00:00'))
                    if first_chapter_date is None or chapterDate < first_chapter_date:
                        first_chapter_date = chapterDate
                    if last_chapter_date is None or chapterDate > last_chapter_date:
                        last_chapter_date = chapterDate
                    date_format = self.getConfig("datechapter_format", self.getConfig("datePublished_format", self.dateformat))
                    if self.add_chapter(chap['title'], chapterUrl, {'date': chapterDate.strftime(date_format)}):
                    ## str to match lookup.
                        self.chapterURLIndex[str(chap['id'])] = self.num_chapters() - 1

        description = soup.select_one('div.description div')
        self.setDescription(url,description)

        ## using first / last chapter entries broken after chapter
        ## pagination and/or could be wrong, use earliest/latest
        self.story.setMetadata('dateUpdated', last_chapter_date)
        self.story.setMetadata('datePublished', first_chapter_date)

        for a in soup.find_all('a',{'class':'fiction-tag'}): # not all stories have genre
            genre = stripHTML(a)
            if not "Unspecified" in genre:
                self.story.addToList('genre',genre)

        for label in [stripHTML(a) for a in soup.find_all('span', {'class':'label'})]:
            if 'COMPLETED' == label:
                self.story.setMetadata('status', 'Completed')
            elif 'ONGOING' == label:
                self.story.setMetadata('status', 'In-Progress')
            elif 'HIATUS' == label:
                self.story.setMetadata('status', 'Hiatus')
            elif 'STUB' == label:
                self.story.setMetadata('status', 'Stub')
            elif 'DROPPED' == label:
                self.story.setMetadata('status', 'Dropped')
            elif 'INACTIVE' == label:
                self.story.setMetadata('status', 'Inactive')
            elif 'Fan Fiction' == label:
                self.story.addToList('category', 'FanFiction')
            elif 'Original' == label:
                self.story.addToList('category', 'Original')

        # 'rating' in FFF speak means G, PG, Teen, Restricted, etc.
        # 'stars' is used instead for RR's 1-5 stars rating.
        stars=soup.find(attrs=dict(property="books:rating:value"))['content']
        self.story.setMetadata('stars',stars)
        # logger.debug("stars:(%s)"%self.story.getMetadata('stars'))

        warning = soup.find('strong',string='Warning')
        if warning != None:
            for li in warning.find_next('ul').find_all('li'):
                self.story.addToList('warnings',stripHTML(li))

        # get cover
        img = soup.find(None,{'class':'row fic-header'}).find('img')
        if img:
            cover_url = img['src']
            # usually URL is for thumbnail. Try expected URL for larger image, if fails fall back to the original URL
            cover_set = self.setCoverImage(url,cover_url.replace('/covers-full/', '/covers-large/'))[0]
            if not cover_set or cover_set.startswith("failedtoload"):
                self.setCoverImage(url,cover_url)

        itag = soup.find('i',title='Story Length')
        if itag and itag.has_attr('data-content'):
            # "calculated from 139,112 words"
            m = re.search(r"calculated from (?P<words>[0-9,]+) words",itag['data-content'])
            if m:
                self.story.setMetadata('numWords',m.group('words'))

    # grab the text for an individual chapter.
    def getChapterText(self, url):

        logger.debug('Getting chapter text from: %s' % url)

        soup = self.make_soup(self.get_request(url))

        div = soup.select_one('div.chapter-inner.chapter-content')

        # TODO: these stories often have tables in, but these wont render correctly
        # defaults.ini output CSS now outlines/pads the tables, at least.

        if None == div:
            raise exceptions.FailedToDownload("Error downloading Chapter: %s!  Missing required element!" % url)

        if self.getConfig("include_author_notes",True):
            # collect both first, changing div for frontnote first
            # causes confusion in the tree.
            frontnote = div.find_previous('div', {'class':'author-note-portlet'})
            endnote = div.find_next('div', {'class':'author-note-portlet'})
            if frontnote:
                # move frontnote into chapter text div.
                div.insert(0,frontnote.extract())
            if endnote:
                # move endnote into chapter text div.
                div.append(endnote.extract())
        def has_display_none_style(tag):
            tag_class = tag.get('class', '')
            return any(style in tag_class for style in self.styles_to_ignore)

        for element in div.find_all(has_display_none_style):
            element.extract()
        return self.utf8FromSoup(url,div)
