from bs4 import BeautifulSoup
import pytest

from fanficfare.adapters.adapter_archiveofourownorg import ArchiveOfOurOwnOrgAdapter
from fanficfare.configurable import Configuration


@pytest.mark.parametrize('note', ['', '<blockquote><p>A chapter note.</p></blockquote>'])
def test_full_work_chapter_end_notes(monkeypatch, note):
    config = Configuration(['archiveofourown.org'], 'EPUB', lightweight=True)
    config.read_string('[archiveofourown.org]\nuse_view_full_work:true')
    url = 'https://archiveofourown.org/works/123'
    adapter = ArchiveOfOurOwnOrgAdapter(config, url)
    chapter_url = url + '/chapters/789'
    adapter.add_chapter('First chapter', url + '/chapters/456')
    adapter.add_chapter('Second chapter', chapter_url)
    whole_work = (
        '<div id="chapter-1"></div>'
        '<div id="chapter-2">'
        '<div class="userstuff module"><p>Chapter text.</p></div>'
        '<div class="end notes module"><h3>Notes:</h3>' + note + '</div>'
        '</div>'
    )

    def get_request(request_url):
        assert request_url == url + '?view_full_work=true'
        return whole_work

    monkeypatch.setattr(adapter, 'get_request', get_request)
    chapter = BeautifulSoup(adapter.getChapterTextNum(chapter_url, 1), 'html.parser')
    assert chapter.select_one('.userstuff.module').get_text(strip=True) == 'Chapter text.'
    footnotes = chapter.select_one('.fff_foot_notes')
    if note:
        assert footnotes.select_one('b').get_text() == 'Notes for the Chapter:'
        assert footnotes.select_one('blockquote').get_text() == 'A chapter note.'
    else:
        assert footnotes is None
