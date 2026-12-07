#!/usr/bin/env bash
# 08-1 FastAPI 단독 검증: 교과 8 Frozen Test에서 정상·이물 이미지를 골라
# 흐림·손상 이미지를 만들고 /predict/image 응답을 표로 기록한다.
# 사용: bash ai_service/tests/check_08_1.sh  (프로젝트 루트, fastapi 컨테이너 실행 중)
set -euo pipefail
SRC=${SRC:-$HOME/G5_kimchi/subject8_kimchi_detection/data/yolo}
OUT=data/test_images/08-1
API=${API:-http://localhost:8001/predict/image}
mkdir -p "$OUT/json"

# ① 정답 라벨로 이미지 고르기: 정상 1장(이물 0~3 없음), 이물 0·1·2번 각 1장
python3 - "$SRC" "$OUT" <<'EOF'
import sys, shutil
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2])
labels = {l.stem: {int(x.split()[0]) for x in l.read_text().splitlines() if x.strip()}
          for l in sorted((src / "labels/test").glob("*.txt"))}
rules = {"normal": lambda c: not c & {0, 1, 2, 3}, "0": lambda c: 0 in c, "1": lambda c: 1 in c, "2": lambda c: 2 in c}
want, used = {}, set()
for k, ok in rules.items():   # 키마다 아직 안 쓴 이미지 중 조건에 맞는 첫 장
    stem = next((s for s, c in labels.items() if s not in used and ok(c)), None)
    img = stem and next((src / "images/test").glob(stem + ".*"), None)
    want[k] = (img, sorted(labels[stem])) if img else None
    used.add(stem)
for k, v in want.items():
    if v is None:
        print(f"[없음] {k}"); continue
    dst = out / f"{'normal' if k == 'normal' else 'foreign_' + k}.jpg"
    shutil.copy(v[0], dst)
    print(f"{dst.name}\t원본={v[0].name}\t정답 클래스={v[1]}")
EOF

# ② 흐림(커널 15·41) 이미지 생성: opencv가 있는 fastapi 이미지에서 실행
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/$OUT:/w" --entrypoint python smart_inspection-fastapi -c "
import cv2, glob
for p in [p for p in glob.glob('/w/*.jpg') if '_blur' not in p and 'broken' not in p]:
    img = cv2.imread(p)
    for k in (15, 41):
        cv2.imwrite(p.replace('.jpg', f'_blur{k}.jpg'), cv2.GaussianBlur(img, (k, k), 0))
"

# ③ 손상 파일: 정상 이미지 앞부분 2000바이트만
head -c 2000 "$OUT/normal.jpg" > "$OUT/broken.jpg"

# ④ 전부 추론해서 표로 기록 (JSON 원본은 json/ 에 저장)
printf "file\thttp\tblur_score\tinfer_ms\tdetections\n" > "$OUT/08-1_result.tsv"
for f in "$OUT"/*.jpg; do
  n=$(basename "$f" .jpg)
  code=$(curl -s -o "$OUT/json/$n.json" -w "%{http_code}" -F "image=@$f" "$API")
  python3 - "$n" "$code" "$OUT/json/$n.json" >> "$OUT/08-1_result.tsv" <<'EOF'
import sys, json
n, code, p = sys.argv[1:]
d = json.load(open(p))
dets = [f"{x['defect_type']}:{x['confidence']:.2f}" for x in d.get("detections", [])]
print(n, code, d.get("blur_score", "-"), d.get("infer_ms", "-"), " ".join(dets) or d.get("detail", "없음"), sep="\t")
EOF
done
column -t -s $'\t' "$OUT/08-1_result.tsv"
