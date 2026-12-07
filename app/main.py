import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import FRONTEND_DIR, PORT
from app.models import (
    ImportExistingCourseRequest,
    ScanCoursesRequest,
    SettingsUpdate,
    StepResetRequest,
    StepRunRequest,
)
from app.services.browser_manager import browser_manager
from app.services.coursera_bot import execute_step, list_existing_courses, scrape_existing_course
from app.services.excel_parser import parse_toc_file
from app.services.state_store import (
    build_course_plan,
    clear_state,
    find_step,
    load_state,
    save_state,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    if browser_manager.is_open():
        browser_manager.close()


app = FastAPI(title="Coursera Automation Studio", version="2.0.0", lifespan=lifespan)

app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/api/health")
def health():
    return {"ok": True, "port": PORT, "browserOpen": browser_manager.is_open()}


@app.get("/api/state")
def get_state():
    return {"ok": True, "state": load_state()}


@app.post("/api/import-toc")
async def import_toc(file: UploadFile = File(...)):
    try:
        raw_bytes = await file.read()
        raw_course = parse_toc_file(file.filename or "toc.xlsx", raw_bytes)
        state = build_course_plan(raw_course)
        state["logs"].append(f"[{time.strftime('%H:%M:%S')}] Imported TOC from {file.filename}.")
        save_state(state)
        return {"ok": True, "state": state}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/clear-state")
def reset_all_state():
    clear_state()
    return {"ok": True, "state": None}


@app.post("/api/coursera/courses")
def scan_coursera_courses(payload: ScanCoursesRequest):
    try:
        courses = list_existing_courses(payload.courseraUrl, payload.searchQuery)
        return {"ok": True, "courses": courses}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/coursera/import-course")
def import_existing_coursera_course(payload: ImportExistingCourseRequest):
    try:
        raw_course = scrape_existing_course(payload.courseUrl, payload.courseTitle)
        state = build_course_plan(raw_course, existing_course_mode=True)
        state["logs"].append(
            f"[{time.strftime('%H:%M:%S')}] Imported existing Coursera course '{state['courseName']}' "
            f"({len(state['modules'])} modules). Ready to automate assignments."
        )
        save_state(state)
        return {"ok": True, "state": state}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/settings")
def update_settings(payload: SettingsUpdate):
    state = load_state()
    if not state:
        raise HTTPException(status_code=400, detail="Import a TOC file before updating course settings.")

    if payload.askPermission is not None:
        state["askPermission"] = payload.askPermission

    cfg = state.setdefault("config", {})
    if payload.courseraUrl is not None:
        cfg["courseraUrl"] = payload.courseraUrl.strip()
        for s in state.get("courseSteps", []):
            if s.get("action") == "launch_browser":
                s["params"]["url"] = cfg["courseraUrl"]
    if payload.leadClipPath is not None:
        cfg["leadClipPath"] = payload.leadClipPath.strip()
    if payload.videoBaseDir is not None:
        cfg["videoBaseDir"] = payload.videoBaseDir.strip()

    save_state(state)
    return {"ok": True, "state": state}


@app.post("/api/run-step")
def run_step(payload: StepRunRequest):
    state = load_state()
    if not state:
        raise HTTPException(status_code=400, detail="No active course plan loaded. Import a TOC file first.")
    if state.get("askPermission", True) and not payload.approved:
        raise HTTPException(status_code=403, detail="Explicit user permission is required before running this step.")
    if state.get("status") in {"Live", "Pending"}:
        raise HTTPException(status_code=403, detail=f"Safety Lock: Cannot automate course in '{state['status']}' status.")

    step = find_step(state, payload.stepId)
    if not step:
        raise HTTPException(status_code=404, detail=f"Step not found: {payload.stepId}")

    try:
        res = execute_step(step, state)
    except Exception as exc:
        state.setdefault("logs", []).append(f"[{time.strftime('%H:%M:%S')}] [ERROR] {step['title']}: {exc}")
        save_state(state)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    step["status"] = "done"
    step["lastResult"] = res
    step["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    state.setdefault("logs", []).append(f"[{res['timestamp']}] [LIVE] {step['title']}: {res['message']}")
    save_state(state)
    return {"ok": True, "step": step, "state": state}


@app.post("/api/reset-step")
def reset_step(payload: StepResetRequest):
    state = load_state()
    if not state:
        raise HTTPException(status_code=400, detail="No active course plan loaded.")
    step = find_step(state, payload.stepId)
    if not step:
        raise HTTPException(status_code=404, detail=f"Step not found: {payload.stepId}")

    step["status"] = "pending"
    step["lastResult"] = None
    step["updatedAt"] = None
    save_state(state)
    return {"ok": True, "state": state}
