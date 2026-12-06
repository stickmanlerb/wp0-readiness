"""Print the evaluation of one fixture case: python3 -m mediacheck_ref fixtures/cases/<case>.json"""

import json
import sys
from pathlib import Path

from .evaluator import evaluate_service

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    config = json.loads((ROOT / "fixtures" / "config.json").read_text(encoding="utf-8"))
    case = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    result = evaluate_service(config, case["service_id"], case["evidence"], case["now"])
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
