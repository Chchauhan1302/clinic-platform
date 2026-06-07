"""
LangGraph deterministic NL->SQL pipeline, mirroring the structure of sql_agent.py:
a fixed sequence of nodes with a shared state dict, ChatOpenAI(gpt-4o-mini), and
optional LangSmith tracing. No autonomous tool-calling loop — each step is explicit
and inspectable, which is what makes it safe and debuggable.
"""
import os
import re
from typing import TypedDict, Optional
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.config import settings
from app.schema_catalog import schema_description_for_prompt
from app.guard import validate_sql

# Configure LangSmith exactly like sql_agent.py (no-op if disabled)
os.environ.setdefault("LANGCHAIN_TRACING_V2", settings.LANGCHAIN_TRACING_V2)
if settings.LANGCHAIN_API_KEY:
    os.environ.setdefault("LANGCHAIN_API_KEY", settings.LANGCHAIN_API_KEY)
    os.environ.setdefault("LANGCHAIN_PROJECT", settings.LANGCHAIN_PROJECT)


class QueryState(TypedDict):
    question: str
    role: str                 # "doctor" | "admin"
    sql: Optional[str]
    valid: Optional[bool]
    guard_reason: Optional[str]
    error: Optional[str]


def _llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.OPENAI_MODEL,
        temperature=0,
        api_key=settings.OPENAI_API_KEY,
    )


SQL_SYSTEM_PROMPT = """You are a careful SQL generator for a cardiology clinic database (MySQL).
Translate the user's question into a SINGLE read-only SELECT statement.

STRICT RULES:
- Output ONLY the SQL, no prose, no markdown fences.
- SELECT only. Never INSERT/UPDATE/DELETE/DROP/ALTER or any write.
- Never use SELECT *. Always name columns explicitly.
- ALWAYS qualify columns with their table name (e.g. patients.full_name).
- Use ONLY the tables and columns listed in the schema below. Never invent columns.
- Add a LIMIT clause (<= {max_rows}) unless the question asks for a single aggregate.
- For "my patients" style questions, just query the patients/assessments tables normally;
  row-level scoping is applied automatically downstream — do NOT add doctor filters yourself.

{schema}
"""


def node_generate_sql(state: QueryState) -> QueryState:
    prompt = SQL_SYSTEM_PROMPT.format(
        max_rows=settings.MAX_ROWS,
        schema=schema_description_for_prompt(),
    )
    try:
        resp = _llm().invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=state["question"]),
        ])
        sql = resp.content.strip()
        # strip accidental code fences
        sql = re.sub(r"^```sql\s*|\s*```$", "", sql, flags=re.IGNORECASE).strip()
        sql = sql.rstrip(";").strip()
        state["sql"] = sql
    except Exception as e:
        state["error"] = f"LLM error: {e}"
    return state


def node_guard(state: QueryState) -> QueryState:
    if state.get("error"):
        return state
    allowed, reason = validate_sql(state["sql"])
    state["valid"] = allowed
    state["guard_reason"] = reason
    if not allowed:
        state["error"] = f"Query rejected by guard: {reason}"
    return state


def build_pipeline():
    g = StateGraph(QueryState)
    g.add_node("generate_sql", node_generate_sql)
    g.add_node("guard", node_guard)
    g.set_entry_point("generate_sql")
    g.add_edge("generate_sql", "guard")
    g.add_edge("guard", END)
    return g.compile()


_PIPELINE = None


def generate_validated_sql(question: str, role: str) -> QueryState:
    """Run the pipeline up to (and including) the guard. Execution happens separately
    so scoping can be applied between guard and execution."""
    global _PIPELINE
    if _PIPELINE is None:
        _PIPELINE = build_pipeline()
    state: QueryState = {
        "question": question, "role": role,
        "sql": None, "valid": None, "guard_reason": None, "error": None,
    }
    return _PIPELINE.invoke(state)
