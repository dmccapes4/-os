"""Check bibliographic claims before graph admission, preserving the model checkpoint."""
import hashlib
import re
from pathlib import Path


POLICY_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
TITLE_CUE = re.compile(r"\b(song|track|single|recording|album|title[ds]?|called)\b", re.I)


def validated(stage, page, result):
    if stage != "song":
        return result, []
    readings, rejected = [], []
    for proposal in result:
        reading = dict(proposal)
        title = reading.get("title_evidence")
        if title:
            line = page["lines"][title["line"] - 1]
            cue = reading["evidence"]
            # Finding the same words elsewhere on a journal page does not identify a song.
            # Require a title-bearing line belonging to this particular musical reference.
            distance = abs(title["line"] - cue["line"])
            introduced = bool(TITLE_CUE.search(line)) and "⟦Song quotation omitted" not in line
            if distance > 2 or not introduced:
                rejected.append({"page": page["key"], "field": "title", "value": reading["title"],
                                 "proposed_line": title["line"], "cue_line": cue["line"],
                                 "reason": "No local title-bearing music credit"})
                reading["title"] = ""
                del reading["title_evidence"]
        readings.append(reading)
    return readings, rejected
