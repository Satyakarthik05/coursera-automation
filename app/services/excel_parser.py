import csv
import io
import json
from pathlib import Path
from typing import Any

import openpyxl


def _read_xlsx_rows(raw_bytes: bytes) -> list[dict[str, str]]:
    """Read the first worksheet of an .xlsx/.xlsm file using openpyxl."""
    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h or "").strip() for h in rows[0]]
    return [
        {headers[i]: str(row[i] or "").strip() for i in range(len(headers)) if i < len(row)}
        for row in rows[1:]
        if any(cell is not None and str(cell).strip() for cell in row)
    ]


def parse_toc_file(filename: str, raw_bytes: bytes) -> dict[str, Any]:
    """Parse JSON, CSV, or XLSX/XLSM into a normalized raw_course dict."""
    ext = Path(filename).suffix.lower()
    if ext == ".json":
        data = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(data, dict) or not data.get("modules"):
            raise ValueError("JSON TOC must contain a 'modules' list.")
        return data

    if ext == ".csv":
        text = raw_bytes.decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
    elif ext in {".xlsx", ".xlsm"}:
        rows = _read_xlsx_rows(raw_bytes)
    else:
        raise ValueError(f"Unsupported file type: {ext}. Upload .xlsx, .xlsm, .csv, or .json.")

    if not rows:
        raise ValueError("No rows found in uploaded TOC file.")

    def pick(row: dict[str, str], *keys: str) -> str:
        lowered = {k.lower().strip(): v for k, v in row.items() if k}
        for k in keys:
            if k in lowered and lowered[k]:
                return lowered[k].strip()
        return ""

    course_name = pick(rows[0], "coursera name", "course name", "course", "courseraname")
    if not course_name:
        course_name = Path(filename).stem

    modules_map: dict[str, dict[str, Any]] = {}

    for row in rows:
        mod_name = pick(row, "module name", "module", "modulename") or "Module 1"
        les_name = pick(row, "lesson name", "lesson", "lessonname") or "Lesson 1"
        vid_title = pick(row, "video name", "video title", "video", "videoname")
        vid_path = pick(row, "video path", "file path", "path", "filepath")
        mod_desc = pick(row, "module description", "description")
        lo_raw = pick(row, "learning objectives", "learning objective", "los")
        lead_flag = pick(row, "lead message", "lead", "leadmessage").lower() in {"yes", "true", "1", "y"}
        intro_flag = pick(row, "intro only", "isintroonly", "intro").lower() in {"yes", "true", "1", "y"}

        if mod_name not in modules_map:
            los = [x.strip() for x in lo_raw.split("|") if x.strip()] if lo_raw else []
            modules_map[mod_name] = {
                "name": mod_name,
                "description": mod_desc,
                "learningObjectives": los,
                "lessons_map": {},
            }

        lmap = modules_map[mod_name]["lessons_map"]
        if les_name not in lmap:
            lmap[les_name] = {"name": les_name, "isIntroOnly": intro_flag, "videos": []}

        if vid_title or vid_path:
            lmap[les_name]["videos"].append(
                {
                    "title": vid_title or Path(vid_path).stem,
                    "filePath": vid_path,
                    "leadMessage": lead_flag,
                }
            )

    modules_list = [
        {
            "name": mod["name"],
            "description": mod["description"],
            "learningObjectives": mod["learningObjectives"],
            "lessons": list(mod["lessons_map"].values()),
        }
        for mod in modules_map.values()
    ]

    return {"courseraName": course_name, "existingName": course_name, "modules": modules_list}
