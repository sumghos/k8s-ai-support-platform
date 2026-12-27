from datetime import datetime, timedelta, timezone
from typing import Optional


class IncidentTimelineBuilder:
    """Build a chronological incident timeline from pod events and container lifecycle data."""

    DEFAULT_CORRELATION_WINDOW_SECONDS = 300

    def __init__(self, correlation_window_seconds: int = DEFAULT_CORRELATION_WINDOW_SECONDS):
        self.correlation_window = timedelta(seconds=correlation_window_seconds)

    def build(self, diagnostic_data: dict) -> dict:
        diagnosis = diagnostic_data.get("diagnosis") or {}
        containers = diagnosis.get("containers") or []
        events = diagnostic_data.get("events") or []

        lifecycle_entries, latest_termination, latest_term_dt, prev_start_dt = (
            self._extract_lifecycle_entries(containers)
        )
        has_restarts = any(
            (c.get("restart_count") or 0) > 0 for c in containers
        )

        event_entries = [
            self._build_event_entry(
                event=event,
                latest_term_dt=latest_term_dt,
                prev_start_dt=prev_start_dt,
                has_restarts=has_restarts,
            )
            for event in events
        ]

        combined = lifecycle_entries + event_entries
        timeline = self._sort_chronologically(combined)

        before_latest = [
            entry
            for entry in event_entries
            if entry["relation_to_latest_termination"] == "before_latest_termination"
        ]
        after_latest = [
            entry
            for entry in event_entries
            if entry["relation_to_latest_termination"] == "after_latest_termination"
        ]
        historical_events = [
            entry
            for entry in event_entries
            if entry["relevance"] == "historical"
        ]
        relevant_events = [
            entry
            for entry in event_entries
            if entry["relevance"] in ("relevant_to_latest_restart", "current")
        ]
        unverified_events = [
            entry
            for entry in event_entries
            if entry["relevance"] == "unverified"
        ]

        return {
            "status": "BUILT",
            "pod": diagnostic_data.get("pod"),
            "latest_termination": latest_termination,
            "timeline_count": len(timeline),
            "timeline": timeline,
            "events_before_latest_termination": self._sort_chronologically(before_latest),
            "events_after_latest_termination": self._sort_chronologically(after_latest),
            "historical_events": self._sort_chronologically(historical_events),
            "relevant_events": self._sort_chronologically(relevant_events),
            "unverified_events": self._sort_chronologically(unverified_events),
        }

    def _extract_lifecycle_entries(self, containers: list) -> tuple:
        entries = []
        terminations = []

        for container in containers:
            name = container.get("name") or "unknown"
            restart_count = container.get("restart_count", 0)
            last_term = container.get("last_termination") or {}

            if last_term:
                prev_started_at = last_term.get("started_at")
                prev_finished_at = last_term.get("finished_at")
                reason = last_term.get("reason")
                exit_code = last_term.get("exit_code")

                if prev_started_at:
                    entries.append({
                        "source": "container_lifecycle",
                        "type": "CONTAINER_STARTED",
                        "container": name,
                        "timestamp": prev_started_at,
                        "summary": f"Container {name} previous instance started.",
                        "details": {"restart_count": restart_count},
                    })

                term_entry = {
                    "source": "container_lifecycle",
                    "type": "CONTAINER_TERMINATED",
                    "container": name,
                    "timestamp": prev_finished_at,
                    "summary": (
                        f"Container {name} terminated "
                        f"(reason={reason or 'Unknown'}, exit_code={exit_code})."
                    ),
                    "details": {
                        "reason": reason,
                        "exit_code": exit_code,
                        "started_at": prev_started_at,
                        "finished_at": prev_finished_at,
                        "restart_count": restart_count,
                    },
                }
                entries.append(term_entry)
                terminations.append({
                    "container": name,
                    "reason": reason,
                    "exit_code": exit_code,
                    "started_at": prev_started_at,
                    "finished_at": prev_finished_at,
                })

            state = (container.get("state") or "").lower()
            if state == "terminated":
                curr_started_at = container.get("started_at")
                curr_finished_at = container.get("finished_at")
                reason = container.get("reason")
                exit_code = container.get("exit_code")

                if curr_started_at:
                    entries.append({
                        "source": "container_lifecycle",
                        "type": "CONTAINER_STARTED",
                        "container": name,
                        "timestamp": curr_started_at,
                        "summary": f"Container {name} started.",
                        "details": {"restart_count": restart_count},
                    })

                entries.append({
                    "source": "container_lifecycle",
                    "type": "CONTAINER_TERMINATED",
                    "container": name,
                    "timestamp": curr_finished_at,
                    "summary": (
                        f"Container {name} terminated "
                        f"(reason={reason or 'Unknown'}, exit_code={exit_code})."
                    ),
                    "details": {
                        "reason": reason,
                        "exit_code": exit_code,
                        "started_at": curr_started_at,
                        "finished_at": curr_finished_at,
                        "restart_count": restart_count,
                    },
                })
                terminations.append({
                    "container": name,
                    "reason": reason,
                    "exit_code": exit_code,
                    "started_at": curr_started_at,
                    "finished_at": curr_finished_at,
                })

            elif state == "running" and container.get("started_at"):
                entries.append({
                    "source": "container_lifecycle",
                    "type": "CONTAINER_STARTED",
                    "container": name,
                    "timestamp": container.get("started_at"),
                    "summary": (
                        f"Container {name} running "
                        f"(restart_count={restart_count})."
                    ),
                    "details": {"restart_count": restart_count},
                })

            elif state == "waiting":
                entries.append({
                    "source": "container_lifecycle",
                    "type": "CONTAINER_WAITING",
                    "container": name,
                    "timestamp": None,
                    "summary": (
                        f"Container {name} waiting "
                        f"(reason={container.get('reason') or 'Unknown'})."
                    ),
                    "details": {
                        "reason": container.get("reason"),
                        "message": container.get("message"),
                        "restart_count": restart_count,
                    },
                })

        latest_termination, latest_term_dt, prev_start_dt = self._pick_latest_termination(
            terminations
        )
        return entries, latest_termination, latest_term_dt, prev_start_dt

    def _pick_latest_termination(self, terminations: list) -> tuple:
        if not terminations:
            return None, None, None

        dated = [
            (self._parse_timestamp(item.get("finished_at")), item)
            for item in terminations
        ]
        valid_dated = [(dt, item) for dt, item in dated if dt is not None]

        if not valid_dated:
            latest = terminations[-1]
            return latest, None, self._parse_timestamp(latest.get("started_at"))

        latest_dt, latest = max(valid_dated, key=lambda pair: pair[0])
        prev_start_dt = self._parse_timestamp(latest.get("started_at"))
        return latest, latest_dt, prev_start_dt

    def _build_event_entry(
        self,
        event: dict,
        latest_term_dt: Optional[datetime],
        prev_start_dt: Optional[datetime],
        has_restarts: bool,
    ) -> dict:
        timestamp = self._first_valid_timestamp(
            event.get("last_timestamp"),
            event.get("event_time"),
            event.get("first_timestamp"),
        )
        event_dt = self._parse_timestamp(timestamp)
        reason = (event.get("reason") or "").strip()
        message = (event.get("message") or "").strip()
        event_type = (event.get("type") or "").strip()

        relation, relevance = self._classify_event_timing(
            event_dt=event_dt,
            latest_term_dt=latest_term_dt,
            prev_start_dt=prev_start_dt,
            has_restarts=has_restarts,
        )

        return {
            "source": "kubernetes_event",
            "type": event_type or "Event",
            "reason": reason,
            "message": message,
            "object": event.get("object") or event.get("involved_object"),
            "timestamp": timestamp,
            "relation_to_latest_termination": relation,
            "relevance": relevance,
            "summary": f"{reason or 'Event'}: {message}" if message else (reason or "Event"),
        }

    def _classify_event_timing(
        self,
        event_dt: Optional[datetime],
        latest_term_dt: Optional[datetime],
        prev_start_dt: Optional[datetime],
        has_restarts: bool,
    ) -> tuple:
        if latest_term_dt is None:
            if event_dt is not None and not has_restarts:
                return "no_termination", "current"
            return "unknown", "unverified"

        if event_dt is None:
            return "unknown", "unverified"

        if event_dt > latest_term_dt:
            return "after_latest_termination", "relevant_to_latest_restart"

        relation = (
            "at_latest_termination"
            if event_dt == latest_term_dt
            else "before_latest_termination"
        )

        if prev_start_dt is not None:
            relevance = (
                "historical"
                if event_dt < prev_start_dt
                else "relevant_to_latest_restart"
            )
            return relation, relevance

        if (latest_term_dt - event_dt) > self.correlation_window:
            return relation, "historical"

        return relation, "relevant_to_latest_restart"

    def _sort_chronologically(self, entries: list) -> list:
        indexed = list(enumerate(entries))

        def sort_key(pair):
            idx, entry = pair
            dt = self._parse_timestamp(entry.get("timestamp"))
            if dt is None:
                return (1, datetime.max.replace(tzinfo=timezone.utc), 99, idx)
            # Within the same timestamp, order lifecycle start before events before termination
            source_order = {
                "CONTAINER_STARTED": 0,
                "kubernetes_event": 1,
                "CONTAINER_TERMINATED": 2,
                "CONTAINER_WAITING": 3,
            }
            priority = source_order.get(
                entry.get("type"),
                source_order.get(entry.get("source"), 1),
            )
            return (0, dt, priority, idx)

        return [entry for _, entry in sorted(indexed, key=sort_key)]

    @staticmethod
    def _first_valid_timestamp(*values) -> Optional[str]:
        for value in values:
            if isinstance(value, datetime):
                return value.isoformat()
            if isinstance(value, str) and value.strip() and value.strip() != "None":
                return value.strip()
        return None

    @staticmethod
    def _parse_timestamp(value) -> Optional[datetime]:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, str):
            text = value.strip()
            if not text or text == "None":
                return None
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            try:
                dt = datetime.fromisoformat(text)
            except ValueError:
                return None
        else:
            return None

        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
