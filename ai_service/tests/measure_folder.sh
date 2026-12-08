#!/usr/bin/env bash
# 실제 카메라 사진 폴더를 /predict/image 에 넣어 흐림 점수·검출 결과를 표로 기록한다.
# 목적: 실제 카메라 기준으로 blur_min 을 다시 정하고, 모델이 실제 사진에서도 잘 잡는지 확인.
# 사용: bash ai_service/tests/measure_folder.sh data/camera_captures
set -euo pipefail
DIR=${1:?사진 폴더를 지정하세요 (예: data/camera_captures)}
API=${API:-http://localhost:8001/predict/image}
OUT="$DIR/measure_result.tsv"

# ① 사진마다 추론해서 한 줄씩 기록
printf "file\thttp\tsize\tblur_score\tinfer_ms\tdetections\n" > "$OUT"
for f in "$DIR"/*.jpg; do
  curl -s -F "image=@$f" -w "\n%{http_code}" "$API" | python3 -c "
import sys, json
*body, code = sys.stdin.read().splitlines()
d = json.loads(''.join(body) or '{}')
dets = ' '.join(f\"{x['defect_type']}:{x['confidence']:.2f}\" for x in d.get('detections', []))
size = f\"{d.get('image_width')}x{d.get('image_height')}\" if 'image_width' in d else '-'
print('$(basename "$f")', code, size, d.get('blur_score', '-'), d.get('infer_ms', '-'), dets or d.get('detail', '없음'), sep='\t')
" >> "$OUT"
done

# ② 흐림 점수 분포 요약 (blur_min 을 정하는 근거)
column -t -s $'\t' "$OUT"
python3 - "$OUT" <<'EOF'
import sys, statistics as st
rows = [l.split("\t") for l in open(sys.argv[1]).read().splitlines()[1:]]
b = sorted(float(r[3]) for r in rows if r[3] not in ("-", "None"))
if b:
    print(f"\n사진 {len(rows)}장 · blur 최소 {b[0]} · 중앙값 {st.median(b)} · 최대 {b[-1]} · 100 미만 {sum(x < 100 for x in b)}장")
EOF
