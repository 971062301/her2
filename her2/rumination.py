# her2/rumination.py
"""反刍驱力：来自她的账本，不来自秒表。"""
def drive(episodes, env):
    recent = episodes[-10:]
    gap = 0.0
    surprise = 0.0
    if recent:
        gap = sum(abs(0.15 - e.energy_delta) for e in recent) / len(recent)
        surprise = sum(1 for e in recent if abs(e.energy_delta) > 0.10) / len(recent)
    pain_after = min(1.0, float(getattr(env, "pain_ticks", 0)) / 5.0)
    return round(min(1.0, 0.45*gap + 0.30*surprise + 0.40*pain_after), 2)
