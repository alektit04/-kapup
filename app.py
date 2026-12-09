"""KaPUP web edition: grade calculator + deadlines, all Python.

Run it:   pip install streamlit
          streamlit run app.py
"""
import datetime as dt
import json
import re
import uuid

import streamlit as st

st.set_page_config(page_title="KaPUP", layout="centered")

PERIODS = ["Midterm", "Finals"]
COMPONENTS = [  # key, label, weight %, example line
    ("Activities", "Activities", 20, "18/20"),
    ("Quiz", "Quizzes", 30, "27/30"),
    ("Exam", "Examination", 50, "82/100"),
]
PASSING = 75
WARN_DAYS = 2
DEADLINE_TYPES = ["Deadline", "Quiz", "Exam", "Other"]

SCALE = [
    (97, "1.00", "Excellent"), (94, "1.25", "Excellent"),
    (91, "1.50", "Very Good"), (88, "1.75", "Very Good"),
    (85, "2.00", "Good"), (82, "2.25", "Good"),
    (79, "2.50", "Satisfactory"), (76, "2.75", "Satisfactory"),
    (75, "3.00", "Passing"),
]
LEGEND = [
    ("1.00", "97 - 100%", "Excellent"), ("1.25", "94 - 96%", "Excellent"),
    ("1.50", "91 - 93%", "Very Good"), ("1.75", "88 - 90%", "Very Good"),
    ("2.00", "85 - 87%", "Good"), ("2.25", "82 - 84%", "Good"),
    ("2.50", "79 - 81%", "Satisfactory"), ("2.75", "76 - 78%", "Satisfactory"),
    ("3.00", "75%", "Passing"), ("4.00", "Midterm below 75%", "Conditional (midterm only)"),
    ("5.00", "Below 75%", "Failure"),
]
LINE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*$")
KEEP_PREFIXES = ("txt|", "tgt|")


# ---------------------------------------------------------------- grading
def equivalent(percent, period=None):
    p = round(percent, 2)
    for low, eq, remark in SCALE:
        if p >= low:
            return eq, remark
    if period == "Midterm":
        return "4.00", "Conditional"
    return "5.00", "Failure"


def tone(eq):
    return {"5.00": "red", "4.00": "orange"}.get(eq, "green")


def component_percent(text):
    """Lines like 18/20. Returns (percent, error). (None, None) means no scores yet."""
    got = possible = 0.0
    used = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        m = LINE.match(line)
        if not m:
            return None, f"'{line.strip()}': write it as score/total, like 18/20"
        score, total = float(m.group(1)), float(m.group(2))
        if total <= 0 or score > total:
            return None, f"'{line.strip()}': the score cannot be more than the total"
        got += score
        possible += total
        used += 1
    if not used:
        return None, None
    return got / possible * 100, None


# ---------------------------------------------------------------- state
def new_subject(name, kind):
    return {"id": uuid.uuid4().hex[:8], "name": name, "kind": kind}


S = st.session_state
if "subjects" not in S:
    S.subjects = [new_subject(n, "Major") for n in (
        "Calculus 1", "Chemistry for Engineers",
        "Computer Fundamentals and Programming", "Introduction to Industrial Engineering")]
    S.subjects += [new_subject(n, "Minor") for n in (
        "Civic Welfare Training Service 1", "Filipinolohiya at Pambansang Kaunlaran",
        "Mathematics in the Modern World/Matematika sa Makabagong Daigdig",
        "Physical Activity Towards Health and Fitness 1")]
    S.deadlines = []

# Streamlit forgets the value of any widget that is not drawn in a run
# (for example the score boxes of a subject you switched away from).
# Re-assigning the value keeps it alive.
for _k in list(S.keys()):
    if str(_k).startswith(KEEP_PREFIXES):
        S[_k] = S[_k]


def remove_subject(sid):
    S.subjects = [s for s in S.subjects if s["id"] != sid]
    S["sure"] = False
    S["sel"] = S.subjects[0]["id"] if S.subjects else None
    for k in list(S.keys()):
        if str(k).startswith(KEEP_PREFIXES) and f"|{sid}|" in str(k) or str(k) == f"tgt|{sid}":
            del S[k]


def clear_scores(sid):
    for k in list(S.keys()):
        if str(k).startswith("txt|") and f"|{sid}|" in str(k):
            S[k] = ""
    S[f"tgt|{sid}"] = None


# ---------------------------------------------------------------- grades tab
def grades_tab():
    with st.expander("Add a subject"):
        with st.form("add_subject", clear_on_submit=True):
            name = st.text_input("Subject name")
            kind = st.radio("Type", ["Major", "Minor"], horizontal=True)
            if st.form_submit_button("Add subject") and name.strip():
                subject = new_subject(" ".join(name.split()), kind)
                S.subjects.append(subject)
                S["sel"] = subject["id"]

    if not S.subjects:
        st.info("No subjects yet. Open 'Add a subject' above and type your first one.")
        return

    ids = [s["id"] for s in S.subjects]
    labels = {s["id"]: f"{s['name']}  ({s['kind']})" for s in S.subjects}
    if S.get("sel") not in ids:
        S["sel"] = ids[0]
    sid = st.selectbox("Subject", ids, format_func=lambda i: labels[i], key="sel")

    grades = {}
    columns = st.columns(2)
    for col, period in zip(columns, PERIODS):
        with col:
            st.markdown(f"### {period}")
            pcts, bad, incomplete = {}, False, False
            for key, label, weight, example in COMPONENTS:
                field = f"txt|{sid}|{period}|{key}"
                if field not in S:
                    S[field] = ""
                text = st.text_area(
                    f"{label} ({weight}%)", key=field, height=95,
                    placeholder=f"One per line, like {example}")
                pct, err = component_percent(text)
                if err:
                    bad = True
                    st.caption(f":red[{err}]")
                elif pct is None:
                    incomplete = True
                    st.caption("No scores yet")
                else:
                    pcts[key] = pct
                    st.caption(f"{pct:.2f}%")
            if bad or incomplete:
                grades[period] = None
            else:
                grades[period] = sum(pcts[k] * w / 100 for k, _, w, _ in COMPONENTS)

    midterm, finals = grades["Midterm"], grades["Finals"]
    overall = (midterm + finals) / 2 if midterm is not None and finals is not None else None

    st.divider()
    st.subheader("Computed grades")
    c1, c2, c3 = st.columns(3)
    for col, label, value, period in (
            (c1, "Midterm", midterm, "Midterm"),
            (c2, "Finals", finals, "Finals"),
            (c3, "Overall average", overall, "Overall")):
        with col:
            st.metric(label, "-" if value is None else f"{value:.2f}")
            if value is not None:
                eq, remark = equivalent(value, period)
                st.markdown(f":{tone(eq)}[**{eq}**  {remark}]")

    if overall is None:
        st.markdown(":orange[**IN PROGRESS**]  Fill in both periods to see your overall grade.")
    else:
        eq, _ = equivalent(overall, "Overall")
        passed = round(overall, 2) >= PASSING
        st.markdown(f":{'green' if passed else 'red'}[**{'PASSED' if passed else 'FAILED'}**  ({eq})]"
                    f"   Midterm + Finals = {midterm + finals:.2f} / 200")

    target = st.number_input(
        "Target average grade (0 to 100)", min_value=0.0, max_value=100.0, step=1.0,
        value=None, key=f"tgt|{sid}", placeholder="Example: 90")
    if target is not None and midterm is not None:
        need = target * 2 - midterm
        eq = equivalent(target, "Overall")[0]
        if need <= 0:
            st.success(f"Target of {target:g} ({eq}) is already secured.")
        elif need > 100:
            st.error(f"You would need {need:.2f} in the Finals, which is more than the 100 maximum.")
        else:
            st.info(f"To average {target:g} ({eq}) you need **{need:.2f}** in the Finals period.")
    elif target is not None:
        st.caption("Enter your Midterm scores to see what you need in the Finals.")

    with st.expander("Grade equivalent scale"):
        st.table({"Equivalent": [r[0] for r in LEGEND], "Percent": [r[1] for r in LEGEND],
                  "Remark": [r[2] for r in LEGEND]})

    with st.expander("Subject options"):
        st.button("Clear scores of this subject", on_click=clear_scores, args=(sid,))
        st.checkbox("I am sure I want to remove this subject", key="sure")
        if S.get("sure"):
            st.button("Remove subject", on_click=remove_subject, args=(sid,), type="primary")


# ---------------------------------------------------------------- deadlines tab
def days_left(ev):
    return (dt.date.fromisoformat(ev["date"]) - dt.date.today()).days


def when_text(ev):
    n = days_left(ev)
    if n == 0:
        return "TODAY"
    if n == 1:
        return "Tomorrow"
    if n > 1:
        return f"in {n} days"
    return f"OVERDUE {-n}d" if ev["type"] == "Deadline" and not ev["done"] else "Passed"


def toggle_done(ev_id):
    for ev in S.deadlines:
        if ev["id"] == ev_id:
            ev["done"] = not ev["done"]


def delete_deadline(ev_id):
    S.deadlines = [ev for ev in S.deadlines if ev["id"] != ev_id]


def show_deadline(ev):
    with st.container(border=True):
        pretty = dt.date.fromisoformat(ev["date"]).strftime("%a, %b %d, %Y").replace(" 0", " ")
        meta = [pretty] + [x for x in (ev["time"], ev["subject"] if ev["subject"] != "General" else "", ev["note"]) if x]
        status = "Done" if ev["done"] else when_text(ev)
        st.markdown(f"**{ev['type']}**: {ev['title']}   |   **{status}**")
        st.caption("  •  ".join(meta))
        b1, b2 = st.columns(2)
        b1.button("Undo" if ev["done"] else "Mark done", key=f"done|{ev['id']}",
                  on_click=toggle_done, args=(ev["id"],))
        b2.button("Delete", key=f"del|{ev['id']}", on_click=delete_deadline, args=(ev["id"],))


def deadlines_tab():
    soon = sorted((e for e in S.deadlines if not e["done"] and 0 <= days_left(e) <= WARN_DAYS),
                  key=lambda e: e["date"])
    if soon:
        st.warning(f"**Due within {WARN_DAYS} days**\n\n" + "\n".join(
            f"- {when_text(e)}: {e['type']}, {e['title']}" for e in soon))

    with st.expander("Add a deadline, quiz or exam", expanded=not S.deadlines):
        with st.form("add_deadline", clear_on_submit=True):
            title = st.text_input("Title", placeholder="Quiz 2, Lab report 3")
            c1, c2 = st.columns(2)
            kind = c1.selectbox("Type", DEADLINE_TYPES)
            subject = c2.selectbox("Subject", ["General"] + [s["name"] for s in S.subjects])
            c3, c4 = st.columns(2)
            date = c3.date_input("Date", value=dt.date.today())
            time_text = c4.text_input("Time (optional)", placeholder="2:30 PM")
            note = st.text_input("Note (optional)")
            if st.form_submit_button("Add to list") and title.strip():
                S.deadlines.append({
                    "id": uuid.uuid4().hex[:8], "title": " ".join(title.split()), "type": kind,
                    "subject": subject, "date": date.isoformat(), "time": time_text.strip(),
                    "note": note.strip(), "done": False})

    ordered = sorted(S.deadlines, key=lambda e: (e["date"], e["title"].lower()))
    active = [e for e in ordered if not e["done"] and (days_left(e) >= 0 or e["type"] == "Deadline")]
    finished = [e for e in ordered if e not in active]

    st.subheader("Coming up")
    if not active:
        st.caption(f"Nothing due. Add a deadline, quiz or exam above and KaPUP warns you {WARN_DAYS} days before.")
    for ev in active:
        show_deadline(ev)
    if finished:
        st.subheader("Done or passed")
        for ev in reversed(finished):
            show_deadline(ev)


# ---------------------------------------------------------------- save / load
def export_text():
    fields = {k: S[k] for k in S.keys() if str(k).startswith(KEEP_PREFIXES)}
    return json.dumps({"version": 1, "subjects": S.subjects, "deadlines": S.deadlines,
                       "fields": fields}, indent=2)


def import_file():
    upload = S.get("upload")
    if upload is None:
        return
    try:
        blob = json.loads(upload.getvalue().decode("utf-8"))
        subjects = [new_subject(str(s["name"]), s["kind"]) | {"id": str(s["id"])} for s in blob["subjects"]]
        deadlines = list(blob["deadlines"])
        fields = {k: v for k, v in blob.get("fields", {}).items()
                  if k.startswith(KEEP_PREFIXES) and (v is None or isinstance(v, (str, int, float)))}
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        S["load_msg"] = "That file could not be read. Use a file saved from KaPUP."
        return
    for k in list(S.keys()):
        if str(k).startswith(KEEP_PREFIXES):
            del S[k]
    S.subjects, S.deadlines = subjects, deadlines
    for k, v in fields.items():
        S[k] = v
    S["sel"] = subjects[0]["id"] if subjects else None
    S["load_msg"] = "Your saved data is loaded."


def save_load_box():
    with st.expander("Save or load my data"):
        st.caption("KaPUP forgets your scores when you close or refresh the page. "
                   "Download your data now and load it back next time.")
        st.download_button("Download my data", export_text(), file_name="kapup-data.json",
                           mime="application/json")
        st.file_uploader("Load a saved file", type="json", key="upload")
        st.button("Load this file", on_click=import_file)
        if S.get("load_msg"):
            st.info(S["load_msg"])


# ---------------------------------------------------------------- page
st.title("KaPUP")
st.caption("Student Productivity Companion")

grades_view, deadlines_view = st.tabs(["Grades", "Deadlines"])
with grades_view:
    grades_tab()
with deadlines_view:
    deadlines_tab()
save_load_box()
