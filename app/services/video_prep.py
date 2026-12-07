import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()


def merge_lead_message(main_video: Path, lead_clip: Path, output_path: Path) -> Path:
    """Append a silent lead message clip onto the end of main_video using FFmpeg."""
    if not main_video.exists():
        raise FileNotFoundError(f"Main video not found: {main_video}")
    if not lead_clip.exists():
        raise FileNotFoundError(f"Lead clip not found: {lead_clip}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        p1 = str(main_video.resolve()).replace("'", "'\\''")
        p2 = str(lead_clip.resolve()).replace("'", "'\\''")
        tf.write(f"file '{p1}'\nfile '{p2}'\n")
        list_path = tf.name

    try:
        cmd = [
            FFMPEG_EXE,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            list_path,
            "-c",
            "copy",
            str(output_path),
        ]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg lead merge failed:\n{proc.stderr[-500:]}")
    finally:
        Path(list_path).unlink(missing_ok=True)

    return output_path
