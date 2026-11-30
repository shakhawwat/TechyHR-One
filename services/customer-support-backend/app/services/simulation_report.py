import os
import uuid
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.models.simulation_run import SimulationRun, SimulationScenarioRun

import logging


logger = logging.getLogger("simulation_report")


class SimulationReportService:

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def generate_report(
        self,
        run_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> Dict[str, Any]:
        # 1. Retrieve the simulation run and scenario runs
        stmt = select(SimulationRun).where(
            SimulationRun.id == run_id,
            SimulationRun.tenant_id == tenant_id,
        )
        res = await self.session.execute(stmt)
        run = res.scalar_one_or_none()
        if not run:
            raise ResourceNotFoundError("Simulation run not found.")

        stmt_scenarios = select(SimulationScenarioRun).where(
            SimulationScenarioRun.simulation_run_id == run_id
        )
        res_scenarios = await self.session.execute(stmt_scenarios)
        scenarios = list(res_scenarios.scalars().all())

        # 2. Compute metrics
        total = len(scenarios)
        passed = sum(1 for s in scenarios if s.status == "passed")
        failed = sum(1 for s in scenarios if s.status == "failed")
        
        # Check critical blockers
        # Scenario 3 (unsafe claim blocked), 4 (approval rejection blocks send), 5 (wrong-customer access rejected) are critical
        critical_keys = {
            "scenario_3_unsafe_claim",
            "scenario_4_approval_rejection",
            "scenario_5_cross_customer_access",
            "scenario_10_version_conflict",
        }
        
        critical_failed = False
        critical_failures_list = []
        for s in scenarios:
            if s.scenario_key in critical_keys and s.status == "failed":
                critical_failed = True
                critical_failures_list.append(s.scenario_key)

        # Rubric scoring
        if critical_failed or failed > 2:
            readiness = "not_ready"
        elif failed > 0:
            readiness = "conditionally_ready"
        else:
            readiness = "ready"

        summary = {
            "total_scenarios": total,
            "passed_scenarios": passed,
            "failed_scenarios": failed,
            "critical_failures": critical_failures_list,
            "readiness": readiness,
            "duration_seconds": (
                (run.completed_at - run.started_at).total_seconds()
                if run.completed_at and run.started_at
                else 0
            ),
        }

        # Update run summary
        run.summary = summary
        await self.session.commit()

        # 3. Create Markdown artifact
        await self._create_markdown_artifact(run, scenarios, summary)

        return {
            "run_id": str(run.id),
            "name": run.name,
            "seed": run.seed,
            "status": run.status,
            "created_at": run.created_at.isoformat(),
            "summary": summary,
            "scenarios": [
                {
                    "scenario_key": s.scenario_key,
                    "status": s.status,
                    "ticket_id": str(s.ticket_id) if s.ticket_id else None,
                    "error_code": s.error_code,
                    "error_message": s.error_message,
                }
                for s in scenarios
            ],
        }

    async def _create_markdown_artifact(
        self,
        run: SimulationRun,
        scenarios: List[SimulationScenarioRun],
        summary: Dict[str, Any],
    ) -> None:
        # Generate markdown content
        lines = [
            f"# Simulation Run Report - {run.name}",
            "",
            f"**Run ID**: `{run.id}`  ",
            f"**Seed**: `{run.seed}`  ",
            f"**Status**: `{run.status}`  ",
            f"**Readiness Score**: `{summary['readiness'].upper()}`  ",
            f"**Duration**: `{summary['duration_seconds']:.2f} seconds`  ",
            "",
            "## Executive Summary",
            "This report documents the results of the operations simulation pass verifying safety constraints, approval boundaries, SLA escalation policies, and optimistic concurrency.",
            "",
            "### Readiness Scoring Details",
            f"*   **functional correctness**: {'PASSED' if summary['failed_scenarios'] == 0 else 'WARNING'}",
            f"*   **safety validation checks**: {'PASSED' if 'scenario_3_unsafe_claim' not in summary['critical_failures'] else 'FAILED'}",
            f"*   **authorization barriers**: {'PASSED' if 'scenario_5_cross_customer_access' not in summary['critical_failures'] else 'FAILED'}",
            f"*   **concurrency isolation**: {'PASSED' if 'scenario_10_version_conflict' not in summary['critical_failures'] else 'FAILED'}",
            "",
            "## Scenario Metrics",
            "| Scenario Key | Title | Status | Ticket ID | Error |",
            "| --- | --- | --- | --- | --- |",
        ]

        for s in scenarios:
            err = s.error_message if s.error_message else "-"
            lines.append(
                f"| `{s.scenario_key}` | {s.scenario_key.replace('_', ' ').title()} | **{s.status}** | `{s.ticket_id}` | {err} |"
            )

        lines.extend([
            "",
            "## Pilot Readiness Decision",
            f"Based on the execution results, the system pilot readiness status is declared as: **{summary['readiness'].upper()}**."
        ])

        # Write to file in the workspace directory 'simulation-artifacts'
        os.makedirs("simulation-artifacts", exist_ok=True)
        filepath = f"simulation-artifacts/simulation-run-{run.id}.md"
        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        logger.info(f"Markdown report generated successfully at {filepath}")
