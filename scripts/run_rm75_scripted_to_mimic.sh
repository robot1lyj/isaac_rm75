#!/usr/bin/env bash
set -Eeuo pipefail

# Thin scripted-source orchestrator.  The lower pipeline owns reset sampling,
# official annotation/DataGenerator, replay, video, and validation.
# Contract: input is the frozen D2A production manifest and a new tag; output
# is a source_kind=scripted 1 -> 10 -> N artifact family.  This helper may
# create only its tagged outputs, never claims VR provenance, and leaves
# complete artifacts untouched when --resume is used.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
PIPELINE="$SCRIPT_DIR/run_rm75_mimicgen_pipeline.sh"
OUTPUT_ROOT="$REPO_ROOT/outputs"
DATASET_ROOT="$OUTPUT_ROOT/datasets/rm75_mimic"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
TAG=""
COUNT=100
RESUME=0

usage() {
    cat <<'EOF'
用法：
  ACCEPT_EULA=Y ./scripts/run_rm75_scripted_to_mimic.sh \
    --tag <name> [--count 100] [--resume]

说明：
  读取已冻结的 D2A production manifest 和 9 个 source anchors，
  通过现有 scripted source 生成自动抓取数据，再按
  source → annotation → Mimic 1 → Mimic 10 → Mimic N 执行。
  该路径只表示 source_kind=scripted，用于 smoke、回归和演示，不能冒充真人 VR。
  --resume 只续跑底层缺失分片，不覆盖完整产物。

产物：
  outputs/datasets/rm75_mimic/pipeline_generated_<N>_scripted_<tag>.hdf5/json
  同名 sample replay、两段 global scene 视频和 .summary.json。
EOF
}

while (($# > 0)); do
    case "$1" in
        --help|-h)
            usage
            exit 0
            ;;
        --tag)
            if (($# < 2)) || [[ -z "$2" ]]; then
                echo "--tag 需要非空值" >&2
                exit 2
            fi
            TAG="$2"
            shift 2
            ;;
        --count)
            if (($# < 2)) || [[ -z "$2" ]]; then
                echo "--count 需要正整数" >&2
                exit 2
            fi
            COUNT="$2"
            shift 2
            ;;
        --resume)
            RESUME=1
            shift
            ;;
        *)
            echo "不支持的参数: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ -z "$TAG" ]]; then
    echo "--tag 是必需的；使用不同 tag 可避免覆盖已有产物" >&2
    usage >&2
    exit 2
fi
if [[ ! "$TAG" =~ ^[A-Za-z0-9_-]+$ ]]; then
    echo "tag 只能包含字母、数字、下划线和连字符: $TAG" >&2
    exit 2
fi
if [[ ! "$COUNT" =~ ^[1-9][0-9]*$ || "$COUNT" -lt 10 ]]; then
    echo "--count 必须是大于等于 10 的正整数，以保留 1→10→N 门禁" >&2
    exit 2
fi

MIMIC_TAG="scripted_${TAG}"
SOURCE_ONE="$DATASET_ROOT/pipeline_source_one_${MIMIC_TAG}.hdf5"
SOURCE_TEN="$DATASET_ROOT/pipeline_source_ten_${MIMIC_TAG}.hdf5"
ANNOTATED="$DATASET_ROOT/pipeline_annotated_ten_${MIMIC_TAG}.hdf5"
GENERATED_ONE="$DATASET_ROOT/pipeline_generated_one_${MIMIC_TAG}.hdf5"
GENERATED_TEN="$DATASET_ROOT/pipeline_generated_ten_${MIMIC_TAG}.hdf5"
BATCH_GENERATED="$DATASET_ROOT/pipeline_generated_${COUNT}_${MIMIC_TAG}.hdf5"
SUMMARY="${BATCH_GENERATED%.hdf5}.summary.json"
VIDEO_ROOT="$OUTPUT_ROOT/videos/rm75_mimic/$MIMIC_TAG"

for pair in \
    "$SOURCE_ONE ${SOURCE_ONE%.hdf5}.json" \
    "$SOURCE_TEN ${SOURCE_TEN%.hdf5}.json" \
    "$ANNOTATED ${ANNOTATED%.hdf5}.json" \
    "$GENERATED_ONE ${GENERATED_ONE%.hdf5}.json" \
    "$GENERATED_TEN ${GENERATED_TEN%.hdf5}.json" \
    "$BATCH_GENERATED ${BATCH_GENERATED%.hdf5}.json"; do
    read -r dataset manifest <<< "$pair"
    if [[ -f "$dataset" && ! -f "$manifest" ]] || [[ -f "$manifest" && ! -f "$dataset" ]]; then
        echo "发现不完整 artifact pair，拒绝猜测或覆盖: $dataset / $manifest" >&2
        exit 5
    fi
    if [[ "$RESUME" != 1 && ( -f "$dataset" || -f "$manifest" ) ]]; then
        echo "artifact 已存在；如需续跑请显式使用 --resume: $dataset" >&2
        exit 5
    fi
done
if [[ -f "$SUMMARY" && "$RESUME" != 1 ]]; then
    echo "summary 已存在；如需续跑请显式使用 --resume: $SUMMARY" >&2
    exit 5
fi

run_lower() {
    local stage="$1"
    local stage_args=("$stage")
    if [[ "$RESUME" == 1 ]]; then
        stage_args+=(--resume)
    fi
    env \
        ACCEPT_EULA=Y \
        FASIM_IMAGE="$IMAGE" \
        RM75_MIMIC_OUTPUT_TAG="$MIMIC_TAG" \
        RM75_MIMIC_BATCH_TAG="$MIMIC_TAG" \
        RM75_MIMIC_BATCH_DEMOS="$COUNT" \
        RM75_MIMIC_EXPECTED_SOURCE_KIND=scripted \
        "$PIPELINE" "${stage_args[@]}"
}

echo "RM75_SCRIPTED_TO_MIMIC_START tag=$MIMIC_TAG count=$COUNT source_kind=scripted"
echo "production reset: outputs/datasets/rm75_mimic/d2a_reset_scan.json (9 source anchors)"
run_lower source-one
run_lower source-ten
run_lower annotate
run_lower mimic-one
run_lower mimic-ten
run_lower mimic-batch

python3 - "$BATCH_GENERATED" "${BATCH_GENERATED%.hdf5}.json" \
    "$SOURCE_TEN" "${SOURCE_TEN%.hdf5}.json" "$ANNOTATED" "$SUMMARY" "$VIDEO_ROOT" <<'PY'
import json
import sys
from pathlib import Path

generated, manifest_path, source, source_manifest, annotated, summary, video_root = map(
    Path, sys.argv[1:]
)
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
if manifest.get("source_kind") != "scripted":
    raise SystemExit("scripted wrapper received a non-scripted generated manifest")
selection_path = Path(f"{generated.with_suffix('')}.video_selection.json")
selection = json.loads(selection_path.read_text(encoding="utf-8"))
videos = []
for index in selection["indices"]:
    index = int(index)
    video = video_root / f"demo_{index}.mp4"
    report = Path(f"{generated.with_suffix('')}_video_reports/demo_{index}.json")
    if not video.is_file() or video.stat().st_size <= 0 or not report.is_file():
        raise SystemExit(f"verified video artifact is missing: demo_{index}")
    videos.append({"demo": index, "video": str(video), "report": str(report)})
payload = {
    "schema_version": 1,
    "stage": "scripted_to_mimic_summary",
    "source_kind": "scripted",
    "source_file": str(source),
    "source_manifest": str(source_manifest),
    "annotated_file": str(annotated),
    "generated_file": str(generated),
    "generated_manifest": str(manifest_path),
    "num_demos": int(manifest.get("num_demos", 0)),
    "sample_replay": str(Path(f"{generated.with_suffix('')}.sample.replay.json")),
    "sample_selection": str(Path(f"{generated.with_suffix('')}.sample_selection.json")),
    "video_selection": str(selection_path),
    "videos": videos,
    "verified_by": "scripts/validate_rm75_mimic_batch.py",
}
summary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("RM75_SCRIPTED_TO_MIMIC_SUMMARY_OK " + json.dumps(payload, sort_keys=True))
PY

echo "RM75_SCRIPTED_TO_MIMIC_DONE source_kind=scripted count=$COUNT"
echo "generated=$BATCH_GENERATED"
echo "summary=$SUMMARY"
