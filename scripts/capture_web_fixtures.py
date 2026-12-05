"""Re-capture the front end's test fixtures from the real API.

Every file in web/tests/fixtures/ is a real response: its request, its HTTP
status and its body. This replays each saved request against hdi.api in-process
(the same code path the server runs) and writes the fresh response back, so the
fixtures follow the API whenever a response gains a field.

    python -m hdi.seed
    python -m scripts.capture_web_fixtures

New fixtures are added by listing them in NEW below; index.json is rewritten to
match what is on disk.
"""

import json
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hdi import api  # noqa: E402

FIXTURES = ROOT / "web" / "tests" / "fixtures"

# Fixtures that did not exist before; (name, method, path, body).
NEW = [
    ("check-licorice-warfarin", "GET", "/interactions/check?medicine_a=Licorice&medicine_b=Warfarin", None),
    ("check-giloy-insulin", "GET", "/interactions/check?medicine_a=Giloy&medicine_b=Insulin", None),
    ("qa-pair-question", "POST", "/qa", {"question": "Does garlic interact with warfarin?"}),
    ("qa-medicine-question", "POST", "/qa", {"question": "What interacts with warfarin?"}),
    ("qa-not-documented", "POST", "/qa", {"question": "Is it ok to take ashwagandha with aspirin?"}),
    ("qa-out-of-scope", "POST", "/qa", {"question": "What should I take for a headache?"}),
    ("check-kalonji-clopidogrel", "GET", "/interactions/check?medicine_a=Kalonji&medicine_b=Clopidogrel", None),
]


def replay(method, path, body):
    parts = urlsplit(path)
    params = dict(parse_qsl(parts.query, keep_blank_values=True))
    return api.handle(method, parts.path, params, body)


def main():
    names = sorted(p.stem for p in FIXTURES.glob("*.json") if p.name != "index.json")
    requests = {}
    for name in names:
        saved = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
        request = saved["request"]
        requests[name] = (request["method"], request["path"], request.get("body"))
    for name, method, path, body in NEW:
        requests[name] = (method, path, body)

    index = {}
    for name in sorted(requests):
        method, path, body = requests[name]
        status, response = replay(method, path, body)
        payload = {
            "request": {"method": method, "path": path, "body": body},
            "status": status,
            "response": response,
        }
        (FIXTURES / f"{name}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        index[name] = {"method": method, "path": path, "status": status}
        print(f"{status}  {name}")

    (FIXTURES / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    print(f"\n{len(index)} fixtures written to {FIXTURES.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
