"""Features 13, 14, 18, 19: domain agents with a Manager controller.

Agents are deterministic (no fabricated content): every answer is composed
from the knowledge core, the database, or trained models. An optional local
LLM (e.g. Ollama) can rephrase retrieved text, but receives strictly
retrieval-only instructions.
"""
from __future__ import annotations

from .knowledge import KnowledgeCore


class BaseAgent:
    name = "base"
    description = ""

    def __init__(self, store, kb: KnowledgeCore, llm=None):
        self.store = store
        self.kb = kb
        self.llm = llm

    def handle(self, question: str) -> dict:
        raise NotImplementedError


class KnowledgeAgent(BaseAgent):
    name = "knowledge_core"
    description = "Document search in the knowledge core (translation/search only)."

    def handle(self, question: str) -> dict:
        res = self.kb.answer(question)
        res["agent"] = self.name
        return res


class ProcessEngineerAgent(BaseAgent):
    name = "process_engineer"
    description = "Log-sheets, equipment, balances and tag data."

    def handle(self, question: str) -> dict:
        stats = self.store.stats()
        tags = self.store.tags()
        res = self.kb.answer(question)
        res["agent"] = self.name
        res["data"] = {"n_tags": len(tags), "sample_tags": tags[:20], "db": stats}
        return res


class EnergyAgent(BaseAgent):
    name = "energy_optimization"
    description = "Energy consumption reduction and production increase."

    def handle(self, question: str) -> dict:
        res = self.kb.answer(question)
        res["agent"] = self.name
        res["data"] = {
            "energy_rows": self.store.stats().get("energy_data", 0),
            "energy_tags": [r[0] for r in self.store.con.execute(
                "SELECT DISTINCT tag FROM energy_data LIMIT 20").fetchall()],
        }
        return res


class DataAnalystAgent(BaseAgent):
    name = "data_analyst"
    description = "Database queries, anomaly reports, time series."

    def handle(self, question: str) -> dict:
        res = self.kb.answer(question)
        res["agent"] = self.name
        res["data"] = self.store.stats()
        return res


class SafetyAgent(BaseAgent):
    name = "safety"
    description = "Safety-related documentation search."

    def handle(self, question: str) -> dict:
        res = self.kb.answer(question)
        res["agent"] = self.name
        res["safety_note"] = ("برای تصمیم‌های ایمنی، همیشه دستورالعمل رسمی واحد و "
                              "سرپرست شیفت ملاک است.")
        return res


class AIAgent(BaseAgent):
    name = "ai_engineer"
    description = "Models, training statistics (R2/p/VIF) and predictions."

    def handle(self, question: str) -> dict:
        res = self.kb.answer(question)
        res["agent"] = self.name
        res["data"] = {"models": self.store.query(
            "SELECT name, kind, target, trained_at FROM models").to_dict("records")}
        return res


class ManagerAgent:
    """Feature 14: controller — routes each question to the right domain agent."""

    ROUTES = [
        ("safety", ("safety", "ایمنی", "خطر", "hazard", "alarm", "trip")),
        ("energy_optimization", ("energy", "انرژی", "مصرف", "بهینه", "optimiz",
                                 "کاهش", "بازده", "production", "تولید")),
        ("ai_engineer", ("model", "مدل", "train", "آموزش", "r2", "prediction",
                         "پیش‌بینی", "vif", "p-value")),
        ("data_analyst", ("data", "داده", "anomal", "ناهنجار", "trend", "روند",
                          "query", "جدول", "series")),
        ("process_engineer", ("equipment", "تجهیز", "balance", "موازنه", "tag",
                              "تگ", "logshe", "لاگ", "کمپرسور", "برج",
                              "compressor", "pump", "tower", "column",
                              "exchanger", "pmp", "twr")),
        ("knowledge_core", ()),
    ]

    def __init__(self, store, kb: KnowledgeCore, llm=None):
        self.store = store
        self.kb = kb
        self.agents = {
            "knowledge_core": KnowledgeAgent(store, kb, llm),
            "process_engineer": ProcessEngineerAgent(store, kb, llm),
            "energy_optimization": EnergyAgent(store, kb, llm),
            "data_analyst": DataAnalystAgent(store, kb, llm),
            "safety": SafetyAgent(store, kb, llm),
            "ai_engineer": AIAgent(store, kb, llm),
        }

    def route(self, question: str) -> str:
        q = question.lower()
        for agent, keywords in self.ROUTES:
            if any(k in q for k in keywords):
                return agent
        return "knowledge_core"

    def ask(self, question: str) -> dict:
        agent_name = self.route(question)
        agent = self.agents[agent_name]
        answer = agent.handle(question)
        answer["routed_to"] = agent_name
        return answer


def chat_with_memory(manager: ManagerAgent, turns: list[dict],
                     question: str, rating: int | None = None) -> dict:
    """Feature 18: chat memory + response rating (1-5)."""
    result = manager.ask(question)
    turns.append({"question": question, "answer": result["answer"],
                  "agent": result.get("routed_to"), "rating": rating})
    result["history_len"] = len(turns)
    return result
