#!/usr/bin/env python3
import asyncio
from src.workers.watchdog_new_trials import launcher_loop


if __name__ == "__main__":
    try:
        asyncio.run(launcher_loop())
    except KeyboardInterrupt:
        print("Lanzador detenido manualmente.")
