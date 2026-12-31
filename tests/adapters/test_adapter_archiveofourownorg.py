import pytest
from unittest.mock import patch

from fanficfare import exceptions
from fanficfare.configurable import Configuration
from fanficfare.adapters.adapter_archiveofourownorg import ArchiveOfOurOwnOrgAdapter

ERROR_404_PAGE = """<!DOCTYPE html>
<html><head><title>404 Error | Archive of Our Own</title></head>
<body><div id="outer" class="wrapper">
<div class="system errors error-404 region" id="main" role="main">
<h2 class="heading">Error 404</h2>
<p>The page you were looking for doesn't exist.</p>
</div></div></body></html>
"""


def test_cached_404_page_raises_story_does_not_exist():
    configuration = Configuration(["archiveofourown.org"], "EPUB", lightweight=True)
    adapter = ArchiveOfOurOwnOrgAdapter(configuration, "https://archiveofourown.org/works/50336299")
    with patch.object(ArchiveOfOurOwnOrgAdapter, "get_request", return_value=ERROR_404_PAGE):
        with pytest.raises(exceptions.StoryDoesNotExist):
            adapter.extractChapterUrlsAndMetadata()
