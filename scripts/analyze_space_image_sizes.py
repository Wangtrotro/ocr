"""Quick-and-dirty helper to inspect image size distribution in space_content."""

from __future__ import annotations

import argparse
import csv
import io
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable

import requests
from PIL import Image

URL_SPLIT = re.compile(r"[，,\s]+")


def extract_image_urls(text: str) -> list[str]:
    if not text:
        return []
    cleaned = text.replace("\n", ",")
    return [part.strip() for part in URL_SPLIT.split(cleaned) if part.strip().startswith("http")]


def iter_space_image_urls(csv_path: Path) -> Iterable[str]:
    with csv_path.open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if "space_content" not in reader.fieldnames:
            raise ValueError(f"{csv_path} does not have space_content column")
        for row in reader:
            content = (row.get("space_content") or "").strip()
            for url in extract_image_urls(content):
                yield url


def fetch_metadata(urls: Iterable[str], timeout: float = 10.0) -> dict[str, dict[str, int] | None]:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "space-image-audit/0.1",
        }
    )
    meta: dict[str, dict[str, int] | None] = {}
    for idx, url in enumerate(urls, start=1):
        try:
            resp = session.get(url, timeout=timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:  # pragma: no cover - best-effort tool
            print(f"[warn] failed to download #{idx} {url}: {exc}", file=sys.stderr)
            meta[url] = None
            continue
        try:
            with Image.open(io.BytesIO(resp.content)) as img:
                width, height = img.size
                fmt = (img.format or "").upper() or "unknown"
        except Exception as exc:  # pragma: no cover - external data
            print(f"[warn] failed to parse #{idx} {url}: {exc}", file=sys.stderr)
            meta[url] = None
            continue
        meta[url] = {
            "width": width,
            "height": height,
            "bytes": len(resp.content),
            "format": fmt,
        }
    return meta


def describe(values: list[int]) -> dict[str, float]:
    if not values:
        return {}
    return {
        "count": len(values),
        "min": min(values),
        "max": max(values),
        "median": statistics.median(values),
        "mean": statistics.fmean(values),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze whiteboard image sizes embedded in space_content.")
    parser.add_argument("--dataset", required=True, type=Path, help="Path to merged CSV dataset.")
    parser.add_argument("--top", type=int, default=10, help="Show top-N most common resolutions.")
    args = parser.parse_args()

    urls = list(iter_space_image_urls(args.dataset))
    if not urls:
        print("No image URLs detected in space_content.")
        return

    url_counter = Counter(urls)
    unique_urls = sorted(url_counter.keys())
    print(f"[info] total image slots={len(urls)}, unique urls={len(unique_urls)}")

    metadata = fetch_metadata(unique_urls)

    size_counter: Counter[tuple[int, int]] = Counter()
    fmt_counter: Counter[str] = Counter()
    width_values: list[int] = []
    height_values: list[int] = []
    file_sizes: list[int] = []
    missing_urls: list[str] = []

    for url, info in metadata.items():
        count = url_counter[url]
        if not info:
            missing_urls.append(url)
            continue
        size_counter[(info["width"], info["height"])] += count
        fmt_counter[info["format"]] += count
        width_values.extend([info["width"]] * count)
        height_values.extend([info["height"]] * count)
        file_sizes.extend([info["bytes"]] * count)

    print(f"[info] downloaded={len(metadata) - len(missing_urls)}, failed={len(missing_urls)}")
    if missing_urls:
        print(f"[warn] failed urls ({len(missing_urls)}):")
        for url in missing_urls:
            print(f"  {url}")

    print("\n[distribution] common resolutions:")
    total = sum(size_counter.values())
    for (width, height), cnt in size_counter.most_common(args.top):
        pct = (cnt / total * 100) if total else 0
        print(f"  {width}x{height}: {cnt} slots ({pct:.1f}%)")

    fmt_total = sum(fmt_counter.values())
    print("\n[file formats]:")
    for fmt, cnt in fmt_counter.most_common():
        pct = (cnt / fmt_total * 100) if fmt_total else 0
        print(f"  {fmt}: {cnt} slots ({pct:.1f}%)")

    print("\n[width stats]:", describe(width_values))
    print("[height stats]:", describe(height_values))
    print("[file size bytes stats]:", describe(file_sizes))


if __name__ == "__main__":
    main()
