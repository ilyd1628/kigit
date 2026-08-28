# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

"""Rewrite the committed output goldens from the current renderer.

    python -m tests.regenerate_output_goldens

Run this whenever the output format changes *on purpose*, then read the diff of the
generated `.txt` files as part of the review. If a diff appears that you did not
intend, that is the test doing its job.
"""

from tests.test_output_levels import GOLDEN_DIR, LEVELS, render


def main() -> None:
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for level, filename in LEVELS.items():
        (GOLDEN_DIR / filename).write_text(render(level), encoding="utf-8")
        print(f"wrote {GOLDEN_DIR / filename}")


if __name__ == "__main__":
    main()
