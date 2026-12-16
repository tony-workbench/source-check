from source_check.numbers import missing
from source_check.text import clean, find, norm


def test_quote_marks_dashes_spaces_and_footnotes_do_not_matter():
    page = "The bridge’s main span is 4,200 feet[12] — then the longest."
    assert find('the bridge\'s main span is 4,200 feet - then the longest', norm(page), clean(page))


def test_one_changed_word_is_not_found():
    page = "The bridge opened to the public on May 27, 1937."
    assert not find("The bridge opened to traffic on May 27, 1937.", norm(page))


def test_ellipsis_shows_what_it_skipped():
    page = "Ibuprofen is generally not recommended for people over 65 who have stomach ulcers."
    hit = find("Ibuprofen is generally ... recommended for people over 65", norm(page), clean(page))
    assert hit and "not" in hit[2]


def test_pdf_line_break_hyphen_joins_words_but_not_number_ranges():
    assert clean("contra-\nindicated") == "contraindicated"
    assert "74- 77" in clean("melting point of 74-\n77°C") or "74-77" in clean("melting point of 74-\n77°C")


def test_numbers_must_be_in_the_quote():
    assert missing("opened in 1937", "opened on May 27, 1937") == []
    assert missing("opened in 1938", "opened on May 27, 1937") == ["1938"]
    assert missing("five decks", "5 decks") == []
    assert missing("2.7 million people", "2,737,000 people") == []        # rounded to the claim's own precision
    assert missing("2,700,000 people", "2,737,000 people") == ["2,700,000"]
    assert missing("took 4 years", "took 4.5 years") == ["4"]
    assert missing("one of the largest", "the largest") == []


def test_numbers_in_a_product_name_only_need_to_be_on_the_page():
    page = "Raspberry Pi 5 product brief. Operating temperature 0°C to 70°C"
    assert missing("Raspberry Pi 5 runs at 0°C to 70°C", "Operating temperature 0°C to 70°C", page) == []
    assert missing("Raspberry Pi 6 runs at 0°C to 70°C", "Operating temperature 0°C to 70°C", page) == ["6"]
    assert missing("It opened in May 1938", "opened May 27, 1937", "in May 1938") == ["1938"]   # a month is not a name


def test_a_capital_that_starts_the_sentence_does_not_make_a_name():
    assert missing("In 1938 the bridge opened", "opened on May 27, 1937", "In 1938 something") == ["1938"]


def test_a_name_number_counts_only_from_the_quote_or_the_header():
    assert missing("The Raspberry Pi 5 runs at 2.4GHz", "a quad-core CPU at 2.4GHz", "Raspberry Pi 5 product brief") == []
    assert missing("For Tax Year 2024 the limit is 15,000", "the limit is 15,000", "Topic 551 Standard deduction") == ["2024"]


def test_rounding_stays_close():
    assert missing("about 4.2 km long", "4.24 km long") == []
    assert missing("1 billion people", "600 million people") == ["1 billion"]
    assert missing("2 deaths per day", "1.6 deaths per day") == ["2"]


def test_a_capitalized_number_word_mid_sentence_is_a_name():
    assert missing("The Pi Zero has 512MB", "512MB of SDRAM", "Raspberry Pi Zero 2 W") == []
    assert missing("The Pi Zero has 512MB", "512MB of SDRAM", "Raspberry Pi 2 W") == ["Zero"]


def test_a_two_word_quote_counts_only_when_it_is_on_the_page_once():
    page = norm("Color pink Shape ROUND Size 8mm. The bridge is red. Its towers are tall.")
    assert find("Shape ROUND", page)
    assert not find("The bridge", page)
    assert not find("Shape ROUND", norm("Shape ROUND Size 8mm. Shape ROUND Size 6mm."))
