"""search_demote: off-query web_search hits move to the tail, the consensus order is untouched."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _pkg import load  # noqa: E402

gw = load()


class FakeCtx:
    def __init__(self, settings=None):
        self.hooks = {}
        self.settings = settings or {}

    def register_hook(self, name, fn, **_):
        self.hooks[name] = fn

    def get_config(self, key, default=None):
        return self.settings.get(key, default)


def setup(settings=None):
    gw._turns.clear()
    ctx = FakeCtx(settings)
    gw.register(ctx)
    return ctx


def data_of(*hits):
    return {"data": {"web": [dict(h, position=i) for i, h in enumerate(hits, 1)]}}


def search_payload(*hits):
    return json.dumps({"success": True, **data_of(*hits)}, ensure_ascii=False)


def annotate(ctx, payload, query="Nous Research Hermes models latest"):
    return ctx.hooks["transform_tool_result"](
        tool_name="web_search", result=payload, args={"query": query}, session_id="s1")


def titles(result):
    return [h["title"] for h in json.loads(result)["data"]["web"]]


ON_TOPIC = {"title": "Hermes AI Agent by Nous Research", "url": "https://hermes-agent.nousresearch.com/"}
RELEASES = {"title": "Releases - NOUS RESEARCH", "url": "https://nousresearch.com/releases"}
NOUS_WIKI = {"title": "Noûs — Wikipédia", "url": "https://fr.wikipedia.org/wiki/No%C3%BBs"}
NOUSLIB = {"title": "Nouslib site de rencontres sans filtre", "url": "https://www.nouslib.com/"}
SCIENCEGATE = {"title": "prediction models Latest Research Papers", "url": "http://www.sciencegate.app/keyword/84811"}
QUERY = "Nous Research Hermes models latest"


# --- unit: _demote_zero_match ---

def test_zero_match_hits_move_to_the_tail():
    d = data_of(NOUS_WIKI, ON_TOPIC, NOUSLIB, RELEASES)
    assert gw._demote_zero_match(d, QUERY) is True
    assert titles(json.dumps(d)) == [ON_TOPIC["title"], RELEASES["title"], NOUS_WIKI["title"], NOUSLIB["title"]]


def test_consensus_order_is_preserved_within_groups():
    d = data_of(RELEASES, NOUS_WIKI, ON_TOPIC, SCIENCEGATE, NOUSLIB)
    gw._demote_zero_match(d, QUERY)
    assert titles(json.dumps(d)) == [
        RELEASES["title"], ON_TOPIC["title"], SCIENCEGATE["title"], NOUS_WIKI["title"], NOUSLIB["title"]]


def test_positions_are_renumbered():
    d = data_of(NOUS_WIKI, ON_TOPIC, RELEASES)
    gw._demote_zero_match(d, QUERY)
    assert [h["position"] for h in d["data"]["web"]] == [1, 2, 3]


def test_a_title_that_carries_query_words_keeps_its_native_rank():
    # ScienceGate matches models/latest/research: lexical, not semantic — it is kept, not promoted.
    d = data_of(SCIENCEGATE, ON_TOPIC)
    assert gw._demote_zero_match(d, QUERY) is False


def test_description_boilerplate_does_not_save_a_hit():
    hit = dict(NOUSLIB, description="CGU · Cookies et vie privée · Contactez-nous")
    d = data_of(hit, ON_TOPIC)
    assert gw._demote_zero_match(d, QUERY) is True
    assert d["data"]["web"][0]["title"] == ON_TOPIC["title"]


def test_stopword_only_query_is_a_noop():
    d = data_of(NOUS_WIKI, ON_TOPIC)
    assert gw._demote_zero_match(d, "le la de nous") is False


def test_accented_letters_stay_inside_their_word():
    # a-z0-9 splitting cut "café" into "caf" and "crème" into "cr" + "me": "CAF" then counted as
    # on-query and stayed on top, while the page about café crème was judged on fragments.
    caf = {"title": "CAF : allocations familiales", "url": "https://caf.example/"}
    match = {"title": "Café crème maison", "url": "https://recette.example/"}
    d = data_of(caf, match)
    assert gw._demote_zero_match(d, "café crème") is True
    assert [h["title"] for h in d["data"]["web"]] == [match["title"], caf["title"]]


def test_an_accented_query_word_is_matched_whole():
    # "Noûs" used to split into "no" (a stopword) and "s" (too short): no token, nothing moved.
    d = data_of(ON_TOPIC, NOUS_WIKI)
    assert gw._demote_zero_match(d, "Noûs") is True
    assert d["data"]["web"][0]["title"] == NOUS_WIKI["title"]


def test_a_percent_encoded_or_punycode_url_is_read_decoded():
    wiki = {"title": "Zoe Saldana — Wikipédia", "url": "https://fr.wikipedia.org/wiki/Zo%C3%AB_Salda%C3%B1a"}
    shop = {"title": "Café boutique", "url": "https://xn--caf-dma.fr/"}
    other = {"title": "Celebrity news", "url": "https://news.example/"}
    d = data_of(other, wiki)
    assert gw._demote_zero_match(d, "Zoë Saldaña") is True
    assert d["data"]["web"][0]["url"] == wiki["url"]
    d = data_of(other, dict(shop, title="Boutique en ligne"))
    assert gw._demote_zero_match(d, "café") is True
    assert d["data"]["web"][0]["url"] == shop["url"]


def test_composed_and_decomposed_accents_are_the_same_word_and_never_folded():
    decomposed = {"title": "Café de Flore", "url": "https://flore.example/"}
    plain = {"title": "Cafe Restaurant", "url": "https://restaurant.example/"}
    d = data_of(plain, decomposed)
    assert gw._demote_zero_match(d, "café") is True  # composed query, decomposed title
    assert d["data"]["web"][0]["title"] == decomposed["title"]
    d = data_of(decomposed, plain)
    assert gw._demote_zero_match(d, "café") is True  # decomposed query does not fold to "cafe"
    assert d["data"]["web"][0]["title"] == decomposed["title"]


def test_queries_in_other_scripts_leave_the_list_alone():
    # Whole-word matching means nothing without spaces (CJK, Thai) or with glued particles and
    # prefixes (Korean, Hebrew, Arabic); Devanagari is left alone too. Only Latin, Greek, Cyrillic.
    cases = [
        ("\u6771\u4eac \u5929\u6c17", "\u6771\u4eac\u306e\u5929\u6c17 - tenki.jp", "\u6771\u4eac \u5929\u6c17\u4e88\u5831"),
        ("\uc11c\uc6b8", "\uc11c\uc6b8\uc758 \ub0a0\uc528", "\uc11c\uc6b8 \ub0a0\uc528"),
        ("\u05d9\u05e8\u05d5\u05e9\u05dc\u05d9\u05dd", "\u05d1\u05d9\u05e8\u05d5\u05e9\u05dc\u05d9\u05dd", "\u05d9\u05e8\u05d5\u05e9\u05dc\u05d9\u05dd \u05d4\u05d9\u05d5\u05dd"),
        ("\u092d\u093e\u0930\u0924", "\u092d\u093e\u0930\u0924\u0940 \u090f\u092f\u0930\u091f\u0947\u0932", "\u092d\u093e\u0930\u0924 \u0938\u0930\u0915\u093e\u0930"),
        ("\uff84\uff73\uff77\uff6e\uff73", "\u5929\u6c17", "\uff84\uff73\uff77\uff6e\uff73"),
    ]
    for query, first, second in cases:
        d = data_of({"title": first, "url": "https://a.example/"}, {"title": second, "url": "https://b.example/"})
        assert gw._demote_zero_match(d, query) is False, query
        assert d["data"]["web"][0]["title"] == first


def test_script_neutral_letters_in_a_query_do_not_turn_the_setting_off():
    # U+02BC (Ukrainian apostrophe), U+02BB (Uzbek), micro sign, ordinal indicator: used in Latin and
    # Cyrillic text but named after no script. They used to make every such query a no-op.
    for query, match in [("компʼютер ціна", "ціна та наявність"),
                         ("Oʻzbekiston", "Oʻzbekiston Respublikasi"),
                         ("5µm filter", "Water filter guide"),
                         ("nº 5 Chanel", "Chanel parfums")]:
        d = data_of({"title": "Gardening tips", "url": "https://g.example/"}, {"title": match, "url": "https://m.example/"})
        assert gw._demote_zero_match(d, query) is True, query
        assert d["data"]["web"][0]["title"] == match


def test_kana_modifier_letters_do_not_open_a_japanese_query():
    d = data_of({"title": "コーヒー", "url": "https://a.example/"}, {"title": "Coffee", "url": "https://b.example/"})
    assert gw._demote_zero_match(d, "コーヒー coffee") is False
    assert gw._demote_zero_match(d, "人々 people") is False


def test_a_latin_word_inside_another_script_still_matches():
    hits = [{"title": t, "url": f"https://{i}.example/"} for i, t in enumerate(
        ["\u82f9\u679ciPhone15\u53d1\u5e03\u4f1a", "iPhone15\u306e\u65b0\u6a5f\u80fd",
         "\u0e23\u0e35\u0e27\u0e34\u0e27iPhone15", "Gardening tips"])]
    d = data_of(*hits)
    assert gw._demote_zero_match(d, "iPhone15") is True
    assert [h["title"] for h in d["data"]["web"]][:3] == [h["title"] for h in hits[:3]]
    assert d["data"]["web"][-1]["title"] == "Gardening tips"


def test_invisible_format_characters_do_not_split_a_word():
    soft = {"title": "Wiki\u00adpedia, the free encyclopedia", "url": "https://w.example/"}
    other = {"title": "News", "url": "https://n.example/"}
    d = data_of(other, soft)
    assert gw._demote_zero_match(d, "wikipedia") is True
    assert d["data"]["web"][0]["title"] == soft["title"]


def test_turkish_dotted_capital_i_matches_its_plain_i():
    official = {"title": "İstanbul Büyükşehir Belediyesi", "url": "https://www.ibb.gov.tr/"}
    other = {"title": "Weather report", "url": "https://weather.example/"}
    d = data_of(other, official)
    assert gw._demote_zero_match(d, "Istanbul") is True
    assert d["data"]["web"][0]["title"] == official["title"]


def test_accented_function_words_are_skipped():
    # "été" is a stopword: only "soleil" counts, so the hit holding only "Été" moves to the end.
    summer = {"title": "\u00c9t\u00e9 2024", "url": "https://s.example/"}
    sun = {"title": "Soleil et plage", "url": "https://p.example/"}
    d = data_of(summer, sun)
    assert gw._demote_zero_match(d, "\u00e9t\u00e9 soleil") is True
    assert [h["title"] for h in d["data"]["web"]] == [sun["title"], summer["title"]]


def test_diacritics_are_not_folded():
    accent = {"title": "Café de la Gare", "url": "https://gare.example/"}
    plain = {"title": "Cafe Restaurant", "url": "https://restaurant.example/"}
    d = data_of(accent, plain)
    assert gw._demote_zero_match(d, "cafe restaurant") is True
    assert d["data"]["web"][0]["title"] == "Cafe Restaurant"
    assert d["data"]["web"][-1]["title"] == "Café de la Gare"


def test_all_match_is_a_noop():
    assert gw._demote_zero_match(data_of(ON_TOPIC, RELEASES), "Nous Research Hermes") is False


def test_none_match_is_a_noop():
    assert gw._demote_zero_match(data_of(NOUS_WIKI, NOUSLIB), "Nous Research Hermes") is False


def test_empty_query_is_a_noop():
    assert gw._demote_zero_match(data_of(NOUS_WIKI, ON_TOPIC), "") is False


@pytest.mark.parametrize("bad", [
    {}, {"data": {}}, {"data": None}, {"data": {"web": []}}, {"data": {"web": [ON_TOPIC]}},
    {"data": {"web": [None, 42]}}, {"data": {"web": "x"}},
])
def test_malformed_payloads_never_crash(bad):
    assert gw._demote_zero_match(bad, "Nous Research Hermes") is False


# --- integration: the transform_tool_result hook ---

def test_hook_demotes_when_setting_on():
    ctx = setup({"search_demote": True})
    out = annotate(ctx, search_payload(NOUS_WIKI, ON_TOPIC, NOUSLIB, RELEASES))
    assert out is not None
    assert titles(out) == [ON_TOPIC["title"], RELEASES["title"], NOUS_WIKI["title"], NOUSLIB["title"]]


def test_hook_is_a_noop_when_setting_off():
    ctx = setup({"search_demote": False})
    assert annotate(ctx, search_payload(NOUS_WIKI, ON_TOPIC, NOUSLIB)) is None


def test_hook_default_is_off():
    ctx = setup()
    assert annotate(ctx, search_payload(NOUS_WIKI, ON_TOPIC, NOUSLIB)) is None


def test_hook_without_args_is_safe():
    ctx = setup({"search_demote": True})
    out = ctx.hooks["transform_tool_result"](
        tool_name="web_search", result=search_payload(NOUS_WIKI, ON_TOPIC, NOUSLIB), session_id="s1")
    assert out is None


def test_empty_search_note_is_preserved():
    ctx = setup({"search_demote": True})
    out = annotate(ctx, json.dumps({"success": True, "data": {"web": []}}))
    assert out is not None and "webgraft_note" in json.loads(out)


def test_failed_search_is_untouched():
    ctx = setup({"search_demote": True})
    assert annotate(ctx, json.dumps({"success": False})) is None


@pytest.mark.parametrize("bad", [None, "", "not json", "{}",
                                 json.dumps({"success": True, "data": {"web": [None, 42]}})])
def test_hook_never_crashes_on_malformed_result(bad):
    ctx = setup({"search_demote": True})
    assert annotate(ctx, bad) is None
