#!/usr/bin/env bash
# Runs a workflow step. If it fails, the end of its output becomes annotations, so the cause is visible
# on the run page without opening the log.
log=$(mktemp)
bash -eo pipefail "$1" 2>&1 | tee "$log"
code=${PIPESTATUS[0]}
if [ "$code" -ne 0 ]; then
	python3 - "$log" "$code" <<'PY'
import re
import sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
text = re.sub(r"\x1b\[[0-9;]*m", "", text.replace("\r", "\n"))[-24000:]
parts = [text[i : i + 3500] for i in range(0, len(text), 3500)][-7:]
for number, part in enumerate(parts, 1):
    part = part.replace("%", "%25").replace("\n", "%0A")
    print(f"::error title=Output {number} of {len(parts)}, exit {sys.argv[2]}::{part}")
PY
fi
exit "$code"
