# Seeding

Purpose: document seed and simulation data entry points.

Audience: backend, QA, and DevOps engineers.

Related documents: [local development](local-development.md), [testing](testing.md).

Seed command:

```bash
cd /home/mithon-hossain/projects/supportops-ai/backend
source .venv/bin/activate
python -m app.simulation.seed
```

Simulation code lives in `backend/app/simulation`. Some simulation paths check `SIMULATION_MODE=true`.

Do not reset seeded data or database volumes during handover unless explicitly approved.
