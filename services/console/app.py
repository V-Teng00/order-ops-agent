import os

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
API = os.getenv("API_URL", "http://localhost:8000")
HEADERS = {"X-API-Token": os.environ["API_TOKEN"]}

st.set_page_config(page_title="Order Ops Console", page_icon="📦", layout="wide")


# ---------- API helper ----------
def api(method: str, path: str, **kwargs):
    try:
        r = requests.request(method, f"{API}{path}", headers=HEADERS, timeout=10, **kwargs)
    except requests.ConnectionError:
        st.error(f"Cannot reach the API at {API}. Is it running?")
        st.stop()
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
            if isinstance(detail, list):  # Pydantic validation errors
                detail = "; ".join(d.get("msg", str(d)).removeprefix("Value error, ") for d in detail)
        except ValueError:
            detail = r.text
        return None, f"{r.status_code}: {detail}"
    return r.json(), None


# ---------- sidebar ----------
st.sidebar.title("📦 Order Ops Console")
reviewer = st.sidebar.text_input("Your name (recorded on approvals)").strip().lower()
health, _ = api("GET", "/health")
st.sidebar.caption(f"API: {'🟢 online' if health else '🔴 offline'} · {API}")

tab_approvals, tab_runs, tab_new, tab_audit = st.tabs(
    ["⏸ Approvals", "📋 Runs", "➕ New event", "🧾 Audit log"])


# ---------- approvals ----------
def decide(thread_id: str, decision: str):
    _, err = api("POST", f"/approvals/{thread_id}",
                 json={"decision": decision, "decided_by": reviewer})
    if err:
        st.error(err)
    else:
        st.toast(f"{decision.capitalize()}: run {thread_id[:8]} is resuming")
        st.rerun()


with tab_approvals:
    orphans, _ = api("GET", "/approvals/orphaned")
    if orphans:
        st.error(f"⚠ {len(orphans)} pending action(s) cannot be decided because their run is not "
                 f"paused: " + ", ".join(f"#{o['id']}" for o in orphans))

    data, err = api("GET", "/approvals")
    if err:
        st.error(err)
    elif not data:
        st.info("No pending approvals.")
    else:
        if not reviewer:
            st.warning("Enter your name in the sidebar to approve or reject.")
        by_thread = {}
        for a in data:
            by_thread.setdefault(a["thread_id"], []).append(a)

        for tid, actions in by_thread.items():
            with st.container(border=True):
                st.markdown(f"**Run** `{tid[:8]}` · order `{actions[0]['order_id']}`")
                for a in actions:
                    amount = f" · **R$ {a['amount']:.2f}**" if a["amount"] is not None else ""
                    st.markdown(f"- `{a['action_type']}`{amount}: {a['reason']}")
                    if a.get("message"):
                        st.caption(f"Message to customer: _{a['message']}_")
                c1, c2, _ = st.columns([1, 1, 6])
                if c1.button("Approve", key=f"ap-{tid}", type="primary", disabled=not reviewer):
                    decide(tid, "approved")
                if c2.button("Reject", key=f"rj-{tid}", disabled=not reviewer):
                    decide(tid, "rejected")


# ---------- runs ----------
STATUSES = ["queued", "running", "paused", "completed", "failed"]


@st.fragment(run_every="5s")
def runs_feed():
    data, err = api("GET", "/runs", params={"limit": 50})
    if err:
        st.error(err)
        return
    df = pd.DataFrame(data)
    if df.empty:
        st.info("No runs yet.")
        return

    counts = df["status"].value_counts()
    for col, s in zip(st.columns(len(STATUSES)), STATUSES):
        col.metric(s.capitalize(), int(counts.get(s, 0)))

    df["event_type"] = df["event"].apply(lambda e: e.get("type"))
    df["target"] = df["event"].apply(
        lambda e: e.get("order_id") or e.get("seller_id") or e.get("date") or (e.get("text") or "")[:40])
    df["has_error"] = df["error"].notna()
    st.dataframe(df[["created_at", "event_type", "target", "route", "status", "root_cause",
                     "has_error", "thread_id"]],
                 hide_index=True, width="stretch")


def show_run(thread_id: str):
    run, err = api("GET", f"/runs/{thread_id}")
    if err:
        st.error(err)
        return
    rep = run.get("report") or {}
    st.markdown(f"**Status:** {run['status']} · **Route:** {run.get('route')} · "
                f"**Root cause:** {rep.get('root_cause')} · **Category:** {rep.get('category')}")
    if run.get("error"):
        st.error(run["error"])
    if rep.get("summary"):
        st.write(rep["summary"])
    if rep.get("proposed_actions"):
        st.markdown("**Proposed actions**")
        st.dataframe(pd.DataFrame(rep["proposed_actions"]), hide_index=True, width="stretch")
    if rep.get("details"):
        with st.expander("Details"):
            st.markdown(rep["details"])


with tab_runs:
    runs_feed()
    st.divider()
    recent, _ = api("GET", "/runs", params={"limit": 50})
    options = {f"{r['thread_id'][:8]} · {r['event'].get('type')} · {r['status']}": r["thread_id"]
               for r in recent or []}
    choice = st.selectbox("Run details", ["(select a run)"] + list(options))
    if choice in options:
        show_run(options[choice])


# ---------- new event ----------
ID_FIELD = {"late_delivery": ("order_id", "Order ID"), "low_review": ("order_id", "Order ID"),
            "seller_check": ("seller_id", "Seller ID"), "daily_report": ("date", "Report date (YYYY-MM-DD)")}

with tab_new:
    left, right = st.columns(2)
    with left:
        st.subheader("Send webhook event")
        etype = st.selectbox("Event type", list(ID_FIELD))
        field, label = ID_FIELD[etype]
        value = st.text_input(label).strip()
        if st.button("Send event", type="primary"):
            payload = {"type": etype, **({field: value} if value else {})}
            data, err = api("POST", "/webhook", json=payload)
            if err:
                st.error(err)
            else:
                st.success(f"Queued · thread `{data['thread_id']}`")
    with right:
        st.subheader("Ask a question")
        question = st.text_area("Question", placeholder="Why are customers in Rio de Janeiro angry?")
        if st.button("Ask"):
            data, err = api("POST", "/chat", json={"text": question})
            if err:
                st.error(err)
            else:
                st.success(f"Queued · thread `{data['thread_id']}`. See the Runs tab.")


# ---------- audit ----------
with tab_audit:
    data, err = api("GET", "/actions", params={"limit": 100})
    if err:
        st.error(err)
    elif not data:
        st.info("No actions recorded yet.")
    else:
        st.dataframe(pd.DataFrame(data)[["id", "created_at", "action_type", "order_id", "amount", "status",
                                         "decided_by", "decided_at", "reason", "message"]],
                     hide_index=True, width="stretch")