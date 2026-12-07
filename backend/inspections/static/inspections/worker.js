const byId = (id) => document.getElementById(id);

function setRunning(running) {
  byId("run-status").textContent = running ? "자동 검사 중" : "자동 검사 중지";
  byId("start").disabled = running;
  byId("stop").disabled = !running;
}

function renderInspection(job, message = "판정 대기") {
  const image = byId("inspection-image");
  const decision = byId("decision");
  const imageUrl = job?.image_url;

  if (imageUrl && image.getAttribute("src") !== imageUrl) {
    image.src = imageUrl;
  } else if (!imageUrl) {
    image.removeAttribute("src");
  }

  image.hidden = !imageUrl;
  byId("image-empty").hidden = Boolean(imageUrl);

  const statusText = {
    PENDING: "검사 대기",
    RUNNING: "검사 중",
    FAILED: "검사 실패",
  };
  decision.textContent = job?.decision ?? statusText[job?.status] ?? message;
  decision.dataset.tone = job?.decision ?? "";
}

async function controlConveyor(action) {
  const start = byId("start");
  const stop = byId("stop");
  start.disabled = stop.disabled = true;
  byId("run-status").textContent = "요청 중…";

  try {
    const response = await fetch(`/api/v1/conveyor/${action}/`, {
      method: "POST",
      headers: {
        "X-CSRFToken": document.querySelector("[name=csrfmiddlewaretoken]").value,
        "Accept": "application/json",
      },
    });

    if (!response.ok) throw new Error(`HTTP ${response.status}`);

    const { run_state } = await response.json();
    if (!["RUNNING", "STOPPED"].includes(run_state)) {
      throw new Error("운전 상태를 확인할 수 없습니다");
    }
    setRunning(run_state === "RUNNING");
  } catch (error) {
    byId("run-status").textContent = `운전 상태 확인 실패 (${error.message})`;
    start.disabled = stop.disabled = false;
  }
}

byId("start").addEventListener("click", () => controlConveyor("start"));
byId("stop").addEventListener("click", () => controlConveyor("stop"));

// 화면 확인용 초기 데이터
function renderCounts(counts = {}) {
  for (const key of ["total", "ok", "ng", "unknown"]) {
    byId(key).textContent = counts[key] ?? "—";
  }
}

renderCounts();

async function loadTodayCounts() {
  try {
    const response = await fetch("/api/v1/stats/today/", {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);

    renderCounts(await response.json());
  } catch {
    renderCounts();
  }
}

async function poll() {
  try {
    const response = await fetch("/api/v1/inspections/latest/", {
      headers: { Accept: "application/json" },
    });

    if (response.status === 404) {
      renderInspection(null);
    } else if (response.ok) {
      renderInspection(await response.json());
    } else {
      renderInspection(null, `조회 실패 (${response.status})`);
    }
  } catch {
    renderInspection(null, "검사 결과 연결 실패");
  }

  await loadTodayCounts();
  setTimeout(poll, 1000);
}

poll();