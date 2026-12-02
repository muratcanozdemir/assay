from assay.pdf_words import Word, line_text, lines, parse_bbox

BBOX = """<!DOCTYPE html><html><body><doc>
<page width="595" height="842">
<word xMin="10.0" yMin="10.0" xMax="20.0" yMax="16.0">a&amp;b</word>
</page>
<page width="595" height="842">
<word xMin="30.0" yMin="40.0" xMax="40.0" yMax="46.0">c</word>
</page>
</doc></body></html>"""


def test_parse_bbox_pages_and_entities():
    pages = parse_bbox(BBOX)
    assert [p.number for p in pages] == [1, 2]
    assert pages[0].words[0].text == "a&b"
    assert pages[1].words[0] == Word(30.0, 40.0, 40.0, 46.0, "c")


def test_lines_group_by_vertical_center_and_sort_by_x():
    words = [Word(50, 10, 60, 16, "right"), Word(10, 11, 20, 17, "left"), Word(10, 30, 20, 36, "below")]
    assert [line_text(l) for l in lines(words)] == ["left right", "below"]


def test_touching_words_merge_even_with_float_overlap():
    # ".759" + superscript "***", and "±" + ".012" overlapping by float noise.
    words = [
        Word(208.58, 184.81, 224.73, 191.53, ".759"),
        Word(224.73, 183.62, 234.78, 188.46, "***"),
        Word(213.33, 192.72, 217.47, 196.78, "±"),
        Word(217.4699999, 192.14, 230.53, 197.42, ".012"),
    ]
    out = lines(words)
    assert [line_text(l) for l in out] == [".759***", "±.012"]
    merged = out[0][0]
    assert [p.text for p in merged.parts] == [".759", "***"]
    assert (merged.x0, merged.x1) == (208.58, 234.78)


def test_separated_words_do_not_merge():
    out = lines([Word(10, 0, 20, 6, "a"), Word(21, 0, 30, 6, "b")])
    assert line_text(out[0]) == "a b"
