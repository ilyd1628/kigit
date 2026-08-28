# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

import os

from hypothesis import HealthCheck, settings

# Two profiles. The property tests are nearly all of the suite's runtime, and a
# minute-long run is a run people stop doing between edits. `dev` keeps the inner
# loop quick; CI and anything that matters uses the thorough one.
#
#   pytest --hypothesis-profile=dev     (or KIGIT_HYPOTHESIS_PROFILE=dev)
_COMMON = dict(deadline=None, suppress_health_check=[HealthCheck.too_slow])

settings.register_profile("kigit", max_examples=200, **_COMMON)
settings.register_profile("dev", max_examples=25, **_COMMON)
settings.register_profile("ci", max_examples=500, **_COMMON)

settings.load_profile(os.environ.get("KIGIT_HYPOTHESIS_PROFILE", "kigit"))
