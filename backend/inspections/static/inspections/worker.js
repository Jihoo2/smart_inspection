const byId = (id) => document.getElementById(id);

function setRunning(running) {
  byId("run-status").textContent = running ? "자동 검사 중" : "자동 검사 중지";
  byId("start").disabled = running;
  byId("stop").disabled = !running;
}

function renderInspection(latest, counts) {
  const image = byId("inspection-image");
  const decision = byId("decision");
  const imageUrl = latest?.imageUrl;

  if (imageUrl) image.src = imageUrl;
  else image.removeAttribute("src");

  image.hidden = !imageUrl;
  byId("image-empty").hidden = Boolean(imageUrl);
  decision.textContent = latest?.decision ?? "판정 대기";
  decision.dataset.tone = latest?.decision ?? "";

  for (const [id, value] of Object.entries(counts)) {
    byId(id).textContent = value;
  }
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
renderInspection(null, { total: 0, ok: 0, ng: 0, unknown: 0 });