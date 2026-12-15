def summarize_deliveries(deliveries: list[dict]) -> dict:
    statuses = ("queued", "processing", "succeeded", "failed", "dead_letter")
    succeeded = sum(item["status"] == "succeeded" for item in deliveries)
    return {
        "total_deliveries": len(deliveries),
        "succeeded": succeeded,
        "failed": sum(item["status"] in {"failed", "dead_letter"} for item in deliveries),
        "success_rate": round(succeeded / len(deliveries) * 100, 1) if deliveries else 0.0,
        "status_counts": {
            status: sum(item["status"] == status for item in deliveries)
            for status in statuses
        },
    }
