# -*- coding: utf-8 -*-

# Copyright 2015 Fanficdownloader team, 2020 FanFicFare team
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

import collections
import email
import imaplib
import re
import requests

from urllib.request import urlopen
from urllib.parse import urljoin
from .ensure import ensure_str

import logging
logger = logging.getLogger(__name__)

from bs4 import BeautifulSoup, Tag

from . import adapters
from .configurable import Configuration
from .exceptions import UnknownSite, FetchEmailFailed

class GetURLs:

    def __init__(self,config=None,get_config=None):
        ## getter includes personal.ini, snippet, etc.
        self.get_config_passed = get_config

        ## Pass in configuration or create a dummy
        ## for passing in cache/cookiejar
        self.configuration = config or self.get_configuration("test1.com")

        ## Cache RR site adapter
        self.saved_royalroad_adapter = None

    def get_configuration(self,url):
        if self.get_config_passed is not None:
            new_config = self.get_config_passed(url)
            ## copy cache/cookiejar
            new_config.set_basic_cache(self.configuration.get_basic_cache())
            new_config.set_cookiejar(self.configuration.get_cookiejar())
            return new_config
        else:
            return Configuration([url],"EPUB",lightweight=True)

    ## calls adapter.get_urls_from_page which in turn calls
    ## geturls.get_urls_from_html.  Does not
    def get_urls_from_page(self,url,normalize=False):
        try:
            adapter = adapters.getAdapter(self.configuration,url,anyurl=True)
            return adapter.get_urls_from_page(url,normalize,geturls=self)
        except UnknownSite:
            # no adapter with anyurl=True, must be a random site.

            # fake adapter just for get_request()
            # Also allows user to set website_encodings for [test1.com]
            # and affect this.
            logger.debug("Using [test1.com] settings for unknown site URL(%s)"%url)
            adapter = adapters.getAdapter(self.configuration,"test1.com",anyurl=True)
            data = adapter.get_request(url)

            return {'urllist':self.get_urls_from_html(data,url,normalize)}
        return {}

    def get_urls_from_html(self,data,url=None,normalize=False,foremail=False):
        # logger.debug("get_urls_from_html")
        urls = collections.OrderedDict()

        if isinstance(data,(BeautifulSoup,Tag)):
            # logger.debug("Using pre-made soup")
            soup = data
        else:
            ## soup and re-soup because BS4/html5lib is more forgiving of
            ## incorrectly nested tags that way.
            # logger.debug("dbl souping")
            soup = BeautifulSoup(str(BeautifulSoup(data,"html5lib")),"html5lib")

        for a in soup.find_all('a'):
            if a.has_attr('href'):
                # logger.debug("a['href']:%s"%a['href'])
                href = self.form_url(url,a['href'])
                # logger.debug("1 urlhref:%s"%href)
                href = self.cleanup_url(href,foremail)
                # logger.debug("1.5 urlhref:%s"%href)
                try:
                    # logger.debug("2 urlhref:%s"%href)
                    adapter = adapters.getAdapter(self.configuration,href)
                    # logger.debug("found adapter")
                    if adapter.story.getMetadata('storyUrl') not in urls:
                        urls[adapter.story.getMetadata('storyUrl')] = [href]
                    else:
                        urls[adapter.story.getMetadata('storyUrl')].append(href)
                    # logger.debug("adapter storyUrl:%s"%adapter.story.getMetadata('storyUrl'))
                except Exception as e:
                    # logger.debug(e)
                    pass

        # Simply return the longest URL with the assumption that it contains the
        # most user readable metadata, if not normalized
        return list(urls.keys()) if normalize else [max(value, key=len) for key, value in urls.items()]

    def get_urls_from_text(self,data,normalize=False,foremail=False):
        urls = collections.OrderedDict()
        try:
            # py3 can have issues with extended chars in txt emails
            data = ensure_str(data,errors='replace')
        except UnicodeDecodeError:
            data = data.decode('utf8') ## for when called outside calibre.

        for href in re.findall(r'\(?http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+\)?', data):
            ## detect and remove ()s around URL ala markdown.
            if href[0] == '(' and href[-1] == ')':
                href = href[1:-1]
            href = self.cleanup_url(href,foremail)
            try:
                adapter = adapters.getAdapter(self.configuration,href)
                if adapter.story.getMetadata('storyUrl') not in urls:
                    urls[adapter.story.getMetadata('storyUrl')] = [href]
                else:
                    urls[adapter.story.getMetadata('storyUrl')].append(href)
            except:
                pass

        # Simply return the longest URL with the assumption that it contains the
        # most user readable metadata, if not normalized
        return list(urls.keys()) if normalize else [max(value, key=len) for key, value in urls.items()]


    def form_url(self,parenturl,url):
         url = url.strip() # ran across an image with a space in the
                           # src. Browser handled it, so we'd better, too.
         retval = urljoin(parenturl,url)
         return retval

    def cleanup_url(self,href,foremail=False):
        ## used to perform some common URL clean up.

        # this (should) catch normal story links, some javascript 'are you
        # old enough' links, and 'Report This' links.
        # logger.debug("pre cleanup_url(%s,%s)"%(href,foremail))
        if 'story.php' in href: ## various eFiction and similar.
            m = re.search(r"(?P<sid>(view)?story\.php\?(sid|psid|no|story|stid)=\d+)",href)
            if m != None:
                href = self.form_url(href,m.group('sid'))
        if foremail and 'forum' in href:
            ## xenforo emails, toss unread and page/post urls.  Emails are
            ## only sent for thread updates, I believe.  Should catch
            ## althist and QQ now as well as SB & SV.  XF2 emails now use
            ## /posts/ or /post- instead of #post-
            if '/threads/' in href:
                href = re.sub(r"/(unread|page-\d+)?(#post-\d+)?(\?new=1)?",r"/",href)
            if re.match(r'.*/post(-|s/)\d+/?$',href):
                href = ""
        # they've changed the domain at least once and the url a couple
        # times now...
        if foremail and ('click' in href or 'fiction/chapter' in href) and 'royalroad' in href:
            logger.debug("Doing royalroad click through link workaround(%s)"%href)
            unwrapped = False
            if 'click' in href:
                try:
                    resp = requests.head(href, allow_redirects=False, timeout=15)
                    location = resp.headers.get('location') or resp.headers.get('Location')
                    if resp.status_code not in (301, 302, 303, 307, 308) or not location:
                        resp = requests.get(href, allow_redirects=False, timeout=15)
                        location = resp.headers.get('location') or resp.headers.get('Location')
                    if resp.status_code in (301, 302, 303, 307, 308) and location:
                        redirecthref = urljoin(href, location)
                        logger.debug("Royalroad email-click (no-redirect): %s -> %s"%(href, redirecthref))
                        href = redirecthref.replace('&index=1','')
                        unwrapped = True
                except requests.RequestException as e:
                    logger.warning("Failed no-redirect unwrap for royalroad email URL %s, got error %s"%(href, e))
            if (not unwrapped or 'fiction/chapter' in href) and 'royalroad' in href:
                try:
                    if not self.saved_royalroad_adapter:
                        adapter = adapters.getAdapter(self.configuration,"royalroad.com",anyurl=True)
                        fake_story_url = adapter.getSiteExampleURLs().split()[0]
                        rr_configuration = self.get_configuration(fake_story_url)
                        adapter = self.saved_royalroad_adapter = adapters.getAdapter(rr_configuration,fake_story_url)
                        ## Login added per #1429
                        adapter.performLogin()
                    else:
                        ## BE WARNED - reusing the same adapter saves
                        ## doing login and loading inis again, but it is
                        ## kinda sketchy using the same adapter with
                        ## *different* URLs.  But we're only using
                        ## get_request_redirected().  Think very carefully
                        ## before doing it again.
                        adapter = self.saved_royalroad_adapter
                    redirecthref = adapter.get_request_redirected(href)[1]
                    logger.debug("Royalroad email-click: %s"%href)
                    logger.debug("Royalroad redirect to: %s"%redirecthref)
                    href = redirecthref.replace('&index=1','')
                except Exception as e:
                    raise
                    logger.warning("Skipping royalroad email URL %s, got HTTP error %s"%(href,e))
        if '/../' in href:
            ## For mcstories.com, see #1160 All my attempts to use
            ## urljoin() got uncomfortably complex in the face of
            ## javascript links and parameter URLs.  And normpath() will
            ## give \ on windows.
            href = re.sub(r'([^/]+/../)',r'',href)
        return href

    def get_urls_from_imap(self,srv,user,passwd,folder,markread=True,normalize_urls=False):

        # logger.debug("get_urls_from_imap:(%s/%s)"%(srv,folder))
        mail = imaplib.IMAP4_SSL(srv)
        try:
            status = mail.login(user, passwd)
            if status[0] != 'OK':
                raise FetchEmailFailed("Failed to login to mail server")
            # Out: list of "folders" aka labels in gmail.
            status = mail.list()
            # logger.debug(status)

            folders = []
            try:
                for f in status[1]:
                    m = re.match(r'^\(.*\) "?."? "?(?P<folder>.+?)"?$',ensure_str(f))
                    if m:
                        folders.append(m.group("folder").replace("\\",""))
                        # logger.debug(folders[-1])
                    else:
                        logger.warning("Failed to parse IMAP folder line(%s)"%ensure_str(f))
            except:
                folders = []
                logger.warning("Failed to parse IMAP folder list, continuing without list.")

            if status[0] != 'OK':
                raise FetchEmailFailed("Failed to list folders on mail server")

            # Needs to be quoted incase there are spaces, etc.  imaplib
            # doesn't correctly quote folders with spaces.  However, it does
            # check and won't quote strings that already start and end with ",
            # so this is safe.  There may be other chars than " that need escaping.
            status = mail.select('"%s"'%folder.replace('"','\\"'))
            if status[0] != 'OK':
                # logger.debug(status)
                if folders:
                    raise FetchEmailFailed("Failed to select folder(%s) on mail server (folder list:%s)"%(folder,folders))
                else:
                    raise FetchEmailFailed("Failed to select folder(%s) on mail server"%folder)

            result, data = mail.uid('search', None, "UNSEEN")

            #logger.debug("result:%s"%result)
            #logger.debug("data:%s"%data)
            urls=set()

            #latest_email_uid = data[0].split()[-1]
            for email_uid in data[0].split():

                result, data = mail.uid('fetch', email_uid, '(BODY.PEEK[])') #RFC822

                # logger.debug("result:%s"%result)
                # logger.debug("data:%s"%data)

                raw_email = data[0][1]

            #raw_email = data[0][1] # here's the body, which is raw text of the whole email
            # including headers and alternate payloads

                try:
                    email_message = email.message_from_string(ensure_str(raw_email))
                except Exception as e:
                    logger.error("Failed decode email message: %s"%e,exc_info=True)
                    continue

                # logger.debug("To:%s"%email_message['To'])
                # logger.debug("From:%s"%email_message['From'])
                # logger.debug("Subject:%s"%email_message['Subject'])
                # logger.debug("payload:%r"%email_message.get_payload(decode=True))

                urllist=[]
                for part in email_message.walk():
                    try:
                        # logger.debug("part mime:%s"%part.get_content_type())
                        if part.get_content_type() == 'text/plain':
                            urllist.extend(self.get_urls_from_text(part.get_payload(decode=True),foremail=True, normalize=normalize_urls))
                        if part.get_content_type() == 'text/html':
                            urllist.extend(self.get_urls_from_html(part.get_payload(decode=True),foremail=True, normalize=normalize_urls))
                    except Exception as e:
                        logger.error("Failed to read email content: %s"%e,exc_info=True)

                if urllist and markread:
                    #obj.store(data[0].replace(' ',','),'+FLAGS','\Seen')
                    r,d = mail.uid('store',email_uid,'+FLAGS','(\\SEEN)')
                    #logger.debug("seen result:%s->%s"%(email_uid,r))

                [ urls.add(x) for x in urllist ]

            return urls
        finally:
            mail.shutdown()

    # used by drag-n-drop of email from thunderbird onto Calibre.
    def get_urls_from_mime(self,mime_data):
        urllist=[]
        if mime_data.hasFormat('text/uri-list'):
            # logger.debug("text/uri-list")
            # logger.debug(mime_data.urls())
            for qurl in mime_data.urls():
                f = qurl.toString()
                if f.endswith('%0D'):
                    ## Firefox bookmarks, when dragged over, have an
                    ## encoded trailing CR for... reasons?
                    f = f[:-3]
                # logger.debug("filename:%s"%f)
                if f.endswith(".eml"):
                    # logger.debug("calling urlopen(%s)"%f)
                    # continue using urlopen,
                    # should only ever be file://
                    fhandle = urlopen(f)
                    if hasattr(email,'message_from_binary_file'):
                        # py3
                        msg = email.message_from_binary_file(fhandle)
                        # logger.debug("email.message_from_binary_file")
                    else:
                        # py2
                        msg = email.message_from_file(fhandle)
                        # logger.debug("email.message_from_file")
                    if msg.is_multipart():
                        for part in msg.walk():
                            # logger.debug("part type:%s"%part.get_content_type())
                            if part.get_content_type() == "text/html":
                                # logger.debug("URL list:%s"%self.get_urls_from_html(part.get_payload(decode=True)))
                                urllist.extend(self.get_urls_from_html(part.get_payload(decode=True),foremail=True))
                            if part.get_content_type() == "text/plain":
                                # logger.debug("part content:text/plain")
                                # logger.debug("part content:%s"%part.get_payload(decode=True))
                                urllist.extend(self.get_urls_from_text(part.get_payload(decode=True),foremail=True))
                    else:
                        # logger.debug(msg.get_payload(decode=True))
                        urllist.extend(self.get_urls_from_text(msg.get_payload(decode=True),foremail=True))
                    if 'Content-Base' in msg:
                        ## try msg header Content-Base.  Only known case
                        ## is Thunderbird RSS because one person uses it
                        ## and isn't shy about asking for stuff.
                        urllist.extend(self.get_urls_from_text(msg['Content-Base'],foremail=True))

                else:
                    urllist.extend(self.get_urls_from_text(f))
        elif mime_data.hasFormat('text/html'):
            # logger.debug("text/html")
            urllist.extend(self.get_urls_from_html(mime_data.html()))
        elif mime_data.hasFormat('text/plain'):
            # logger.debug("text/plain")
            urllist.extend(self.get_urls_from_text(mime_data.text()))
        return urllist

