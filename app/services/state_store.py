import json
import time
from typing import Any

from app.config import COURSERA_TEACH_URL, STATE_FILE


def _make_step(
    step_id: str,
    action: str,
    title: str,
    description: str,
    params: dict[str, Any],
    pre_done: bool = False,
    pre_done_msg: str = "Already present in existing Coursera course.",
) -> dict[str, Any]:
    return {
        "id": step_id,
        "action": action,
        "title": title,
        "description": description,
        "params": params,
        "status": "done" if pre_done else "pending",
        "lastResult": (
            {"mode": "existing", "message": pre_done_msg, "timestamp": time.strftime("%H:%M:%S")}
            if pre_done
            else None
        ),
        "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S") if pre_done else None,
    }


def build_course_plan(raw_course: dict[str, Any], existing_course_mode: bool = False) -> dict[str, Any]:
    """Convert raw course/TOC data into a granular, step-by-step Coursera automation plan."""
    course_name = raw_course.get("courseraName") or raw_course.get("name") or "Untitled Course"
    coursera_url = raw_course.get("courseUrl") or COURSERA_TEACH_URL
    modules_in = raw_course.get("modules", [])
    total_modules = len(modules_in)

    course_steps = [
        _make_step(
            "course_browser",
            "launch_browser",
            "Launch Coursera Browser Session",
            "Open persistent Chromium profile so you can sign in to Coursera Educator Admin.",
            {"url": coursera_url, "safetyLock": ["Live", "Pending"]},
            pre_done=existing_course_mode,
            pre_done_msg=f"Connected to existing course at {coursera_url}.",
        ),
        _make_step(
            "course_create",
            "create_course",
            "Create Course & Public Session",
            f"Create '{course_name}' (Public -> Create New -> Session = Course Name -> Build manually).",
            {"courseName": course_name, "sessionName": course_name, "visibility": "Public"},
            pre_done=existing_course_mode,
        ),
        _make_step(
            "course_shell",
            "build_shell",
            "Build Module & Lesson Shell",
            f"Create {total_modules} modules and all lesson placeholders from TOC.",
            {
                "moduleCount": total_modules,
                "modules": [
                    {
                        "name": m.get("name", f"Module {idx + 1}"),
                        "lessons": [l.get("name", f"Lesson {idx + 1}.{l_idx + 1}") for l_idx, l in enumerate(m.get("lessons", []))],
                    }
                    for idx, m in enumerate(modules_in)
                ],
            },
            pre_done=existing_course_mode,
        ),
    ]

    modules_out = []
    for m_idx, mod in enumerate(modules_in):
        m_num = m_idx + 1
        is_last_module = m_idx == total_modules - 1
        mod_name = mod.get("name", f"Module {m_num}")
        mod_desc = mod.get("description", "")
        raw_los = mod.get("learningObjectives", [])
        cleaned_los = [lo.split(":", 1)[-1].strip() for lo in raw_los if lo.strip()]
        reversed_los = list(reversed(cleaned_los))

        mod_steps = [
            _make_step(
                f"m{m_num}_meta",
                "fill_module_meta",
                "Fill Module Description & Learning Objectives",
                f"Paste module description and add {len(reversed_los)} learning objectives in reverse order.",
                {
                    "moduleIndex": m_num,
                    "moduleName": mod_name,
                    "description": mod_desc,
                    "learningObjectivesReversed": reversed_los,
                },
            )
        ]

        lessons_in = mod.get("lessons", [])
        total_lessons = len(lessons_in)
        lessons_out = []

        for l_idx, les in enumerate(lessons_in):
            l_num = l_idx + 1
            is_first_course_lesson = m_idx == 0 and l_idx == 0
            is_last_lesson_of_module = l_idx == total_lessons - 1
            is_intro_only = bool(les.get("isIntroOnly", False))
            les_name = les.get("name", f"Lesson {m_num}.{l_num}")
            videos = les.get("videos", [])
            lead_videos = [v for v in videos if v.get("leadMessage")]

            lesson_steps = []

            if lead_videos:
                lesson_steps.append(
                    _make_step(
                        f"m{m_num}_l{l_num}_lead",
                        "merge_lead_messages",
                        f"Merge Lead Messages ({len(lead_videos)} video{'s' if len(lead_videos) > 1 else ''})",
                        "Append silent lead message clip to the end of tagged videos using FFmpeg.",
                        {"moduleIndex": m_num, "lessonIndex": l_num, "videos": lead_videos},
                    )
                )

            lesson_steps.append(
                _make_step(
                    f"m{m_num}_l{l_num}_videos",
                    "upload_videos",
                    f"Upload & Map Videos ({len(videos)})",
                    "Upload lesson videos to Asset Library, map each to its placeholder, and publish.",
                    {
                        "moduleIndex": m_num,
                        "lessonIndex": l_num,
                        "lessonName": les_name,
                        "addCourseSyllabusReading": is_first_course_lesson,
                        "videos": videos,
                    },
                    pre_done=existing_course_mode,
                    pre_done_msg="Videos already uploaded on Coursera.",
                )
            )

            if not is_intro_only:
                q_count = 3 if (total_modules == 1 and len(videos) <= 2) else 5
                lesson_steps.append(
                    _make_step(
                        f"m{m_num}_l{l_num}_practice",
                        "create_practice",
                        f"Generate Practice Assessment ({q_count} MCQs)",
                        f"Create 'Quiz on {les_name}' (15 min, Unlimited, 50% pass), generate buffer, trim to 4 options/Q.",
                        {
                            "moduleIndex": m_num,
                            "lessonIndex": l_num,
                            "title": f"Quiz on {les_name}",
                            "timeMinutes": 15,
                            "attempts": "Unlimited",
                            "passingThreshold": 50,
                            "questionCount": q_count,
                            "generateBuffer": q_count + 3,
                        },
                        pre_done=False,
                    )
                )

            if is_last_lesson_of_module:
                if is_last_module:
                    comp_type = "Graded Role Play (AI-Graded)"
                elif m_num % 2 == 1:
                    comp_type = "Dialogue"
                else:
                    comp_type = "Role Play"

                lesson_steps.append(
                    _make_step(
                        f"m{m_num}_l{l_num}_interactive",
                        "create_interactive",
                        f"Add {comp_type}",
                        f"Add {comp_type} component in the final lesson of Module {m_num}.",
                        {
                            "moduleIndex": m_num,
                            "lessonIndex": l_num,
                            "componentType": comp_type,
                            "moduleName": mod_name,
                        },
                        pre_done=False,
                    )
                )

                graded_count = 10 if total_modules == 1 and len(videos) <= 2 else 15
                lesson_steps.append(
                    _make_step(
                        f"m{m_num}_l{l_num}_graded",
                        "create_graded",
                        f"Generate Graded Assessment ({graded_count} MCQs)",
                        f"Create Graded Assessment for Module {m_num} (90 min, 3 attempts, 8-23 range, 50% pass).",
                        {
                            "moduleIndex": m_num,
                            "lessonIndex": l_num,
                            "moduleName": mod_name,
                            "timeMinutes": 90,
                            "attemptLimit": 3,
                            "timeRange": "8-23",
                            "passingThreshold": 50,
                            "questionCount": graded_count,
                            "generateBuffer": graded_count + 3,
                        },
                        pre_done=False,
                    )
                )

                lesson_steps.append(
                    _make_step(
                        f"m{m_num}_l{l_num}_aigraded",
                        "generate_ai_graded",
                        "Add AI-Graded Questions & Clean Rubrics (5 Practice + 3 Graded)",
                        "Generate scenario questions, pick 1 rubric, set points 0-3, strip 'Absent:'/'Proficient:' labels.",
                        {
                            "moduleIndex": m_num,
                            "lessonIndex": l_num,
                            "courseName": course_name,
                            "moduleName": mod_name,
                            "practiceAiCount": 5,
                            "gradedAiCount": 3,
                            "rubricPoints": [0, 1, 2, 3],
                        },
                        pre_done=False,
                    )
                )

            lessons_out.append(
                {
                    "id": f"m{m_num}_l{l_num}",
                    "lessonNumber": l_num,
                    "name": les_name,
                    "description": les.get("description", ""),
                    "isFirstCourseLesson": is_first_course_lesson,
                    "isLastLessonOfModule": is_last_lesson_of_module,
                    "isIntroOnly": is_intro_only,
                    "readings": les.get("readings", []),
                    "videos": videos,
                    "contentItems": les.get("contentItems", []),
                    "hasPractice": bool(les.get("hasPractice")),
                    "hasGraded": bool(les.get("hasGraded")),
                    "hasInteractive": bool(les.get("hasInteractive")),
                    "hasAiGraded": bool(les.get("hasAiGraded")),
                    "steps": lesson_steps,
                }
            )

        modules_out.append(
            {
                "id": f"m{m_num}",
                "moduleNumber": m_num,
                "name": mod_name,
                "description": mod_desc,
                "duration": mod.get("duration", ""),
                "learningObjectivesCount": mod.get("learningObjectivesCount", len(cleaned_los)),
                "learningObjectives": cleaned_los,
                "incompleteScan": bool(mod.get("incompleteScan", False)),
                "steps": mod_steps,
                "lessons": lessons_out,
            }
        )

    final_steps = [
        _make_step(
            "course_audit",
            "self_review_audit",
            "Final Self-Review & Zero-Draft Audit",
            "Verify zero 'Draft in progress' items, auto-generated subtitles on all videos, and checklist counts.",
            {"courseName": course_name},
        )
    ]

    # Compute accurate course-wide content summary
    summary = {
        "totalModules": len(modules_out),
        "incompleteModules": sum(1 for m in modules_out if m.get("incompleteScan")),
        "totalLessons": 0,
        "totalItems": 0,
        "videos": 0,
        "readings": 0,
        "practiceAssignments": 0,
        "gradedAssignments": 0,
        "interactiveItems": 0,
        "otherItems": 0,
        "publishedItems": 0,
        "unpublishedItems": 0,
    }
    for m in modules_out:
        for l in m.get("lessons", []):
            summary["totalLessons"] += 1
            items = l.get("contentItems", [])
            if items:
                for it in items:
                    summary["totalItems"] += 1
                    t = (it.get("type") or "").lower()
                    if t == "video":
                        summary["videos"] += 1
                    elif t == "reading":
                        summary["readings"] += 1
                    elif t in {"practice assignment", "quiz"}:
                        summary["practiceAssignments"] += 1
                    elif t == "graded assignment":
                        summary["gradedAssignments"] += 1
                    elif t in {"dialogue", "role play", "graded role play"}:
                        summary["interactiveItems"] += 1
                    else:
                        summary["otherItems"] += 1

                    ps = (it.get("publicationStatus") or "").lower()
                    if ps == "published":
                        summary["publishedItems"] += 1
                    else:
                        summary["unpublishedItems"] += 1
            else:
                summary["videos"] += len(l.get("videos", []))
                summary["readings"] += len(l.get("readings", []))

    return {
        "courseName": course_name,
        "existingName": raw_course.get("existingName", course_name),
        "status": raw_course.get("courseStatus", "Draft" if existing_course_mode else "New"),
        "askPermission": True,
        "config": {
            "courseraUrl": coursera_url,
            "leadClipPath": "",
            "videoBaseDir": "",
        },
        "summary": summary,
        "courseSteps": course_steps,
        "modules": modules_out,
        "finalSteps": final_steps,
        "logs": [],
    }


def load_state() -> dict[str, Any] | None:
    if not STATE_FILE.exists():
        return None
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any]) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def clear_state() -> None:
    if STATE_FILE.exists():
        STATE_FILE.unlink()


def find_step(state: dict[str, Any], step_id: str) -> dict[str, Any] | None:
    for s in state.get("courseSteps", []):
        if s["id"] == step_id:
            return s
    for m in state.get("modules", []):
        for s in m.get("steps", []):
            if s["id"] == step_id:
                return s
        for l in m.get("lessons", []):
            for s in l.get("steps", []):
                if s["id"] == step_id:
                    return s
    for s in state.get("finalSteps", []):
        if s["id"] == step_id:
            return s
    return None
