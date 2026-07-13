"""Pretty-print a VentureGraph JSON (from stdin) as an indented tree. Used by demo.sh."""

import json
import sys

TIER_ABBR = {"major": "MAJOR", "medium": "MEDIUM", "mini": "MINI", "nano": "NANO"}


def walk(nodes: list, indent: int = 0) -> None:
    for n in nodes:
        rr = "  🟥 RED RECTANGLE" if n.get("red_rectangle") else ""
        meta = "" if indent == 0 else f"  (rvi={n['rvi']} · {n['est_hours']}h · {n['risk']})"
        print("  " * indent + f"[{n['id']}] {TIER_ABBR.get(n['tier'], n['tier'])}: {n['title']}{meta}{rr}")
        walk(n.get("children", []), indent + 1)


def main() -> None:
    g = json.load(sys.stdin)
    if "nodes" not in g:
        print(json.dumps(g, indent=2))  # error payload — show it raw
        return
    s = g["stats"]
    print(f"\n=== VENTURE GRAPH · {g['company']} ===")
    print(f"tiers: {' → '.join(g['generated_tiers'])}")
    print(
        f"nodes: {s['total_nodes']}  "
        f"(major {s['counts']['major']} · medium {s['counts']['medium']} · "
        f"mini {s['counts']['mini']} · nano {s['counts']['nano']})  |  "
        f"~{s['total_est_hours']}h leaf effort  |  {s['red_rectangle_count']} red rectangles"
    )
    print(f"grounded in: {', '.join(g['knowledge_sources'])}\n")
    walk(g["nodes"])
    print()
    for note in g.get("notes", []):
        print(f"• {note}")


if __name__ == "__main__":
    main()
