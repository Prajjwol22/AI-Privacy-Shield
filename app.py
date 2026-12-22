"""Local Streamlit interface. Start with run_local.sh, not a public server."""

import json
import hashlib
import secrets
from collections import Counter
import streamlit as st
from privacyshield.engine import (
    AUTH_FIELDS,
    CATEGORY_LABELS,
    MAX_TEXT,
    detect_sensitive,
    model_for_mode,
    manual_spans,
    protect_text,
    restore_text,
)
from privacyshield.documents import extract_document
from privacyshield.benchmark_cli import suites
from privacyshield.evaluation import evaluate_model

st.set_page_config(page_title="AI Privacy Shield", page_icon="🛡️", layout="wide")
st.markdown(
    """<style>
.block-container {max-width:1120px;padding-top:2.8rem}
[data-testid="stSidebar"] {border-right:1px solid #80969a33}
.ps-hero {background:#103745;color:#fff;padding:26px 30px;border-radius:16px;margin-bottom:14px}
.ps-hero h1 {color:#fff;font-size:2.3rem;margin:0 0 8px}
.ps-hero p {color:#d6e8e9;margin:0}
[data-testid="stMetric"] {border:1px solid #84969d55;border-radius:12px;padding:12px}
.stButton button,.stDownloadButton button {border-radius:9px}
</style>""",
    unsafe_allow_html=True,
)


def reset_result():
    for k in ("confirmed", "restored_output", "restore_input"):
        st.session_state.pop(k, None)


def clear_session():
    generation = st.session_state.get("generation", 0) + 1
    for k in list(st.session_state):
        del st.session_state[k]
    st.session_state.generation = generation


def invalidate_scan():
    for k in list(st.session_state):
        if k.startswith(("review_", "manual_", "reveal_")) or k == "scan":
            del st.session_state[k]
    reset_result()


def upload_changed():
    invalidate_scan()
    st.session_state.source = ""
    st.session_state.pop("extract_error", None)


def extract():
    invalidate_scan()
    st.session_state.pop("extract_error", None)
    file = st.session_state.get(f"upload_{st.session_state.generation}")
    # Never keep a previous document looking like a successful new extraction.
    st.session_state.source = ""
    if file:
        try:
            st.session_state.source = extract_document(file.name, file.getvalue())
        except Exception:
            st.session_state.extract_error = (
                "Extraction failed or the document is unsupported. Paste its text instead."
            )


st.session_state.setdefault("generation", 0)
st.session_state.setdefault("source", "")
st.sidebar.header("Protection settings")
mode = st.sidebar.radio(
    "Detection mode",
    ["Fast", "Advanced", "Maximum protection", "Rules only"],
    on_change=invalidate_scan,
    help="Fast and Advanced use local English spaCy models. Maximum combines both; it can over-redact. Rules only misses contextual entities.",
)
with st.sidebar.expander("Sensitive information types", expanded=True):
    settings = {
        key: st.checkbox(
            label,
            value=True,
            key="category_" + key,
            disabled=key in AUTH_FIELDS,
            on_change=invalidate_scan,
        )
        for key, label in CATEGORY_LABELS.items()
    }
reversible = st.sidebar.checkbox(
    "Allow restoration of ordinary entities",
    value=False,
    key="allow_restore",
    on_change=invalidate_scan,
    help="Names, email and similar categories only. Detected passwords, keys, cards, SSNs and manual values are never mapped. Raw input is still in memory.",
)
st.sidebar.button("Clear session data", on_click=clear_session)
st.sidebar.caption("Local session only. Clearing data is not secure memory erasure.")
st.markdown(
    '<div class="ps-hero"><h1>AI Privacy Shield</h1><p>Review and remove sensitive values before sharing text with an AI service.</p></div>',
    unsafe_allow_html=True,
)
st.caption("2.2 release candidate · Review all output. Detection can miss sensitive details.")
protect, restore, lab = st.tabs(["Protect", "Restore", "Evaluation lab"])

with protect:
    st.subheader("1. Add text")
    st.file_uploader(
        "Optional document (PDF, DOCX, TXT, CSV · maximum 5 MB)",
        type=["pdf", "docx", "txt", "csv"],
        key=f"upload_{st.session_state.generation}",
        on_change=upload_changed,
    )
    st.button("Extract document", on_click=extract)
    if st.session_state.get("extract_error"):
        st.error(st.session_state.extract_error)
    st.caption(
        "Use only trusted documents. Output is extracted plain text, not a sanitized document. Images, metadata and hidden content may be missed. macOS may not enforce the parser memory cap."
    )
    source = st.text_area(
        "Text to protect", key="source", max_chars=MAX_TEXT, height=210, on_change=invalidate_scan
    )
    if st.button("Scan text", type="primary", key="scan_button"):
        invalidate_scan()
        if not source.strip():
            st.warning("Enter some text first.")
        else:
            try:
                with st.spinner("Scanning locally…"):
                    findings = detect_sensitive(source, settings, model_for_mode(mode))
                st.session_state.scan = {
                    "source": source,
                    "settings": settings,
                    "mode": mode,
                    "reversible": reversible,
                    "findings": findings,
                    "nonce": secrets.token_hex(8),
                }
            except Exception:
                st.error(
                    "Scan failed. Install the selected model or split the text. Rules-only mode is an explicit lower-coverage option."
                )
    scan = st.session_state.get("scan")
    if scan and (scan["source"], scan["settings"], scan["mode"], scan["reversible"]) == (
        source,
        settings,
        mode,
        reversible,
    ):
        findings = scan["findings"]
        st.subheader("2. Review findings")
        a, b, c = st.columns(3)
        a.metric("Detected", len(findings))
        b.metric("Categories", len({f["category"] for f in findings}))
        c.metric("Mode", mode)
        if findings:
            st.bar_chart(dict(Counter(f["category"] for f in findings)))
        else:
            st.warning("Nothing detected. Sensitive information may still be present.")
        show = st.checkbox("Reveal original detected values", key="reveal_values")
        selected = []
        for i, item in enumerate(findings):
            label = (
                f"{item['category']} · characters {item['start']}–{item['end']} · {item['source']}"
            )
            if st.checkbox(
                label,
                value=True,
                disabled=item["category"] in AUTH_FIELDS or item.get("irreversible", False),
                key=f"review_{i}",
                on_change=reset_result,
            ):
                selected.append(item)
            if show:
                st.text(item["value"])
        manual = st.text_area(
            "Add missed values (one exact value per line)",
            key="manual_values",
            max_chars=5000,
            on_change=reset_result,
        )
        try:
            selected += manual_spans(source, manual.splitlines())
            preview, mapping = protect_text(
                source, selected, reversible=reversible, namespace=scan["nonce"]
            )
        except ValueError:
            st.error("Too many or invalid selections. Split the input and rescan.")
        else:
            st.subheader("3. Inspect protected text")
            st.warning(
                "Check the entire output for missed identifiers. Only share after reviewing it yourself."
            )
            st.code(preview, language=None)
            ack_key = "review_ack_" + hashlib.sha256(preview.encode("utf-8")).hexdigest()
            for key in list(st.session_state):
                if key.startswith("review_ack_") and key != ack_key:
                    del st.session_state[key]
            reviewed = st.checkbox(
                "I reviewed the output and understand detection can miss information.",
                key=ack_key,
                on_change=reset_result,
            )
            if st.button(
                "Confirm protected text",
                disabled=not reviewed,
                type="primary",
                key="confirm_button",
            ):
                st.session_state.confirmed = (preview, mapping)
            if reviewed and st.session_state.get("confirmed") == (preview, mapping):
                st.success("Confirmed. Download the reviewed plain text.")
                st.download_button(
                    "Download protected text", preview, "protected.txt", mime="text/plain"
                )
            elif st.session_state.get("confirmed"):
                reset_result()

with restore:
    st.subheader("Restore ordinary entities")
    current = st.session_state.get("confirmed")
    if not current or not current[1]:
        st.info(
            "Enable optional restoration before scanning and confirm a reviewed output. High-risk detections are not restored."
        )
    else:
        response = st.text_area(
            "Paste AI response containing exact placeholders",
            key="restore_input",
            max_chars=MAX_TEXT,
            on_change=lambda: st.session_state.pop("restored_output", None),
        )
        if st.button("Restore locally", key="restore_button"):
            try:
                st.session_state.restored_output = restore_text(response, current[1])
            except ValueError:
                st.error("Invalid response.")
        if "restored_output" in st.session_state:
            st.warning(
                "Restored text contains sensitive information. Do not send it back to an AI service without reviewing."
            )
            st.code(st.session_state.restored_output, language=None)

with lab:
    st.subheader("Evaluation lab")
    st.caption(
        "These synthetic examples have been used during development. They cannot establish real-world accuracy."
    )
    benchmark_mode = st.selectbox(
        "Benchmark mode", ["Rules only", "Fast", "Advanced", "Maximum protection"]
    )
    if st.button("Run benchmark"):
        try:
            with st.spinner("Running frozen test cases…"):
                mdl = model_for_mode(benchmark_mode)
                st.session_state.reports = [
                    evaluate_model(mdl, benchmark_mode, cases, name)
                    for name, cases in suites().items()
                ]
        except Exception:
            st.session_state.pop("reports", None)
            st.error("Benchmark failed; verify installed model.")
    reports = st.session_state.get("reports")
    if reports:
        st.dataframe([r["metrics"] for r in reports], hide_index=True)
        suite_name = st.selectbox(
            "Inspect errors in suite", [r["metrics"]["Suite"] for r in reports]
        )
        report = next(r for r in reports if r["metrics"]["Suite"] == suite_name)
        if report["errors"]:
            st.dataframe(report["errors"], hide_index=True)
        else:
            st.success("No exact-span errors in this suite.")
        st.download_button(
            "Download synthetic results (JSON)",
            json.dumps(reports, indent=2),
            "benchmark-results.json",
            mime="application/json",
        )
