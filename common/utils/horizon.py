def interval_to_minutes(interval: str) -> int:
    """
    Convertit '5m', '15m', '30m' en minutes
    """
    if not interval.endswith("m"):
        raise ValueError(f"Unsupported interval format: {interval}")
    return int(interval[:-1])


def compute_horizon_steps(horizon: str, interval: str) -> int:
    """
    horizon='30m', interval='5m'  -> 6
    horizon='30m', interval='15m' -> 2
    horizon='30m', interval='30m' -> 1
    """
    horizon_min = interval_to_minutes(horizon)
    interval_min = interval_to_minutes(interval)
    return horizon_min // interval_min
