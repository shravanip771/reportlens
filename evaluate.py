"""Step 4: check whether search finds the correct page."""
import pandas as pd

from rag import DEFAULT_TOP_K, build_index, search

DIAGNOSTIC_DEPTH = 50

tests = pd.read_csv("eval/questions.csv").dropna()
if tests.empty:
    raise SystemExit("Add your questions to eval/questions.csv first.")

index = build_index()
hits = 0
for row in tests.itertuples():
    expected_page = int(row.page)
    found = search(index, row.question, row.report, k=DEFAULT_TOP_K)
    found_pages = [c["page"] for c in found]
    ok = expected_page in found_pages
    hits += ok
    if ok:
        rank = found_pages.index(expected_page) + 1
        print(f"PASS (rank #{rank}) - {row.question}")
    else:
        deeper = search(index, row.question, row.report, k=DIAGNOSTIC_DEPTH)
        deeper_pages = [c["page"] for c in deeper]
        actual_rank = (
            f"#{deeper_pages.index(expected_page) + 1}"
            if expected_page in deeper_pages
            else f">{DIAGNOSTIC_DEPTH}"
        )
        unique_pages = list(dict.fromkeys(found_pages))
        print(
            f"FAIL (expected p.{expected_page} rank {actual_rank}; "
            f"got pages {unique_pages}) - {row.question}"
        )

print(
    f"\nCorrect page found (top {DEFAULT_TOP_K}) for {hits} of {len(tests)} "
    f"questions ({hits / len(tests):.0%})"
)
