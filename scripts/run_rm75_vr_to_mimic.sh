#!/usr/bin/env bash
set -Eeuo pipefail

# Thin VR-source orchestrator.  Validation and Isaac Lab work stay in the
# existing pipeline and Python entry points; this script only fixes source
# provenance, artifact names, and the 1 -> 10 -> N stage order.
# Contract: input is a completed source_kind=vr_teleop HDF5/manifest; output is
# the tagged annotation, Mimic, replay, video, and summary artifact family.
# It may create those outputs and child-process logs, refuses incomplete pairs,
# and leaves cleanup/recovery to the lower resumable pipeline.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
PIPELINE="$SCRIPT_DIR/run_rm75_mimicgen_pipeline.sh"
OUTPUT_ROOT="$REPO_ROOT/outputs"
DATASET_ROOT="$OUTPUT_ROOT/datasets/rm75_mimic"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
SOURCE_FILE=""
SOURCE_MANIFEST=""
TAG=""
COUNT=100
RESUME=0

usage() {
    cat <<'EOF'
用法：
  ./scripts/run_rm75_vr_to_mimic.sh \
    --source <vr_source.hdf5> --manifest <vr_source.json> \
    [--count 100] [--tag <name>] [--resume]

说明：
  输入必须是已完成的 source_kind=vr_teleop Recorder 数据；synthetic
  runtime_reset_gate 和 scripted source 会在 Docker/Isaac 启动前拒绝。
  顺序固定为 annotation → Mimic 1 → Mimic 10 → Mimic N，N 默认 100。
  共享 scripts/run_rm75_mimicgen_pipeline.sh 的 DataGenerator、replay、
  video 和 batch validator；不会覆盖已有文件。

产物：
  outputs/datasets/rm75_mimic/vr_to_mimic_annotated_<tag>.hdf5/json
  outputs/datasets/rm75_mimic/pipeline_generated_<N>_vr_<tag>.hdf5/json
  同名 sample replay、两段 global scene 视频和 .summary.json。
EOF
}

while (($# > 0)); do
    case "$1" in
        --help|-h)
            usage
            exit 0
            ;;
        --source)
            if (($# < 2)) || [[ -z "$2" ]]; then
                echo "--source 需要非空路径" >&2
                exit 2
            fi
            SOURCE_FILE="$2"
            shift 2
            ;;
        --manifest)
            if (($# < 2)) || [[ -z "$2" ]]; then
                echo "--manifest 需要非空路径" >&2
                exit 2
            fi
            SOURCE_MANIFEST="$2"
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
        --tag)
            if (($# < 2)) || [[ -z "$2" ]]; then
                echo "--tag 需要非空值" >&2
                exit 2
            fi
            TAG="$2"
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

if [[ -z "$SOURCE_FILE" || -z "$SOURCE_MANIFEST" ]]; then
    echo "--source 和 --manifest 都是必需的" >&2
    usage >&2
    exit 2
fi
if [[ ! "$COUNT" =~ ^[1-9][0-9]*$ || "$COUNT" -lt 10 ]]; then
    echo "--count 必须是大于等于 10 的正整数，以保留 1→10→N 流程" >&2
    exit 2
fi

SOURCE_FILE="$(realpath -m "$SOURCE_FILE")"
SOURCE_MANIFEST="$(realpath -m "$SOURCE_MANIFEST")"
case "$SOURCE_FILE" in
    "$REPO_ROOT"/*) ;;
    *) echo "--source 必须位于仓库内，通常放在 outputs/ 下: $SOURCE_FILE" >&2; exit 4 ;;
esac
case "$SOURCE_MANIFEST" in
    "$REPO_ROOT"/*) ;;
    *) echo "--manifest 必须位于仓库内，通常放在 outputs/ 下: $SOURCE_MANIFEST" >&2; exit 4 ;;
esac
if [[ "$SOURCE_FILE" != *.hdf5 || "$SOURCE_MANIFEST" != *.json ]]; then
    echo "source 必须是 .hdf5，manifest 必须是 .json" >&2
    exit 4
fi
if [[ ! -f "$SOURCE_FILE" || ! -f "$SOURCE_MANIFEST" ]]; then
    echo "source HDF5/manifest 不存在" >&2
    exit 4
fi

if [[ -z "$TAG" ]]; then
    source_stem="$(basename "$SOURCE_FILE" .hdf5)"
    source_stem="${source_stem#rm75_vr_}"
    TAG="${source_stem:-source}"
fi
if [[ ! "$TAG" =~ ^[A-Za-z0-9_-]+$ ]]; then
    echo "tag 只能包含字母、数字、下划线和连字符: $TAG" >&2
    exit 2
fi

source_info="$(python3 - "$SOURCE_MANIFEST" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
try:
    metadata = json.loads(path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as exc:
    raise SystemExit(f"无法读取 VR source manifest: {exc}")
if not isinstance(metadata, dict):
    raise SystemExit("VR source manifest 必须是 JSON object")
source_kind = metadata.get("source_kind")
if source_kind != "vr_teleop":
    raise SystemExit(
        "VR→Mimic requires source_kind=vr_teleop; "
        f"got {source_kind!r}"
    )
if metadata.get("stage") != "vr_teleop_source":
    raise SystemExit("VR source manifest stage must be vr_teleop_source")
if metadata.get("status") != "completed":
    raise SystemExit("VR source manifest is not completed")
count = metadata.get("num_demos")
if not isinstance(count, int) or count < 10:
    raise SystemExit("VR source must contain at least 10 successful demos")
print(f"{source_kind} {count}")
PY
)" || {
    echo "$source_info" >&2
    exit 5
}
read -r SOURCE_KIND SOURCE_DEMOS <<< "$source_info"
if [[ "$SOURCE_KIND" != "vr_teleop" ]]; then
    echo "source provenance resolution failed: $SOURCE_KIND" >&2
    exit 5
fi

echo "正在验证 VR source provenance: demos=$SOURCE_DEMOS source_kind=$SOURCE_KIND"
python3 "$SCRIPT_DIR/validate_rm75_mimic_pipeline.py" \
    --stage source --dataset-file "$SOURCE_FILE" --manifest-file "$SOURCE_MANIFEST" \
    --expected-demos "$SOURCE_DEMOS" --expected-source-kind vr_teleop

MIMIC_TAG="vr_${TAG}"
ANNOTATED="$DATASET_ROOT/vr_to_mimic_annotated_${TAG}.hdf5"
ANNOTATED_MANIFEST="${ANNOTATED%.hdf5}.json"
GENERATED_ONE="$DATASET_ROOT/pipeline_generated_one_${MIMIC_TAG}.hdf5"
GENERATED_TEN="$DATASET_ROOT/pipeline_generated_ten_${MIMIC_TAG}.hdf5"
BATCH_GENERATED="$DATASET_ROOT/pipeline_generated_${COUNT}_${MIMIC_TAG}.hdf5"
SUMMARY="${BATCH_GENERATED%.hdf5}.summary.json"
VIDEO_ROOT="$OUTPUT_ROOT/videos/rm75_mimic/$MIMIC_TAG"

for pair in \
    "$ANNOTATED $ANNOTATED_MANIFEST" \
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
        RM75_MIMIC_BATCH_INPUT_DEMOS="$SOURCE_DEMOS" \
        RM75_MIMIC_EXPECTED_SOURCE_KIND=vr_teleop \
        RM75_MIMIC_SOURCE_FILE="$SOURCE_FILE" \
        RM75_MIMIC_SOURCE_MANIFEST="$SOURCE_MANIFEST" \
        RM75_MIMIC_ANNOTATED_FILE="$ANNOTATED" \
        RM75_MIMIC_ANNOTATED_MANIFEST="$ANNOTATED_MANIFEST" \
        RM75_MIMIC_BATCH_INPUT_FILE="$ANNOTATED" \
        RM75_MIMIC_BATCH_INPUT_MANIFEST="$ANNOTATED_MANIFEST" \
        "$PIPELINE" "${stage_args[@]}"
}

echo "RM75_VR_TO_MIMIC_START source=$SOURCE_FILE manifest=$SOURCE_MANIFEST"
echo "stages=annotate-external,mimic-one,mimic-ten,mimic-batch count=$COUNT tag=$MIMIC_TAG"
run_lower annotate-external
run_lower mimic-one
run_lower mimic-ten
run_lower mimic-batch

python3 - "$BATCH_GENERATED" "${BATCH_GENERATED%.hdf5}.json" \
    "$SOURCE_FILE" "$SOURCE_MANIFEST" "$ANNOTATED" "$SUMMARY" "$VIDEO_ROOT" <<'PY'
import json
import sys
from pathlib import Path

generated, manifest_path, source, source_manifest, annotated, summary, video_root = map(
    Path, sys.argv[1:]
)
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
selection = json.loads(Path(f"{generated.with_suffix('')}.video_selection.json").read_text(encoding="utf-8"))
videos = []
for index in selection["indices"]:
    path = video_root / f"demo_{int(index)}.mp4"
    report = generated.with_suffix("")
    report = Path(f"{report}_video_reports/demo_{int(index)}.json")
    if not path.is_file() or path.stat().st_size <= 0 or not report.is_file():
        raise SystemExit(f"verified video artifact is missing: demo_{index}")
    videos.append({"demo": int(index), "video": str(path), "report": str(report)})
payload = {
    "schema_version": 1,
    "stage": "vr_to_mimic_summary",
    "source_kind": manifest.get("source_kind"),
    "source_file": str(source),
    "source_manifest": str(source_manifest),
    "annotated_file": str(annotated),
    "generated_file": str(generated),
    "generated_manifest": str(manifest_path),
    "num_demos": int(manifest.get("num_demos", 0)),
    "sample_replay": str(Path(f"{generated.with_suffix('')}.sample.replay.json")),
    "sample_selection": str(Path(f"{generated.with_suffix('')}.sample_selection.json")),
    "video_selection": str(Path(f"{generated.with_suffix('')}.video_selection.json")),
    "videos": videos,
    "verified_by": "scripts/validate_rm75_mimic_batch.py",
}
summary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("RM75_VR_TO_MIMIC_SUMMARY_OK " + json.dumps(payload, sort_keys=True))
PY

echo "RM75_VR_TO_MIMIC_DONE source_kind=vr_teleop count=$COUNT"
echo "generated=$BATCH_GENERATED"
echo "summary=$SUMMARY"
