"""Use docfold.split like a caller on make_samples.py output (argv[1]).

Grouping, event-loop lag, repeat and concurrent runs, bad input, a failing classifier, cancel.
"""

import asyncio
import sys
import time

from docfold.split import TextPageClassifier, split_document

TYPES = ["Invoice", "Act", "UPD"]


class Boom:
    name = "boom"

    async def label(self, doc, types):
        raise RuntimeError("backend down")


async def split(path, types=TYPES, classifiers=None, **kw):
    return await split_document(path, types, classifiers or [TextPageClassifier()], **kw)


async def with_loop_lag(coro):
    worst, done = 0.0, False

    async def ticker():
        nonlocal worst
        while not done:
            start = time.perf_counter()
            await asyncio.sleep(0.01)
            worst = max(worst, time.perf_counter() - start - 0.01)

    tick = asyncio.create_task(ticker())
    result = await coro
    done = True
    await tick
    return result, worst


async def main(d):
    first, lag = await with_loop_lag(split(f"{d}/text.pdf"))
    print("text.pdf", first.to_dict(), f"max loop lag {lag:.3f}s")
    print("repeat identical:", (await split(f"{d}/text.pdf")).to_dict() == first.to_dict())
    many = await asyncio.gather(*[split(f"{d}/text.pdf") for _ in range(5)])
    print("5 concurrent identical:", all(r.to_dict() == first.to_dict() for r in many))
    print("scan.pdf", (await split(f"{d}/scan.pdf")).to_dict())
    print("big.pdf", (await split(f"{d}/big.pdf")).method)
    print("no types", (await split(f"{d}/text.pdf", types=[])).method)
    print("failing classifier", (await split(f"{d}/text.pdf", classifiers=[Boom()])).to_dict())
    for bad in ["empty.pdf", "corrupt.pdf", "encrypted.pdf", "fake.pdf", "missing.pdf"]:
        try:
            print(bad, (await split(f"{d}/{bad}")).to_dict())
        except Exception as e:  # noqa: BLE001
            print(bad, "raised", type(e).__name__, str(e)[-60:])
    task = asyncio.create_task(split(f"{d}/big.pdf", max_pages=1000))
    await asyncio.sleep(0.05)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("cancelled halfway: ok")
    print("after cancel identical:", (await split(f"{d}/text.pdf")).to_dict() == first.to_dict())


if __name__ == "__main__":  # required: split preparation runs in a spawned process (DOCFOLD-35)
    asyncio.run(main(sys.argv[1]))
