from collections import Counter
from datetime import date


STATUSES = ("todo", "in_progress", "done")


def analyze_tasks(tasks: list[dict], today: date | None = None) -> dict:
    current_date = today or date.today()
    status_counts = {
        status: sum(task["status"] == status for task in tasks) for status in STATUSES
    }
    open_tasks = [task for task in tasks if task["status"] != "done"]
    overdue_tasks = [
        task
        for task in open_tasks
        if task.get("due_date")
        and date.fromisoformat(task["due_date"]) < current_date
    ]
    high_priority_tasks = [
        task for task in open_tasks if task["priority"] == "high"
    ]
    workload = Counter(
        (task.get("assignee") or "").strip() or "Unassigned" for task in open_tasks
    )
    completed = status_counts["done"]

    return {
        "total_tasks": len(tasks),
        "open_tasks": len(open_tasks),
        "completed_tasks": completed,
        "completion_rate": round(completed / len(tasks) * 100, 1) if tasks else 0.0,
        "overdue_tasks": len(overdue_tasks),
        "high_priority_open_tasks": len(high_priority_tasks),
        "unassigned_open_tasks": sum(
            not (task.get("assignee") or "").strip() for task in open_tasks
        ),
        "status_counts": status_counts,
        "workload_by_assignee": dict(sorted(workload.items())),
    }
