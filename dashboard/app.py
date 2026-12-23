"""Review flagged transactions.

    python -m streamlit run dashboard/app.py
"""

import streamlit as st

from dashboard.data import FILTERS, ORDERS, count_alerts, load_alerts, save_review
from features.wording import category_name
from streaming.database import connect

PAGE_SIZE = 10
VERDICT_LABELS = {"fraud": "Fraud", "not_fraud": "Not fraud"}

st.set_page_config(page_title="Fraud alerts", layout="centered")
st.title("Fraud alerts")
st.caption(
    "Simulated data. Reasons show what raised the model's score. They are not proof of fraud."
)


def first_page() -> None:
    st.session_state.page = 0


def score_text(score: float) -> str:
    """Never round up to 100%: the model is not certain."""
    return "over 99.9%" if score > 0.999 else f"{score:.1%}"


def review(trans_num: str, verdict: str) -> None:
    with connect() as connection:
        save_review(connection, trans_num, verdict)


show = st.segmented_control(
    "Show", list(FILTERS), default="To review", required=True, on_change=first_page
)
order = st.selectbox("Sort by", list(ORDERS), on_change=first_page)

with connect() as connection:
    counts = count_alerts(connection)
    pages = max(1, -(-counts[show] // PAGE_SIZE))
    # Reviewing the last alert on the last page removes that page.
    page = min(st.session_state.get("page", 0), pages - 1)
    alerts = load_alerts(connection, show, order, PAGE_SIZE, page * PAGE_SIZE)

st.write(
    f"**{counts['To review']}** to review, **{counts['Reviewed']}** reviewed "
    f"({counts['fraud']} marked as fraud)"
)
if not alerts:
    st.info("No alerts here.")

for alert in alerts:
    key = alert["trans_num"]
    with st.container(border=True):
        st.markdown(f"**{alert['amt']:,.2f}**, {category_name(alert['category'])}")
        st.caption(
            f"{alert['time']:%d %b %Y, %H:%M} | card {alert['card']}... | "
            f"fraud score {score_text(alert['score'])}"
        )
        if alert["reasons"]:
            st.markdown("\n".join(f"- {reason}" for reason in alert["reasons"]))
        else:
            st.markdown("No reasons stored for this alert.")
        if alert["verdict"]:
            st.markdown(f"Marked as: **{VERDICT_LABELS[alert['verdict']]}**")
        with st.container(horizontal=True):
            for verdict, label in VERDICT_LABELS.items():
                st.button(
                    label,
                    key=f"{verdict}:{key}",
                    on_click=review,
                    args=(key, verdict),
                    disabled=alert["verdict"] == verdict,
                )

if pages > 1:
    with st.container(horizontal=True, vertical_alignment="center"):
        if st.button("Previous", disabled=page == 0):
            st.session_state.page = page - 1
            st.rerun()
        st.write(f"Page {page + 1} of {pages}")
        if st.button("Next", disabled=page == pages - 1):
            st.session_state.page = page + 1
            st.rerun()
