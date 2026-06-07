import time
import uuid
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.auth import get_principal
from app.pipeline import generate_validated_sql
from app.executor import run_select
from app.audit import audit_log
from app.scoping import (
    ensure_doctor_views,
    scope_query_for_doctor,
    scope_query_for_admin,
)

app = FastAPI(title="Clinic Read-Only MCP Query Server", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    question: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/mcp/tools")
def list_tools(principal: dict = Depends(get_principal)):
    return {
        "tools": [{
            "name": "query_clinic",
            "description": "Ask a read-only question in natural language about patients and assessments.",
            "input_schema": {"question": "string"},
        }]
    }


@app.post("/mcp/call")
async def call_tool(
    body: QueryRequest,
    request: Request,
    principal: dict = Depends(get_principal),
):
    start = time.time()
    req_id = str(uuid.uuid4())
    role = principal["role"]
    user_id = principal["user_id"]

    entry = {
        "request_id": req_id,
        "role": role,
        "user_id": user_id,
        "client": request.client.host if request.client else "unknown",
        "question": body.question[:500],
        "timestamp": time.time(),
        "steps": [],
    }

    # 1) NL -> SQL + guard
    state = generate_validated_sql(body.question, role)
    entry["generated_sql"] = state.get("sql")
    entry["guard_reason"] = state.get("guard_reason")

    if state.get("error"):
        entry["steps"].append({"step": "rejected", "reason": state["error"]})
        audit_log(entry)
        raise HTTPException(status_code=400, detail=state["error"])

    sql = state["sql"]

    # 2) Apply role scoping. Both roles are rewritten onto the read-only v_* views, since
    #    clinic_readonly has no base-table grants. Doctors additionally get row-level
    #    scoping via per-doctor views; admins see all rows.
    try:
        if role == "doctor":
            ensure_doctor_views(user_id)               # create/refresh per-doctor views
            sql = scope_query_for_doctor(sql, user_id) # rewrite tables -> per-doctor views
            entry["steps"].append({"step": "scoped_for_doctor"})
        else:  # admin
            sql = scope_query_for_admin(sql)           # rewrite tables -> shared v_* views
            entry["steps"].append({"step": "scoped_for_admin"})
        entry["scoped_sql"] = sql
    except Exception as e:
        entry["steps"].append({"step": "scoping_error", "error": str(e)})
        audit_log(entry)
        raise HTTPException(status_code=500, detail=f"Scoping error: {e}")

    # 3) Execute read-only
    try:
        result = await run_select(sql)
        entry["row_count"] = result["row_count"]
        entry["steps"].append({"step": "executed"})
        entry["exec_time_ms"] = (time.time() - start) * 1000.0
        audit_log(entry)
        return {
            "request_id": req_id,
            "question": body.question,
            "sql": state["sql"],          # show the model's SQL (pre-scoping) to the user
            "columns": result["columns"],
            "rows": result["rows"],
            "row_count": result["row_count"],
            "exec_time_ms": entry["exec_time_ms"],
        }
    except Exception as e:
        entry["steps"].append({"step": "execution_error", "error": str(e)})
        audit_log(entry)
        raise HTTPException(status_code=500, detail=f"Execution error: {e}")
