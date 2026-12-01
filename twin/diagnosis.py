"""Compare complete alternative histories without feeding the result back to tracking."""


def status(position, paths):
    compatible = [p for p in paths if p[:len(position.path)] == position.path]
    if not compatible:
        return "off_route"
    if position.path in compatible and not position.entering:
        return "arrived"
    return "consistent"


def assess(positions, paths):
    states = {status(p, paths) for p in positions}
    if len(states) == 1:
        return states.pop()
    return "ambiguous"


def overdue(positions, paths, clock, train, speed, timings, margin, speed_changed):
    """Warn only if every viable explanation is past its measured IN-to-IN window."""
    if clock is None or speed is None:
        return False
    for pos in positions:
        if pos.in_time is None or (speed_changed is not None and speed_changed > pos.in_time):
            return False
        completed = len(pos.path) - int(pos.entering)
        compatible = [p for p in paths if p[:len(pos.path)] == pos.path]
        if not compatible:
            return False
        for path in compatible:
            if len(path) <= completed:
                return False
            profile = timings.get(train, path[completed], speed)
            if not profile or profile["n"] < 2:
                return False
            if clock - pos.in_time <= profile["max"] + margin:
                return False
    return True
