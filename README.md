# Forge

**Should a factory pay to expedite a late shipment, or change the order in which it builds bikes?**

Forge turns a supplier email into a production decision. It verifies the claim against a mock ERP, forecasts which orders will miss their deadlines, ranks recovery strategies under uncertain delivery dates and measures the approved action on a factory copy.

https://github.com/user-attachments/assets/5c3e2c79-7c88-4674-87a1-2e759c311b08

[Download the full-resolution demo](https://github.com/Saikushal185/Forge/raw/refs/heads/main/docs/media/forge.mp4?download=1) · [Transcript](docs/demo.md) · [Case study](docs/case-study.md) · [Architecture](docs/architecture.md) · [Run locally](#run-locally)

[![Forge checks](https://github.com/Saikushal185/Forge/actions/workflows/check.yml/badge.svg)](https://github.com/Saikushal185/Forge/actions/workflows/check.yml)

### The decision changed with the information available

On day three of the reference run, one pedal unit remains. The next order needs three. A supplier expects to deliver 200 units five days late.

| Action | Expected cost across four arrival dates | Cost in the five-day replay | Late order-days after the decision |
| --- | ---: | ---: | ---: |
| Wait | $1,086 | $820 | 164 |
| Resequence | **$1,076** | $810 | 152 |
| Expedite | $1,094 | $790 | 88 |
| Expedite and resequence | $1,084 | **$780** | 76 |

Resequencing was the least expensive choice in expectation. In the five-day replay, it moved **11 orders earlier**, delayed none and saved $10. Paying for expedited shipping too would have saved $40 against waiting in that particular replay.

This is a simulated factory. The product catalog comes from [Microsoft AdventureWorks](https://github.com/microsoft/sql-server-samples/tree/master/samples/databases/adventure-works). Orders, messages, fees and arrival weights are synthetic. [Planning inputs and results](reports/recovery_example.json) · [Execution results](reports/execution_validation.json)

### How it works

1. **Investigate.** A local TF-IDF and linear SVM classifier labels dated sentences. Rules check quantities, sender convention, purchase order and component. Ambiguity routes to review.
2. **Trace.** Seven ERP resources become a versioned dependency graph in PostgreSQL. Follow a pedal from its supplier through five assemblies to open orders.
3. **Forecast.** Compare two capacity-constrained schedules. Save the forecast before the evaluator reads simulated outcomes.
4. **Decide.** Evaluate eight feasible action combinations under four possible arrival dates. Switch between expected cost, worst cost and maximum regret.
5. **Verify.** Approve or reject a frozen proposal. Execution and its audit event commit in one transaction. Compare each completion date with waiting.

### Repository guide

| Folder | Contents |
| --- | --- |
| [backend](backend/) | Factory simulator, ERP, planning engines and APIs |
| [dashboard](dashboard/) | React operations dashboard |
| [scripts](scripts/) | Launchers, demo setup and forecast validation |
| [tests](tests/) | Simulator, API and browser tests |
| [reports](reports/) | Reproducible simulation results |
| [docs](docs/) | Architecture, case study and operating instructions |

### Run locally

Use Python 3.14, Node.js 24 and PostgreSQL 18 for the tested setup. On Windows, run the following from the checkout. The helper creates an isolated loopback cluster on port 55432 using the installed PostgreSQL binaries.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.adventureworks
npm.cmd ci --prefix dashboard
npm.cmd run build --prefix dashboard
.\scripts\Start-Forge.ps1
.\.venv\Scripts\python.exe -m scripts.demo
```

Open the link printed by the last command. Each invocation creates a separate day-three run, investigates a sample email and ranks the strategies. **It leaves approval to the reviewer.**

On other systems, set `FORGE_DATABASE_URL` to a dedicated development database with schema creation privileges. Run the same installation steps with the activated virtual environment, then start `python -m backend.deploy` and run `python -m scripts.demo` in another terminal. [Setup, local reviewer key and troubleshooting](docs/operations.md)

### Test the boundary

With PostgreSQL running, execute the following inside the Python environment. Approval tests need permission to create disposable databases. The browser test uses Chrome and the built dashboard.

```sh
python -m unittest -v tests.test_simulate tests.integration_erp tests.integration_graph tests.integration_agent tests.integration_impact tests.integration_recovery tests.integration_approval
python -m tests.test_approval_ui
```

The [forecast test](reports/impact_validation.json) matched 188 of 188 open completion dates across four scenarios with correct supplier estimates. In a fifth run the supplier was two days more optimistic than the simulated outcome. Only **12 of 50** dates matched. The experiment tests scheduling consistency and sensitivity to a wrong input. It cannot establish forecast accuracy at a real factory.

### Project guide

| Start here | What to inspect |
| --- | --- |
| [Architecture and data contracts](docs/architecture.md) | Service boundaries, snapshot consistency, forecast isolation and transaction semantics |
| [Case study](docs/case-study.md) | Costs, counterfactuals and limitations |
| [Technical interview notes](docs/interview.md) | Design choices, alternatives and questions to expect |
| [Demo chapters and transcript](docs/demo.md) | Three-minute walkthrough and [SRT captions](docs/media/forge.srt) |
| [Operations guide](docs/operations.md) | Setup, APIs, replay commands and local deployment |

**Scope.** Forge runs on loopback for a single local operator. It has no live ERP, mailbox, external purchasing or multi-user identity service. The approval key gates simulated decisions. Do not expose this installation to the internet.
