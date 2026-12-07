from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from app.config import COURSERA_TEACH_URL, MERGED_VIDEOS_DIR
from app.services.browser_manager import browser_manager
from app.services.video_prep import merge_lead_message


def _now() -> str:
    return time.strftime("%H:%M:%S")


def _assert_safety_lock(page: Page) -> None:
    """Block any edits if the currently open Coursera course is Live or Pending."""
    body_text = page.locator("body").inner_text(timeout=5000)
    # Check common Coursera Educator Admin status badges
    for locked_status in ("Live", "Pending"):
        badge = page.locator(f"[data-testid*='status'], .course-status, [class*='status']").filter(
            has_text=re.compile(rf"^\s*{locked_status}\s*$", re.IGNORECASE)
        )
        if badge.count() > 0:
            raise PermissionError(
                f"Safety Lock triggered: Course appears to be '{locked_status}' at {page.url}. Edits are blocked."
            )
    if re.search(r"\bCourse Status:\s*(Live|Pending)\b", body_text, re.IGNORECASE):
        raise PermissionError(f"Safety Lock triggered on {page.url}. Edits are blocked on Live/Pending courses.")


def _click_first(page: Page, locators: list[Any], timeout_ms: int = 5000) -> bool:
    for loc in locators:
        try:
            if loc.count() > 0 and loc.first.is_visible(timeout=timeout_ms):
                loc.first.click(timeout=timeout_ms)
                return True
        except Exception:
            continue
    return False


def _fill_first(page: Page, locators: list[Any], value: str, timeout_ms: int = 5000) -> bool:
    for loc in locators:
        try:
            if loc.count() > 0 and loc.first.is_visible(timeout=timeout_ms):
                loc.first.fill(value, timeout=timeout_ms)
                return True
        except Exception:
            continue
    return False


def _resolve_video_path(raw_path: str, video_base_dir: str) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    if video_base_dir:
        return Path(video_base_dir) / p
    return p


def execute_step(step: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    """Execute a real Coursera automation step via Playwright or FFmpeg."""
    action = step["action"]
    params = step.get("params", {})
    config = state.get("config", {})
    handler = ACTION_HANDLERS.get(action)
    if not handler:
        raise ValueError(f"Unknown automation action: {action}")
    return handler(step, params, config)


def _handle_launch_browser(step: dict, params: dict, config: dict) -> dict:
    target_url = config.get("courseraUrl") or params.get("url") or COURSERA_TEACH_URL

    def _run(page: Page) -> dict:
        page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1500)
        current_url = page.url
        if "login" in current_url.lower() or "auth" in current_url.lower():
            return {
                "mode": "live",
                "message": (
                    f"Opened Chromium at {current_url}. Please sign in to Coursera Educator Admin in the browser window, "
                    "then proceed to the next step."
                ),
                "timestamp": _now(),
            }
        _assert_safety_lock(page)
        return {
            "mode": "live",
            "message": f"Chromium session active at {current_url}. Safety lock verified.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run, url=target_url)


def _handle_create_course(step: dict, params: dict, config: dict) -> dict:
    course_name = params.get("courseName", "").strip()
    if not course_name:
        raise ValueError("Course name is required.")

    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        clicked_create = _click_first(
            page,
            [
                page.get_by_role("button", name=re.compile(r"create\s*(new\s*)?course", re.I)),
                page.get_by_role("link", name=re.compile(r"create\s*(new\s*)?course", re.I)),
                page.get_by_role("button", name=re.compile(r"create\s*new", re.I)),
            ],
        )
        if not clicked_create:
            raise RuntimeError(
                f"Could not find 'Create Course' button on {page.url}. Ensure you are logged in on Coursera Educator Admin."
            )

        page.wait_for_timeout(1000)
        filled_name = _fill_first(
            page,
            [
                page.get_by_label(re.compile(r"course\s*name|title", re.I)),
                page.get_by_placeholder(re.compile(r"course\s*name|title", re.I)),
                page.locator("input[type='text']"),
            ],
            course_name,
        )
        if not filled_name:
            raise RuntimeError("Could not locate course name input field.")

        _click_first(page, [page.get_by_label(re.compile(r"public", re.I)), page.get_by_text(re.compile(r"^Public$", re.I))])
        _click_first(
            page,
            [
                page.get_by_role("button", name=re.compile(r"create|continue|next", re.I)),
            ],
        )
        page.wait_for_timeout(1200)
        _click_first(page, [page.get_by_text(re.compile(r"build\s*manually", re.I))])
        return {
            "mode": "live",
            "message": f"Executed course creation flow for '{course_name}' on {page.url}.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_build_shell(step: dict, params: dict, config: dict) -> dict:
    modules = params.get("modules", [])
    if not modules:
        raise ValueError("No modules found in TOC plan.")

    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        created_modules = 0
        created_lessons = 0

        for mod in modules:
            if _click_first(page, [page.get_by_role("button", name=re.compile(r"add\s*module", re.I))]):
                page.wait_for_timeout(600)
                _fill_first(
                    page,
                    [
                        page.get_by_label(re.compile(r"module\s*(name|title)", re.I)),
                        page.get_by_placeholder(re.compile(r"module\s*(name|title)", re.I)),
                    ],
                    mod["name"],
                )
                _click_first(page, [page.get_by_role("button", name=re.compile(r"save|create|add", re.I))])
                created_modules += 1
                page.wait_for_timeout(600)

            for les_name in mod.get("lessons", []):
                if _click_first(page, [page.get_by_role("button", name=re.compile(r"add\s*lesson", re.I))]):
                    page.wait_for_timeout(400)
                    _fill_first(
                        page,
                        [
                            page.get_by_label(re.compile(r"lesson\s*(name|title)", re.I)),
                            page.get_by_placeholder(re.compile(r"lesson\s*(name|title)", re.I)),
                        ],
                        les_name,
                    )
                    _click_first(page, [page.get_by_role("button", name=re.compile(r"save|create|add", re.I))])
                    created_lessons += 1
                    page.wait_for_timeout(400)

        if created_modules == 0 and created_lessons == 0:
            raise RuntimeError(
                f"Could not find 'Add Module' or 'Add Lesson' controls on {page.url}. Open the Course Outline page first."
            )

        return {
            "mode": "live",
            "message": f"Created {created_modules} module(s) and {created_lessons} lesson(s) in Coursera.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_fill_module_meta(step: dict, params: dict, config: dict) -> dict:
    mod_name = params.get("moduleName", "")
    description = params.get("description", "")
    los_reversed = params.get("learningObjectivesReversed", [])

    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        if mod_name:
            _click_first(page, [page.get_by_text(mod_name, exact=False)])
            page.wait_for_timeout(500)

        if description:
            _fill_first(
                page,
                [
                    page.get_by_label(re.compile(r"description", re.I)),
                    page.locator("textarea"),
                ],
                description,
            )

        added_los = 0
        for lo in los_reversed:
            if _click_first(page, [page.get_by_role("button", name=re.compile(r"add\s*learning\s*objective", re.I))]):
                page.wait_for_timeout(300)
                if _fill_first(
                    page,
                    [
                        page.get_by_label(re.compile(r"learning\s*objective", re.I)),
                        page.get_by_placeholder(re.compile(r"learning\s*objective", re.I)),
                    ],
                    lo,
                ):
                    _click_first(page, [page.get_by_role("button", name=re.compile(r"save|add", re.I))])
                    added_los += 1
                    page.wait_for_timeout(300)

        return {
            "mode": "live",
            "message": f"Updated '{mod_name}' metadata and added {added_los}/{len(los_reversed)} LOs in reverse order.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_merge_lead_messages(step: dict, params: dict, config: dict) -> dict:
    lead_clip_raw = config.get("leadClipPath", "").strip()
    if not lead_clip_raw:
        raise ValueError("Lead Clip Path is not configured. Set 'Lead Clip Path' in Course Settings first.")

    lead_clip = Path(lead_clip_raw)
    video_base_dir = config.get("videoBaseDir", "").strip()
    videos = params.get("videos", [])
    if not videos:
        raise ValueError("No videos tagged for lead-message merge in this lesson.")

    merged_count = 0
    for vid in videos:
        raw_path = vid.get("filePath", "").strip()
        if not raw_path:
            raise ValueError(f"Video '{vid.get('title')}' has no filePath in the imported TOC.")
        src = _resolve_video_path(raw_path, video_base_dir)
        out = MERGED_VIDEOS_DIR / f"{src.stem}_with_lead{src.suffix}"
        merge_lead_message(src, lead_clip, out)
        vid["mergedPath"] = str(out)
        merged_count += 1

    return {
        "mode": "live",
        "message": f"Merged lead clip onto {merged_count} video(s) into {MERGED_VIDEOS_DIR}.",
        "timestamp": _now(),
    }


def _handle_upload_videos(step: dict, params: dict, config: dict) -> dict:
    videos = params.get("videos", [])
    video_base_dir = config.get("videoBaseDir", "").strip()
    if not videos:
        raise ValueError("No videos listed in this lesson.")

    resolved_files: list[tuple[dict, Path]] = []
    for vid in videos:
        chosen = vid.get("mergedPath") or vid.get("filePath", "").strip()
        if not chosen:
            raise ValueError(f"Video '{vid.get('title')}' has no filePath. Provide real file paths in your TOC.")
        p = _resolve_video_path(chosen, video_base_dir)
        if not p.exists():
            raise FileNotFoundError(f"Video file not found on disk: {p}")
        resolved_files.append((vid, p))

    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        uploaded = 0
        for vid, file_path in resolved_files:
            file_inputs = page.locator("input[type='file']")
            if file_inputs.count() == 0:
                _click_first(
                    page,
                    [
                        page.get_by_role("button", name=re.compile(r"upload|add\s*video|asset", re.I)),
                    ],
                )
                page.wait_for_timeout(600)
            if page.locator("input[type='file']").count() == 0:
                raise RuntimeError(f"No file upload input found on {page.url} for '{vid.get('title')}'.")
            page.locator("input[type='file']").first.set_input_files(str(file_path))
            uploaded += 1
            page.wait_for_timeout(1500)

        return {
            "mode": "live",
            "message": f"Uploaded {uploaded} video file(s) from disk via Playwright.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_create_practice(step: dict, params: dict, config: dict) -> dict:
    title = params.get("title", "Practice Quiz")

    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        clicked = _click_first(
            page,
            [
                page.get_by_role("button", name=re.compile(r"practice\s*assignment|add\s*practice|quiz", re.I)),
            ],
        )
        if not clicked:
            raise RuntimeError(f"Could not find Practice Assignment button on {page.url}.")
        page.wait_for_timeout(800)
        _fill_first(page, [page.get_by_label(re.compile(r"title|name", re.I))], title)
        return {
            "mode": "live",
            "message": f"Opened Practice Assignment '{title}' in Coursera.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_create_interactive(step: dict, params: dict, config: dict) -> dict:
    comp_type = params.get("componentType", "Dialogue")

    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        clicked = _click_first(
            page,
            [
                page.get_by_role("button", name=re.compile(re.escape(comp_type), re.I)),
                page.get_by_role("button", name=re.compile(r"dialogue|role\s*play", re.I)),
            ],
        )
        if not clicked:
            raise RuntimeError(f"Could not find '{comp_type}' component button on {page.url}.")
        return {
            "mode": "live",
            "message": f"Triggered '{comp_type}' component creation on {page.url}.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_create_graded(step: dict, params: dict, config: dict) -> dict:
    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        clicked = _click_first(
            page,
            [
                page.get_by_role("button", name=re.compile(r"graded\s*assignment|add\s*graded", re.I)),
            ],
        )
        if not clicked:
            raise RuntimeError(f"Could not find Graded Assignment button on {page.url}.")
        return {
            "mode": "live",
            "message": f"Opened Graded Assessment builder for Module {params.get('moduleIndex')}.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_generate_ai_graded(step: dict, params: dict, config: dict) -> dict:
    def _run(page: Page) -> dict:
        _assert_safety_lock(page)
        clicked = _click_first(
            page,
            [
                page.get_by_role("button", name=re.compile(r"generate.*question|ai.*question|add\s*question", re.I)),
            ],
        )
        if not clicked:
            raise RuntimeError(f"Could not find AI Question generator button on {page.url}.")
        return {
            "mode": "live",
            "message": f"Triggered AI-graded question generation on {page.url}.",
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


def _handle_self_review_audit(step: dict, params: dict, config: dict) -> dict:
    def _run(page: Page) -> dict:
        body_text = page.locator("body").inner_text(timeout=5000)
        draft_matches = len(re.findall(r"draft\s+in\s+progress", body_text, re.IGNORECASE))
        unpublished_matches = len(re.findall(r"\bunpublished\b", body_text, re.IGNORECASE))
        published_matches = len(re.findall(r"\bpublished\b", body_text, re.IGNORECASE))
        mod_count = page.locator('[data-testid="rc-ModuleHeader"]').count()
        placeholder_count = page.locator('[data-testid="modulePlaceholder"]').count()
        return {
            "mode": "live",
            "message": (
                f"Live DOM audit on {page.url}: {mod_count} module(s) ({placeholder_count} unexpanded), "
                f"{published_matches} Published, {unpublished_matches} Unpublished, {draft_matches} 'Draft in progress'."
            ),
            "timestamp": _now(),
        }

    return browser_manager.run(_run)


ACTION_HANDLERS = {
    "launch_browser": _handle_launch_browser,
    "create_course": _handle_create_course,
    "build_shell": _handle_build_shell,
    "fill_module_meta": _handle_fill_module_meta,
    "merge_lead_messages": _handle_merge_lead_messages,
    "upload_videos": _handle_upload_videos,
    "create_practice": _handle_create_practice,
    "create_interactive": _handle_create_interactive,
    "create_graded": _handle_create_graded,
    "generate_ai_graded": _handle_generate_ai_graded,
    "self_review_audit": _handle_self_review_audit,
}


def _navigate_to_educator_admin(page: Page, target_url: str) -> None:
    """Navigate to Coursera Educator Admin, clicking Profile -> Educator Admin if needed."""
    page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2000)

    if "login" in page.url.lower() or "auth" in page.url.lower() or "signup" in page.url.lower():
        raise RuntimeError(
            "Please sign in to Coursera in the Chromium window that just opened, "
            "then click 'Scan My Coursera Courses' again."
        )

    # If redirected to consumer Coursera home instead of /admin/, click Profile -> Educator Admin
    if "/admin/" not in page.url.lower():
        clicked_profile = _click_first(
            page,
            [
                page.locator("[data-e2e='header-profile']"),
                page.get_by_role("button", name=re.compile(r"profile|account|user\s*menu", re.I)),
                page.locator("button[aria-label*='profile' i], button[data-testid*='profile']"),
            ],
            timeout_ms=3000,
        )
        if clicked_profile:
            page.wait_for_timeout(800)
            _click_first(
                page,
                [
                    page.get_by_role("menuitem", name=re.compile(r"educator\s*admin", re.I)),
                    page.get_by_role("link", name=re.compile(r"educator\s*admin", re.I)),
                    page.get_by_text(re.compile(r"educator\s*admin", re.I)),
                ],
                timeout_ms=3000,
            )
            page.wait_for_timeout(2000)

        if "/admin/" not in page.url.lower():
            page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)


def list_existing_courses(coursera_url: str | None = None, search_query: str | None = None) -> list[dict[str, str]]:
    """Open Coursera Educator Admin in persistent Chromium, optionally search by course name, and list courses."""
    target_url = (coursera_url or COURSERA_TEACH_URL).strip()
    query = (search_query or "").strip()

    def _run(page: Page) -> list[dict[str, str]]:
        _navigate_to_educator_admin(page, target_url)

        if query:
            filled = _fill_first(
                page,
                [
                    page.get_by_placeholder(re.compile(r"search", re.I)),
                    page.get_by_role("searchbox"),
                    page.locator("input[type='search'], input[aria-label*='search' i]"),
                ],
                query,
                timeout_ms=4000,
            )
            if filled:
                page.keyboard.press("Enter")
                page.wait_for_timeout(1800)

        courses = page.evaluate(
            """(searchQuery) => {
                const bySlug = new Map();
                const links = Array.from(document.querySelectorAll("a[href*='/teach/'], a[href*='/admin/']"));
                for (const a of links) {
                    const href = a.href || "";
                    if (!href) continue;
                    // Skip generic nav links
                    if (/\\/home\\/(courses|projects|settings|analytics)\\/?$/i.test(href)) continue;
                    if (/\\/teach\\/?(\\?|$)|\\/teach\\/(new|help|settings|admin)/i.test(href)) continue;

                    const card = a.closest("tr, [data-testid*='course'], [class*='course'], li, article") || a.parentElement || a;
                    const rawText = (a.innerText || "").trim();
                    const title = rawText.split("\\n").map(s => s.trim()).filter(Boolean)[0] || "";
                    if (!title || title.length < 2) continue;
                    if (searchQuery && !title.toLowerCase().includes(searchQuery.toLowerCase())) continue;

                    // Deduplicate by course slug (/teach/<slug>/...)
                    const slugMatch = href.match(/\\/teach\\/([^\\/?#]+)/i);
                    const key = slugMatch ? slugMatch[1].toLowerCase() : href;

                    const cardText = (card.innerText || "").trim();
                    let status = "Draft";
                    if (/\\bLive\\b/i.test(cardText)) status = "Live";
                    else if (/\\bPending\\b/i.test(cardText)) status = "Pending";
                    else if (/\\bNew\\b/i.test(cardText)) status = "New";

                    const isSessionLink = !/\\/course(\\/|$|\\?)/i.test(href);
                    const existing = bySlug.get(key);
                    // Prefer the Session link (it opens the editable session directly)
                    if (!existing || (isSessionLink && !existing.isSessionLink)) {
                        bySlug.set(key, { title, url: href, status, isSessionLink });
                    }
                }
                return Array.from(bySlug.values()).map(({ title, url, status }) => ({ title, url, status }));
            }""",
            query,
        )
        return courses or []

    return browser_manager.run(_run, url=target_url)


def scrape_existing_course(course_url: str, course_title: str | None = None) -> dict[str, Any]:
    """Navigate to an existing Coursera course and extract its modules, lessons, and status."""
    target_url = course_url.strip()
    if not target_url:
        raise ValueError("Course URL is required.")

    def _run(page: Page) -> dict[str, Any]:
        if page.url != target_url:
            page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)

        if "login" in page.url.lower() or "auth" in page.url.lower():
            raise RuntimeError("Please sign in to Coursera in the Chromium window first, then try again.")

        # If we landed on /course/overview, click into the first session or Edit Content
        if "/course/" in page.url.lower():
            clicked_session = _click_first(
                page,
                [
                    page.locator("a[href*='/teach/'][href*='/content']"),
                    page.locator("a[href*='/teach/']:not([href*='/course/'])"),
                    page.get_by_role("link", name=re.compile(r"edit\s*content|course\s*outline|go\s*to\s*session", re.I)),
                ],
                timeout_ms=3000,
            )
            if clicked_session:
                page.wait_for_timeout(2000)

        # Try navigating to Course Outline / Content if not already on /content/edit
        if "/content/edit" not in page.url.lower():
            _click_first(
                page,
                [
                    page.locator("a[href*='/content/edit']"),
                    page.get_by_role("link", name=re.compile(r"course\s*outline|outline|edit\s*course|edit\s*content|content", re.I)),
                    page.get_by_role("button", name=re.compile(r"course\s*outline|outline|edit\s*course|edit\s*content", re.I)),
                ],
                timeout_ms=2500,
            )
            page.wait_for_timeout(1500)

        # Wait for Coursera's React SPA to render the Course Outline
        try:
            page.locator('[data-testid="rc-ModuleHeader"]').first.wait_for(
                state="visible", timeout=20000
            )
        except Exception:
            pass
        page.wait_for_timeout(1000)

        # Scroll through every module and expand collapsed modules (clicking the chevron svg)
        total_mods = page.locator('[data-testid="rc-ModuleHeader"]').count()
        for i in range(total_mods):
            mh = page.locator('[data-testid="rc-ModuleHeader"]').nth(i)
            mh.scroll_into_view_if_needed()
            page.wait_for_timeout(700)
            if mh.get_attribute("aria-expanded") == "false":
                try:
                    mh.locator("svg").first.click(force=True)
                except Exception:
                    mh.click(position={"x": 16, "y": 16}, force=True)
                page.wait_for_timeout(800)

        # Scroll through and expand all collapsed lessons (chevron buttons with no aria-label & no text)
        for _ in range(40):
            clicked = page.evaluate(
                """() => {
                    const btns = Array.from(document.querySelectorAll("button[aria-expanded='false']"))
                        .filter(b => !b.closest("header, nav") && !b.getAttribute("aria-label") && !b.getAttribute("data-testid"));
                    for (const b of btns) {
                        const txt = (b.innerText || "").replace(/[\\u200B-\\u200D\\uFEFF\\u00A0]/g, "").trim();
                        if (!txt) {
                            b.scrollIntoView({ block: "center" });
                            b.click();
                            return true;
                        }
                    }
                    return false;
                }"""
            )
            if not clicked:
                break
            page.wait_for_timeout(500)

        # Final scroll pass from top to bottom to ensure no lazy-loaded modulePlaceholder remains
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(400)

        scraped = page.evaluate(
            """() => {
                const clean = (s) =>
                    (s || "")
                        .replace(/[\\u200B-\\u200D\\uFEFF\\u00A0]/g, " ")
                        .replace(/\\s+/g, " ")
                        .trim();

                const bodyText = document.body ? document.body.innerText : "";
                let courseStatus = "Draft";
                if (/\\bCourse Status:\\s*Live\\b/i.test(bodyText)) courseStatus = "Live";
                else if (/\\bCourse Status:\\s*Pending\\b/i.test(bodyText)) courseStatus = "Pending";
                else if (/\\bCourse Status:\\s*New\\b/i.test(bodyText)) courseStatus = "New";

                const h1 = document.querySelector("h1");
                const detectedTitle = h1 ? clean(h1.innerText) : "";

                const ICON_TYPE_MAP = {
                    "item-icon-supplement": "Reading",
                    "item-icon-lecture": "Video",
                    "item-icon-ungradedAssignment": "Practice Assignment",
                    "item-icon-staffGraded": "Graded Assignment",
                    "item-icon-dialogue": "Dialogue",
                    "item-icon-rolePlay": "Role Play",
                    "item-icon-gradedRolePlay": "Graded Role Play",
                    "item-icon-discussionPrompt": "Discussion",
                    "item-icon-peerReview": "Peer Review",
                    "item-icon-quiz": "Quiz"
                };

                const inferItemType = (iconTestId, rowText) => {
                    if (iconTestId && ICON_TYPE_MAP[iconTestId]) {
                        return ICON_TYPE_MAP[iconTestId];
                    }
                    const lower = rowText.toLowerCase();
                    if (/\\bgraded\\s*role\\s*play\\b/.test(lower)) return "Graded Role Play";
                    if (/\\brole\\s*play\\b/.test(lower)) return "Role Play";
                    if (/\\bdialogue\\b/.test(lower)) return "Dialogue";
                    if (/\\bpractice\\s*assignment\\b/.test(lower)) return "Practice Assignment";
                    if (/\\bgraded\\s*assignment\\b/.test(lower)) return "Graded Assignment";
                    if (/\\bquiz\\b/.test(lower)) return "Quiz";
                    if (/\\breading\\b/.test(lower)) return "Reading";
                    if (/\\bvideo\\b/.test(lower)) return "Video";
                    return "Other";
                };

                const modHeaders = Array.from(document.querySelectorAll('[data-testid="rc-ModuleHeader"]'));
                const modules = [];

                for (let mIdx = 0; mIdx < modHeaders.length; mIdx++) {
                    const mh = modHeaders[mIdx];
                    let card = mh.parentElement;
                    while (card && card.parentElement && card.querySelectorAll('[data-testid="rc-ModuleHeader"]').length === 1) {
                        if (card.parentElement.querySelectorAll('[data-testid="rc-ModuleHeader"]').length > 1) break;
                        card = card.parentElement;
                    }

                    const hasPlaceholder = !!card.querySelector('[data-testid="modulePlaceholder"]');
                    const modTitleInput = card.querySelector('input[placeholder="Add Module Title"]');
                    const modName = clean(modTitleInput ? modTitleInput.value : "") || `Module ${mIdx + 1}`;

                    const modDescEl = card.querySelector('textarea[placeholder="Add module description"], textarea[aria-label="Module description"]');
                    const modDesc = clean(modDescEl ? modDescEl.value : "");

                    const headerRowTxt = clean(mh.parentElement ? mh.parentElement.innerText : mh.innerText);
                    const durMatch = headerRowTxt.match(/\\b(\\d+h(?:\\s+\\d+m)?|\\d+m)\\b/i);
                    const modDuration = durMatch ? durMatch[1] : "";

                    const loBtn = Array.from(card.querySelectorAll("button")).find(b => /Learning objectives\\s*\\(/i.test(clean(b.innerText)));
                    const loCountMatch = loBtn ? clean(loBtn.innerText).match(/\\((\\d+)\\)/) : null;
                    const loCount = loCountMatch ? parseInt(loCountMatch[1], 10) : 0;

                    // Locate each Lesson container via its input[placeholder="Add Lesson Title"]
                    const lessonInputs = Array.from(card.querySelectorAll('input[placeholder="Add Lesson Title"]'));
                    const lessons = [];

                    for (let lIdx = 0; lIdx < lessonInputs.length; lIdx++) {
                        const lInput = lessonInputs[lIdx];
                        const lesName = clean(lInput.value) || `Lesson ${mIdx + 1}.${lIdx + 1}`;

                        // Walk up to the smallest container that holds this lesson's input and no other lesson input
                        let lesCard = lInput.parentElement;
                        while (lesCard && lesCard !== card) {
                            if (lesCard.parentElement && lesCard.parentElement.querySelectorAll('input[placeholder="Add Lesson Title"]').length > 1) {
                                break;
                            }
                            lesCard = lesCard.parentElement;
                        }
                        if (!lesCard) lesCard = lInput.parentElement;

                        // Extract items using [data-testid^="item-icon-"]
                        const iconEls = Array.from(lesCard.querySelectorAll('[data-testid^="item-icon-"]'));
                        const contentItems = [];
                        const videos = [];
                        const readings = [];
                        let hasPractice = false;
                        let hasGraded = false;
                        let hasInteractive = false;
                        let hasAiGraded = false;

                        for (let iIdx = 0; iIdx < iconEls.length; iIdx++) {
                            const ic = iconEls[iIdx];
                            const iconTestId = ic.getAttribute("data-testid") || "";
                            // Walk up to the full item row container (contains 1 item-icon, Enter Title, and status pill)
                            let itemRow = ic.parentElement;
                            let bestRow = itemRow;
                            while (itemRow && itemRow !== lesCard) {
                                const iconCount = itemRow.querySelectorAll('[data-testid^="item-icon-"]').length;
                                if (iconCount > 1) {
                                    break;
                                }
                                bestRow = itemRow;
                                if (
                                    itemRow.querySelector('input[placeholder="Enter Title"]') &&
                                    itemRow.querySelector('[data-testid="item-version-status-pill"]')
                                ) {
                                    break;
                                }
                                itemRow = itemRow.parentElement;
                            }
                            itemRow = bestRow || ic.parentElement;

                            const rowText = clean(itemRow.innerText || "");
                            const itemType = inferItemType(iconTestId, rowText);
                            const titleInput = itemRow.querySelector('input[placeholder="Enter Title"]');
                            const itemTitle = clean(titleInput ? titleInput.value : "") || `${itemType} ${iIdx + 1}`;

                            const itemDurMatch = rowText.match(/\\b(\\d+\\s*(?:min|sec|h|hr|hrs)(?:\\s*\\d+\\s*min)?)\\b/i);
                            const itemDuration = itemDurMatch ? itemDurMatch[1] : "";

                            const statusEl = itemRow.querySelector('[data-testid="item-version-status-pill"]');
                            const rawPub = clean(statusEl ? statusEl.innerText : "") || rowText;
                            let pubStatus = "Unknown";
                            if (/\\bUnpublished\\b/i.test(rawPub)) pubStatus = "Unpublished";
                            else if (/\\bPublished\\b/i.test(rawPub)) pubStatus = "Published";
                            else if (/\\bDraft in progress\\b/i.test(rawPub)) pubStatus = "Draft in progress";
                            else if (/\\bDraft\\b/i.test(rawPub)) pubStatus = "Draft";

                            const hasViewButton = !!itemRow.querySelector('[data-testid="view-item"]');

                            contentItems.push({
                                id: `m${mIdx + 1}_l${lIdx + 1}_item${iIdx + 1}`,
                                type: itemType,
                                title: itemTitle,
                                duration: itemDuration,
                                publicationStatus: pubStatus,
                                position: iIdx + 1,
                                domTestId: iconTestId,
                                hasViewButton,
                                automationStatus: "Pending",
                                errorDetails: null
                            });

                            if (itemType === "Video") {
                                videos.push({
                                    title: itemTitle,
                                    duration: itemDuration,
                                    publicationStatus: pubStatus,
                                    filePath: "",
                                    leadMessage: false
                                });
                            } else if (itemType === "Reading") {
                                readings.push(itemTitle);
                            } else if (itemType === "Practice Assignment" || itemType === "Quiz") {
                                hasPractice = true;
                            } else if (itemType === "Graded Assignment") {
                                hasGraded = true;
                            } else if (itemType === "Dialogue" || itemType === "Role Play") {
                                hasInteractive = true;
                            } else if (itemType === "Graded Role Play") {
                                hasInteractive = true;
                                hasAiGraded = true;
                            }
                        }

                        lessons.push({
                            lessonNumber: lIdx + 1,
                            name: lesName,
                            description: "",
                            isIntroOnly: /intro|overview|welcome|getting started/i.test(lesName) && lIdx === 0 && mIdx === 0 && !hasPractice,
                            readings,
                            videos,
                            contentItems,
                            hasPractice,
                            hasGraded,
                            hasInteractive,
                            hasAiGraded
                        });
                    }

                    modules.push({
                        moduleNumber: mIdx + 1,
                        name: modName,
                        description: modDesc,
                        duration: modDuration,
                        learningObjectivesCount: loCount,
                        learningObjectives: [],
                        incompleteScan: hasPlaceholder || (lessons.length === 0),
                        lessons
                    });
                }

                return {
                    detectedTitle,
                    courseStatus,
                    modules,
                    debugSnippet: clean(bodyText).slice(0, 300)
                };
            }"""
        )

        modules = scraped.get("modules") or []
        if not modules:
            raise RuntimeError(
                f"Could not detect modules on {page.url}. Page preview: {scraped.get('debugSnippet', '')}"
            )

        return {
            "courseraName": course_title or scraped.get("detectedTitle") or "Existing Coursera Course",
            "existingName": course_title or scraped.get("detectedTitle") or "Existing Coursera Course",
            "courseUrl": page.url,
            "courseStatus": scraped.get("courseStatus", "Draft"),
            "modules": modules,
        }

    return browser_manager.run(_run, url=target_url)
