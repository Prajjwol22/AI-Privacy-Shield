import re
import ipaddress
from collections import Counter
from functools import lru_cache
from types import SimpleNamespace
import secrets
from .normalization import structured_view

MAX_TEXT = 100_000
MAX_DETECTIONS = 1000


@lru_cache(maxsize=2)
def load_model(model_name):
    import spacy

    return spacy.load(model_name, disable=["parser", "tagger", "lemmatizer", "attribute_ruler"])


class RulesOnly:
    meta = {"version": "rules-only"}

    def __call__(self, text):
        return SimpleNamespace(ents=())


PATTERNS = {
    "EMAIL": r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b",
    "PHONE": r"(?<!\d)(?:\+1[-. \t]?)?(?:\(\d{3}\)|\d{3})[-. \t]?\d{3}[-. \t]?\d{4}(?!\d)",
    "SSN": r"\b\d{3}-\d{2}-\d{4}\b",
}

# Common technical terms that should not be hidden
SAFE_TERMS = {
    "AI",
    "ML",
    "SQL",
    "PYTHON",
    "JAVA",
    "JAVASCRIPT",
    "HTML",
    "CSS",
    "JSON",
    "REST",
    "API",
    "APIS",
    "QA",
    "CRM",
    "OPERATIONS",
    "AI ANALYTICS",
    "INFORMATION TECHNOLOGY",
    "COMPUTER SCIENCE",
    "DATA SCIENCE",
    "ROOT-CAUSE ANALYSIS",
    "ROOT CAUSE ANALYSIS",
    "ANALYTICS",
    "REPORTING",
    "EDUCATION",
    "EXPERIENCE",
    "SKILLS",
    "SUMMARY",
    "ARTIFICIAL INTELLIGENCE",
    "MACHINE LEARNING",
    "PROJECT MANAGEMENT",
}

US_STATES = set(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS "
    "KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY "
    "NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV "
    "WI WY DC".split()
)

FIELD_LABELS = {
    "PASSWORD",
    "PWD",
    "PASSWD",
    "API KEY",
    "API_KEY",
    "TOKEN",
    "IP",
    "IP ADDRESS",
    "EMAIL",
    "E-MAIL",
    "PHONE",
    "TELEPHONE",
    "SSN",
    "NAME",
    "ADDRESS",
    "PATIENT",
    "CONTACT",
    "DOB",
    "DATE OF BIRTH",
    "SERVER IP",
}
SAFE_TERMS.update(
    {
        "MARKDOWN",
        "GIT",
        "GITHUB",
        "DOCKER",
        "KUBERNETES",
        "TYPESCRIPT",
        "NLP",
        "LLM",
        "REST API",
        "CI/CD",
        "NOSQL",
        "DEVOPS",
        "LINUX",
        "MICROSERVICES",
        "UAT",
        "SDK",
        "TCP/IP",
        "UI",
        "UX",
    }
)

# A suffix is attached only to an existing organization detection.
COMPANY_SUFFIX = re.compile(
    r"[ \t]+(?:LLC|L\.L\.C\.?|LLP|L\.L\.P\.?|Inc\.?|Corp\.?|"
    r"Corporation|Ltd\.?|Limited|PLC|GmbH|Co\.?)(?!\w)",
    re.IGNORECASE,
)

CATEGORY_LABELS = {
    "PERSON": "Personal names",
    "EMAIL": "Email addresses",
    "PHONE": "US phone numbers",
    "SSN": "Social Security number patterns",
    "ORG": "Organizations",
    "LOCATION": "Locations",
    "CARD": "Payment card numbers",
    "PASSWORD": "Password assignments",
    "API_KEY": "API keys and access tokens",
    "IP_ADDRESS": "IPv4 and IPv6 addresses",
    "PRIVATE_KEY": "Private key blocks",
    "DOB": "Labeled dates of birth",
    "ADDRESS": "Labeled street addresses",
}
MODE_NAMES = {"Fast": "en_core_web_sm", "Advanced": "en_core_web_lg"}
RESTORABLE = frozenset({"PERSON", "EMAIL", "PHONE", "ORG", "LOCATION"})
SAFE_PLACEHOLDER = re.compile(r"\[(?:PERSON|EMAIL|PHONE|ORG|LOCATION)_[a-f0-9]{16}_\d+\]")
AUTH_FIELDS = frozenset({"PASSWORD", "API_KEY", "PRIVATE_KEY"})
SENSITIVE_RESTORE = (CATEGORY_LABELS.keys() - RESTORABLE) | {"CUSTOM"}


def model_for_mode(mode):
    if mode == "Rules only":
        return RulesOnly()
    if mode == "Maximum protection":
        return (load_model("en_core_web_sm"), load_model("en_core_web_lg"))
    return load_model(MODE_NAMES[mode])


def is_luhn_card(value):
    """Check the checksum only; this does not verify that a card exists."""
    digits = re.sub(r"[ -]", "", value)
    if not (digits.isascii() and digits.isdigit() and 13 <= len(digits) <= 19):
        return False
    if len(set(digits)) == 1:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        n = int(digit) * (2 if index % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


CARD_PATTERN = re.compile(r"(?<![\w\d])(?:[0-9][ -]?){12,18}[0-9](?![\w\d])")
IPV4_PATTERN = re.compile(r"(?<![\w.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?!\w|\.[0-9])")
IPV6_PATTERN = re.compile(r"(?<![\w:])[0-9A-Fa-f:.]{0,45}:[0-9A-Fa-f:.]{1,45}(?![\w:])")
# Capture only the value following a known field label. Quotes remain in the output.
SECRET_VALUE = r"""(?:"((?:\\[^\r\n]|[^"\\\r\n])*)"|'((?:\\[^\r\n]|[^'\\\r\n])*)'|([^\s,;"']+))"""
PASSWORD_LABEL = (
    r"pass[ _-]?word|passwd|pwd|pass[ _-]?phrase|pass[ _-]?code|otp|pin|mfa|2fa|"
    r"one[ _-]?time[ _-]?(?:code|password)|verification[ _-]?code|"
    r"(?:recovery|backup|login|sign[ _-]?in|2fa|mfa|security|authentication|auth)[ _-]?code"
)
TOKEN_LABEL = (
    r"api[ _-]?key|secret|secret[ _-]?access[ _-]?key|session[ _-]?id|"
    r"access[ _-]?token|auth[ _-]?token|secret[ _-]?key|client[ _-]?secret|"
    r"refresh[ _-]?token|session[ _-]?token|authorization|token|"
    r"authentication[ _-]?(?:key|secret|token)|auth[ _-]?key|signing[ _-]?key|app[ _-]?key|sessionid|jwt|cookie|secret[ _-]?token"
)


def credential_prefix(labels):
    # Accept JSON/config fields and natural language, including "is:" and
    # values on a following line. Consume whitespace only once (Python 3.12).
    field = r"(?<![\w-])(?:[a-z0-9]{1,32}[_-]){0,5}(?:" + labels + r")"
    separator = (
        r"""(?:["']?[ \t]*+[:=]\s*+|[ \t]++(?:is|was)\b"""
        r"(?:[ \t]*+[:=]\s*+|\s++)(?!required\s+(?:before|to|for)\b))"
    )
    return "(?i)" + field + separator


def credential_pattern(labels, scheme=""):
    return re.compile(credential_prefix(labels) + scheme + SECRET_VALUE)


PASSWORD_PATTERN = credential_pattern(PASSWORD_LABEL)
API_KEY_PATTERN = credential_pattern(TOKEN_LABEL, r"(?:(?:Bearer|Basic)[ \t]+)?")
BEARER_PATTERN = re.compile(r"(?i)(?<![\w-])(?:Bearer|Basic)[ \t]+([A-Za-z0-9._~+/=-]{8,})")
# Recognize a limited set of common token-like prefixes. Contextual rules
# cover other keys; we do not claim to detect all vendors or secret formats.
PREFIX_KEY_PATTERN = re.compile(
    r"(?<![\w-])(?:github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{20,})(?![\w-])"
)


def placeholder_or_empty(value):
    return not value.strip() or bool(re.fullmatch(r"\[[A-Z_]+_(?:[a-f0-9]{16}_)?\d+\]", value))


PRIVATE_KEY_PATTERN = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----[\s\S]*?(?:-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|\Z)"
)
DOB_PATTERN = re.compile(
    r"(?i)\b(?:dob|date of birth|birth date)[ \t]*[:=][ \t]*(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4})\b"
)
ADDRESS_PATTERN = re.compile(
    r"(?im)^[ \t]*(?:street address|mailing address|home address|address)[ \t]*[:=][ \t]*([^\r\n]+)"
)
AWS_KEY_PATTERN = re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])")

# Additional explicit credential contexts. Prefer masking a whole cookie
# header or unquoted phrase to exposing its trailing fragments.
EXTRA_SECRETS = (
    ("API_KEY", re.compile(r"(?i)(?<![\w-])(?:[a-z][a-z0-9+.-]{0,31}://)[^\s/@:]+:([^\s/@]+)@")),
    ("API_KEY", re.compile(r"(?<![\w-])(eyJ[\w-]{6,}\.[\w-]{4,}\.[\w-]{4,})(?![\w-])")),
    ("PASSWORD", re.compile(credential_prefix(PASSWORD_LABEL) + r"""([^\s"'][^\r\n]*)""")),
    # Unknown authorization schemes and comma-separated credentials must
    # not leave a second field available for restoration as an email or name.
    ("API_KEY", re.compile(credential_prefix(TOKEN_LABEL)
                           + r"""(?:(?:Bearer|Basic)[ \t]++)?+([^\s"'][^\r\n]*)""")),
    ("PASSWORD", re.compile(
        r"(?i)\b(?:otp|pin|mfa|2fa|(?:login|verification|security|auth|one[ -]time)[ -]code)"
        r"[ \t]++([0-9](?:[ -]?[0-9]){3,11})(?!\d)"
    )),
    ("API_KEY", re.compile(r"(?i)\b(?:cookie|set-cookie)[ \t]*:[ \t]*([^\r\n]+)")),
    (
        "API_KEY",
        re.compile(
            r"(?i)\b(?:[a-z]+_)?(?:sid|sessionid|session_id|auth_token|access_token|refresh_token)[ \t]*=[ \t]*([^;\s]+)"
        ),
    ),
    (
        "API_KEY",
        re.compile(
            r"(?i)\b(?:pairing[ _-]?(?:key|token)|bearer[ _-]?token)[ \t]*(?::|=|is\b)[ \t]*([^\r\n]+)"
        ),
    ),
)


def credential_spans(text):
    for category, pattern in EXTRA_SECRETS:
        for match in pattern.finditer(text):
            value = match[1].rstrip()
            if not placeholder_or_empty(value):
                yield match.start(1), match.start(1) + len(value), category
    for match in PRIVATE_KEY_PATTERN.finditer(text):
        yield match.start(), match.end(), "PRIVATE_KEY"
    for match in AWS_KEY_PATTERN.finditer(text):
        yield match.start(), match.end(), "API_KEY"
    for category, pattern in (("DOB", DOB_PATTERN), ("ADDRESS", ADDRESS_PATTERN)):
        for match in pattern.finditer(text):
            yield match.start(1), match.end(1), category
    for match in CARD_PATTERN.finditer(text):
        if is_luhn_card(match.group()):
            yield match.start(), match.end(), "CARD"
    for pattern in (IPV4_PATTERN, IPV6_PATTERN):
        for match in pattern.finditer(text):
            value = match.group().rstrip(".")
            try:
                ipaddress.ip_address(value)
            except ValueError:
                continue
            yield match.start(), match.start() + len(value), "IP_ADDRESS"
    for category, pattern in (("PASSWORD", PASSWORD_PATTERN), ("API_KEY", API_KEY_PATTERN)):
        for match in pattern.finditer(text):
            group = next((n for n in range(1, 4) if match.group(n) is not None), None)
            if group is None:
                continue
            value = match.group(group)
            if not placeholder_or_empty(value):
                yield match.start(group), match.end(group), category
    # A malformed quoted assignment may still contain a secret. Hide its
    # remainder conservatively, rather than treating the failed parse as safe.
    for category, pattern in (("PASSWORD", PASSWORD_PATTERN), ("API_KEY", API_KEY_PATTERN)):
        prefix = pattern.pattern[: pattern.pattern.index(SECRET_VALUE)]
        for match in re.finditer(prefix + r"""(["'])([^\r\n]*)""", text):
            if match[2] and pattern.match(text, match.start()) is None:
                yield match.start(2), match.end(2), category
    for match in BEARER_PATTERN.finditer(text):
        yield match.start(1), match.end(1), "API_KEY"
    for match in PREFIX_KEY_PATTERN.finditer(text):
        yield match.start(), match.end(), "API_KEY"


def merge_detections(text, lists):
    """Combine overlapping proposals into their full union; never expose
    a substring merely because the two models disagree on boundaries."""
    candidates = sorted(
        (item for group in lists for item in group), key=lambda item: (item["start"], item["end"])
    )
    if not candidates:
        return []
    clusters = []
    for item in candidates:
        if clusters and item["start"] < clusters[-1][1]:
            group, end = clusters[-1]
            group.append(item)
            clusters[-1] = (group, max(end, item["end"]))
        else:
            clusters.append(([item], item["end"]))
    chosen = []
    priority = {"Credential rule": 0, "Regex": 1, "Context rule": 2, "AI / NLP": 3}
    for group, end in clusters:
        start = min(item["start"] for item in group)
        # Prefer the structured category, then explicit context, then a
        # longer model span. Stable tie-break by category for reproducibility.
        best = min(
            group,
            key=lambda item: (
                priority.get(item["source"], 4),
                -(item["end"] - item["start"]),
                item["category"],
            ),
        )
        unique = {(item["start"], item["end"], item["category"]) for item in group}
        chosen.append(
            {
                "start": start,
                "end": end,
                "value": text[start:end],
                "category": best["category"],
                "irreversible": any(
                    item.get("irreversible", False) or item["category"] in SENSITIVE_RESTORE
                    for item in group
                ),
                "source": (
                    "Credential rule"
                    if best["source"] == "Credential rule"
                    else "Combined / overlap" if len(unique) > 1 else best["source"]
                ),
            }
        )
    return chosen


def detect_sensitive(text, settings, model):
    validate_text(text)
    result = (
        merge_detections(text, [detect_single(text, settings, m) for m in model])
        if isinstance(model, tuple)
        else detect_single(text, settings, model)
    )
    repeated = []
    normalized, offsets = structured_view(text)
    seen = set()
    for start, end, category in credential_spans(normalized):
        if category not in AUTH_FIELDS or not settings.get(category):
            continue
        value = normalized[start:end]
        if not value.strip() or value in seen:
            continue
        seen.add(value)
        if len(seen) > MAX_DETECTIONS:
            raise ValueError("Too many sensitive values.")
        if normalized.find(value) == start and normalized.find(value, start + 1) < 0:
            continue
        for match in manual_spans(normalized, [value], category):
            if match["start"] != start:
                left, right = offsets[match["start"]], offsets[match["end"] - 1] + 1
                repeated.append(
                    dict(
                        start=left,
                        end=right,
                        value=text[left:right],
                        category=category,
                        source="Credential rule",
                        irreversible=True,
                    )
                )
            if len(repeated) > MAX_DETECTIONS * 2:
                raise ValueError("Too many repeated sensitive values.")
    result = merge_detections(text, [result, repeated])
    if len(result) > MAX_DETECTIONS:
        raise ValueError("Too many detections; split your text into smaller sections.")
    return result


def model_version(model):
    if isinstance(model, tuple):
        return " + ".join(m.meta.get("version", "unknown") for m in model)
    return model.meta.get("version", "unknown")


def review_label(item, reveal=False):
    if item["category"] in SENSITIVE_RESTORE and not reveal:
        return f'{item["category"]}: [hidden; {len(item["value"])} characters] — {item["source"]}'
    return f'{item["value"]} — {item["source"]}'


def detect_single(text, settings, model):
    results = []

    def add(start, end, category, source):
        # Preserve exact offsets while trimming whitespace, not punctuation.
        while source != "Credential rule" and start < end and text[start].isspace():
            start += 1
        while source != "Credential rule" and end > start and text[end - 1].isspace():
            end -= 1
        if start < end and settings.get(category, False):
            results.append(
                {
                    "start": start,
                    "end": end,
                    "value": text[start:end],
                    "category": category,
                    "source": source,
                }
            )

    for start, end, category in credential_spans(text):
        add(start, end, category, "Credential rule")

    for category, pattern in PATTERNS.items():
        for match in re.finditer(pattern, text):
            add(match.start(), match.end(), category, "Regex")

    # Match structured identifiers in a narrow normalized view, mapping each
    # detection back to the original source including internal invisible chars.
    normalized, offsets = structured_view(text)
    if normalized != text:
        for start, end, category in credential_spans(normalized):
            add(offsets[start], offsets[end - 1] + 1, category, "Credential rule")
        for category, pattern in PATTERNS.items():
            for match in re.finditer(pattern, normalized):
                add(offsets[match.start()], offsets[match.end() - 1] + 1, category, "Regex")

    # A contextual name rule is limited to one line and capitalized name tokens.
    # Unicode letters allow many accented and non-English names.
    name_word = r"[^\W\d_]+(?:[-'’][^\W\d_]+)*"
    cue = r"(?im:\bmy name is[ \t]+|^[ \t]*(?:name|patient|full name):[ \t]*)"
    for prefix in re.finditer(cue, text):
        start = prefix.end()
        first = re.match(name_word, text[start:])
        if not first or not first.group()[0].isupper():
            continue
        end = start + first.end()
        for _ in range(3):
            following = re.match(r"[ \t]+(" + name_word + r")", text[end:])
            if not following or not following.group(1)[0].isupper():
                break
            if following.group(1).upper() in FIELD_LABELS:
                break
            end += following.end()
        add(start, end, "PERSON", "Context rule")

    # Explicit employer/supplier field followed by a legal entity name.
    org_word = r"[A-Z][\w&'’.-]*"
    org_cue = (
        r"(?im:\b(?:supplier|employer|company|vendor|organization|client)[ \t]*(?::|\bis\b)[ \t]*)"
    )
    org_suffix = r"(?i:LLC|LLP|Inc\.?|Corp\.?|Corporation|Ltd\.?|Limited|PLC|GmbH)"
    for match in re.finditer(
        org_cue
        + r"("
        + org_word
        + r"(?:[ \t]+"
        + org_word
        + r"){0,5}?[ \t]+"
        + org_suffix
        + r")(?!\w)",
        text,
    ):
        add(match.start(1), match.end(1), "ORG", "Context rule")

    # A resume-style standalone name near a contact block.
    lines = text.splitlines(keepends=True)
    if lines:
        first = lines[0].rstrip("\r\n")
        words = first.strip().split()
        contact_block = "".join(lines[1:4])
        if (
            2 <= len(words) <= 4
            and all(re.fullmatch(name_word, word) and word[0].isupper() for word in words)
            and not any(
                word.upper() in SAFE_TERMS or word.upper() in FIELD_LABELS for word in words
            )
            and not re.search(
                r"\b(?:LLC|Inc|Corp|Ltd|University|College|Institute|Company)\b", first, re.I
            )
            and re.search(PATTERNS["EMAIL"], contact_block)
            and (
                re.search(r",[ \t]*[A-Z]{2}\b", contact_block)
                or re.search(PATTERNS["PHONE"], contact_block)
            )
        ):
            add(0, len(first), "PERSON", "Context rule")

    for match in re.finditer(r",[ \t]*([A-Z]{2})\b", text):
        if match.group(1) in US_STATES:
            add(match.start(1), match.end(1), "LOCATION", "Context rule")

    labels = {"PERSON": "PERSON", "ORG": "ORG", "GPE": "LOCATION", "LOC": "LOCATION"}
    offset = 0
    for line in text.splitlines(keepends=True):
        # Retain original offsets, but do not give line endings to NER.
        body = line.rstrip("\r\n")
        doc = model(body)
        entities = []
        for entity in doc.ents:
            cat = labels.get(entity.label_)
            if not cat:
                continue
            start, end = entity.start_char, entity.end_char
            while start < end and body[start].isspace():
                start += 1
            while end > start and body[end - 1].isspace():
                end -= 1
            if end <= start:
                continue
            value = body[start:end]
            normalized = value.upper()
            before = body[:start]
            after = body[end:]
            explicit_org = bool(
                re.search(
                    r"(?i)(?:works? at|employed by|employer:|company:|supplier:|"
                    r"joined|hired by|contract with|clients?:)[ \t]*$",
                    before,
                )
            )
            suffix = COMPANY_SUFFIX.match(after)
            # Preserve CI/CD terminology and non-PII invoice identifiers.
            if normalized in {"CI", "CD"} and (before.endswith("CI/") or after.startswith("/CD")):
                continue
            if (
                cat == "LOCATION"
                and re.fullmatch(r"[A-Z]{2,8}-[0-9]+", value)
                and re.search(r"(?i)invoice(?: number| id)?(?: is|:)?[ \t]*$", before)
            ):
                continue

            # A technology name can also be a real organization.
            if normalized in SAFE_TERMS:
                if explicit_org or suffix:
                    cat = "ORG"
                else:
                    continue
            if normalized in FIELD_LABELS:
                # Skip field labels, even if spaCy mistakes them for a name.
                # An explicit organization context is an exception.
                if not explicit_org and not suffix:
                    continue
                cat = "ORG"

            if cat == "ORG":
                if normalized in US_STATES and re.search(r",[ \t]*$", before):
                    cat = "LOCATION"
                elif len(value.split()) > 6 and not re.search(
                    r"\b(?:university|college|institute|corporation|company)\b",
                    value,
                    re.IGNORECASE,
                ):
                    # This removes some false positives, but may miss long names.
                    continue
                elif re.search(
                    r"\b(?:workflows|analysis|reporting|dashboards|management|testing)\b",
                    value,
                    re.IGNORECASE,
                ):
                    if not (
                        explicit_org
                        or suffix
                        or re.search(
                            r"\b(?:inc|llc|corp|university|company|bank|ltd|institute|college)\b",
                            value,
                            re.IGNORECASE,
                        )
                    ):
                        continue

            # Extend an ORG to an immediately following legal company suffix,
            # unless the original detection already includes the suffix.
            if cat == "ORG" and suffix:
                end += suffix.end()
            entities.append((start, end, cat))

        # Merge an academic organization + 'at' + adjacent location or ORG.
        # Restrict the rule to institution-shaped names, not generic employers.
        entities.sort()
        i = 0
        while i < len(entities):
            start, end, cat = entities[i]
            if cat == "ORG" and settings.get("ORG") and i + 1 < len(entities):
                ns, ne, nc = entities[i + 1]
                connector = body[end:ns] if end <= ns else ""
                if (
                    nc in ("LOCATION", "ORG")
                    and re.search(r"\b(?:university|college|institute)\b", body[start:end], re.I)
                    and re.fullmatch(r"[ \t]+at[ \t]+", connector, re.I)
                ):
                    end = ne
                    i += 1
            add(offset + start, offset + end, cat, "AI / NLP")
            i += 1
        offset += len(line)

    if len(results) > MAX_DETECTIONS * 5:
        raise ValueError("Too many candidates; split the text.")
    return merge_detections(text, [results])


def validate_text(text):
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError("Text must be at most 100,000 characters.")
    if "\x00" in text or re.search(r"[\ud800-\udfff]", text):
        raise ValueError("Binary content is not supported.")


def validated_spans(text, detections):
    validate_text(text)
    if len(detections) > MAX_DETECTIONS:
        raise ValueError("Too many proposals; split the input.")
    valid = []
    for item in detections:
        start, end, cat = item["start"], item["end"], item["category"]
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= len(text)
            or cat not in CATEGORY_LABELS.keys() | {"CUSTOM"}
            or item.get("value") != text[start:end]
        ):
            raise ValueError("Invalid or stale detection; scan again.")
        valid.append({**item, "source": item.get("source", "Manual")})
    return merge_detections(text, [valid])


def manual_spans(text, values, category="CUSTOM"):
    validate_text(text)
    result = []
    for value in dict.fromkeys(values):
        if not value or not value.strip():
            continue
        # Find even overlapping occurrences (e.g. aba in ababa).
        start = text.find(value)
        while start != -1:
            result.append(
                dict(
                    start=start,
                    end=start + len(value),
                    value=value,
                    category=category,
                    source="Manual",
                )
            )
            if len(result) > MAX_DETECTIONS:
                raise ValueError("Too many manual matches.")
            start = text.find(value, start + 1)
    return result


def protect_text(text, detections, *, reversible=False, namespace=None):
    """Replace the whole union of reviewed ranges. Secrets are never mapped."""
    spans = validated_spans(text, detections)
    namespace = namespace or secrets.token_hex(8)
    if not re.fullmatch(r"[a-f0-9]{16}", namespace):
        raise ValueError("Invalid token namespace.")
    # Collision protection includes literal placeholders already in the source.
    while f"_{namespace}_" in text:
        namespace = secrets.token_hex(8)
    # Prevent a disabled category or manual deselection from making a
    # separately classified occurrence of a recognized secret restorable.
    restricted = set()
    protected_ranges = []
    if reversible:
        normalized, offsets = structured_view(text)
        for view in (normalized, text) if normalized != text else (text,):
            for a, b, kind in credential_spans(view):
                if kind in SENSITIVE_RESTORE:
                    if b <= a:
                        continue
                    protected_ranges.append(
                        (a, b) if view is text else (offsets[a], offsets[b - 1] + 1)
                    )
                    restricted.add(structured_view(view[a:b])[0])
                    if len(restricted) > MAX_DETECTIONS:
                        raise ValueError("Too many sensitive values.")
    identities, mapping, output = {}, {}, []
    cursor = 0
    for item in spans:
        value, category = item["value"], item["category"]
        # Never restore a merged span containing any high-risk component.
        blocked = item.get("irreversible", False) or category not in RESTORABLE
        if reversible and not blocked and restricted:
            candidate = structured_view(value)[0]
            blocked = any(item["start"] < b and a < item["end"] for a, b in protected_ranges)
            blocked |= any(secret and secret in candidate for secret in restricted)
        identity = (category, value, blocked)
        if identity not in identities:
            token = f"[{category}_{namespace}_{len(identities)+1}]"
            identities[identity] = token
            if reversible and not blocked:
                mapping[token] = value
        output.extend((text[cursor : item["start"]], identities[identity]))
        cursor = item["end"]
    output.append(text[cursor:])
    return "".join(output), mapping


def restore_text(text, mapping):
    validate_text(text)
    if not mapping:
        return text
    # One pass, with a strict output budget before allocating expanded text.
    # Model output can repeat a valid token thousands of times.
    parts, cursor, size = [], 0, 0
    for match in re.finditer(r"\[[A-Z_]+_[a-f0-9]{16}_\d+\]", text):
        key = match.group()
        value = mapping.get(key, key) if SAFE_PLACEHOLDER.fullmatch(key) else key
        size += match.start() - cursor + len(value)
        if size > MAX_TEXT:
            raise ValueError("Restored text exceeds the output limit.")
        parts.extend((text[cursor : match.start()], value))
        cursor = match.end()
    if size + len(text) - cursor > MAX_TEXT:
        raise ValueError("Restored text exceeds the output limit.")
    parts.append(text[cursor:])
    return "".join(parts)
