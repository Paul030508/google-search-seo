"""Did a change work? Compare changed pages with unchanged pages of the same site, week by week.

The question is always the same: is the gap after the release larger than the gaps this site shows anyway?
Method: weekly log ratio of changed to unchanged pages, tested with moving block permutations as in
Chernozhukov, Wuethrich and Zhu (2021), https://arxiv.org/abs/1712.09089. A verdict must also survive
taking out the trend from before the release. See references/measurement.md.
"""
import math
import random

MIN_BEFORE, MIN_AFTER = 12, 3
ALPHA = 0.1  # Ranges are 90% ranges.


def log_ratio(changed, control):
    # Half a click keeps weeks without clicks usable.
    return [math.log((a + 0.5) / (b + 0.5)) for a, b in zip(changed, control)]


def shifts(series, after):
    """Size of the average deviation in every block of this length, the block wraps around the end."""
    mean = sum(series) / len(series)
    rest = [value - mean for value in series]
    return [abs(sum(rest[(start + i) % len(rest)] for i in range(after))) / after for start in range(len(rest))]


def p_value(series, after):
    """Share of all blocks that deviate at least as much as the weeks after the release."""
    sizes = shifts(series, after)
    observed = sizes[len(series) - after]
    return sum(size >= observed - 1e-12 for size in sizes) / len(sizes)


def percent(value):
    return round(100 * (math.exp(value) - 1), 1)


def effect_range(series, after):
    """All effects that would leave the weeks after the release unremarkable. None marks an open end."""
    split = len(series) - after
    kept = [step / 100 for step in range(-300, 301)
            if p_value(series[:split] + [value - step / 100 for value in series[split:]], after) > ALPHA]
    if not kept:
        return None, None
    return (None if kept[0] <= -3 else percent(kept[0])), (None if kept[-1] >= 3 else percent(kept[-1]))


def visible_from(before, after):
    """Changes smaller than this disappear in the usual ups and downs of this pair of groups."""
    sizes = sorted(shifts(before, after))
    return percent(sizes[min(len(sizes) - 1, math.ceil((1 - ALPHA) * len(sizes)) - 1)])


def judge(series, before):
    """A finding needs an unusual gap that also remains once the older trend is taken out."""
    after, flat = len(series) - before, without_trend(series, before)
    size, flat_size = (sum(line[before:]) / after - sum(line[:before]) / before for line in (series, flat))
    p = p_value(series, after)
    if p > ALPHA:
        found = "none"
    elif p_value(flat, after) > ALPHA or flat_size * size <= 0:
        found = "trend"
    else:
        found = "rise" if size > 0 else "fall"
    return p, size, flat_size, found


def measure(changed, control, after):
    """Weekly totals of both groups, oldest first. The last `after` weeks follow the release."""
    if len(changed) != len(control):
        raise ValueError("Both groups need the same weeks.")
    before = len(changed) - after
    if before < MIN_BEFORE or after < MIN_AFTER:
        raise ValueError(f"Needs at least {MIN_BEFORE} weeks before and {MIN_AFTER} full weeks after the release.")
    series = log_ratio(changed, control)
    p, size, flat_size, found = judge(series, before)
    # With an older trend the range would be wrong far too often, so there is none.
    low, high = effect_range(series, after) if found != "trend" else (None, None)
    weekly = [sum(changed[:before]) / before, sum(control[:before]) / before]
    warnings = []
    if weekly[0] < 20:
        warnings.append("The changed pages had fewer than 20 a week before. Only a very large effect could show up.")
    if weekly[1] < weekly[0]:
        warnings.append("The unchanged pages are smaller than the changed ones, so they are a shaky yardstick.")
    verdict = {"none": "not distinguishable from the usual ups and downs", "trend": "unclear, the two groups were already drifting apart before the release",
               "rise": "clear rise", "fall": "clear fall"}[found]
    return dict(verdict=verdict, effect_percent=percent(size), range_90_percent=[low, high], p_value=round(p, 3),
                effect_percent_without_trend=percent(flat_size), weeks_before=before, weeks_after=after,
                changed_per_week=[round(weekly[0], 1), round(sum(changed[before:]) / after, 1)],
                unchanged_per_week=[round(weekly[1], 1), round(sum(control[before:]) / after, 1)], warnings=warnings)


def without_trend(series, before):
    """Take out the straight line that the weeks before the release already followed."""
    middle, mean = (before - 1) / 2, sum(series[:before]) / before
    slope = sum((i - middle) * (value - mean) for i, value in enumerate(series[:before])) / sum((i - middle) ** 2 for i in range(before))
    return [value - slope * i for i, value in enumerate(series)]


def split_pages(clicks, seed):
    """Pair pages of similar size and let chance decide which of each pair is changed."""
    order = sorted(clicks, key=lambda page: (-clicks[page], page))
    chance, change, keep = random.Random(seed), [], []
    for first, second in zip(order[::2], order[1::2]):
        if chance.random() < 0.5:
            first, second = second, first
        change.append(first)
        keep.append(second)
    return change, keep + order[len(order) // 2 * 2:]
