"""Read-only HTTP smoke checks for the default two local services."""

import httpx


def main():
    with httpx.Client(
        base_url="http://127.0.0.1:8000", trust_env=False, timeout=5
    ) as client:
        for path in (
            "/",
            "/api/dashboard",
            "/api/studio",
            "/api/demos",
            "http://127.0.0.1:8001/",
        ):
            client.get(path).raise_for_status()
        if len(client.get("/api/invoices").raise_for_status().json()) != 160:
            raise RuntimeError("Expected the development invoice library.")
        if client.get("/samples/WT-1005.pdf").status_code != 404:
            raise RuntimeError("Held-out samples must stay private.")
        print("Dashboard, studio, recordings, samples and ledger are available.")


if __name__ == "__main__":
    main()
