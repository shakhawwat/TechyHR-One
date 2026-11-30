from datetime import datetime, timedelta, timezone


def main() -> None:
    sla_minutes = 60
    fraction = 0.75
    now = datetime.now(timezone.utc)
    due_at = now + timedelta(minutes=45)

    start_at = due_at - timedelta(minutes=sla_minutes)
    warning_at = start_at + timedelta(minutes=sla_minutes * fraction)

    print(f"now: {now}")
    print(f"due_at: {due_at}")
    print(f"start_at: {start_at}")
    print(f"warning_at: {warning_at}")
    print(f"now >= warning_at: {now >= warning_at}")


if __name__ == "__main__":
    main()
