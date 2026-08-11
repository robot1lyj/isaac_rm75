#!/usr/bin/env python3
"""Export the RGB observation stream from one episode to an H.264 MP4."""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

import h5py
import numpy as np


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--fps", type=float, default=10.0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("ffmpeg is required to export MP4")

    args.destination.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(args.dataset, "r") as source:
        images = source["data/demo_0/obs/agentview_image"]
        if images.ndim != 4 or images.shape[-1] != 3:
            raise ValueError(f"expected RGB array [T,H,W,3], got {images.shape}")
        frame_count, height, width, _ = images.shape
        if width % 2 or height % 2:
            raise ValueError(f"H.264 yuv420p requires even dimensions, got {width}x{height}")

        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            f"{width}x{height}",
            "-framerate",
            str(args.fps),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(args.destination),
        ]
        process = subprocess.Popen(command, stdin=subprocess.PIPE)
        assert process.stdin is not None
        try:
            for index in range(frame_count):
                frame = np.asarray(images[index], dtype=np.uint8)
                process.stdin.write(np.ascontiguousarray(frame).tobytes())
        finally:
            process.stdin.close()
        return_code = process.wait()
        if return_code:
            raise RuntimeError(f"ffmpeg failed with exit code {return_code}")

    size_mb = args.destination.stat().st_size / (1024 * 1024)
    duration = frame_count / args.fps
    print(
        "ORIGINAL_EPISODE_MP4 "
        f"{args.destination} frames={frame_count} resolution={width}x{height} "
        f"fps={args.fps:g} duration_s={duration:.2f} size_mb={size_mb:.2f}"
    )


if __name__ == "__main__":
    main()
