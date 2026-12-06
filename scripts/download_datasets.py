"""Download invoice datasets into data/raw/. The repo does not commit them."""

from invoice_agent.datasets import main

if __name__ == "__main__":
    raise SystemExit(main())
