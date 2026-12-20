import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from fanficfare.adapters.adapter_wattpadcom import WattpadComAdapter
from fanficfare.configurable import Configuration
from fanficfare.writers.writer_epub import EpubWriter


@pytest.mark.parametrize('epub_version', ['2.0', '3.0'])
def test_wattpad_titles_are_text_in_epub(epub_version):
    url = 'https://www.wattpad.com/story/12345'
    chapter_url = 'https://www.wattpad.com/67890'
    date = '2020-01-01T00:00:00Z'
    story = {
        'title': 'I <3 Books &amp; Tea', 'user': {'name': 'Reader'},
        'url': url, 'tags': [], 'mature': False, 'completed': True,
        'readCount': 0, 'description': '', 'cover': '', 'categories': [],
        'language': {'name': 'English'}, 'createDate': date, 'modifyDate': date,
        'lastPublishedPart': {'createDate': date},
        'parts': [{'title': 'Chapter: I <3 "茶"', 'url': chapter_url,
                   'createDate': date, 'modifyDate': date, 'photoUrl': ''}],
    }
    config = Configuration(['www.wattpad.com'], 'epub', lightweight=True)
    config.read(str(Path(__file__).parents[2] / 'fanficfare' / 'defaults.ini'))
    config.set('overrides', 'epub_version', epub_version)
    config.set('overrides', 'include_images', 'false')
    adapter = WattpadComAdapter(config, url)
    responses = {adapter.API_STORYINFO % '12345': json.dumps(story),
                 adapter.API_STORYTEXT % '67890': '<p>A cup of tea.</p>'}
    out = io.BytesIO()
    with patch.object(WattpadComAdapter, 'CATEGORY_DEFs', []), \
         patch.object(adapter, 'get_request', side_effect=responses.__getitem__):
        EpubWriter(config, adapter).writeStory(outstream=out)

    ns = {'h': 'http://www.w3.org/1999/xhtml'}
    with ZipFile(out) as epub:
        title_page = ET.fromstring(epub.read('OEBPS/title_page.xhtml'))
        assert title_page.findtext('h:head/h:title', namespaces=ns) == 'I <3 Books & Tea by Reader'
        chapter = ET.fromstring(epub.read('OEBPS/file0001.xhtml'))
        assert chapter.findtext('h:head/h:title', namespaces=ns) == 'Chapter: I <3 "茶"'
        assert chapter.findtext('h:body/h:h3', namespaces=ns) == 'Chapter: I <3 "茶"'
        info = chapter.find('h:head/h:meta[@name="fff_chapter_data"]', ns)
        assert json.loads(info.get('content'))['title'] == 'Chapter: I <3 "茶"'
