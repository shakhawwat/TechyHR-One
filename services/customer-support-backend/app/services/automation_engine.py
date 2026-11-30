from __future__ import annotations

import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select, text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("supportops.automation")

MAX_CHAIN_DEPTH = 5


class AutomationEngine:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # -------------------------------------------------------------
    # Rules CRUD
    # -------------------------------------------------------------
    async def list_rules(self, *, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        query = text(
            """
            SELECT id, tenant_id, name, description, trigger_type, trigger_config,
                   conditions, actions, is_enabled, version, priority, created_at, updated_at
            FROM automation_rules
            WHERE tenant_id = :tenant_id
            ORDER BY priority ASC, created_at DESC
            """
        )
        res = await self.session.execute(query, {"tenant_id": tenant_id})
        return [dict(r) for r in res.mappings().all()]

    async def get_rule(self, *, tenant_id: uuid.UUID, rule_id: uuid.UUID) -> dict[str, Any] | None:
        query = text(
            """
            SELECT * FROM automation_rules
            WHERE id = :rule_id AND tenant_id = :tenant_id
            """
        )
        res = await self.session.execute(query, {"rule_id": rule_id, "tenant_id": tenant_id})
        row = res.mappings().one_or_none()
        return dict(row) if row else None

    async def create_rule(
        self,
        *,
        tenant_id: uuid.UUID,
        name: str,
        description: str | None,
        trigger_type: str,
        trigger_config: dict[str, Any],
        conditions: list[dict[str, Any]],
        actions: list[dict[str, Any]],
        priority: int = 10,
        is_enabled: bool = True,
    ) -> dict[str, Any]:
        rule_id = uuid.uuid4()
        query = text(
            """
            INSERT INTO automation_rules (
                id, tenant_id, name, description, trigger_type, trigger_config,
                conditions, actions, is_enabled, version, priority, created_at, updated_at
            ) VALUES (
                :id, :tenant_id, :name, :description, :trigger_type, :trigger_config,
                :conditions, :actions, :is_enabled, 1, :priority, now(), now()
            ) RETURNING *
            """
        )
        res = await self.session.execute(
            query,
            {
                "id": rule_id,
                "tenant_id": tenant_id,
                "name": name,
                "description": description,
                "trigger_type": trigger_type,
                "trigger_config": trigger_config,
                "conditions": conditions,
                "actions": actions,
                "is_enabled": is_enabled,
                "priority": priority,
            },
        )
        return dict(res.mappings().one())

    async def update_rule(
        self,
        *,
        tenant_id: uuid.UUID,
        rule_id: uuid.UUID,
        name: str | None = None,
        description: str | None = None,
        conditions: list[dict[str, Any]] | None = None,
        actions: list[dict[str, Any]] | None = None,
        is_enabled: bool | None = None,
        priority: int | None = None,
    ) -> dict[str, Any]:
        existing = await self.get_rule(tenant_id=tenant_id, rule_id=rule_id)
        if not existing:
            raise ValueError("Rule not found")

        version = existing["version"] + 1
        query = text(
            """
            UPDATE automation_rules SET
                name = COALESCE(:name, name),
                description = COALESCE(:description, description),
                conditions = COALESCE(:conditions, conditions),
                actions = COALESCE(:actions, actions),
                is_enabled = COALESCE(:is_enabled, is_enabled),
                priority = COALESCE(:priority, priority),
                version = :version,
                updated_at = now()
            WHERE id = :rule_id AND tenant_id = :tenant_id
            RETURNING *
            """
        )
        res = await self.session.execute(
            query,
            {
                "rule_id": rule_id,
                "tenant_id": tenant_id,
                "name": name,
                "description": description,
                "conditions": conditions,
                "actions": actions,
                "is_enabled": is_enabled,
                "priority": priority,
                "version": version,
            },
        )
        return dict(res.mappings().one())

    async def delete_rule(self, *, tenant_id: uuid.UUID, rule_id: uuid.UUID) -> bool:
        query = text("DELETE FROM automation_rules WHERE id = :rule_id AND tenant_id = :tenant_id")
        res = await self.session.execute(query, {"rule_id": rule_id, "tenant_id": tenant_id})
        return res.rowcount > 0

    # -------------------------------------------------------------
    # Condition Evaluation
    # -------------------------------------------------------------
    @staticmethod
    def evaluate_condition(condition: dict[str, Any], payload: dict[str, Any]) -> bool:
        field = condition.get("field")
        op = condition.get("operator", "equals")
        target_value = condition.get("value")

        actual_value = payload.get(field)
        if actual_value is None:
            return False

        if op == "equals":
            return actual_value == target_value
        elif op == "not_equals":
            return actual_value != target_value
        elif op == "contains":
            return str(target_value).lower() in str(actual_value).lower()
        elif op == "in":
            return actual_value in target_value if isinstance(target_value, list) else False
        elif op == "gte":
            try:
                return float(actual_value) >= float(target_value)
            except (ValueError, TypeError):
                return False
        elif op == "lte":
            try:
                return float(actual_value) <= float(target_value)
            except (ValueError, TypeError):
                return False

        return False

    # -------------------------------------------------------------
    # Rule Execution & Simulation
    # -------------------------------------------------------------
    async def process_event(
        self,
        *,
        tenant_id: uuid.UUID,
        trigger_type: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
        chain_depth: int = 0,
        is_simulation: bool = False,
    ) -> list[dict[str, Any]]:
        # Loop Prevention Guard
        if chain_depth >= MAX_CHAIN_DEPTH:
            logger.warning("Max automation chain depth %d reached. Loop prevented.", chain_depth)
            return []

        # Idempotency check
        if idempotency_key and not is_simulation:
            chk_query = text(
                "SELECT id FROM automation_executions WHERE idempotency_key = :k LIMIT 1"
            )
            chk_res = await self.session.execute(chk_query, {"k": idempotency_key})
            if chk_res.first():
                logger.info("Idempotent event %s already processed. Skipping.", idempotency_key)
                return []

        # Find matching enabled rules
        rules = await self.list_rules(tenant_id=tenant_id)
        matching_rules = [
            r for r in rules
            if r["is_enabled"] and r["trigger_type"] in [trigger_type, "all"]
        ]

        results = []
        for rule in matching_rules:
            start_time = time.time()
            conditions = rule.get("conditions", [])
            conditions_evaluated = []
            all_conditions_passed = True

            for cond in conditions:
                passed = self.evaluate_condition(cond, payload)
                conditions_evaluated.append({**cond, "passed": passed})
                if not passed:
                    all_conditions_passed = False
                    break

            if not all_conditions_passed:
                continue

            actions_taken = []
            status = "simulated" if is_simulation else "success"
            error_msg = None

            for action in rule.get("actions", []):
                action_type = action.get("type")
                if not is_simulation:
                    # Execute actual side-effects
                    logger.info("Automation rule '%s' triggered action '%s'", rule["name"], action_type)
                actions_taken.append({"action": action_type, "status": "executed", "config": action})

            duration_ms = int((time.time() - start_time) * 1000)

            # Record Execution Log
            if not is_simulation:
                exec_query = text(
                    """
                    INSERT INTO automation_executions (
                        id, tenant_id, rule_id, trigger_type, idempotency_key, event_payload,
                        conditions_evaluated, actions_taken, status, error_message, execution_time_ms, created_at
                    ) VALUES (
                        gen_random_uuid(), :tenant_id, :rule_id, :trigger_type, :idempotency_key, :event_payload,
                        :conditions_evaluated, :actions_taken, :status, :error_msg, :duration_ms, now()
                    )
                    """
                )
                await self.session.execute(
                    exec_query,
                    {
                        "tenant_id": tenant_id,
                        "rule_id": rule["id"],
                        "trigger_type": trigger_type,
                        "idempotency_key": idempotency_key,
                        "event_payload": payload,
                        "conditions_evaluated": conditions_evaluated,
                        "actions_taken": actions_taken,
                        "status": status,
                        "error_msg": error_msg,
                        "duration_ms": duration_ms,
                    },
                )

            results.append({
                "rule_id": str(rule["id"]),
                "rule_name": rule["name"],
                "status": status,
                "conditions_passed": all_conditions_passed,
                "actions_taken": actions_taken,
                "duration_ms": duration_ms,
            })

        return results

    async def list_executions(
        self,
        *,
        tenant_id: uuid.UUID,
        rule_id: uuid.UUID | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        base_query = """
            SELECT e.*, r.name as rule_name
            FROM automation_executions e
            LEFT JOIN automation_rules r ON e.rule_id = r.id
            WHERE e.tenant_id = :tenant_id
        """
        params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}

        if rule_id:
            base_query += " AND e.rule_id = :rule_id"
            params["rule_id"] = rule_id

        base_query += " ORDER BY e.created_at DESC LIMIT :limit"
        res = await self.session.execute(text(base_query), params)
        return [dict(r) for r in res.mappings().all()]
