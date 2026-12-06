from sdvet.maskcheck import leftovers, token_counts


def test_leftovers_reports_codes_outside_placeholders():
    # '$' inside a known code is masked; a stray '|' and '{' are not on their own.
    assert leftovers("Hi.$h") == set()
    assert leftovers("a {name} b") == set()  # special-order token
    assert leftovers("a {1x} b") == {"{", "}"}
    assert leftovers("50% off") == {"%"}
    assert leftovers("line\nbreak") == set()  # \n is masked


def test_token_counts_by_kind():
    counts = token_counts(["Hi, @.$h", "Hey @!"])
    assert counts["insert"].most_common(1) == [("@", 2)]
    assert counts["structural"]["$h"] == 1
