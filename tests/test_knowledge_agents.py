from u600.agents import ManagerAgent, chat_with_memory
from u600.knowledge import KnowledgeCore


def test_kb_search(store):
    kb = KnowledgeCore.from_store(store)
    hits = kb.search("compressor discharge pressure")
    assert hits and "C-6001" in hits[0]["title"] + hits[0]["snippet"]


def test_kb_refuses_when_no_match(store):
    kb = KnowledgeCore.from_store(store)
    res = kb.answer("zzzqqq unrelated quantum widget")
    assert not res["found"] and "fabricat" in res["answer"].lower()


def test_manager_routing(store):
    kb = KnowledgeCore.from_store(store)
    m = ManagerAgent(store, kb)
    assert m.route("مشکل ایمنی در کمپرسور") == "safety"
    assert m.route("how to reduce energy consumption?") == "energy_optimization"
    assert m.route("train a model for R2") == "ai_engineer"
    res = m.ask("energy consumption of the unit")
    assert res["routed_to"] == "energy_optimization"


def test_chat_memory(store):
    kb = KnowledgeCore.from_store(store)
    m = ManagerAgent(store, kb)
    turns = []
    chat_with_memory(m, turns, "compressor data")
    chat_with_memory(m, turns, "compressor data", rating=5)
    assert len(turns) == 2 and turns[1]["rating"] == 5
