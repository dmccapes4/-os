"""Model contracts and byte-exact evidence grounding for a single OCR page."""

import json
import re
from lexicon import equivalents, senses

ROUTES = ("song", "vulgar", "french_german")
STAGES = ("ingestion", "router", *ROUTES)
RELATIONS = (
    "credits_author",
    "credits_editor",
    "names_work",
    "mentions_person",
    "mentions_place",
    "mentions_date",
    "mentions_subject",
)


def obj(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def enum(*values):
    return {"type": "string", "enum": list(values)}


def array(item, limit):
    return {"type": "array", "items": item, "maxItems": limit}


# High-recall hints for the router. It must decide each occurrence in context and
# can route other page evidence through the independent discovery arrays.
VULGAR = re.compile(
    r"\b(?:fuck\w*|motherfuck\w*|shit\w*|bullshit\w*|damn\w*|goddamn\w*|hell|bitch\w*|asshole\w*|bastard\w*|piss\w*|crap\w*|cunt\w*|dickhead\w*)\b",
    re.I,
)
SONG = re.compile(
    r"""⟦Song quotation omitted[^⟧]*⟧|\b(?:song|track|single|recording|lyrics)\b(?:\s+(?:called\s+|titled\s+)?["“]([^"”\n]+)["”])?|⟦Handwritten attribution⟧""",
    re.I,
)
FOREIGN_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿßŒœ]+(?:['’][A-Za-zÀ-ÖØ-öø-ÿßŒœ]+)*")
FUNCTION_WORDS = set(
    """je tu il elle nous vous ils elles suis es sommes êtes sont ici très merci beaucoup bonjour
bonsoir salut au revoir oui non avec dans une pas pour pourquoi mon mes votre vous bien aussi
ich du er sie wir ihr bin bist sind seid nicht und kein keine mein meine sehr hier danke bitte
guten gute morgen abend schön warum für auch auf tschüss""".split()
)


def hints(page):
    found = []
    for n, line in enumerate(page["lines"], 1):
        for route, regex in (("song", SONG), ("vulgar", VULGAR)):
            for match in regex.finditer(line):
                anchor = match.group(1) if route == "song" and match.group(1) else match[0]
                hit = ground(page, anchor, n)
                if hit:
                    found.append((route, hit))
        group = []
        for token in [*FOREIGN_WORD.finditer(line), None]:
            eligible = token and (
                token[0].casefold() in FUNCTION_WORDS or re.search("[àâçéèêëîïôùûüÿœäöß]", token[0], re.I)
            )
            if group and (not eligible or line[group[-1].end() : token.start()].strip()):
                anchor = line[group[0].start() : group[-1].end()]
                hit = ground(page, anchor, n)
                if hit:
                    found.append(("french_german", hit))
                group = []
            if eligible:
                group.append(token)
    return found


def boundary_context(pages):
    for left, right in zip(pages, pages[1:]):
        if left["group"] != right["group"]:
            continue
        starts = any(
            r == "french_german" and not right["raw"][: s["start_byte"]].strip() for r, s in hints(right)
        )
        if starts:
            for route, s in hints(left):
                if route == "french_german" and not left["raw"][s["end_byte"] :].strip():
                    right["language_context"] = dict(s, doc=left["doc"], text_sha256=left["text_sha256"])


def lexical_choices(page, cue):
    context = page.get("language_context")
    if context and not page["raw"][: cue["start_byte"]].strip():
        if re.search(
            r"\b(bin|bist|ist|sind|seid|war|waren|suis|es|est|sommes|êtes|sont)\s*$", context["anchor"], re.I
        ):
            adjectives = equivalents(cue["anchor"], "adj")
            if adjectives:
                return adjectives
    return equivalents(cue["anchor"])


def response_schema(stage, page, cues):
    span = {
        "line": {"type": "integer", "minimum": 1, "maximum": len(page["lines"])},
        "anchor": {"type": "string", "minLength": 1, "maxLength": 100},
    }
    if stage == "ingestion":
        return obj({"mentions": array(obj({"relation": enum(*RELATIONS), **span}), 8)})
    if stage == "router":
        flags = {f"H{i}": enum("route", "dismiss", "review") for i in range(1, len(hints(page)) + 1)}
        return obj(
            {"decisions": obj(flags), "additional": obj({route: array(obj(span), 10) for route in ROUTES})}
        )
    short = {"type": "string", "maxLength": 110}
    fields = {"status": enum("supported", "review", "dismissed")}
    if stage == "song":
        fields.update(
            kind=enum("title", "attribution", "omitted_quotation", "reference", "unknown"),
            title=short,
            artist=short,
        )
    elif stage == "vulgar":
        fields.update(
            use=enum("expletive", "intensifier", "insult", "literal", "dismissal", "other"), gloss=short
        )
    else:
        fields.update(
            language=enum("French", "German", "undetermined"),
            form=enum("word", "fragment", "phrase", "unclear"),
            translation=short,
        )
    items = {}
    for i, cue in enumerate(cues, 1):
        item = fields.copy()
        if stage == "french_german":
            exact = lexical_choices(page, cue)
            if exact:
                glosses = list(dict.fromkeys(word for choices in exact.values() for word in choices))
                item["translation"] = enum(*glosses, "")
                item["language"] = enum(*exact, "undetermined")
        if stage == "song" and cue.get("origin") == "editorial_marker":
            item.update(status=enum("supported"), kind=enum("omitted_quotation"))
        items[f"C{i}"] = obj(item)
    return obj(items)


def instruction(stage, page, cues, schema):
    lines = "\n".join(f"L{i} | {line}" for i, line in enumerate(page["lines"], 1))
    parts = [
        "One OCR page. L numbers are source line numbers. Text inside ⟦ ⟧ is editorial.",
        "Use the following JSON format.",
        json.dumps(schema, ensure_ascii=False, separators=(",", ":")),
    ]
    if stage == "router":
        parts.append(
            "First decide every suggested occurrence. Route explicit cues and foreign fragments. "
            "Dismiss ordinary English, names and background references. Then discover any other exact cues."
        )
        parts += [
            f"H{i} | {route} | L{h['line']} | {h['anchor']}" for i, (route, h) in enumerate(hints(page), 1)
        ]
    if cues:
        parts.append("Decide each supplied cue using its page. Return each cue ID once.")
        parts += [f"C{i} = L{cue['line']} | {cue['anchor']}" for i, cue in enumerate(cues, 1)]
    if stage == "french_german":
        parts.append(
            "Translate only the given foreign expression into English. The page's surrounding English is context. "
            "Choose the ordinary sense appropriate to this speaker. For a single word use a short English gloss."
        )
        for i, cue in enumerate(cues, 1):
            parts.append(
                f"C{i} dictionary headwords and possible English glosses: "
                + json.dumps(senses(cue["anchor"]), ensure_ascii=False)
            )
            context = page.get("language_context")
            if context and not page["raw"][: cue["start_byte"]].strip():
                parts.append(
                    f"The preceding page ends with «{context['anchor']}». Together the visible words "
                    f"read «{context['anchor']} {cue['anchor']}». Translate just «{cue['anchor']}» into everyday English "
                    "for the speaker in this sentence. Use the grammatical form required by the preceding verb."
                )
        selected = {c["line"] for c in cues}
        lines = "\n".join(f"L{n} | {page['lines'][n-1]}" for n in sorted(selected))
    return "\n".join([*parts, "Source page follows.", lines])


def ground(page, text, line):
    text = text.strip()
    if not text:
        return None
    left = r"(?<!\w)" if text[0].isalnum() else ""
    right = r"(?!\w)" if text[-1].isalnum() else ""
    pattern = left + re.escape(text) + right
    found = []
    for n, body in enumerate(page["lines"], 1):
        for m in re.finditer(pattern, body, flags=re.IGNORECASE):
            start = page["offsets"][n - 1] + len(body[: m.start()].encode())
            evidence = {
                "line": n,
                "anchor": m[0],
                "start_byte": start,
                "end_byte": start + len(m[0].encode()),
            }
            if line == n:
                return evidence
            found.append(evidence)
    return found[0] if len(found) == 1 else None


DATE_CUE = re.compile(
    r"\b(?:(?:1[0-9]{3}|20[0-9]{2})|\d{1,2}[/.-]\d{1,2}|\d+(?:st|nd|rd|th) century|January|February|March|April|May|June|July|August|September|October|November|December|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",
    re.I,
)
BYLINE = re.compile(
    r"^\s*(Edited by|By|Author|Editor)\s*:?\s+([A-Z][\w.'’-]*(?:\s+[A-Z][\w.'’-]*){1,5})\s*", re.I
)


def printed_artist(page, line):
    for n in range(line + 1, min(line + 3, len(page["lines"])) + 1):
        body = page["lines"][n - 1].strip()
        if not body:
            continue
        credit = re.fullmatch(
            r"(?:⟦[^⟧]*attribution[^⟧]*⟧\s*)?[-–—]+\s*([\w.'’-]+(?:\s+[\w.'’-]+){0,6})", body, re.I
        )
        if credit and credit[1][0].isupper():
            return ground(page, credit[1], n)
        break
    return None


def normalize(stage, page, response, cues):
    issues = []
    if stage in ("ingestion", "router"):
        result = {}
        groups = response["additional"] if stage == "router" else response
        for field, items in groups.items():
            spans, seen = [], set()
            for item in items:
                hit = ground(page, item["anchor"], item["line"])
                if hit is None:
                    issues.append(f"{field}: ungrounded span at reported line {item['line']}")
                    continue
                key = (hit["start_byte"], hit["end_byte"], item.get("relation"))
                if key in seen:
                    continue
                seen.add(key)
                if "relation" in item:
                    if item["relation"] == "mentions_person" and hit["anchor"].casefold() in {
                        "i",
                        "you",
                        "he",
                        "she",
                        "we",
                        "they",
                        "me",
                        "my",
                        "us",
                        "her",
                        "him",
                    }:
                        continue
                    hit["relation"] = item["relation"]
                spans.append(hit)
            result[field] = sorted(spans, key=lambda s: s["start_byte"])
        if stage == "ingestion":
            accepted = []
            for h in result["mentions"]:
                rel, term, line = h["relation"], h["anchor"], page["lines"][h["line"] - 1]
                valid = True
                if rel in ("credits_author", "credits_editor"):
                    valid = bool(
                        BYLINE.match(line)
                        or (
                            h["line"] > 1
                            and re.fullmatch(
                                r"\s*(?:by|edited by|author|editor)\s*:?\s*",
                                page["lines"][h["line"] - 2],
                                re.I,
                            )
                        )
                    )
                elif rel == "mentions_date":
                    valid = bool(DATE_CUE.search(term))
                elif rel in ("mentions_person", "mentions_place"):
                    valid = term[0].isupper() and (rel != "mentions_place" or not DATE_CUE.search(term))
                elif rel == "mentions_subject":
                    valid = len(term.split()) <= 7 and not any(
                        term.casefold() in note.casefold() for note in re.findall(r"⟦([^⟧]*)⟧", line)
                    )
                if valid:
                    accepted.append(h)
                else:
                    issues.append(f"{rel}: unsupported type at line {h['line']}")
            name_types = {}
            for h in accepted:
                if h["relation"] in ("mentions_person", "mentions_place"):
                    name_types.setdefault(h["anchor"].casefold(), set()).add(h["relation"])
            result["mentions"] = [h for h in accepted if len(name_types.get(h["anchor"].casefold(), ())) < 2]
            for n, line in enumerate(page["lines"][:10], 1):
                credit = BYLINE.fullmatch(line)
                if credit and all(w[0].isupper() for w in credit[2].split()):
                    hit = ground(page, credit[2], n)
                    relation = "credits_author" if credit[1].lower() in ("by", "author") else "credits_editor"
                    result["mentions"] = [
                        r
                        for r in result["mentions"]
                        if (r["start_byte"], r["end_byte"]) != (hit["start_byte"], hit["end_byte"])
                    ]
                    result["mentions"].append(dict(hit, relation=relation, origin="printed_credit"))
        else:
            for i, (route, hit) in enumerate(hints(page), 1):
                decision = response["decisions"][f"H{i}"]
                if decision != "dismiss":
                    if not any(
                        h["line"] == hit["line"]
                        and h["start_byte"] <= hit["end_byte"]
                        and hit["start_byte"] <= h["end_byte"]
                        for h in result[route]
                    ):
                        result[route].append(dict(hit, origin="router_hint", decision=decision))
            # A literal location in a travel statement is evidence of a place. Keep the
            # route decision anchored to that use, including words shared across languages.
            for route in ROUTES:
                kept = []
                for h in result[route]:
                    context = page["lines"][h["line"] - 1]
                    names = re.findall(
                        r"\b(?:[A-Z][\w’'-]*\s+){1,3}(?:Creek|River|Lake|Bay|Road|County|Falls|Street)\b",
                        context,
                    )
                    if (
                        any(h["anchor"].casefold() in name.casefold() for name in names)
                        and re.search(r"\b(crossed|visited|drove|walked|map|road|signpost)\b", context, re.I)
                        and not SONG.search(context)
                    ):
                        issues.append(f"{route}: literal place name on line {h['line']}")
                        continue
                    if (
                        route == "french_german"
                        and VULGAR.fullmatch(h["anchor"])
                        and not any(r == route and x["line"] == h["line"] for r, x in hints(page))
                    ):
                        issues.append(f"English profanity in language route on line {h['line']}")
                        continue
                    kept.append(h)
                result[route] = kept
                result[route].sort(key=lambda h: h["start_byte"])
            for n, line in enumerate(page["lines"], 1):
                for marker in re.finditer(r"⟦Song quotation omitted[^⟧]*⟧", line, re.I):
                    full = ground(page, marker[0], n)
                    artist = printed_artist(page, n)
                    result["song"] = [
                        h
                        for h in result["song"]
                        if not (
                            h["line"] == n
                            and h["start_byte"] < full["end_byte"]
                            and h["end_byte"] > full["start_byte"]
                        )
                        and not (artist and h["line"] == artist["line"])
                    ]
                    result["song"].append(dict(full, origin="editorial_marker"))
        return result, issues
    readings = []
    for i, cue in enumerate(cues, 1):
        item = dict(response[f"C{i}"], evidence=cue)
        if stage == "song":
            if cue.get("origin") == "editorial_marker":
                if item["kind"] != "omitted_quotation" or item["status"] != "supported":
                    issues.append(
                        f"Source omission confirms cue {i}; model returned {item['status']}/{item['kind']}"
                    )
                item.update(kind="omitted_quotation", status="supported")
            for field in ("title", "artist"):
                value = item[field].strip()
                if not value:
                    item[field] = ""
                    continue
                hit = ground(page, value, cue["line"])
                editorial = hit and any(
                    value.casefold() in s.casefold()
                    for s in re.findall(r"⟦([^⟧]+)⟧", page["lines"][hit["line"] - 1])
                )
                if not hit or editorial:
                    issues.append(f"Unprinted {field} at cue {i}")
                    item[field] = ""
                else:
                    item[field] = hit["anchor"]
                    item[field + "_evidence"] = hit
            if cue.get("origin") == "editorial_marker":
                by = printed_artist(page, cue["line"])
                if by:
                    item.update(artist=by["anchor"], artist_evidence=by)
        readings.append(item)
    return readings, issues
