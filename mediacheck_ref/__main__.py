"""Print the evaluation of one fixture case: python3 -m mediacheck_ref fixtures/cases/<case>.json"""

import json
import sys
from pathlib import Path

from .casefile import evaluate_case


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    case = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    print(json.dumps(evaluate_case(case), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
