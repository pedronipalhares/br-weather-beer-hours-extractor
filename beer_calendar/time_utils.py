"""Shared time-of-day multiplier using piecewise linear interpolation."""


def time_multiplier(kickoff_brt: str) -> float:
    """Continuous time-of-day multiplier for football match kick-off times.

    Uses piecewise linear interpolation between anchor points to avoid
    hard boundary jumps (e.g., 13:59 vs 14:00).

    Anchor points: (hour, multiplier)
        4:00 → 0.3  (off-hours floor)
        8:00 → 0.45 (morning transition)
       11:00 → 0.6  (daytime plateau)
       14:00 → 1.0  (prime start)
       18:00 → 1.0  (prime plateau)
       22:00 → 0.6  (prime wind-down)
       24:00 → 0.3  (off-hours)
    """
    hour, minute = map(int, kickoff_brt.split(":"))
    t = hour + minute / 60.0

    anchors = [
        (0, 0.3),
        (4, 0.3),
        (8, 0.45),
        (11, 0.6),
        (14, 1.0),
        (18, 1.0),
        (22, 0.6),
        (24, 0.3),
    ]

    for i in range(len(anchors) - 1):
        t1, m1 = anchors[i]
        t2, m2 = anchors[i + 1]
        if t1 <= t <= t2:
            ratio = (t - t1) / (t2 - t1)
            return round(m1 + ratio * (m2 - m1), 4)

    return 0.3  # fallback (should not be reached with 0-24 coverage)
