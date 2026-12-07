const courseTitleEl = document.getElementById("courseTitle");
const courseStatusEl = document.getElementById("courseStatus");
const progressTextEl = document.getElementById("progressText");
const progressBarFillEl = document.getElementById("progressBarFill");
const askPermissionToggle = document.getElementById("askPermissionToggle");
const importTocBtn = document.getElementById("importTocBtn");
const emptyImportBtn = document.getElementById("emptyImportBtn");
const openExistingCourseBtn = document.getElementById("openExistingCourseBtn");
const emptyExistingCourseBtn = document.getElementById("emptyExistingCourseBtn");
const clearCourseBtn = document.getElementById("clearCourseBtn");
const tocFileInput = document.getElementById("tocFileInput");

const existingCourseModal = document.getElementById("existingCourseModal");
const teachDashboardUrlInput = document.getElementById("teachDashboardUrlInput");
const courseSearchInput = document.getElementById("courseSearchInput");
const scanCoursesBtn = document.getElementById("scanCoursesBtn");
const directCourseUrlInput = document.getElementById("directCourseUrlInput");
const loadDirectCourseBtn = document.getElementById("loadDirectCourseBtn");
const existingCourseStatus = document.getElementById("existingCourseStatus");
const existingCoursesList = document.getElementById("existingCoursesList");
const existingCourseCloseBtn = document.getElementById("existingCourseCloseBtn");

const emptyStatePanel = document.getElementById("emptyStatePanel");
const workspacePanels = document.getElementById("workspacePanels");

const courseraUrlInput = document.getElementById("courseraUrlInput");
const videoBaseDirInput = document.getElementById("videoBaseDirInput");
const leadClipPathInput = document.getElementById("leadClipPathInput");
const saveConfigBtn = document.getElementById("saveConfigBtn");

const courseStepsList = document.getElementById("courseStepsList");
const courseSummaryGrid = document.getElementById("courseSummaryGrid");
const modulesContainer = document.getElementById("modulesContainer");
const finalStepsList = document.getElementById("finalStepsList");
const logBox = document.getElementById("logBox");

const permissionModal = document.getElementById("permissionModal");
const modalTitle = document.getElementById("modalTitle");
const modalDesc = document.getElementById("modalDesc");
const modalParams = document.getElementById("modalParams");
const modalCancelBtn = document.getElementById("modalCancelBtn");
const modalApproveBtn = document.getElementById("modalApproveBtn");

let currentState = null;
let pendingStep = null;

function countSteps(state) {
  let total = 0;
  let done = 0;
  const check = (s) => {
    total++;
    if (s.status === "done") done++;
  };
  (state.courseSteps || []).forEach(check);
  (state.modules || []).forEach((m) => {
    (m.steps || []).forEach(check);
    (m.lessons || []).forEach((l) => (l.steps || []).forEach(check));
  });
  (state.finalSteps || []).forEach(check);
  return { total, done };
}

function createStepElement(step) {
  const row = document.createElement("div");
  row.className = `step-row ${step.status === "done" ? "done" : ""}`;

  const info = document.createElement("div");
  info.className = "step-info";

  const title = document.createElement("div");
  title.className = "step-title";
  const badge = document.createElement("span");
  badge.className = `pill ${step.status === "done" ? "done" : "pending"}`;
  badge.textContent = step.status === "done" ? "Done" : "Pending";
  title.append(document.createTextNode(step.title), badge);

  const desc = document.createElement("div");
  desc.className = "step-desc";
  desc.textContent = step.description;

  info.append(title, desc);

  if (step.lastResult && step.lastResult.message) {
    const res = document.createElement("div");
    res.className = "step-result";
    res.textContent = `[${step.lastResult.mode}] ${step.lastResult.message}`;
    info.append(res);
  }

  const actions = document.createElement("div");
  actions.className = "step-actions";

  if (step.status === "done") {
    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.className = "btn secondary";
    resetBtn.textContent = "Reset";
    resetBtn.addEventListener("click", () => resetStep(step.id));
    actions.append(resetBtn);
  }

  const runBtn = document.createElement("button");
  runBtn.type = "button";
  runBtn.className = "btn primary";
  runBtn.textContent = step.status === "done" ? "Re-run" : "Automate";
  runBtn.addEventListener("click", () => requestRunStep(step));
  actions.append(runBtn);

  row.append(info, actions);
  return row;
}

function renderState(state) {
  currentState = state;

  if (!state) {
    courseTitleEl.textContent = "No Course Loaded";
    courseStatusEl.textContent = "Awaiting TOC";
    progressTextEl.textContent = "0 / 0 steps completed";
    progressBarFillEl.style.width = "0%";
    emptyStatePanel.classList.remove("hidden");
    workspacePanels.classList.add("hidden");
    clearCourseBtn.classList.add("hidden");
    return;
  }

  emptyStatePanel.classList.add("hidden");
  workspacePanels.classList.remove("hidden");
  clearCourseBtn.classList.remove("hidden");

  courseTitleEl.textContent = state.courseName || "Untitled Course";
  courseStatusEl.textContent = state.status || "New";
  askPermissionToggle.checked = state.askPermission !== false;

  const cfg = state.config || {};
  courseraUrlInput.value = cfg.courseraUrl || "https://www.coursera.org/admin/simplilearn/home/courses";
  videoBaseDirInput.value = cfg.videoBaseDir || "";
  leadClipPathInput.value = cfg.leadClipPath || "";

  const { total, done } = countSteps(state);
  progressTextEl.textContent = `${done} / ${total} steps completed`;
  progressBarFillEl.style.width = total ? `${Math.round((done / total) * 100)}%` : "0%";

  courseStepsList.innerHTML = "";
  (state.courseSteps || []).forEach((s) => courseStepsList.append(createStepElement(s)));

  // Render accurate course-wide content summary counts
  const sum = state.summary || {};
  const stats = [
    ["Modules", sum.totalModules ?? (state.modules || []).length],
    ["Lessons", sum.totalLessons ?? 0],
    ["Videos", sum.videos ?? 0],
    ["Readings", sum.readings ?? 0],
    ["Practice", sum.practiceAssignments ?? 0],
    ["Graded", sum.gradedAssignments ?? 0],
    ["Interactive", sum.interactiveItems ?? 0],
    ["Published", sum.publishedItems ?? 0],
    ["Unpublished", sum.unpublishedItems ?? 0],
  ];
  courseSummaryGrid.innerHTML = "";
  stats.forEach(([label, val]) => {
    const box = document.createElement("div");
    box.className = "summary-stat";
    const v = document.createElement("div");
    v.className = "stat-val";
    v.textContent = String(val);
    const l = document.createElement("div");
    l.className = "stat-lbl";
    l.textContent = label;
    box.append(v, l);
    courseSummaryGrid.append(box);
  });

  modulesContainer.innerHTML = "";
  (state.modules || []).forEach((mod) => {
    const modDetails = document.createElement("details");
    modDetails.className = "accordion";
    modDetails.open = true;

    const modSummary = document.createElement("summary");
    const h3 = document.createElement("h3");
    const numPrefix = mod.moduleNumber ? `Module ${mod.moduleNumber} — ` : "";
    h3.textContent = `${numPrefix}${mod.name}`;

    const totalModuleVideos = (mod.lessons || []).reduce(
      (acc, l) => acc + ((l.videos || []).length),
      0
    );
    const totalModuleItems = (mod.lessons || []).reduce(
      (acc, l) => acc + ((l.contentItems || []).length),
      0
    );
    const modMeta = document.createElement("div");
    modMeta.style.display = "flex";
    modMeta.style.gap = "8px";
    modMeta.style.alignItems = "center";

    if (mod.duration) {
      const durPill = document.createElement("span");
      durPill.className = "pill";
      durPill.textContent = mod.duration;
      modMeta.append(durPill);
    }
    const loPill = document.createElement("span");
    loPill.className = "pill";
    loPill.textContent = `LOs: ${mod.learningObjectivesCount ?? (mod.learningObjectives || []).length}`;
    modMeta.append(loPill);

    const modPill = document.createElement("span");
    modPill.className = "pill";
    modPill.textContent = `${(mod.lessons || []).length} Lessons • ${totalModuleVideos} Videos • ${totalModuleItems} Items`;
    modMeta.append(modPill);

    if (mod.incompleteScan) {
      const warnPill = document.createElement("span");
      warnPill.className = "pill pill-unpublished";
      warnPill.textContent = "Incomplete Scan";
      modMeta.append(warnPill);
    }

    modSummary.append(h3, modMeta);

    const modBody = document.createElement("div");
    modBody.className = "accordion-body";

    if (mod.description) {
      const modDesc = document.createElement("div");
      modDesc.className = "module-desc";
      modDesc.textContent = mod.description;
      modBody.append(modDesc);
    }

    const modSteps = document.createElement("div");
    modSteps.className = "steps-list";
    (mod.steps || []).forEach((s) => modSteps.append(createStepElement(s)));
    modBody.append(modSteps);

    (mod.lessons || []).forEach((les) => {
      const lesDetails = document.createElement("details");
      lesDetails.className = "accordion";
      lesDetails.style.marginTop = "10px";
      lesDetails.open = true;

      const lesSummary = document.createElement("summary");
      const lesTitle = document.createElement("strong");
      lesTitle.textContent = `Lesson ${mod.moduleNumber || ""}.${les.lessonNumber || ""} — ${les.name}`;

      const vidCount = document.createElement("span");
      vidCount.className = "hint";
      const itemsCount = (les.contentItems || []).length;
      const badges = [`${itemsCount} item(s)`, `${(les.videos || []).length} video(s)`];
      if ((les.readings || []).length > 0) badges.push(`${les.readings.length} reading`);
      if (les.isIntroOnly) badges.push("Intro Only");
      if (les.hasPractice) badges.push("Practice");
      if (les.hasInteractive) badges.push("Dialogue/RolePlay");
      if (les.hasGraded) badges.push("Graded");
      if (les.hasAiGraded) badges.push("AI-Graded");
      vidCount.textContent = badges.join(" • ");
      lesSummary.append(lesTitle, vidCount);

      const lesBody = document.createElement("div");
      lesBody.className = "accordion-body";

      if ((les.contentItems || []).length > 0) {
        const itemsList = document.createElement("div");
        itemsList.className = "content-items-list";
        les.contentItems.forEach((it) => {
          const row = document.createElement("div");
          row.className = "content-item-row";

          const posEl = document.createElement("span");
          posEl.className = "item-pos";
          posEl.textContent = `#${it.position || ""}`;

          const typeEl = document.createElement("span");
          typeEl.className = "pill pill-type";
          typeEl.textContent = it.type || "Item";

          const titleEl = document.createElement("span");
          titleEl.className = "item-title";
          titleEl.textContent = it.title || "";
          titleEl.title = it.title || "";

          const durEl = document.createElement("span");
          durEl.className = "item-dur";
          durEl.textContent = it.duration || "—";

          const pubEl = document.createElement("span");
          const isPub = (it.publicationStatus || "").toLowerCase() === "published";
          pubEl.className = `pill ${isPub ? "pill-published" : "pill-unpublished"}`;
          pubEl.textContent = it.publicationStatus || "Unknown";

          const autoEl = document.createElement("span");
          autoEl.className = "pill";
          autoEl.textContent = `Auto: ${it.automationStatus || "Pending"}`;

          row.append(posEl, typeEl, titleEl, durEl, pubEl, autoEl);
          itemsList.append(row);
        });
        lesBody.append(itemsList);
      }

      const lesSteps = document.createElement("div");
      lesSteps.className = "steps-list";
      (les.steps || []).forEach((s) => lesSteps.append(createStepElement(s)));
      lesBody.append(lesSteps);

      lesDetails.append(lesSummary, lesBody);
      modBody.append(lesDetails);
    });

    modDetails.append(modSummary, modBody);
    modulesContainer.append(modDetails);
  });

  finalStepsList.innerHTML = "";
  (state.finalSteps || []).forEach((s) => finalStepsList.append(createStepElement(s)));

  logBox.textContent = (state.logs || []).join("\n") || "No activity yet.";
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || data.error || `Request failed (${res.status})`);
  }
  return data;
}

async function fetchState() {
  const data = await apiJson("/api/state");
  renderState(data.state);
}

function requestRunStep(step) {
  if (currentState && currentState.askPermission === false) {
    executeStep(step.id, true);
    return;
  }
  pendingStep = step;
  modalTitle.textContent = `Run Live: ${step.title}`;
  modalDesc.textContent = step.description;
  modalParams.textContent = JSON.stringify(step.params || {}, null, 2);
  permissionModal.classList.remove("hidden");
}

async function executeStep(stepId, approved) {
  try {
    const data = await apiJson("/api/run-step", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stepId, approved }),
    });
    renderState(data.state);
  } catch (err) {
    alert(err.message);
    await fetchState();
  }
}

async function resetStep(stepId) {
  try {
    const data = await apiJson("/api/reset-step", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stepId }),
    });
    renderState(data.state);
  } catch (err) {
    alert(err.message);
  }
}

modalCancelBtn.addEventListener("click", () => {
  pendingStep = null;
  permissionModal.classList.add("hidden");
});

modalApproveBtn.addEventListener("click", async () => {
  if (!pendingStep) return;
  const id = pendingStep.id;
  pendingStep = null;
  permissionModal.classList.add("hidden");
  await executeStep(id, true);
});

askPermissionToggle.addEventListener("change", async () => {
  try {
    const data = await apiJson("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ askPermission: askPermissionToggle.checked }),
    });
    renderState(data.state);
  } catch (err) {
    alert(err.message);
  }
});

saveConfigBtn.addEventListener("click", async () => {
  try {
    const data = await apiJson("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        courseraUrl: courseraUrlInput.value,
        videoBaseDir: videoBaseDirInput.value,
        leadClipPath: leadClipPathInput.value,
      }),
    });
    renderState(data.state);
    alert("Configuration saved.");
  } catch (err) {
    alert(err.message);
  }
});

clearCourseBtn.addEventListener("click", async () => {
  if (!confirm("Clear the current course plan and start fresh?")) return;
  const data = await apiJson("/api/clear-state", { method: "POST" });
  renderState(data.state);
});

importTocBtn.addEventListener("click", () => tocFileInput.click());
emptyImportBtn.addEventListener("click", () => tocFileInput.click());

tocFileInput.addEventListener("change", async () => {
  const file = tocFileInput.files[0];
  if (!file) return;
  try {
    const formData = new FormData();
    formData.append("file", file);
    const data = await apiJson("/api/import-toc", {
      method: "POST",
      body: formData,
    });
    renderState(data.state);
  } catch (err) {
    alert(err.message);
  } finally {
    tocFileInput.value = "";
  }
});

function openExistingCoursePicker() {
  existingCourseStatus.textContent = "";
  existingCoursesList.innerHTML = "";
  existingCourseModal.classList.remove("hidden");
}

openExistingCourseBtn.addEventListener("click", openExistingCoursePicker);
emptyExistingCourseBtn.addEventListener("click", openExistingCoursePicker);
existingCourseCloseBtn.addEventListener("click", () => {
  existingCourseModal.classList.add("hidden");
});

async function importSelectedCourse(courseUrl, courseTitle = null) {
  existingCourseStatus.textContent = "Scraping modules and lessons from Coursera...";
  try {
    const data = await apiJson("/api/coursera/import-course", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ courseUrl, courseTitle }),
    });
    existingCourseModal.classList.add("hidden");
    renderState(data.state);
  } catch (err) {
    existingCourseStatus.textContent = err.message;
  }
}

scanCoursesBtn.addEventListener("click", async () => {
  existingCourseStatus.textContent = "Opening Chromium and scanning Coursera courses...";
  existingCoursesList.innerHTML = "";
  try {
    const data = await apiJson("/api/coursera/courses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        courseraUrl: teachDashboardUrlInput.value,
        searchQuery: courseSearchInput.value,
      }),
    });
    const courses = data.courses || [];
    if (!courses.length) {
      existingCourseStatus.textContent =
        "No course links found on that page. Ensure you are signed in and on your Coursera Teach dashboard, or paste a direct Course URL below.";
      return;
    }
    existingCourseStatus.textContent = `Found ${courses.length} course(s). Select one to load its modules and lessons:`;
    courses.forEach((c) => {
      const item = document.createElement("div");
      item.className = "existing-course-item";

      const meta = document.createElement("div");
      meta.className = "existing-course-meta";

      const titleRow = document.createElement("div");
      titleRow.className = "existing-course-title";
      const badge = document.createElement("span");
      badge.className = "pill";
      badge.textContent = c.status || "Draft";
      titleRow.append(document.createTextNode(c.title), badge);

      const urlEl = document.createElement("div");
      urlEl.className = "existing-course-url";
      urlEl.textContent = c.url;

      meta.append(titleRow, urlEl);

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn primary";
      btn.textContent = "Load Modules & Lessons";
      btn.addEventListener("click", () => importSelectedCourse(c.url, c.title));

      item.append(meta, btn);
      existingCoursesList.append(item);
    });
  } catch (err) {
    existingCourseStatus.textContent = err.message;
  }
});

loadDirectCourseBtn.addEventListener("click", () => {
  const url = directCourseUrlInput.value.trim();
  if (!url) {
    existingCourseStatus.textContent = "Please paste a Coursera Course URL first.";
    return;
  }
  importSelectedCourse(url, null);
});

fetchState();
