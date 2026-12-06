"""Release packaging; same as ``python -m sdvet.release`` (see its docstring).

Usage (repo root):  uv run python tools/release.py build 0.1.0-alpha.1 [--reuse PACK_DIR] [--dist dist]
                    uv run python tools/release.py validate dist/EestiKeel-0.1.0-alpha.1.zip [--version 0.1.0-alpha.1]
"""

from sdvet.release import main

if __name__ == "__main__":
    main()
