from hypothesis import HealthCheck, settings

settings.register_profile(
    "kigit",
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("kigit")
