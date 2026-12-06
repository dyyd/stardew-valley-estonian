from sdvet.mask import check, mask, unmask


def test_farmer_name_and_random_words_become_xml_placeholders():
    masked, tokens = mask("Oh, @! I found a %noun in the %place today.")
    assert masked == 'Oh, <x id="1"/>! I found a <x id="2"/> in the <x id="3"/> today.'
    assert [t.text for t in tokens] == ["@", "%noun", "%place"]


def test_dialogue_box_break_and_portrait_codes_are_masked():
    masked, tokens = mask("I'm so happy!$h#$b#Thanks, @.$s")
    assert [t.text for t in tokens] == ["$h", "#$b#", "@", "$s"]
    assert "$" not in masked and "#" not in masked


def test_format_slots_and_bracket_tokens_are_masked():
    masked, tokens = mask("You got {0} [LocalizedText Strings\\Objects:Parsnip_Name]!")
    assert [t.text for t in tokens] == ["{0}", "[LocalizedText Strings\\Objects:Parsnip_Name]"]


def test_gender_split_caret_is_masked():
    _, tokens = mask("He's a good guy.^She's a good gal.")
    assert [t.text for t in tokens] == ["^"]


def test_unmask_restores_reordered_placeholders():
    _, tokens = mask("Oh, @! I found a %noun in the %place today.")
    et = 'Oh, <x id="1"/>! Leidsin täna <x id="3"/> juurest <x id="2"/>.'
    assert unmask(et, tokens) == "Oh, @! Leidsin täna %place juurest %noun."


def test_check_passes_clean_translation():
    _, tokens = mask("Hi, @!$h")
    assert check('Tere, <x id="1"/>!<x id="2"/>', tokens) == []


def test_check_reports_missing_and_duplicated_placeholders():
    _, tokens = mask("Hi, @! Want a %noun?")
    problems = check('Tere, <x id="1"/>! <x id="1"/>?', tokens)
    assert "missing:2" in problems
    assert "duplicated:1" in problems


def test_check_reports_unknown_placeholder():
    _, tokens = mask("Hi, @!")
    assert "unknown:7" in check('Tere, <x id="1"/><x id="7"/>!', tokens)


def test_check_flags_case_ending_glued_to_runtime_slot():
    # Inserted names/items cannot be inflected: "{2}-st" or "@ile" breaks at runtime.
    _, tokens = mask("I found {1} in {2}.")
    assert "inflected:2" in check('Leidsin <x id="1"/> <x id="2"/>-st.', tokens)
    _, tokens = mask("Give this to @.")
    assert "inflected:1" in check('Anna see <x id="1"/>ile.', tokens)


def test_check_allows_punctuation_after_runtime_slot():
    _, tokens = mask("Thanks, @!")
    assert check('Aitäh, <x id="1"/>!', tokens) == []


def test_structural_tokens_may_touch_letters():
    # A portrait code sits right after text and is not a runtime insert.
    _, tokens = mask("Great$h")
    assert check('Suurepärane<x id="1"/>', tokens) == []


# --- syntax found in the real 1.6.15 text (phase 0 unpack) ---------------------

def test_mail_item_attachment_is_one_token():
    _, tokens = mask("Here's some seeds.%item id (O)388 50 %%[#]A Gift")
    assert [t.text for t in tokens] == ["%item id (O)388 50 %%", "[#]"]


def test_question_and_command_codes_keep_their_arguments():
    _, tokens = mask("Hi.#$q 17/18 Sun_old#Do you like it?#$r 17 10 q_yes#Yes")
    assert [t.text for t in tokens] == ["#", "$q 17/18 Sun_old", "#", "#", "$r 17 10 q_yes", "#"]


def test_query_and_action_commands_are_masked_whole_up_to_separator():
    _, tokens = mask("$query PLAYER_NPC_RELATIONSHIP Current Any Married#Hello")
    assert tokens[0].text == "$query PLAYER_NPC_RELATIONSHIP Current Any Married"


def test_narration_percent_with_capital_is_text_not_a_token():
    masked, tokens = mask("%Abigail is blushing.")
    assert tokens == [] and masked == "%Abigail is blushing."


def test_random_variant_bar_glyphs_and_newlines_are_structural():
    _, tokens = mask("Nice day!|Hello there. <\nBye~=")
    assert [t.text for t in tokens] == ["|", "<", "\n", "~", "="]


def test_inline_gender_switch_is_kept_for_translation_with_markers_masked():
    # ${guy^lady}$ : both words need translating, so only the markers are masked.
    masked, tokens = mask("You're a nice ${guy^lady}$.")
    assert [t.text for t in tokens] == ["${", "^", "}$"]
    assert "guy" in masked and "lady" in masked


def test_special_order_brace_tokens_are_inserts():
    _, tokens = mask("Bring {Widget:TextPlural} and {Thing:Count} {Hello}, not {0}.")
    assert [(t.text, t.kind) for t in tokens] == [
        ("{Widget:TextPlural}", "insert"), ("{Thing:Count}", "insert"), ("{Hello}", "insert"), ("{0}", "insert")]


def test_brace_insert_does_not_swallow_inline_gender_switch():
    _, tokens = mask("A ${dude^dudette}$!")
    assert [t.text for t in tokens] == ["${", "^", "}$"]


def test_percent_commands_that_insert_no_text_are_structural():
    _, tokens = mask("Tasty.$h%revealtaste:Bob:(O)12%revealtaste:Bob:34#$e#Hm.%noturn")
    assert [(t.text, t.kind) for t in tokens] == [
        ("$h", "structural"), ("%revealtaste:Bob:(O)12", "structural"),
        ("%revealtaste:Bob:34", "structural"), ("#$e#", "structural"), ("%noturn", "structural")]
    _, tokens = mask("Hmm... %fork$4")
    assert [(t.text, t.kind) for t in tokens] == [("%fork", "structural"), ("$4", "structural")]


def test_check_allows_letters_right_after_percent_commands():
    _, tokens = mask("Nice.%noturn")
    assert check('Tore.<x id="1"/>', tokens) == []
    _, tokens = mask("%fork Yes")
    assert check('<x id="1"/>Jah', tokens) == []


def test_percent_words_that_insert_text_stay_inserts():
    words = ("%adj %noun %place %spouse %kid1 %kid2 %farm %name %pet %firstnameletter %band %book %rival"
             " %time %season %year %secretsanta")
    _, tokens = mask(words)
    assert {t.kind for t in tokens} == {"insert"} and len(tokens) == 17


def test_dollar_followed_by_space_is_text():
    masked, tokens = mask("$ {0}g inside")
    assert [t.text for t in tokens] == ["{0}"] and masked.startswith("$ ")


def test_numeric_item_reference_in_brackets_is_a_token():
    _, tokens = mask("Here, take this. [253]")
    assert [t.text for t in tokens] == ["[253]"]


def test_at_sign_before_a_letter_is_a_handle_not_the_farmer_name():
    masked, tokens = mask("Send it to @ConcernedApe. Thanks, @!")
    assert masked == 'Send it to @ConcernedApe. Thanks, <x id="1"/>!'
    assert [t.text for t in tokens] == ["@"]


def test_gold_unit_letter_after_an_insert_is_not_an_inflection():
    _, tokens = mask("Sell for {0}g")
    assert check('Müü: <x id="1"/>g', tokens) == []
    assert check('Müü <x id="1"/>g.', tokens) == []
    assert check('Müü <x id="1"/>ga', tokens) == ["inflected:1"]
    assert check('Müü <x id="1"/>-g', tokens) == ["inflected:1"]


def test_chat_format_labels_in_brackets_are_text():
    # Strings/UI Chat_ErrorMessageFormat / Chat_PrivateMessageFormat: the chat box shows the bracketed label
    # (the official de/ru/fr files translate it), so it is translated like any other word.
    masked, tokens = mask("[Error] {0}")
    assert masked == '[Error] <x id="1"/>'
    assert [t.text for t in tokens] == ["{0}"]
    masked, tokens = mask("{0} [Private]: {1}")
    assert masked == '<x id="1"/> [Private]: <x id="2"/>'
    # Game tokens and sprite commands in brackets stay tokens.
    for code in ("[FarmerStat monstersKilled]", "[textcolor black]", "[image]", "[FarmName]"):
        assert [t.text for t in mask(f"x {code} y")[1]] == [code]


def test_credits_size_tag_is_structural_so_a_glued_heading_is_not_an_inflection():
    masked, tokens = mask("[3]Gardening:")
    assert [t.kind for t in tokens] == ["structural"]
    assert check(masked.replace("Gardening", "Aiandus"), tokens) == []
    assert [t.kind for t in mask("Here, take this. [253]")[1]] == ["insert"]  # a gift reference stays an insert
