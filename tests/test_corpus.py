from urllib.parse import urlsplit

from agent.tools import Corpus


def test_real_search_indexes_have_distinct_inputs_and_scores():
    corpus = Corpus()
    for hit in corpus.catalog.values():
        assert urlsplit(hit["url"]).scheme == "https"
        assert all(hit[key] for key in ["publisher", "source_id", "title", "locator", "text"])
    web = corpus.simulated_web("firewall policy")
    notes = corpus.documents("passive IDS forwarding path")
    assert web[0]["id"] == "W-FW" and notes[0]["id"] == "D-PASSIVE"
    assert {h["id"] for h in web}.isdisjoint(h["id"] for h in notes)
    for hits in [web, notes]:
        assert [h["score"] for h in hits] == sorted([h["score"] for h in hits], reverse=True)
    assert corpus.simulated_web("xyzzy") == corpus.documents("xyzzy") == []
