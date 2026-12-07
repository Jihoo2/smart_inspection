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

byId("start").addEventListener("click", () => setRunning(true));
byId("stop").addEventListener("click", () => setRunning(false));

// 화면 확인용 초기 데이터
renderInspection(null, { total: 0, ok: 0, ng: 0, unknown: 0 });