"""Compile and minify UI assets.

Use only the standard library: the wheel hook imports this before dependencies
are installed.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

SUFFIXES = {".html", ".css", ".js", ".svg"}

TAILWIND_SOURCE = Path(__file__).resolve().parents[2] / "ui" / "tailwind.css"


def compile_css(
    output: Path, source: Path = TAILWIND_SOURCE, tailwind_bin: str = "tailwindcss"
) -> Path:
    """Compile the Tailwind stylesheet."""
    exe = shutil.which(tailwind_bin)
    if exe is None:
        raise FileNotFoundError(
            f"{tailwind_bin!r} not found on PATH (https://tailwindcss.com/docs/installation/tailwind-cli)"
        )
    if not source.is_file():
        raise FileNotFoundError(f"{source} not found: run this from a source checkout")
    done = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [exe, "-i", str(source), "-o", str(output)],
        capture_output=True,
        text=True,
        check=False,  # the exit status is checked below, to report the compiler's own message
    )
    if done.returncode:
        raise RuntimeError(f"tailwindcss failed:\n{done.stderr.strip()}")
    return output


def build(static_dir: Path, minify_bin: str = "minify") -> list[Path]:
    """Minify assets into static_dir/dist and return their paths."""
    exe = shutil.which(minify_bin)
    if exe is None:
        raise FileNotFoundError(
            f"{minify_bin!r} not found on PATH (https://github.com/tdewolff/minify)"
        )
    dist = static_dir / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    dist.mkdir()
    written = []
    for src in sorted(
        p for p in static_dir.iterdir() if p.is_file() and p.suffix in SUFFIXES
    ):
        target = dist / src.name
        subprocess.run(  # noqa: S603 - fixed argv, no shell
            [exe, "-o", str(target), str(src)], check=True, capture_output=True
        )
        written.append(target)
    return written


def serving_root(static_dir: Path) -> Path:
    """Prefer built assets over source files."""
    dist = static_dir / "dist"
    return dist if (dist / "index.html").is_file() else static_dir
