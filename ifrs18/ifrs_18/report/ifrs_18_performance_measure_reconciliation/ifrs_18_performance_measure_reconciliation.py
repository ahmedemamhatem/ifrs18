# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

from ifrs18.engine import reports


def execute(filters=None):
	return reports.execute("IFRS 18 Performance Measure Reconciliation", filters)
