from __future__ import annotations

import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "benchmarks" / "raw"


def number(pattern: str, text: str, default: float | None = 0.0) -> float | None:
    match = re.search(pattern, text, re.MULTILINE)
    return float(match.group(1).replace(",", "")) if match else default


def parse(path: Path) -> dict[str, float | None]:
    text = path.read_text(encoding="utf-8", errors="replace")
    percentiles = {}
    in_table = False
    for line in text.splitlines():
        if "Percentage of the requests served" in line:
            in_table = True
            continue
        if in_table:
            match = re.match(r"\s*(50|90|99)%\s+([\d.]+)", line)
            if match:
                percentiles[f"p{match.group(1)}"] = float(match.group(2))
    completed_match = re.search(r"Total of (\d+) requests completed", text)
    return {
        "rps": number(r"Requests per second:\s+([\d.]+)", text, None),
        "mean_ms": number(r"Time per request:\s+([\d.]+)\s+\[ms\] \(mean\)", text, None),
        "p50": percentiles.get("p50"), "p90": percentiles.get("p90"), "p99": percentiles.get("p99"),
        "non2xx": number(r"Non-2xx responses:\s+([\d.]+)", text, 0),
        "failed": number(r"Failed requests:\s+([\d.]+)", text, 0),
        "keepalive": number(r"Keep-Alive requests:\s+([\d.]+)", text, 0),
        "completed": float(completed_match.group(1)) if completed_match else None,
    }


def median(rows: list[dict[str, float | None]], key: str) -> float | None:
    values = [row[key] for row in rows if row[key] is not None]
    return statistics.median(values) if values else None


def main() -> int:
    groups: dict[str, list[dict[str, float | None]]] = {}
    for path in sorted(RAW.glob("*.txt")):
        match = re.match(r"(.+)_r[0-9]+\.txt$", path.name)
        if match:
            groups.setdefault(match.group(1), []).append(parse(path))
    print("scenario | runs | median req/s [min-max] | mean ms | p50/p90/p99 ms | non-2xx | failed | keep-alive")
    for name, rows in groups.items():
        valid = [row for row in rows if row["rps"] is not None]
        if not valid:
            partial = [row["completed"] for row in rows if row["completed"] is not None]
            completion = f"ABORTED ({statistics.median(partial):.0f} completed)" if partial else "NO DATA"
            print(f"{name} | {len(rows)} | {completion} | -- | -- | -- | -- | --")
            continue
        rates = [float(row["rps"]) for row in valid]
        fmt = lambda key: "--" if median(valid, key) is None else f"{median(valid, key):.2f}"
        print(f"{name} | {len(rows)} ({len(valid)} complete) | {statistics.median(rates):.2f} [{min(rates):.2f}-{max(rates):.2f}] | "
              f"{fmt('mean_ms')} | {fmt('p50')}/{fmt('p90')}/{fmt('p99')} | "
              f"{fmt('non2xx')} | {fmt('failed')} | {fmt('keepalive')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
