const byId = (id) => document.getElementById(id);
const cameraUrl = new URLSearchParams(location.search).get("camera");

function showCamera(running) {
  const image = byId("inspection-image");
  const message = byId("image-empty");

  if (running && cameraUrl) {
    message.textContent = "카메라 연결 중";
    message.hidden = false;
    image.hidden = false;
    image.src = cameraUrl;
  } else {
    image.removeAttribute("src");
    image.hidden = true;
    message.hidden = false;
    message.textContent = running ? "카메라 주소가 필요합니다" : "카메라 대기 중";
  }
}

byId("inspection-image").addEventListener("load", () => {
  byId("image-empty").hidden = true;
});

byId("inspection-image").addEventListener("error", () => {
  byId("inspection-image").hidden = true;
  byId("image-empty").hidden = false;
  byId("image-empty").textContent = "카메라 연결을 확인하세요";
});

function setRunning(running) {
  byId("run-status").textContent = running ? "자동 검사 중" : "자동 검사 중지";
  byId("start").disabled = running;
  byId("stop").disabled = !running;
  showCamera(running);
}

function renderInspection(job, message = "판정 대기") {
  const decision = byId("decision");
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