# The engine uses only the Python standard library

`careeros/` depends on nothing outside Python 3.11+ stdlib. `python -m careeros` runs with no install step; `pip install -e .` remains optional.

**Considered options**: pydantic/click/rich — rejected: faster to write, but adds a supply-chain surface to a project that touches personal data, complicates the "clone and run" story, and buys little for this domain; numpy/pandas — rejected: none of the computations need them.

**Consequences**: Models are dataclasses with hand-written validators (tested), the CLI is argparse, and every scorer is pure Python so evaluation numbers are reproducible on any machine.
