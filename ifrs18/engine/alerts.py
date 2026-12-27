# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Finds figures that need an explanation before a statement is issued. Pure Python, no Frappe."""

NEW = "New This Period"
STOPPED = "No Longer Used"
SIGN = "Changed Sign"
LARGE = "Large Change"
USE = "Use Changed Since Approval"


def default_minimum(values):
	"""A starting point for a small amount: 0.5% of the largest figure, never below 1."""
	return max([abs(v) for v in values] + [200]) * 0.005


def compare(current, previous, threshold, minimum):
	"""Return ``(kind, percent)`` when a change deserves attention, otherwise ``None``.

	``threshold`` is a percentage. Changes below ``minimum`` are ignored, whatever their percentage.
	"""
	change = current - previous
	if abs(change) < max(minimum, 0.005):
		return None
	if abs(previous) < 0.005:
		return NEW, None
	percent = change / abs(previous) * 100
	if abs(current) < 0.005:
		return STOPPED, percent
	if current * previous < 0:
		return SIGN, percent
	return (LARGE, percent) if abs(percent) >= threshold else None


def find_changes(items, threshold=25.0, minimum=0.0):
	"""``items`` have ``current`` and ``previous``. The largest change comes first."""
	found = []
	for item in items:
		result = compare(item["current"], item["previous"], threshold, minimum)
		if result:
			change = item["current"] - item["previous"]
			level = "High" if result[0] == SIGN or abs(change) >= 10 * max(minimum, 0.005) else "Medium"
			found.append({**item, "kind": result[0], "percent": result[1], "change": change, "level": level})
	order = {"High": 0, "Medium": 1}
	return sorted(found, key=lambda d: (order[d["level"]], -abs(d["change"]), d["code"]))
