"""Entrypoint for odoo shell in the isolated lab."""
import os

from full_bench import WORK, main

index = int(os.getenv("SF_INDEX", "0"))
stride = int(os.getenv("SF_STRIDE", "1"))
queue = WORK / f"retry-{index}.txt"
if queue.exists():
    pending = [int(task) - 2000 for task in queue.read_text(encoding="utf-8-sig").split()]
    assert all(0 <= n < 300 for n in pending)
    main(env, pending)
else:
    main(env, range(index, 300, stride))
