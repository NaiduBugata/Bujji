from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrieval.faiss_engine import VignanFaissEngine


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Vignan TXT-based FAISS index")
    parser.add_argument("--force", action="store_true", help="Rebuild the processed TXT and FAISS index")
    args = parser.parse_args()

    engine = VignanFaissEngine()
    engine.build_index(force=args.force)
    print(f"[FAISS] Indexed {len(engine.chunks)} chunks")
    print(f"[FAISS] TXT knowledge base: {engine.processed_txt_path}")
    print(f"[FAISS] Index file: {engine.index_path}")


if __name__ == "__main__":
    main()