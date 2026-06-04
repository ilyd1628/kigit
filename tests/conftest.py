# Copyright (c) 2026 RUB-SELAB-2026
#
# Licensed under the MIT License.
# See the LICENSE file in the project root for full license information.

from hypothesis import HealthCheck, settings

settings.register_profile(
    "kigit",
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("kigit")
