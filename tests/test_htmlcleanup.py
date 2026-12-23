from fanficfare.htmlcleanup import removeAllEntities


def test_numeric_entities_outside_basic_multilingual_plane():
    assert removeAllEntities("&#128512; &#x1F600; &#X1f600;") == "😀 😀 😀"


def test_numeric_entities_with_short_codes_and_sgml_suffixes():
    assert removeAllEntities("&#xE9; &#27861; &#8212e;ver") == "é 法 —ever"
