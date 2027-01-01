"""Times the busiest pages, and counts their SQL queries, as the member list grows.

    python scripts/benchmark.py --members 100
"""
import argparse
import statistics
import time

from sqlalchemy import event

from sample_data import build, db, login

PAGES = [
    ("admin@example.com", "/admin/dashboard"),
    ("board@example.com", "/user/list"),
    ("board@example.com", "/pending/hours"),
    ("board@example.com", "/tasks/status"),
    ("member0@example.com", "/intern/dashboard"),
    ("member0@example.com", "/my/tasks"),
    ("member0@example.com", "/grades/view"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--members", type=int, default=100)
    parser.add_argument("--repeats", type=int, default=15)
    args = parser.parse_args()

    app = build(members=args.members)
    queries = 0

    def count(*_):
        nonlocal queries
        queries += 1

    with app.app_context():
        event.listen(db.engine, "before_cursor_execute", count)

    print(f"{args.members} members, 6 hour logs and 6 tasks each, SQLite, {args.repeats} requests per page\n")
    print("| Page | Median ms | Slowest ms | SQL queries |")
    print("|---|---:|---:|---:|")
    for email, path in PAGES:
        client = login(email)
        client.get(path)  # compile the template first
        times = []
        for _ in range(args.repeats):
            queries = 0
            started = time.perf_counter()
            assert client.get(path).status_code == 200, path
            times.append((time.perf_counter() - started) * 1000)
        print(f"| `{path}` | {statistics.median(times):.1f} | {max(times):.1f} | {queries} |")


if __name__ == "__main__":
    main()
