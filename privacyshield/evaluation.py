import re, csv, io
from time import perf_counter
from statistics import median
from collections import Counter
from .engine import CATEGORY_LABELS, detect_sensitive, model_version

# AI evaluation: hand-labeled synthetic cases.
# [[CATEGORY|value]] marks a known entity. The marker is removed
# before the detection engine sees the text.
EVALUATION_CASES = [
    ("name_01", "My name is [[PERSON|Hari Sharma]]."),
    ("name_02", "Please introduce [[PERSON|Alice Morgan]] to [[PERSON|Daniel Lee]]."),
    ("name_03", "Name: [[PERSON|Priya Rao]]"),
    ("name_04", "[[PERSON|Fatima Al-Hassan]] submitted the report."),
    ("name_05", "The meeting was led by [[PERSON|José García]]."),
    ("name_06", "[[PERSON|John Smith]] called [[PERSON|John Smith]] later that day."),
    ("name_07", "My name is [[PERSON|Sita]]."),
    ("name_08", "[[PERSON|Amina Okafor]] will review the draft."),
    ("email_01", "Contact [[EMAIL|alex@example.com]] for details."),
    ("email_02", "Send a copy to [[EMAIL|jane.doe+work@example.org]]."),
    ("email_03", "Two addresses: [[EMAIL|one@example.net]], [[EMAIL|two@example.com]]."),
    ("email_04", "Email: [[EMAIL|help@sub.example.org]]"),
    ("email_05", "The address [[EMAIL|a@example.com]] appears twice: [[EMAIL|a@example.com]]."),
    ("email_06", "Write to [[EMAIL|FIRST.LAST@example.com]]."),
    ("email_07", "My email is [[EMAIL|user_42@example.net]]."),
    ("phone_01", "Phone: [[PHONE|214-555-0100]]"),
    ("phone_02", "Call [[PHONE|(212) 555-0101]] tomorrow."),
    ("phone_03", "Reach me at [[PHONE|+1 415-555-0102]]."),
    ("phone_04", "The callback number is [[PHONE|206.555.0103]]."),
    ("phone_05", "Phone: [[PHONE|6175550104]]"),
    ("phone_06", "Contact numbers: [[PHONE|312-555-0105]] or [[PHONE|702-555-0106]]."),
    ("ssn_01", "Fictional SSN: [[SSN|000-12-3456]]."),
    ("ssn_02", "Example ID formatted as an SSN: [[SSN|999-99-9999]]."),
    ("ssn_03", "SSN field: [[SSN|000-00-0000]]"),
    ("ssn_04", "Test record SSNs: [[SSN|000-11-2222]] and [[SSN|000-33-4444]]."),
    ("org_01", "She works at [[ORG|Microsoft]]."),
    ("org_02", "The team joined [[ORG|Google]] for a workshop."),
    ("org_03", "Our supplier is [[ORG|Northwind Logistics LLC]]."),
    ("org_04", "The contract was signed by [[ORG|Acme Corporation]]."),
    ("org_05", "He studied at [[ORG|University of Texas at Arlington]]."),
    ("org_06", "[[ORG|OpenAI]] released a research report."),
    ("location_01", "I live in [[LOCATION|Dallas]], [[LOCATION|TX]]."),
    ("location_02", "The office is in [[LOCATION|McLean]], [[LOCATION|VA]]."),
    ("location_03", "We traveled from [[LOCATION|Kathmandu]] to [[LOCATION|Seattle]]."),
    ("location_04", "She relocated to [[LOCATION|New York City]]."),
    ("location_05", "The conference is in [[LOCATION|London]]."),
    ("location_06", "Their office moved to [[LOCATION|San Francisco]], [[LOCATION|CA]]."),
    (
        "mixed_01",
        "My name is [[PERSON|Hari Sharma]]. I work at [[ORG|Microsoft]] in [[LOCATION|Dallas]]. Email: [[EMAIL|hari@example.com]].",
    ),
    (
        "mixed_02",
        "Contact [[PERSON|Emma Wilson]] at [[EMAIL|emma@example.org]] or [[PHONE|512-555-0107]].",
    ),
    ("mixed_03", "[[PERSON|Noah Brown]] works at [[ORG|Acme Inc.]] in [[LOCATION|Austin]]."),
    (
        "mixed_04",
        "Resume\n[[PERSON|Sophia Patel]]\n[[LOCATION|Boston]], [[LOCATION|MA]]\n[[EMAIL|sophia@example.net]]\nSkills: Python, SQL, Docker.",
    ),
    (
        "mixed_05",
        "Patient: [[PERSON|Leila Hassan]]\nPhone: [[PHONE|303-555-0108]]\nFictional SSN: [[SSN|000-45-6789]]",
    ),
    (
        "mixed_06",
        "Please help [[PERSON|Maya Chen]] from [[ORG|Blue Harbor LLC]] prepare a report using Python and REST API.",
    ),
    ("negative_01", "I use Python, SQL, JavaScript and REST API."),
    (
        "negative_02",
        "Skills: Artificial Intelligence, Information Technology and Root-Cause Analysis.",
    ),
    ("negative_03", "The invoice total is 12345.67 and the project ID is ABC-123."),
    ("negative_04", "The build uses HTML, CSS, JSON, Git and Docker."),
    ("negative_05", "Our dashboard tracks workflows, testing, reporting and analytics."),
    ("negative_06", "The release is scheduled for next week. No contact details are included."),
    ("negative_07", "Document headings: Education, Experience, Skills, Summary."),
]


# New validation suite (not used to choose the v0.8 fixes).
# It is newly authored synthetic data, not a blinded or external test set.
VALIDATION_CASES = [
    ("val_01", "Full name: [[PERSON|Amélie Dubois]]\nEmail: [[EMAIL|amelie.d@example.org]]"),
    ("val_02", "Patient: [[PERSON|D'Angelo Cruz]]\nPhone: [[PHONE|(713) 555-0110]]"),
    ("val_03", "[[PERSON|Hana Kim]] asked [[PERSON|Luca Rossi]] for help."),
    ("val_04", "My name is [[PERSON|Nisha Thapa]]."),
    ("val_05", "[[PERSON|Omar Farouk]] sent a message to [[PERSON|Omar Farouk]]."),
    ("val_06", "Reply to [[EMAIL|case.test+one@sub.example.com]] or [[EMAIL|second@example.net]]."),
    ("val_07", "Email: [[EMAIL|support-team@example.org]]"),
    ("val_08", "Call [[PHONE|+1 (646) 555-0111]] or [[PHONE|404.555.0112]]."),
    ("val_09", "Callback: [[PHONE|9515550113]]"),
    ("val_10", "Test SSN: [[SSN|000-55-1234]]\nFictional alternate: [[SSN|999-11-0000]]"),
    ("val_11", "The supplier is [[ORG|Cedar Ridge LLC]]."),
    ("val_12", "The proposal from [[ORG|Silver Birch Ltd.]] was approved."),
    ("val_13", "I studied at [[ORG|University of Colorado at Boulder]]."),
    ("val_14", "She works at [[ORG|Docker]] and uses Python."),
    ("val_15", "[[ORG|Pine Valley Corporation]] signed the agreement."),
    ("val_16", "We met the team from [[ORG|Global Health Institute]]."),
    ("val_17", "Our office is in [[LOCATION|Portland]], [[LOCATION|OR]]."),
    ("val_18", "I moved from [[LOCATION|Chicago]] to [[LOCATION|Miami]]."),
    ("val_19", "The workshop takes place in [[LOCATION|Vancouver]]."),
    ("val_20", "Location: [[LOCATION|San Diego]], [[LOCATION|CA]]"),
    (
        "val_21",
        "[[PERSON|Isabel Reyes]]\n[[LOCATION|Phoenix]], [[LOCATION|AZ]]\n[[EMAIL|isabel@example.com]]\nSkills: Git, Docker, HTML.",
    ),
    ("val_22", "[[PERSON|Nora Ibrahim]] works at [[ORG|Maple River Inc.]] in [[LOCATION|Denver]]."),
    (
        "val_23",
        "Please contact [[PERSON|Arjun Mehta]] at [[PHONE|718-555-0114]] or [[EMAIL|arjun@example.org]].",
    ),
    (
        "val_24",
        "Name: [[PERSON|Elena Ivanova]]\nEmployer: [[ORG|Cobalt Systems LLC]]\nPhone: [[PHONE|512-555-0115]]",
    ),
    ("val_25", "Skills: Kubernetes, GitHub, SQL, Docker, TypeScript, and JSON."),
    ("val_26", "The email and phone fields are blank; no SSN was provided."),
    ("val_27", "Our team presented a root-cause analysis using CI/CD and REST API."),
    ("val_28", "Version 2.4.1 is ready. The invoice number is INV-4362."),
    ("val_29", "We use Docker to package services and Git to track changes."),
    ("val_30", "The summary describes testing, reporting, workflows, and project management."),
]


# Separate synthetic suite for newly added detectors, not included in previous suites.
# Card numbers are commonly used payment-test values; all other secret strings are fictional.
CREDENTIAL_CASES = [
    ("cred_01", "Test card: [[CARD|4111 1111 1111 1111]]"),
    ("cred_02", "Test card: [[CARD|5555-5555-5555-4444]]"),
    ("cred_03", "Test card: [[CARD|378282246310005]]"),
    ("cred_04", "The number 4111111111111112 fails the checksum."),
    ("cred_05", "Card fields: [[CARD|4242424242424242]]; email [[EMAIL|billing@example.org]]"),
    ("cred_06", "password = '[[PASSWORD|Fictional!Demo2026]]'"),
    ("cred_07", 'Password: "[[PASSWORD|fictional example with spaces]]"'),
    ("cred_08", "pwd=[[PASSWORD|ExampleOnly!9]]"),
    ("cred_09", "A password is required before login."),
    ("cred_10", "password: [PASSWORD_1]"),
    ("cred_11", "api_key = '[[API_KEY|example_key_not_real_abc123]]'"),
    ("cred_12", "Access token: [[API_KEY|sample_token_fake_12345]]"),
    ("cred_13", "Authorization: Bearer [[API_KEY|fictional.bearer.demo123456789]]"),
    ("cred_14", "The API key field is empty."),
    ("cred_15", "Token prefix example: [[API_KEY|sk-exampleONLYdummyNOTREAL123456]]"),
    ("cred_16", "IP address: [[IP_ADDRESS|192.0.2.42]]"),
    ("cred_17", "The server uses [[IP_ADDRESS|198.51.100.10]] and [[IP_ADDRESS|203.0.113.25]]."),
    ("cred_18", "IPv6: [[IP_ADDRESS|2001:db8::1234]]"),
    ("cred_19", "URL: https://[[IP_ADDRESS|192.0.2.80]]:8080/status"),
    ("cred_20", "Invalid address: 999.1.2.3"),
    ("cred_21", "Software version 2.4.1, release build 1005."),
    (
        "cred_22",
        'client_secret: "[[API_KEY|synthetic-only-no-real-secret]]"\npassword: "[[PASSWORD|OnlyAnExample_123]]"',
    ),
    (
        "cred_23",
        "Contact [[EMAIL|demo@example.net]]; password: '[[PASSWORD|example@somewhere.net]]'",
    ),
    ("cred_24", "Test data: [[CARD|4000 0566 5566 5556]]; endpoint [[IP_ADDRESS|2001:db8::20]]"),
]


def decode_case(marked_text):
    """Convert annotations to plain text and exact character-span labels."""
    chunks = []
    expected = []
    cursor = 0
    position = 0
    for match in re.finditer(r"\[\[([A-Z_]+)\|([^\]]+)\]\]", marked_text):
        prefix = marked_text[cursor : match.start()]
        chunks.append(prefix)
        position += len(prefix)
        category, value = match.groups()
        chunks.append(value)
        expected.append((position, position + len(value), category))
        position += len(value)
        cursor = match.end()
    chunks.append(marked_text[cursor:])
    return "".join(chunks), set(expected)


def score_counts(tp, fp, fn):
    """Return micro-averaged metrics; undefined ratios are None."""
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
    return {"TP": tp, "FP": fp, "FN": fn, "Precision": precision, "Recall": recall, "F1": f1}


def evaluate_model(model, model_name, cases, suite_name, progress_callback=None):
    # Same hybrid engine and settings for both models.
    settings = {key: True for key in CATEGORY_LABELS}
    # Warm up inference before measuring. Model load and this warmup are not timed.
    detect_sensitive("Warm-up example.", settings, model)
    totals = Counter()
    per_category = {category: Counter() for category in settings}
    rows = []
    errors = []
    case_times = []
    covered_chars = 0
    sensitive_chars = 0

    for index, (case_id, annotated) in enumerate(cases):
        text, expected = decode_case(annotated)
        start = perf_counter()
        detections = detect_sensitive(text, settings, model)
        elapsed_ms = (perf_counter() - start) * 1000
        actual = {(item["start"], item["end"], item["category"]) for item in detections}
        # Coverage is separate from exact entity classification. It estimates
        # how much annotated sensitive text was replaced, ignoring labels.
        gold_chars = {i for a, b, _ in expected for i in range(a, b)}
        predicted_chars = {i for a, b, _ in actual for i in range(a, b)}
        covered_chars += len(gold_chars & predicted_chars)
        sensitive_chars += len(gold_chars)
        true_positives = expected & actual
        false_positives = actual - expected
        false_negatives = expected - actual

        counts = {"TP": len(true_positives), "FP": len(false_positives), "FN": len(false_negatives)}
        totals.update(counts)
        for name, spans in (
            ("TP", true_positives),
            ("FP", false_positives),
            ("FN", false_negatives),
        ):
            for _, _, category in spans:
                per_category[category][name] += 1

        def describe(spans):
            return "; ".join(
                f"{category}: {text[a:b]} ({a}:{b})" for a, b, category in sorted(spans)
            )

        rows.append(
            {
                "Suite": suite_name,
                "Model": model_name,
                "Case": case_id,
                "Input": text,
                "Expected": describe(expected),
                "Predicted": describe(actual),
                "False positives": describe(false_positives),
                "False negatives": describe(false_negatives),
                "TP": counts["TP"],
                "FP": counts["FP"],
                "FN": counts["FN"],
                "Runtime (ms)": round(elapsed_ms, 3),
                "Passed": not false_positives and not false_negatives,
            }
        )
        for error_type, spans in (
            ("False positive", false_positives),
            ("False negative", false_negatives),
        ):
            for a, b, category in sorted(spans):
                errors.append(
                    {
                        "Suite": suite_name,
                        "Model": model_name,
                        "Case": case_id,
                        "Error": error_type,
                        "Category": category,
                        "Value": text[a:b],
                        "Start": a,
                        "End": b,
                    }
                )
        case_times.append(elapsed_ms)
        if progress_callback:
            progress_callback((index + 1) / len(cases))

    metrics = score_counts(totals["TP"], totals["FP"], totals["FN"])
    metrics.update(
        {
            "Suite": suite_name,
            "Model": model_name,
            "Model version": model_version(model),
            "Cases": len(rows),
            "Exact passes": sum(row["Passed"] for row in rows),
            "Character coverage": covered_chars / sensitive_chars if sensitive_chars else None,
            "Total inference (ms)": round(sum(case_times), 2),
            "Mean case (ms)": round(sum(case_times) / len(case_times), 3),
            "Median case (ms)": round(median(case_times), 3),
        }
    )
    categories = [
        {
            "Suite": suite_name,
            "Model": model_name,
            "Category": category,
            **score_counts(c["TP"], c["FP"], c["FN"]),
        }
        for category, c in per_category.items()
    ]
    return {"metrics": metrics, "categories": categories, "cases": rows, "errors": errors}


def csv_report(rows):
    if not rows:
        return ""
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()
