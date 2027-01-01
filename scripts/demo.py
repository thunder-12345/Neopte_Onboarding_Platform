"""Try the platform with made-up data; nothing is saved.

    python scripts/demo.py            # serve at http://127.0.0.1:5001
    python scripts/demo.py --samples  # rewrite the PDFs in docs/samples/
"""
import argparse

from sample_data import PASSWORD, ROOT, build, login


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--samples", action="store_true", help="write sample PDFs instead of serving")
    args = parser.parse_args()
    app = build()

    if args.samples:
        client = login("member0@example.com")
        for path, name in [("/certificate/view", "certificate.pdf"), ("/grades/view", "grades_report.pdf")]:
            (ROOT / "docs/samples" / name).write_bytes(client.get(path).data)
            print(f"wrote docs/samples/{name}")
        return

    print(f"Log in with password '{PASSWORD}' as admin@example.com, board@example.com,")
    print("member0@example.com (intern) or member1@example.com (volunteer).")
    print("File uploads need Cloudflare R2, so they do not work in the demo.")
    app.run(port=5001)


if __name__ == "__main__":
    main()
