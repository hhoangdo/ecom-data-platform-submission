"""Entry point for the offline writer image."""

from vina_bim_shop.llm.streaming.consumer import main

if __name__ == "__main__":
    raise SystemExit(main("offline"))
