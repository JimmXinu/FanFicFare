from fanficfare.htmlheuristics import replace_br_with_p


def paragraphs(html):
    return [
        line for line in replace_br_with_p(html).split('\n') if line.startswith('<p>')
    ]


def test_it_keeps_letters_at_the_ends_of_text():
    html = '<div>but red cars<p>middle</p>stars<br /><br />some rabbits</div>'

    assert paragraphs(html) == [
        '<p>but red cars</p>',
        '<p>middle</p>',
        '<p>stars</p>',
        '<p>some rabbits</p></div>',
    ]


def test_it_still_removes_breaks_at_the_ends_of_text():
    html = '<div>first<br /><br />last<br /></div>'

    assert paragraphs(html) == ['<p>first</p>', '<p>last</p></div>']
