"""Sweet potato progressive-harvest decision-support engine.

Analytical core for the Streamlit application in ``app.py``. The engine is kept
separate from the user interface so that every calculation can be tested and
re-run from a documented configuration file (see ``run_scenario.py``).

Evidence classes used throughout the package (see ``provenance.py``):

* OBSERVED       - measured in the field (sample points, test digs, weather records)
* INTERPOLATED   - derived spatially from observations (kriged yield map)
* ASSUMED        - user or default planning inputs (crew size, productivity, unit)
* SIMULATED      - deterministic consequence of data + assumptions (schedules)
* LITERATURE     - uncalibrated published reference values (bulking sensitivity)
* PREDICTED      - calibrated estimate: latest observed dig + growth fitted to repeated local digs
"""
__version__ = "0.17.0"
