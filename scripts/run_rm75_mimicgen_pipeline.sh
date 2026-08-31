#!/usr/bin/env bash
set -Eeuo pipefail

# Resumable single-environment RM75 source -> official Mimic pipeline.
# The repository is read-only in the container; only outputs and Isaac caches
# are writable.  Every stage refuses to overwrite an existing artifact.
# Each Isaac stage receives a fresh single-environment process/container; this
# keeps PhysX contact history and controller state from leaking between demos.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
SCENE_HOST="${RM75_SCENE_HOST:-$REPO_ROOT/assets/rm75_curling/RM75_scout_curling_scene_v003.usd}"
OUTPUT_ROOT="$REPO_ROOT/outputs"
DATASET_DIR="$OUTPUT_ROOT/datasets/rm75_mimic"
SCREENSHOT_ROOT="$OUTPUT_ROOT/screenshots/rm75_mimic"
CACHE_ROOT="${RM75_MIMIC_CACHE_ROOT:-$REPO_ROOT/.cache/isaaclab-runtime}"
SEED="${RM75_MIMIC_SEED:-20260830}"
TARGET_SEED="${RM75_MIMIC_TARGET_SEED:-$((SEED + 10000))}"
MAX_FAILURES="${RM75_MIMIC_MAX_FAILURES:-25}"
OUTPUT_TAG="${RM75_MIMIC_OUTPUT_TAG:-}"
STAGE="${1:-all}"
RESUME=0

usage() {
    cat <<'EOF'
用法：
  ACCEPT_EULA=Y ./scripts/run_rm75_mimicgen_pipeline.sh [stage] [--resume]
  ACCEPT_EULA=Y ./scripts/run_rm75_mimicgen_pipeline.sh --stage [stage] [--resume]

stage: source-one | source-ten | annotate | annotate-external | mimic-one | mimic-ten | mimic-batch |
       verify-batch | verify-all | all

默认产物：
  pipeline_source_one.hdf5/json
  pipeline_source_ten.hdf5/json
  pipeline_annotated_ten.hdf5/json
  pipeline_generated_one.hdf5/json + .replay.json
  pipeline_generated_ten.hdf5/json + .replay.json
  pipeline_generated_<N>_<tag>.hdf5/json + sampled replay and video reports

固定门禁：单环境、RTX 4060 Ti、本地 fasim-isaac:5.1.0-rm75-lab232、
官方 Isaac Lab 2.3.2 DataGenerator、P4 合法 XY/yaw reset；不覆盖已有文件。
EOF
}

case "${1:-}" in
    -h|--help) usage; exit 0;;
    --stage)
        STAGE="${2:-}"
        if [[ "${3:-}" == "--resume" ]]; then RESUME=1; fi
        ;;
    --resume)
        STAGE=all
        RESUME=1
        ;;
    *)
        STAGE="${1:-all}"
        if [[ "${2:-}" == "--resume" ]]; then RESUME=1; fi
        ;;
esac
case "$STAGE" in
    source-one|source-ten|annotate|annotate-external|mimic-one|mimic-ten|mimic-batch|verify-batch|verify-all|all) ;;
    *) usage >&2; exit 2 ;;
esac
if [[ "${ACCEPT_EULA:-}" != "Y" ]]; then
    echo "请先设置 ACCEPT_EULA=Y" >&2
    exit 2
fi
if [[ ! -f "$SCENE_HOST" ]]; then echo "缺少场景: $SCENE_HOST" >&2; exit 3; fi
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then echo "未找到镜像: $IMAGE" >&2; exit 3; fi
if ! [[ "$SEED" =~ ^[0-9]+$ && "$TARGET_SEED" =~ ^[0-9]+$ && "$MAX_FAILURES" =~ ^[0-9]+$ ]]; then
    echo "RM75_MIMIC_SEED/TARGET_SEED/MAX_FAILURES 必须是非负整数" >&2
    exit 4
fi
if [[ -n "$OUTPUT_TAG" && ! "$OUTPUT_TAG" =~ ^[A-Za-z0-9_-]+$ ]]; then
    echo "RM75_MIMIC_OUTPUT_TAG 只能包含字母、数字、下划线和连字符" >&2
    exit 4
fi

mkdir -p "$DATASET_DIR" "$SCREENSHOT_ROOT" \
    "$CACHE_ROOT/kit-cache" "$CACHE_ROOT/kit-data" "$CACHE_ROOT/kit-logs"
case "$SCENE_HOST" in
    "$REPO_ROOT"/*) SCENE_CONTAINER="/workspace/FaSim-Isaac/${SCENE_HOST#"$REPO_ROOT"/}";;
    *) echo "RM75_SCENE_HOST 必须位于仓库内" >&2; exit 4;;
esac

D2A_MANIFEST="${RM75_PRODUCTION_MANIFEST_HOST:-$REPO_ROOT/assets/rm75_curling/d2a_reset_scan.json}"
case "$D2A_MANIFEST" in
    "$REPO_ROOT"/*) ;;
    *) echo "RM75_PRODUCTION_MANIFEST_HOST 必须位于仓库内" >&2; exit 4;;
esac
if [[ ! -f "$D2A_MANIFEST" ]]; then
    echo "缺少已冻结的 D2A manifest: $D2A_MANIFEST" >&2
    exit 5
fi
python3 - "$D2A_MANIFEST" <<'PY'
import json
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if manifest.get("stage") != "d2a_reset_scan" or manifest.get("status") != "completed":
    raise SystemExit("D2A manifest is not completed")
region = manifest.get("production_region")
if not isinstance(region, dict):
    raise SystemExit("D2A manifest lacks production_region")
anchors = region.get("source_anchor_offsets")
if not isinstance(anchors, list) or len(anchors) != 9:
    raise SystemExit("D2A production region must contain exactly 9 source anchors")
if int(region.get("source_anchor_successes", 0)) < 8:
    raise SystemExit("D2A source anchors do not meet the 8/9 gate")
print(
    "D2B_PRODUCTION_REGION_OK"
    f" bounds={region.get('bounds_m')}"
    f" tested={region.get('tested_successes')}/{region.get('tested_points')}"
    f" anchors={region.get('source_anchor_successes')}/{region.get('source_anchor_total')}"
)
PY
mapfile -t SOURCE_ANCHOR_OFFSETS < <(python3 - "$D2A_MANIFEST" <<'PY'
import json
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for offset in manifest["production_region"]["source_anchor_offsets"]:
    print(" ".join(str(float(value)) for value in offset))
PY
)
if [[ "${#SOURCE_ANCHOR_OFFSETS[@]}" -ne 9 ]]; then
    echo "D2A source anchor 读取数量异常: ${#SOURCE_ANCHOR_OFFSETS[@]}" >&2
    exit 5
fi

docker_isaac() {
    docker run --rm --gpus all --network host --user ubuntu \
        --env HOME=/home/ubuntu --env ACCEPT_EULA=Y \
        --env PRIVACY_CONSENT="${PRIVACY_CONSENT:-Y}" \
        --env PYTHONUNBUFFERED=1 \
        --env PYTHONPATH=/workspace/FaSim-Isaac/source/rm75_curling_mimic:/workspace/FaSim-Isaac \
        --volume "$REPO_ROOT:/workspace/FaSim-Isaac:ro" \
        --volume "$OUTPUT_ROOT:/workspace/FaSim-Isaac/outputs:rw" \
        --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache:rw" \
        --volume "$CACHE_ROOT/kit-logs:/isaac-sim/kit/logs:rw" \
        --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data:rw" \
        --entrypoint /isaac-sim/python.sh "$IMAGE" "$@"
}

host_path() { echo "/workspace/FaSim-Isaac/${1#"$REPO_ROOT"/}"; }
SOURCE_ONE="$DATASET_DIR/pipeline_source_one.hdf5"
SOURCE_TEN="$DATASET_DIR/pipeline_source_ten.hdf5"
ANNOTATED="$DATASET_DIR/pipeline_annotated_ten.hdf5"
GENERATED_ONE="$DATASET_DIR/pipeline_generated_one.hdf5"
GENERATED_TEN="$DATASET_DIR/pipeline_generated_ten.hdf5"
if [[ -n "$OUTPUT_TAG" ]]; then
    SOURCE_ONE="$DATASET_DIR/pipeline_source_one_${OUTPUT_TAG}.hdf5"
    SOURCE_TEN="$DATASET_DIR/pipeline_source_ten_${OUTPUT_TAG}.hdf5"
    ANNOTATED="$DATASET_DIR/pipeline_annotated_ten_${OUTPUT_TAG}.hdf5"
    GENERATED_ONE="$DATASET_DIR/pipeline_generated_one_${OUTPUT_TAG}.hdf5"
    GENERATED_TEN="$DATASET_DIR/pipeline_generated_ten_${OUTPUT_TAG}.hdf5"
fi
ANNOTATED_MANIFEST="${RM75_MIMIC_ANNOTATED_MANIFEST:-${ANNOTATED%.hdf5}.json}"
if [[ -n "${RM75_MIMIC_ANNOTATED_FILE:-}" ]]; then
    ANNOTATED="$(realpath -m "$RM75_MIMIC_ANNOTATED_FILE")"
    ANNOTATED_MANIFEST="${RM75_MIMIC_ANNOTATED_MANIFEST:-${ANNOTATED%.hdf5}.json}"
    case "$ANNOTATED" in
        "$REPO_ROOT"/*) ;;
        *) echo "RM75_MIMIC_ANNOTATED_FILE 必须位于仓库内" >&2; exit 4 ;;
    esac
    case "$ANNOTATED_MANIFEST" in
        "$REPO_ROOT"/*) ;;
        *) echo "RM75_MIMIC_ANNOTATED_MANIFEST 必须位于仓库内" >&2; exit 4 ;;
    esac
fi
BATCH_DEMOS="${RM75_MIMIC_BATCH_DEMOS:-100}"
BATCH_TAG="${RM75_MIMIC_BATCH_TAG:-${OUTPUT_TAG:-d2c}}"
BATCH_INPUT_FILE="${RM75_MIMIC_BATCH_INPUT_FILE:-$ANNOTATED}"
BATCH_INPUT_MANIFEST="${RM75_MIMIC_BATCH_INPUT_MANIFEST:-${BATCH_INPUT_FILE%.hdf5}.json}"
BATCH_INPUT_DEMOS="${RM75_MIMIC_BATCH_INPUT_DEMOS:-10}"
BATCH_SAMPLE_COUNT="${RM75_MIMIC_REPLAY_SAMPLE_COUNT:-10}"
BATCH_SAMPLE_SEED="${RM75_MIMIC_REPLAY_SAMPLE_SEED:-$((TARGET_SEED + 900000))}"
BATCH_MIN_SUCCESS="${RM75_MIMIC_REPLAY_MIN_SUCCESS:-8}"
BATCH_SOURCE_KIND="${RM75_MIMIC_EXPECTED_SOURCE_KIND:-}"
if ! [[ "$BATCH_DEMOS" =~ ^[0-9]+$ && "$BATCH_INPUT_DEMOS" =~ ^[0-9]+$ &&
        "$BATCH_SAMPLE_COUNT" =~ ^[0-9]+$ &&
        "$BATCH_SAMPLE_SEED" =~ ^[0-9]+$ && "$BATCH_MIN_SUCCESS" =~ ^[0-9]+$ ]]; then
    echo "RM75_MIMIC_BATCH_DEMOS/BATCH_INPUT_DEMOS/REPLAY_SAMPLE_COUNT/REPLAY_SAMPLE_SEED/REPLAY_MIN_SUCCESS 必须是非负整数" >&2
    exit 4
fi
if (( BATCH_DEMOS < 1 || BATCH_INPUT_DEMOS < 1 || BATCH_SAMPLE_COUNT < 1 || BATCH_SAMPLE_COUNT > BATCH_DEMOS ||
      BATCH_MIN_SUCCESS > BATCH_SAMPLE_COUNT )); then
    echo "Mimic batch/sample 参数范围无效" >&2
    exit 4
fi
if [[ -n "$BATCH_SOURCE_KIND" && "$BATCH_SOURCE_KIND" != "scripted" &&
      "$BATCH_SOURCE_KIND" != "vr_teleop" ]]; then
    echo "RM75_MIMIC_EXPECTED_SOURCE_KIND 必须是 scripted 或 vr_teleop" >&2
    exit 4
fi
if [[ -z "$BATCH_TAG" || ! "$BATCH_TAG" =~ ^[A-Za-z0-9_-]+$ ]]; then
    echo "RM75_MIMIC_BATCH_TAG 只能包含字母、数字、下划线和连字符" >&2
    exit 4
fi
BATCH_GENERATED="$DATASET_DIR/pipeline_generated_${BATCH_DEMOS}_${BATCH_TAG}.hdf5"
BATCH_PART_ROOT="${BATCH_GENERATED%.hdf5}_parts"
BATCH_REPLAY_PART_ROOT="${BATCH_PART_ROOT}_replay"
BATCH_SAMPLE_SELECTION="${BATCH_GENERATED%.hdf5}.sample_selection.json"
BATCH_SAMPLE_REPLAY="${BATCH_GENERATED%.hdf5}.sample.replay.json"
BATCH_VIDEO_SELECTION="${BATCH_GENERATED%.hdf5}.video_selection.json"
BATCH_VIDEO_ROOT="$OUTPUT_ROOT/videos/rm75_mimic/$BATCH_TAG"
BATCH_VIDEO_RESULT_ROOT="${BATCH_GENERATED%.hdf5}_video_reports"
SCREENSHOT_SUFFIX=""
if [[ -n "$OUTPUT_TAG" ]]; then SCREENSHOT_SUFFIX="_${OUTPUT_TAG}"; fi
SOURCE_ONE_SCREENSHOTS="$SCREENSHOT_ROOT/pipeline_source_one${SCREENSHOT_SUFFIX}"
SOURCE_TEN_PART_SCREENSHOTS="$SCREENSHOT_ROOT/pipeline_source_ten_parts${SCREENSHOT_SUFFIX}"
SOURCE_ONE_REPLAY_SCREENSHOTS="$SCREENSHOT_ROOT/pipeline_source_one_replay${SCREENSHOT_SUFFIX}"
SOURCE_TEN_REPLAY_SCREENSHOTS="$SCREENSHOT_ROOT/pipeline_source_ten_replay${SCREENSHOT_SUFFIX}"
GENERATED_ONE_REPLAY_SCREENSHOTS="$SCREENSHOT_ROOT/pipeline_generated_one_replay${SCREENSHOT_SUFFIX}"
GENERATED_TEN_REPLAY_SCREENSHOTS="$SCREENSHOT_ROOT/pipeline_generated_ten_replay${SCREENSHOT_SUFFIX}"
SOURCE_PART_ROOT="${SOURCE_TEN%.hdf5}_parts"
SOURCE_REPLAY_PART_ROOT="${SOURCE_PART_ROOT}_replay"
GENERATED_PART_ROOT="${GENERATED_TEN%.hdf5}_parts"
GENERATED_REPLAY_PART_ROOT="${GENERATED_PART_ROOT}_replay"

source_one() {
    if [[ "$RESUME" == 1 && -f "$SOURCE_ONE" && -f "${SOURCE_ONE%.hdf5}.json" ]]; then
        python3 scripts/validate_rm75_mimic_pipeline.py --stage source --dataset-file "$SOURCE_ONE" --manifest-file "${SOURCE_ONE%.hdf5}.json" --expected-demos 1
        :
    else
        docker_isaac /workspace/FaSim-Isaac/scripts/generate_rm75_scripted_sources.py \
            --scene "$(host_path "$SCENE_HOST")" --output-file "$(host_path "$SOURCE_ONE")" \
            --manifest-file "$(host_path "${SOURCE_ONE%.hdf5}.json")" \
            --screenshot-dir "$(host_path "$SOURCE_ONE_SCREENSHOTS")" \
            --num-demos 1 --seed "$SEED" --reset-mode reachable_xy \
            --reset-offset ${SOURCE_ANCHOR_OFFSETS[0]} \
            --production-manifest "$(host_path "$D2A_MANIFEST")" \
            --attempt-limit 1 --capture-pixels --headless
    fi
    if [[ ! -f "${SOURCE_ONE%.hdf5}.replay.json" ]]; then
        docker_isaac /workspace/FaSim-Isaac/scripts/replay_rm75_mimic_dataset.py \
            --dataset-file "$(host_path "$SOURCE_ONE")" --manifest-file "$(host_path "${SOURCE_ONE%.hdf5}.json")" \
            --scene "$(host_path "$SCENE_HOST")" --result-file "$(host_path "${SOURCE_ONE%.hdf5}.replay.json")" \
            --screenshot-dir "$(host_path "$SOURCE_ONE_REPLAY_SCREENSHOTS")" --replay-from-reset --headless
    fi
}
source_ten() {
    if [[ -f "$SOURCE_TEN" || -f "${SOURCE_TEN%.hdf5}.json" ]]; then
        if [[ "$RESUME" != 1 || ! -f "$SOURCE_TEN" || ! -f "${SOURCE_TEN%.hdf5}.json" ]]; then
            echo "source-ten artifact already exists; use --resume only after completing it" >&2
            exit 5
        fi
        python3 scripts/validate_rm75_mimic_pipeline.py --stage source --dataset-file "$SOURCE_TEN" --manifest-file "${SOURCE_TEN%.hdf5}.json" --expected-demos 10
    else
        part_args=()
        for index in $(seq 0 9); do
            part="$SOURCE_PART_ROOT/demo_${index}.hdf5"
            part_manifest="${part%.hdf5}.json"
            if [[ -f "$part" || -f "$part_manifest" ]]; then
                if [[ "$RESUME" != 1 || ! -f "$part" || ! -f "$part_manifest" ]]; then
                    echo "source-ten part artifact is incomplete: $part" >&2
                    exit 5
                fi
                python3 scripts/validate_rm75_mimic_pipeline.py --stage source --dataset-file "$part" --manifest-file "$part_manifest" --expected-demos 1
            else
                anchor_index=$((index % 9))
                read -r anchor_x anchor_y anchor_yaw <<< "${SOURCE_ANCHOR_OFFSETS[$anchor_index]}"
                docker_isaac /workspace/FaSim-Isaac/scripts/generate_rm75_scripted_sources.py \
                    --scene "$(host_path "$SCENE_HOST")" --output-file "$(host_path "$part")" \
                    --manifest-file "$(host_path "$part_manifest")" \
                    --screenshot-dir "$(host_path "$SOURCE_TEN_PART_SCREENSHOTS/demo_${index}")" \
                    --num-demos 1 --start-index "$index" --seed "$SEED" --reset-mode reachable_xy \
                    --reset-offset "$anchor_x" "$anchor_y" "$anchor_yaw" \
                    --production-manifest "$(host_path "$D2A_MANIFEST")" \
                    --attempt-limit 1 --settle-steps 60 --capture-pixels --headless
            fi
            part_args+=(--input "$part")
        done
        python3 scripts/merge_rm75_mimic_sources.py \
            "${part_args[@]}" --output-file "$SOURCE_TEN" \
            --manifest-file "${SOURCE_TEN%.hdf5}.json"
    fi
    if [[ ! -f "${SOURCE_TEN%.hdf5}.replay.json" ]]; then
        if [[ ! -d "$SOURCE_PART_ROOT" ]]; then
            echo "source-ten replay requires isolated source parts: $SOURCE_PART_ROOT" >&2
            exit 5
        fi
        replay_args=()
        for index in $(seq 0 9); do
            part="$SOURCE_PART_ROOT/demo_${index}.hdf5"
            part_manifest="${part%.hdf5}.json"
            part_result="$SOURCE_REPLAY_PART_ROOT/demo_${index}.json"
            if [[ -f "$part_result" ]]; then
                validate_args=(--stage replay --dataset-file "$part" --manifest-file "$part_manifest" --replay-file "$part_result" --expected-demos 1)
                python3 scripts/validate_rm75_mimic_pipeline.py "${validate_args[@]}"
            else
                docker_isaac /workspace/FaSim-Isaac/scripts/replay_rm75_mimic_dataset.py \
                    --dataset-file "$(host_path "$part")" --manifest-file "$(host_path "$part_manifest")" \
                    --scene "$(host_path "$SCENE_HOST")" --result-file "$(host_path "$part_result")" \
                    --screenshot-dir "$(host_path "$SOURCE_TEN_REPLAY_SCREENSHOTS/demo_${index}")" \
                    --replay-from-reset --headless
            fi
            replay_args+=(--input "$part_result")
        done
        python3 scripts/merge_rm75_mimic_replays.py \
            "${replay_args[@]}" --dataset-file "$SOURCE_TEN" \
            --manifest-file "${SOURCE_TEN%.hdf5}.json" \
            --output-file "${SOURCE_TEN%.hdf5}.replay.json"
    fi
}
annotate() {
    if [[ "$RESUME" == 1 && -f "$ANNOTATED" && -f "${ANNOTATED%.hdf5}.json" ]]; then
        python3 scripts/validate_rm75_mimic_pipeline.py --stage annotation --dataset-file "$ANNOTATED" --manifest-file "${ANNOTATED%.hdf5}.json" --input-file "$SOURCE_TEN" --expected-demos 10
        :
    else
        if [[ ! -d "$SOURCE_PART_ROOT" ]]; then
            echo "annotation requires isolated source parts: $SOURCE_PART_ROOT" >&2
            exit 5
        fi
        annotation_args=()
        ANNOTATED_PART_ROOT="${SOURCE_PART_ROOT}_annotated"
        for index in $(seq 0 9); do
            source_part="$SOURCE_PART_ROOT/demo_${index}.hdf5"
            source_part_manifest="${source_part%.hdf5}.json"
            annotated_part="$ANNOTATED_PART_ROOT/demo_${index}.hdf5"
            annotated_part_manifest="${annotated_part%.hdf5}.json"
            if [[ "$RESUME" == 1 && -f "$annotated_part" && -f "$annotated_part_manifest" ]]; then
                python3 scripts/validate_rm75_mimic_pipeline.py \
                    --stage annotation --dataset-file "$annotated_part" \
                    --manifest-file "$annotated_part_manifest" --input-file "$source_part" \
                    --expected-demos 1
            else
                docker_isaac /workspace/FaSim-Isaac/scripts/annotate_rm75_mimic.py \
                    --scene "$(host_path "$SCENE_HOST")" --input-file "$(host_path "$source_part")" \
                    --output-file "$(host_path "$annotated_part")" \
                    --source-manifest "$(host_path "$source_part_manifest")" \
                    --settle-steps 60 --headless
            fi
            annotation_args+=(--input "$annotated_part")
        done
        python3 scripts/merge_rm75_mimic_annotated.py \
            "${annotation_args[@]}" --source-file "$SOURCE_TEN" \
            --output-file "$ANNOTATED" --manifest-file "${ANNOTATED%.hdf5}.json"
    fi
}
annotate_external() {
    local source_file="${RM75_MIMIC_SOURCE_FILE:-}"
    local source_manifest="${RM75_MIMIC_SOURCE_MANIFEST:-}"
    if [[ -z "$source_file" || -z "$source_manifest" ]]; then
        echo "annotate-external 需要 RM75_MIMIC_SOURCE_FILE 和 RM75_MIMIC_SOURCE_MANIFEST" >&2
        exit 5
    fi
    if [[ ! -f "$source_file" || ! -f "$source_manifest" ]]; then
        echo "外部 source HDF5/manifest 不存在" >&2
        exit 5
    fi
    for path in "$source_file" "$source_manifest" "$ANNOTATED" "$ANNOTATED_MANIFEST"; do
        case "$path" in
            "$REPO_ROOT"/*) ;;
            *) echo "外部 annotation 文件必须位于仓库内: $path" >&2; exit 5 ;;
        esac
    done
    local expected_demos
    expected_demos="$(python3 - "$source_manifest" <<'PY'
import json
import sys
from pathlib import Path

metadata = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if not isinstance(metadata, dict):
    raise SystemExit("source manifest must be a JSON object")
count = metadata.get("num_demos")
if not isinstance(count, int) or count < 1:
    raise SystemExit("source manifest lacks a positive num_demos")
print(count)
PY
)"
    if [[ -f "$ANNOTATED" || -f "$ANNOTATED_MANIFEST" ]]; then
        if [[ "$RESUME" != 1 || ! -f "$ANNOTATED" || ! -f "$ANNOTATED_MANIFEST" ]]; then
            echo "external annotation artifact already exists or is incomplete; use --resume only for a complete pair" >&2
            exit 5
        fi
    else
        docker_isaac /workspace/FaSim-Isaac/scripts/annotate_rm75_mimic.py \
            --scene "$(host_path "$SCENE_HOST")" \
            --input-file "$(host_path "$source_file")" \
            --output-file "$(host_path "$ANNOTATED")" \
            --source-manifest "$(host_path "$source_manifest")" \
            --settle-steps 60 --headless
    fi
    annotation_source_kind_args=()
    if [[ -n "$BATCH_SOURCE_KIND" ]]; then
        annotation_source_kind_args=(--expected-source-kind "$BATCH_SOURCE_KIND")
    fi
    python3 scripts/validate_rm75_mimic_pipeline.py \
        --stage annotation --dataset-file "$ANNOTATED" \
        --manifest-file "$ANNOTATED_MANIFEST" --input-file "$source_file" \
        --expected-demos "$expected_demos" "${annotation_source_kind_args[@]}"
}
mimic_one() {
    if [[ "$RESUME" == 1 && -f "$GENERATED_ONE" && -f "${GENERATED_ONE%.hdf5}.json" ]]; then
        python3 scripts/validate_rm75_mimic_pipeline.py --stage generation --dataset-file "$GENERATED_ONE" --manifest-file "${GENERATED_ONE%.hdf5}.json" --input-file "$ANNOTATED" --expected-demos 1
        :
    else
        docker_isaac /workspace/FaSim-Isaac/scripts/generate_rm75_mimic_dataset.py \
            --scene "$(host_path "$SCENE_HOST")" --input-file "$(host_path "$ANNOTATED")" \
            --source-manifest "$(host_path "$ANNOTATED_MANIFEST")" \
            --output-file "$(host_path "$GENERATED_ONE")" --generation-num-trials 1 \
            --object-seed "$TARGET_SEED" --production-manifest "$(host_path "$D2A_MANIFEST")" \
            --settle-steps 60 --max-failures "$MAX_FAILURES" --headless
    fi
    if [[ ! -f "${GENERATED_ONE%.hdf5}.replay.json" ]]; then
        docker_isaac /workspace/FaSim-Isaac/scripts/replay_rm75_mimic_dataset.py \
            --dataset-file "$(host_path "$GENERATED_ONE")" --manifest-file "$(host_path "${GENERATED_ONE%.hdf5}.json")" \
            --scene "$(host_path "$SCENE_HOST")" --result-file "$(host_path "${GENERATED_ONE%.hdf5}.replay.json")" \
            --screenshot-dir "$(host_path "$GENERATED_ONE_REPLAY_SCREENSHOTS")" \
            --replay-from-reset --preserve-reset-object-state --reencode-targets \
            --physical-success-only --headless
    fi
}
mimic_ten() {
    if [[ "$RESUME" == 1 && -f "$GENERATED_TEN" && -f "${GENERATED_TEN%.hdf5}.json" ]]; then
        python3 scripts/validate_rm75_mimic_pipeline.py --stage generation --dataset-file "$GENERATED_TEN" --manifest-file "${GENERATED_TEN%.hdf5}.json" --input-file "$ANNOTATED" --expected-demos 10
    else
        generation_args=()
        for index in $(seq 0 9); do
            part="$GENERATED_PART_ROOT/demo_${index}.hdf5"
            part_manifest="${part%.hdf5}.json"
            if [[ "$RESUME" == 1 && -f "$part" && -f "$part_manifest" ]]; then
                python3 scripts/validate_rm75_mimic_pipeline.py \
                    --stage generation --dataset-file "$part" \
                    --manifest-file "$part_manifest" --input-file "$ANNOTATED" \
                    --expected-demos 1
            else
                docker_isaac /workspace/FaSim-Isaac/scripts/generate_rm75_mimic_dataset.py \
                    --scene "$(host_path "$SCENE_HOST")" --input-file "$(host_path "$ANNOTATED")" \
                    --source-manifest "$(host_path "$ANNOTATED_MANIFEST")" \
                    --output-file "$(host_path "$part")" --generation-num-trials 1 \
                    --object-seed "$((TARGET_SEED + index))" \
                    --production-manifest "$(host_path "$D2A_MANIFEST")" \
                    --settle-steps 60 --max-failures "$MAX_FAILURES" --headless
            fi
            generation_args+=(--input "$part")
        done
        python3 scripts/merge_rm75_mimic_generated.py \
            "${generation_args[@]}" --source-file "$ANNOTATED" \
            --output-file "$GENERATED_TEN" \
            --manifest-file "${GENERATED_TEN%.hdf5}.json"
    fi
    if [[ ! -f "${GENERATED_TEN%.hdf5}.replay.json" ]]; then
        replay_args=()
        for index in $(seq 0 9); do
            part_result="$GENERATED_REPLAY_PART_ROOT/demo_${index}.json"
            if [[ -f "$part_result" ]]; then
                validate_args=(--stage replay --dataset-file "$GENERATED_TEN" --manifest-file "${GENERATED_TEN%.hdf5}.json" --replay-file "$part_result" --expected-demos 1 --allow-physical-success-only)
                python3 scripts/validate_rm75_mimic_pipeline.py "${validate_args[@]}"
            else
                docker_isaac /workspace/FaSim-Isaac/scripts/replay_rm75_mimic_dataset.py \
                    --dataset-file "$(host_path "$GENERATED_TEN")" \
                    --manifest-file "$(host_path "${GENERATED_TEN%.hdf5}.json")" \
                    --scene "$(host_path "$SCENE_HOST")" --demo-name "demo_${index}" \
                    --result-file "$(host_path "$part_result")" \
                    --replay-from-reset --preserve-reset-object-state \
                    --reencode-targets --physical-success-only --headless
            fi
            replay_args+=(--input "$part_result")
        done
        python3 scripts/merge_rm75_mimic_replays.py \
            "${replay_args[@]}" --dataset-file "$GENERATED_TEN" \
            --manifest-file "${GENERATED_TEN%.hdf5}.json" \
            --output-file "${GENERATED_TEN%.hdf5}.replay.json"
    fi
}
batch_input_gate() {
    if [[ "$BATCH_INPUT_FILE" != "$REPO_ROOT"/* || "$BATCH_INPUT_MANIFEST" != "$REPO_ROOT"/* ]]; then
        echo "RM75_MIMIC_BATCH_INPUT_FILE/MANIFEST 必须位于仓库内" >&2
        exit 5
    fi
    batch_source_kind_args=()
    if [[ -n "$BATCH_SOURCE_KIND" ]]; then
        batch_source_kind_args=(--expected-source-kind "$BATCH_SOURCE_KIND")
    fi
    python3 scripts/validate_rm75_mimic_pipeline.py \
        --stage annotation --dataset-file "$BATCH_INPUT_FILE" \
        --manifest-file "$BATCH_INPUT_MANIFEST" --expected-demos "$BATCH_INPUT_DEMOS" \
        "${batch_source_kind_args[@]}"
}
batch_generate() {
    batch_input_gate
    batch_manifest="${BATCH_GENERATED%.hdf5}.json"
    if [[ -f "$BATCH_GENERATED" || -f "$batch_manifest" ]]; then
        if [[ "$RESUME" != 1 || ! -f "$BATCH_GENERATED" || ! -f "$batch_manifest" ]]; then
            echo "Mimic batch artifact already exists or is incomplete; use --resume after checking it" >&2
            exit 5
        fi
        python3 scripts/validate_rm75_mimic_pipeline.py \
            --stage generation --dataset-file "$BATCH_GENERATED" \
            --manifest-file "$batch_manifest" --input-file "$BATCH_INPUT_FILE" \
            --expected-demos "$BATCH_DEMOS"
        return
    fi
    mkdir -p "$BATCH_PART_ROOT"
    generation_args=()
    for index in $(seq 0 $((BATCH_DEMOS - 1))); do
        part="$BATCH_PART_ROOT/demo_${index}.hdf5"
        part_manifest="${part%.hdf5}.json"
        if [[ -f "$part" || -f "$part_manifest" ]]; then
            if [[ "$RESUME" != 1 || ! -f "$part" || ! -f "$part_manifest" ]]; then
                echo "Mimic batch part artifact is incomplete: $part" >&2
                exit 5
            fi
            python3 scripts/validate_rm75_mimic_pipeline.py \
                --stage generation --dataset-file "$part" --manifest-file "$part_manifest" \
                --input-file "$BATCH_INPUT_FILE" --expected-demos 1
        else
            docker_isaac /workspace/FaSim-Isaac/scripts/generate_rm75_mimic_dataset.py \
                --scene "$(host_path "$SCENE_HOST")" --input-file "$(host_path "$BATCH_INPUT_FILE")" \
                --source-manifest "$(host_path "$BATCH_INPUT_MANIFEST")" \
                --output-file "$(host_path "$part")" --generation-num-trials 1 \
                --object-seed "$((TARGET_SEED + index))" \
                --production-manifest "$(host_path "$D2A_MANIFEST")" \
                --settle-steps 60 --max-failures "$MAX_FAILURES" --headless
        fi
        generation_args+=(--input "$part")
    done
    python3 scripts/merge_rm75_mimic_generated.py \
        "${generation_args[@]}" --expected-demos "$BATCH_DEMOS" \
        --source-file "$BATCH_INPUT_FILE" --output-file "$BATCH_GENERATED" \
        --manifest-file "$batch_manifest"
}
batch_sample_indices() {
    python3 - "$BATCH_SAMPLE_SELECTION" <<'PY'
import json
import sys
from pathlib import Path

selection = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for index in selection["indices"]:
    print(int(index))
PY
}
batch_replay() {
    batch_manifest="${BATCH_GENERATED%.hdf5}.json"
    if [[ "$RESUME" == 1 ]]; then
        python3 scripts/select_rm75_mimic_replay_sample.py \
            --dataset-file "$BATCH_GENERATED" --manifest-file "$batch_manifest" \
            --selection-file "$BATCH_SAMPLE_SELECTION" --count "$BATCH_SAMPLE_COUNT" \
            --seed "$BATCH_SAMPLE_SEED" --resume
    else
        python3 scripts/select_rm75_mimic_replay_sample.py \
            --dataset-file "$BATCH_GENERATED" --manifest-file "$batch_manifest" \
            --selection-file "$BATCH_SAMPLE_SELECTION" --count "$BATCH_SAMPLE_COUNT" \
            --seed "$BATCH_SAMPLE_SEED"
    fi
    mapfile -t sample_indices < <(batch_sample_indices)
    if [[ "${#sample_indices[@]}" -ne "$BATCH_SAMPLE_COUNT" ]]; then
        echo "sample selection count mismatch: ${#sample_indices[@]}" >&2
        exit 5
    fi
    if [[ -f "$BATCH_SAMPLE_REPLAY" ]]; then
        if [[ "$RESUME" != 1 ]]; then
            echo "sample replay artifact already exists; use --resume" >&2
            exit 5
        fi
        python3 scripts/validate_rm75_mimic_pipeline.py \
            --stage replay --dataset-file "$BATCH_GENERATED" --manifest-file "$batch_manifest" \
            --replay-file "$BATCH_SAMPLE_REPLAY" --expected-demos "$BATCH_SAMPLE_COUNT" \
            --allow-physical-success-only --allow-formal-failures \
            --minimum-successes "$BATCH_MIN_SUCCESS"
        return
    fi
    mkdir -p "$BATCH_REPLAY_PART_ROOT"
    replay_args=()
    merge_sample_args=()
    # A sample replay is one isolated Isaac process per demo; --resume validates
    # a complete result pair and never silently regenerates a missing half.
    for index in "${sample_indices[@]}"; do
        part_result="$BATCH_REPLAY_PART_ROOT/demo_${index}.json"
        if [[ -f "$part_result" ]]; then
            if [[ "$RESUME" != 1 ]]; then
                echo "sample replay part already exists; use --resume: $part_result" >&2
                exit 5
            fi
            python3 scripts/validate_rm75_mimic_pipeline.py \
                --stage replay --dataset-file "$BATCH_GENERATED" --manifest-file "$batch_manifest" \
                --replay-file "$part_result" --expected-demos 1 \
                --allow-physical-success-only --allow-formal-failures --minimum-successes 0
        else
            docker_isaac /workspace/FaSim-Isaac/scripts/replay_rm75_mimic_dataset.py \
                --dataset-file "$(host_path "$BATCH_GENERATED")" \
                --manifest-file "$(host_path "$batch_manifest")" \
                --scene "$(host_path "$SCENE_HOST")" --demo-name "demo_${index}" \
                --result-file "$(host_path "$part_result")" \
                --replay-from-reset --preserve-reset-object-state --reencode-targets \
                --physical-success-only --record-failure --headless
        fi
        replay_args+=(--input "$part_result")
        merge_sample_args+=(--sample-index "$index")
    done
    python3 scripts/merge_rm75_mimic_replays.py \
        "${replay_args[@]}" --expected-demos "$BATCH_SAMPLE_COUNT" \
        --allow-failures --minimum-successes "$BATCH_MIN_SUCCESS" \
        --sample-seed "$BATCH_SAMPLE_SEED" "${merge_sample_args[@]}" \
        --dataset-file "$BATCH_GENERATED" --manifest-file "$batch_manifest" \
        --output-file "$BATCH_SAMPLE_REPLAY"
    python3 scripts/validate_rm75_mimic_pipeline.py \
        --stage replay --dataset-file "$BATCH_GENERATED" --manifest-file "$batch_manifest" \
        --replay-file "$BATCH_SAMPLE_REPLAY" --expected-demos "$BATCH_SAMPLE_COUNT" \
        --allow-physical-success-only --allow-formal-failures \
        --minimum-successes "$BATCH_MIN_SUCCESS"
}
batch_video_indices() {
    python3 - "$BATCH_VIDEO_SELECTION" <<'PY'
import json
import sys
from pathlib import Path

selection = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for index in selection["indices"]:
    print(int(index))
PY
}
batch_videos() {
    batch_manifest="${BATCH_GENERATED%.hdf5}.json"
    if [[ "$RESUME" == 1 ]]; then
        python3 scripts/select_rm75_mimic_video_pair.py \
            --manifest-file "$batch_manifest" --selection-file "$BATCH_VIDEO_SELECTION" --resume
    else
        python3 scripts/select_rm75_mimic_video_pair.py \
            --manifest-file "$batch_manifest" --selection-file "$BATCH_VIDEO_SELECTION"
    fi
    mapfile -t video_indices < <(batch_video_indices)
    if [[ "${#video_indices[@]}" -ne 2 ]]; then
        echo "video selection must contain two demos" >&2
        exit 5
    fi
    mkdir -p "$BATCH_VIDEO_ROOT" "$BATCH_VIDEO_RESULT_ROOT"
    for index in "${video_indices[@]}"; do
        video_file="$BATCH_VIDEO_ROOT/demo_${index}.mp4"
        result_file="$BATCH_VIDEO_RESULT_ROOT/demo_${index}.json"
        if [[ -f "$video_file" || -f "$result_file" ]]; then
            if [[ "$RESUME" != 1 || ! -f "$video_file" || ! -f "$result_file" ]]; then
                echo "video artifact is incomplete: demo_${index}" >&2
                exit 5
            fi
            python3 scripts/validate_rm75_mimic_pipeline.py \
                --stage replay --dataset-file "$BATCH_GENERATED" \
                --manifest-file "$batch_manifest" --replay-file "$result_file" \
                --expected-demos 1 --allow-physical-success-only
            continue
        fi
        docker_isaac /workspace/FaSim-Isaac/scripts/replay_rm75_mimic_dataset.py \
            --dataset-file "$(host_path "$BATCH_GENERATED")" \
            --manifest-file "$(host_path "$batch_manifest")" \
            --scene "$(host_path "$SCENE_HOST")" --demo-name "demo_${index}" \
            --result-file "$(host_path "$result_file")" \
            --video-file "$(host_path "$video_file")" --video-camera scene --video-fps 10 \
            --replay-from-reset --preserve-reset-object-state --reencode-targets \
            --physical-success-only --headless
    done
}
verify_batch() {
    batch_source_kind_args=()
    if [[ -n "$BATCH_SOURCE_KIND" ]]; then
        batch_source_kind_args=(--expected-source-kind "$BATCH_SOURCE_KIND")
    fi
    python3 scripts/validate_rm75_mimic_batch.py \
        --dataset-file "$BATCH_GENERATED" --manifest-file "${BATCH_GENERATED%.hdf5}.json" \
        --sample-file "$BATCH_SAMPLE_REPLAY" --sample-selection "$BATCH_SAMPLE_SELECTION" \
        --video-selection "$BATCH_VIDEO_SELECTION" --video-report-dir "$BATCH_VIDEO_RESULT_ROOT" \
        --video-dir "$BATCH_VIDEO_ROOT" --expected-demos "$BATCH_DEMOS" \
        --sample-count "$BATCH_SAMPLE_COUNT" --minimum-successes "$BATCH_MIN_SUCCESS" \
        "${batch_source_kind_args[@]}"
    echo "RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-batch"
}
mimic_batch() {
    batch_generate
    batch_replay
    batch_videos
    verify_batch
}
verify_all() {
    python3 scripts/validate_rm75_mimic_pipeline.py --stage all \
        --source-one-file "$SOURCE_ONE" --source-one-manifest "${SOURCE_ONE%.hdf5}.json" \
        --source-one-replay "${SOURCE_ONE%.hdf5}.replay.json" \
        --source-ten-file "$SOURCE_TEN" --source-ten-manifest "${SOURCE_TEN%.hdf5}.json" \
        --source-ten-replay "${SOURCE_TEN%.hdf5}.replay.json" \
        --annotated-file "$ANNOTATED" --annotated-manifest "${ANNOTATED%.hdf5}.json" \
        --generated-one-file "$GENERATED_ONE" --generated-one-manifest "${GENERATED_ONE%.hdf5}.json" \
        --generated-one-replay "${GENERATED_ONE%.hdf5}.replay.json" \
        --generated-ten-file "$GENERATED_TEN" --generated-ten-manifest "${GENERATED_TEN%.hdf5}.json" \
        --generated-ten-replay "${GENERATED_TEN%.hdf5}.replay.json"
    echo "RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-all"
}

case "$STAGE" in
    source-one) source_one;;
    source-ten) source_ten;;
    annotate) annotate;;
    annotate-external) annotate_external;;
    mimic-one) mimic_one;;
    mimic-ten) mimic_ten;;
    mimic-batch) mimic_batch;;
    verify-batch) verify_batch;;
    verify-all) verify_all;;
    all) source_one; source_ten; annotate; mimic_one; mimic_ten; verify_all;;
esac
