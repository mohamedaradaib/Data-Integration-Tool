from datetime import date
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import streamlit as st

from analytics import analyze_tasks


STATUSES = ("todo", "in_progress", "done")
STATUS_LABELS = {
    "todo": "To do",
    "in_progress": "In progress",
    "done": "Done",
}
PRIORITIES = ("low", "medium", "high")


class TrackerApiError(Exception):
    pass


def api_request(method: str, path: str, payload: dict | None = None) -> dict | list | None:
    base_url = os.getenv("TRACKER_API_URL", "http://localhost:8000").rstrip("/")
    if not base_url:
        raise TrackerApiError("TRACKER_API_URL must be a non-empty URL.")

    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        f"{base_url}{path}",
        data=body,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status == 204:
                if method in {"POST", "PATCH", "DELETE"}:
                    st.session_state.pop("ai_insights_result", None)
                return None
            result = json.loads(response.read())
            if method in {"POST", "PATCH", "DELETE"}:
                st.session_state.pop("ai_insights_result", None)
            return result
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("detail", str(exc))
        except (json.JSONDecodeError, AttributeError):
            detail = str(exc)
        raise TrackerApiError(f"API returned {exc.code}: {detail}") from exc
    except URLError as exc:
        raise TrackerApiError(f"Could not connect to the tracker API: {exc.reason}") from exc


def _create_task_form() -> None:
    with st.popover("New task"):
        st.markdown("#### Create a task")
        with st.form("create_task", clear_on_submit=True):
            title = st.text_input("Title", max_chars=200)
            description = st.text_area("Description", max_chars=5000)
            assignee = st.text_input("Assignee", max_chars=200)
            priority_col, status_col = st.columns(2)
            with priority_col:
                priority = st.selectbox("Priority", PRIORITIES, index=1)
            with status_col:
                status = st.selectbox(
                    "Status",
                    STATUSES,
                    format_func=lambda value: STATUS_LABELS[value],
                )
            due_date = st.date_input("Due date (optional)", value=None)
            submitted = st.form_submit_button("Create task", use_container_width=True)

        if submitted:
            try:
                api_request(
                    "POST",
                    "/tasks",
                    {
                        "title": title,
                        "description": description,
                        "assignee": assignee or None,
                        "status": status,
                        "priority": priority,
                        "due_date": due_date.isoformat() if due_date else None,
                    },
                )
            except TrackerApiError as exc:
                st.error(str(exc))
            else:
                st.success("Task created.")
                st.rerun()


def _render_task(task: dict) -> None:
    task_id = task["id"]
    priority = task["priority"].capitalize()
    assignee = task["assignee"] or "Unassigned"
    due_date = task["due_date"]
    overdue = (
        due_date is not None
        and date.fromisoformat(due_date) < date.today()
        and task["status"] != "done"
    )
    due_label = f"Overdue - {due_date}" if overdue else due_date or "No due date"

    with st.expander(f'{task["title"]}  |  {priority}'):
        st.caption(f"{assignee}  |  Due: {due_label}")
        has_due_date = st.checkbox(
            "Set a due date",
            value=due_date is not None,
            key=f"has_due_date_{task_id}",
        )
        edited_due_date = None
        if has_due_date:
            edited_due_date = st.date_input(
                "Due date",
                value=date.fromisoformat(due_date) if due_date else date.today(),
                key=f"due_date_{task_id}",
            )

        with st.form(f"edit_task_{task_id}"):
            title = st.text_input(
                "Title", value=task["title"], max_chars=200, key=f"title_{task_id}"
            )
            description = st.text_area(
                "Description",
                value=task["description"],
                max_chars=5000,
                key=f"description_{task_id}",
            )
            assignee_value = st.text_input(
                "Assignee",
                value=task["assignee"] or "",
                max_chars=200,
                key=f"assignee_{task_id}",
            )
            status_col, priority_col = st.columns(2)
            with status_col:
                status = st.selectbox(
                    "Status",
                    STATUSES,
                    index=STATUSES.index(task["status"]),
                    format_func=lambda value: STATUS_LABELS[value],
                    key=f"status_{task_id}_{task['status']}",
                )
            with priority_col:
                priority = st.selectbox(
                    "Priority",
                    PRIORITIES,
                    index=PRIORITIES.index(task["priority"]),
                    key=f"priority_{task_id}",
                )
            save = st.form_submit_button("Save changes")

        if save:
            try:
                api_request(
                    "PATCH",
                    f"/tasks/{task_id}",
                    {
                        "title": title,
                        "description": description,
                        "assignee": assignee_value or None,
                        "status": status,
                        "priority": priority,
                        "due_date": (
                            edited_due_date.isoformat() if edited_due_date else None
                        ),
                    },
                )
            except TrackerApiError as exc:
                st.error(str(exc))
            else:
                st.success("Task updated.")
                st.rerun()

        action_col, delete_col = st.columns(2)
        if task["status"] != "done":
            with action_col:
                if st.button("Mark complete", key=f"complete_{task_id}"):
                    try:
                        api_request("PATCH", f"/tasks/{task_id}", {"status": "done"})
                    except TrackerApiError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()
        with delete_col:
            if st.button("Delete task", key=f"delete_{task_id}", type="secondary"):
                try:
                    api_request("DELETE", f"/tasks/{task_id}")
                except TrackerApiError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()


def _summary_cards(tasks: list[dict]) -> None:
    counts = {
        "All tasks": len(tasks),
        "To do": sum(task["status"] == "todo" for task in tasks),
        "In progress": sum(task["status"] == "in_progress" for task in tasks),
        "Done": sum(task["status"] == "done" for task in tasks),
    }
    cards = "".join(
        f'<div class="summary-card"><span>{label}</span><strong>{count}</strong></div>'
        for label, count in counts.items()
    )
    st.markdown(f'<div class="summary-grid">{cards}</div>', unsafe_allow_html=True)


def filter_tasks(
    tasks: list[dict], search: str = "", status: str = "all"
) -> list[dict]:
    filtered = tasks
    if status != "all":
        filtered = [task for task in filtered if task["status"] == status]
    if search.strip():
        term = search.strip().casefold()
        filtered = [
            task
            for task in filtered
            if term
            in " ".join(
                (task["title"], task["description"], task["assignee"] or "")
            ).casefold()
        ]
    return filtered


def _render_analytics(tasks: list[dict]) -> None:
    metrics = analyze_tasks(tasks)
    metric_cols = st.columns(4)
    metric_cols[0].metric("Completion rate", f'{metrics["completion_rate"]}%')
    metric_cols[1].metric("Overdue", metrics["overdue_tasks"])
    metric_cols[2].metric("High-priority open", metrics["high_priority_open_tasks"])
    metric_cols[3].metric("Unassigned open", metrics["unassigned_open_tasks"])

    chart_cols = st.columns(2)
    with chart_cols[0]:
        st.subheader("Tasks by status")
        status_data = {
            "Status": [STATUS_LABELS[status] for status in STATUSES],
            "Tasks": [metrics["status_counts"][status] for status in STATUSES],
        }
        if metrics["total_tasks"]:
            st.bar_chart(status_data, x="Status", y="Tasks")
        else:
            st.caption("Add tasks to see status distribution.")
    with chart_cols[1]:
        st.subheader("Open workload by assignee")
        workload = metrics["workload_by_assignee"]
        if workload:
            workload_data = {
                "Assignee": list(workload),
                "Open tasks": list(workload.values()),
            }
            st.bar_chart(
                workload_data,
                x="Assignee",
                y="Open tasks",
                horizontal=True,
            )
        else:
            st.caption("No open tasks to compare.")

    st.divider()
    st.subheader("AI workload insights")
    st.info(
        "AI is optional. When you select Generate insights, task titles, assignees, "
        "statuses, priorities, and due dates are sent to OpenAI. Descriptions are "
        "excluded, and AI suggestions never change tasks."
    )
    if st.button(
        "Generate AI insights",
        type="primary",
        disabled=not tasks,
        key="generate_ai_insights",
    ):
        try:
            result = api_request("POST", "/analytics/insights")
        except TrackerApiError as exc:
            st.error(str(exc))
        else:
            if (
                not isinstance(result, dict)
                or not isinstance(result.get("insights"), str)
                or not isinstance(result.get("task_count"), int)
                or not isinstance(result.get("generated_at"), str)
            ):
                st.error("The tracker API returned an invalid AI insights response.")
            else:
                st.session_state["ai_insights_result"] = result

    result = st.session_state.get("ai_insights_result")
    if result:
        st.caption(
            f'Generated for {result["task_count"]} tasks at {result["generated_at"]}.'
        )
        st.markdown(result["insights"])


def main() -> None:
    st.set_page_config(page_title="Team Workflow Tracker", layout="wide")
    st.markdown(
        """
        <style>
        .stApp { background: #f4f6f9; color: #17212f; }
        .block-container { max-width: 1440px; padding: 2rem 2rem 4rem; }
        h1 { color: #17212f; font-size: 2.2rem !important; margin-bottom: 0.1rem !important; }
        h3 { color: #243248; }
        .summary-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.85rem;
            margin: 1.25rem 0 1.5rem;
        }
        .summary-card {
            display: flex;
            flex-direction: column;
            gap: 0.4rem;
            padding: 1rem 1.1rem;
            background: #fff;
            border: 1px solid #e1e7ef;
            border-radius: 0.85rem;
            box-shadow: 0 2px 8px rgba(23, 33, 47, 0.035);
        }
        .summary-card span {
            color: #64748b;
            font-size: 0.82rem;
            font-weight: 600;
        }
        .summary-card strong {
            color: #17212f;
            font-size: 1.8rem;
            line-height: 1;
        }
        div[data-testid="stPopover"] {
            width: fit-content;
            margin-left: auto;
        }
        div[data-testid="stPopover"] > button { width: auto; min-width: 9rem; }
        [data-testid="stExpander"] {
            background: #fff;
            border: 1px solid #e1e7ef;
            border-radius: 0.75rem;
            margin: 0.6rem 0;
        }
        [data-testid="stForm"] {
            padding: 0.7rem;
            border: 1px solid #e1e7ef;
            border-radius: 0.75rem;
            background: #fff;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            background: rgba(255, 255, 255, 0.72);
            border-color: #e1e7ef;
            border-radius: 0.9rem;
        }
        [data-testid="stMetric"] {
            background: #fff;
            padding: 0.85rem;
            border: 1px solid #e1e7ef;
            border-radius: 0.75rem;
        }
        @media (max-width: 760px) {
            .block-container { padding: 1.25rem 1rem 3rem; }
            .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            h1 { font-size: 1.7rem !important; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    title_col, action_col = st.columns([4, 1])
    with title_col:
        st.title("Team Workflow Tracker")
        st.caption("A clear view of ownership, priorities, and what needs to happen next.")
    with action_col:
        _create_task_form()

    try:
        tasks = api_request("GET", "/tasks")
    except TrackerApiError as exc:
        st.error(str(exc))
        st.info("Start the API with `uv run uvicorn main:app --reload --port 8000`.")
        return
    if not isinstance(tasks, list):
        st.error("The tracker API returned an invalid task list.")
        return

    _summary_cards(tasks)

    board_tab, analytics_tab = st.tabs(["Board", "Analytics"])
    with board_tab:
        search_col, status_col = st.columns([2, 1])
        with search_col:
            search = st.text_input(
                "Search tasks",
                placeholder="Search title, description, or assignee",
            )
        with status_col:
            status_filter = st.selectbox(
                "Status",
                ("all", *STATUSES),
                format_func=lambda value: (
                    "All statuses" if value == "all" else STATUS_LABELS[value]
                ),
            )

        visible_tasks = filter_tasks(tasks, search, status_filter)
        st.caption(f"Showing {len(visible_tasks)} of {len(tasks)} tasks")
        columns = st.columns(3)
        for column, status in zip(columns, STATUSES, strict=True):
            status_tasks = [
                task for task in visible_tasks if task["status"] == status
            ]
            with column:
                with st.container(border=True):
                    st.subheader(f"{STATUS_LABELS[status]} ({len(status_tasks)})")
                    if not status_tasks:
                        st.caption(
                            "No matching tasks."
                            if search.strip() or status_filter != "all"
                            else "Nothing here yet."
                        )
                    for task in status_tasks:
                        _render_task(task)

    with analytics_tab:
        _render_analytics(tasks)


if __name__ == "__main__":
    main()
