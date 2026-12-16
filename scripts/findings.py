"""Summarizes a live-check report: findings per span, without the noise.

Leaves out `not_stable` (every GenAI convention is in development), opt-in
and conditionally required attributes, and recommended attributes a span
doesn't set, so what remains is what breaks the conventions. Attributes outside the
gen_ai.* and a2a.* namespaces (HTTP, vendor and replay attributes) are left
out too: the GenAI registry doesn't declare them.
"""

import json
import sys
from collections import defaultdict

QUIET = {
    "not_stable",
    "opt_in_attribute_not_present",
    "conditionally_required_attribute_not_present",
    "recommended_attribute_not_present",
    "entity_recommended_attribute_not_present",
    "extends_namespace",
    # The gen_ai.main_agent entity is optional: the conventions say not to emit
    # it without a stable agent ID, which these agents don't have. Live-check
    # still asks for its identity on every span that may carry it.
    "entity_required_attribute_not_present",
}


GENAI = ("gen_ai.", "a2a.")


def advice(result):
    return [a for a in (result or {}).get("all_advice", []) if a["id"] not in QUIET]


def in_scope(key):
    return not key or key.startswith(GENAI)


def collect(report):
    """Returns {span: set of findings} for every span in the report."""
    by_span = defaultdict(set)
    for sample in report["samples"]:
        span = sample.get("span")
        if not span:
            continue
        key = f"{span['name']} ({span['kind']})"
        by_span[key]
        for a in advice(span.get("live_check_result")):
            if not in_scope(a["context"].get("attribute_key", "")):
                continue
            by_span[key].add(f"{a['level']}: {a['id']} {a['context'].get('attribute_key', '')}".rstrip())
        for attr in span.get("attributes", []):
            if not in_scope(attr["name"]):
                continue
            for a in advice(attr.get("live_check_result")):
                by_span[key].add(f"{a['level']}: {a['id']} {attr['name']}")
    return by_span


def main(path):
    for key, found in sorted(collect(json.load(open(path))).items()):
        print(key)
        for line in sorted(found) or ["no findings"]:
            print(f"  {line}")


if __name__ == "__main__":
    main(sys.argv[1])
