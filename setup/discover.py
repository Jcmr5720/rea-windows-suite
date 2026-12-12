"""Search local tools/list exports without connecting to a runtime."""
import argparse
import json
from pathlib import Path
import re
import sys


def select(raw, query="", offset=0, limit=10, detail=False):
    if len(raw) > 8388608 or offset < 0 or not 1 <= limit <= 100:
        raise ValueError("bounds")
    data = json.loads(raw)
    pages = data if isinstance(data, list) else [data]
    if not 1 <= len(pages) <= 128:
        raise ValueError("pages")
    tools = {}
    cursors = set()
    for i, page in enumerate(pages):
        result = page.get("result", page)
        cursor = result.get("nextCursor")
        if cursor is not None:
            if not isinstance(cursor, str) or not cursor or cursor in cursors:
                raise ValueError("cursor")
            cursors.add(cursor)
        if (cursor is not None) != (i + 1 < len(pages)) or not isinstance(result["tools"], list):
            raise ValueError("incomplete")
        for item in result["tools"]:
            name = item["name"]
            if not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,128}", name) or name in tools:
                raise ValueError("name")
            tools[name] = item
    terms = query.casefold().split()
    if len(terms) > 16 or len(query) > 512:
        raise ValueError("query")
    matches = []
    for name, item in tools.items():
        text = (name + " " + item.get("description", "")).casefold()
        if all(t in text for t in terms):
            matches.append(name)
    matches.sort(key=lambda n: (n.casefold() != query.casefold(), -sum(t in n.casefold() for t in terms), n))
    end = offset + limit
    return {"total": len(matches), "items": [tools[n] if detail else n for n in matches[offset:end]],
            "next_offset": end if end < len(matches) else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--detail", action="store_true")
    args = parser.parse_args()
    try:
        with args.catalog.open("rb") as stream:
            result = select(stream.read(8388609), args.query, args.offset, args.limit, args.detail)
        print(json.dumps(result, separators=(",", ":"), allow_nan=False))
    except (ValueError, OSError, AttributeError, TypeError, KeyError, RecursionError):
        print("Invalid or incomplete catalog, query or page.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
