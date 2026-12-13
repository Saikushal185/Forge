# Forge operations guide

Investigate a supplier delay, trace its effects on customer orders and compare recovery plans against the same factory with an on-time delivery.

## Phase 8 | Private deployment and approvals

Open [Forge on this PC](http://127.0.0.1:8090/) or [the approval queue](http://127.0.0.1:8090/#approvals). The private runtime serves the compiled dashboard and all six APIs from one loopback listener. The development servers below are optional. After a reboot, run the following from the Forge directory.

```powershell
.\scripts\Start-Forge.ps1
```

Use `.\scripts\Stop-Forge.ps1` to stop this deployment. PostgreSQL remains running. The launcher does not install a login task or Windows service. Logs are under %LOCALAPPDATA%\Forge. For a new installation complete Phase 2 setup, install Node 24, run `npm.cmd ci --prefix dashboard` and `npm.cmd run build --prefix dashboard` before starting. Rebuild after frontend changes and restart after Python changes. The runtime uses ports 8090 and 55432. Do not expose the loopback services to other machines.

### Review and execute

1. Open Recovery, select a strategy, enter a rationale and submit. Forge freezes the chosen policy, fees, snapshot day and evidence references. Requests are scoped to the current run.
2. Review the request in Approvals. Approving or rejecting requires a note and the key in `%LOCALAPPDATA%\Forge\reviewer.key`. Keep this file private. The UI clears the field on submission. The audit actor is the Windows account running Forge. This shared-key workflow does not distinguish individual users on that account. Other local operations including execution of an approved request do not require a key.
3. A separate execution step requires a note. The source run must still be on the same day. If it advanced, investigate again before planning. A rejected request cannot execute. New submissions can follow rejection.
4. Execution copies ERP state into a new run and completes all remaining orders and receipts. It replays waiting from the same state using the underlying simulated supplier date. It applies approved changes to daily processing without importing the optimizer's predicted completion dates. The original factory remains unchanged.
5. Inspect the resulting comparison, individual order dates and factory copy. Return to the source run for its decision history. The cost comparison covers future late order-days and intervention fees. A backup PO remains payable even if it arrives after production finishes.

Decisions and audit events are append-only under application operation. PostgreSQL triggers reject edits and deletion. The database administrator still controls the database. A row lock serializes repeated execution requests. Branch creation, ERP postings and the execution event commit together. A failed transaction leaves the request approved and retryable. This is a local simulator with no real purchase, payment or messaging integrations.

### Reproducing the outcome tests

Run `.\.venv\Scripts\python.exe -m tests.integration_approval` and `.\.venv\Scripts\python.exe -m tests.test_approval_ui`. Each creates and drops a disposable PostgreSQL database and generates its own test key. The Chrome test also starts an isolated runtime. Tests require local database creation privileges. Neither script approves a live request.

The [measured results](../reports/execution_validation.json) and [Chrome test screenshot](media/audit.png) come from automated runs with seed 42, a five-day delay, a day-three decision and a $5 penalty. Waiting costs $820, resequencing $810, and expediting with resequencing $780. These are realized simulation costs for that single arrival date. Phase 6 ranks by weighted costs across several dates. The test also covers a supplier reporting five days but delivering seventeen days late.

## Phase 7 | Interactive operations dashboard

On the configured Windows workstation, run this from the Forge directory.

```powershell
.\.venv\Scripts\python.exe -m scripts.start_dashboard
```

Open [Forge development mode](http://127.0.0.1:5173/). The launcher checks the isolated PostgreSQL instance, six local APIs on ports 8042–8047 and Vite on port 5173. Ctrl+C stops only the application processes it started. PostgreSQL stays running. Use the Phase 2 instructions below to stop the local cluster. Use local, synthetic data only.

For a new installation, first follow the Phase 2 Python and PostgreSQL setup. Install Node.js 24, then run `npm.cmd ci --prefix dashboard`. The dashboard uses React, Vite, Lucide and bundled Inter fonts. Its same-origin proxies forward requests to the local APIs. Static hosting of the dist folder alone cannot serve API requests.

| View | Try it |
| --- | --- |
| [Overview](http://127.0.0.1:5173/#overview) | Choose a run, compare production with the baseline and hover over a day for quantities. Filled dots are recorded output, hollow dots are forecast. Overdue orders are a subset of open orders. |
| [Incidents](http://127.0.0.1:5173/#incidents) | Select a report or submit a mock email. Inspect evidence quotes, ERP facts and reasons for review. A verified delay triggers a saved impact prediction. |
| [Ontology](http://127.0.0.1:5173/#ontology) | Search for a PO, part or order. Follow relationships, filter by type and inspect supplier lead times. The graph uses the current run snapshot. |
| [Impact](http://127.0.0.1:5173/#impact) | Inspect the selected forecast, filter newly late orders, export the filtered CSV or follow an order back to the graph. |
| [Recovery](http://127.0.0.1:5173/#recovery) | Edit fees, penalties, budget, objective and arrival weights. Evaluate, select a strategy, then expand an arrival scenario's order schedule. Costs are illustrative and plans never execute. |
| [Simulation lab](http://127.0.0.1:5173/#lab) | Create a separate experiment, then advance the selected run and review its production log. Advances commit to the mock ERP. |

For the reference scenario, create a run with seed 42 and a five-day delay. Advance three days. The factory should show 39 bikes produced, 38 open orders and three overdue. The first forecast stays pinned to day zero. To reassess on day three, open Incidents, choose Investigate email and submit the prefilled simulated supplier message. Review messages without an incident have no attached forecast. Select a verified report to restore the impact and recovery views.

The run UUID is stored in the URL and browser storage. Refresh synchronizes the latest ERP state. The UI does not poll. Recovery assumptions persist per forecast in the current browser tab. For an existing run the email editor creates an example from the selected delay or defaults to five days, so check the dates before submitting.

From dashboard, `npm.cmd run build` creates the production bundle and `npm.cmd test` runs the Chrome end-to-end test against the running app. The test creates a separate persistent seed-17 run, exercises all six views, submits an ambiguous message, changes a budget and checks mobile widths. The backend test commands below cover the individual services.

## Phase 6 | Recovery planning

The [recovery API](http://127.0.0.1:8046/docs) compares decisions from a saved impact prediction and its original graph version. Start Phase 3 and Phase 5 to read an existing prediction. For a new prediction follow the Phase 2–5 demo below. In another PowerShell window run

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.recovery_api:app --host 127.0.0.1 --port 8046
```

From the Phase 5 shell with $prediction set, run

```powershell
$planner = 'http://127.0.0.1:8046'
$url = "$planner/predictions/$($prediction.id)/optimize"
$plan = Invoke-RestMethod $url -Method Post -Body '{}' -ContentType application/json
$plan.strategies | Format-Table strategy,fee_cents,expected_cost_cents,worst_cost_cents,expected_saved_order_days
$details = "$planner/evaluations/$($plan.id)/scenarios"
(Invoke-RestMethod $details).scenarios | Format-Table
(Invoke-RestMethod "${details}?schedule=true").scenarios[1].schedule | Format-Table
$query = @{strategy='expedite+resequence'; schedule='true'}
Invoke-RestMethod $details -Body $query -Method Get
$body = '{"objective":"worst_cost","penalty_cents":500,"budget_cents":40000,"cases":[{"offset_days":0,"weight":3},{"offset_days":5,"weight":1}]}'
Invoke-RestMethod $url -Method Post -ContentType application/json -Body $body
```

All money fields use USD cents. Dates in the output are simulated calendar dates. Use GET /evaluations/{id} for the saved ranking. Request a schedule for individual order completion dates and changes relative to waiting. Encode a literal plus sign as %2B when entering a combination in a URL. The service never advances production, places orders or sends messages. Results describe the pinned prediction, even if the ERP has since moved on.

### Decision model

The engine checks that waiting at the reported ETA reproduces Phase 5 open order dates and remaining blocked days. It then enumerates the following options and their combinations. The intervention decision is the same in every scenario. Daily dispatch only uses supply already received.

| Option | Assumptions |
| --- | --- |
| Wait | Keep original PO and due-date queue. Whole orders only. |
| Resequence | For an illustrative $50, when the next order cannot fit, use the earliest due order that fits remaining capacity and available parts. This is a dispatch heuristic. |
| Expedite | For an illustrative $350, reduce the original lead time remaining by up to two days. The earliest expedited arrival is tomorrow, without delaying an earlier receipt. Success is assumed. |
| Backup | Buy the whole uncovered quantity, raised to the vendor minimum. Exclude orders above the maximum. Assume availability at the catalog price and average lead time. The original PO remains open. Count full purchase cost without resale or leftover credit. |

The engine optimizes across this finite menu. It does not search all possible order sequences, partial buys or split shipments. The immediate budget covers fees and backup purchase cost. No penalty is imposed for already accrued days. The charge is the intervention cost plus the penalty times future late order-days for all open orders. This differs from Phase 5's incremental days versus an on-time baseline. The penalty comes from the request, then the prediction, then an illustrative $5 per late order-day. The response records the source.

The default arrival offsets are −2, 0, +3 and +12 days from the reported ETA, weighted 20%, 50%, 20% and 10%. These are illustrative stress scenarios, not learned probabilities. Default dates before the decision day are dropped. Explicit dates before that day are rejected. Positive weights are normalized. The objectives minimize weighted cost (expected_cost), highest scenario cost (worst_cost), or largest gap to the best feasible action for each scenario (max_regret).

### Demo results

The [saved comparison](../reports/recovery_example.json) uses the day-three snapshot, 38 open orders and 134 uncovered pedal units. The alternate supplier can deliver an estimated January 22 at $4,018.66 for 134 units. It beats the original receipt by one day only in the January 23 case. Resequencing moves 11 orders earlier and none later in each scenario, although all 38 still miss their deadlines.

| Strategy | Expected future late order-days | Expected cost | Worst cost |
| --- | ---: | ---: | ---: |
| Wait | 217.2 | $1,086 | $3,100 |
| Resequence | 205.2 | $1,076 | $3,090 |
| Expedite | 148.8 | $1,094 | $3,070 |
| Expedite and resequence | 136.8 | $1,084 | $3,060 |
| Backup only | 213.4 | $5,085.66 | $6,928.66 |

The expected-cost winner saves $10 over waiting. The $8 gap to expedited resequencing is sensitive to the assumed penalty and rush fee. At $2.50 per order-day waiting wins. At $10 expedited resequencing wins. Confirm actual commercial terms before acting.

Run `.\.venv\Scripts\python.exe -m unittest -v tests.integration_recovery` with PostgreSQL running. The tests exercise the full chain on disposable records, compare waiting against 16 simulator runs and check inventory and capacity for every demo schedule. Intervention benefits are modeled estimates. The base simulator executes the wait policy. Phase 8 tests the other strategies on isolated factory copies.

Set FORGE_IMPACT_API and FORGE_ONTOLOGY_URL to change upstream services. FORGE_RECOVERY_URL optionally selects a separate PostgreSQL database. Default storage is forge_recovery.evaluations. These local services have no authentication.

## Phase 5 | Downstream impact

Run the ERP, ontology and investigation services as described below. Start the [impact API](http://127.0.0.1:8045/docs) in a separate PowerShell window.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.impact_api:app --host 127.0.0.1 --port 8045
```

After running the Phase 4 demo, use the same shell containing $run and $agent. The POST saves an immutable projection and returns all order and daily results. Repeating a request for the same investigation and penalty returns the same prediction.

```powershell
$incident = (Invoke-RestMethod "$agent/incidents")[0]
$impact = "http://127.0.0.1:8045/runs/$($run.id)"
$url = "$impact/incidents/$($incident.incident_id)/predict"
$prediction = Invoke-RestMethod $url -Method Post
$prediction.summary
$prediction.orders | Where-Object newly_late | Format-Table
$prediction.daily | Format-Table
Invoke-RestMethod "$impact/predictions"
Invoke-RestMethod "http://127.0.0.1:8045/predictions/$($prediction.id)"
.\.venv\Scripts\python.exe -m scripts.validate_impact $prediction.id --seed 42 --actual-delay 5
```

### How the forecast works

The engine reads the latest supporting incident report and the exact graph version recorded with it. This is an as-of forecast. Advancing the ERP does not silently change the evidence. For a new assessment, investigate the latest email again while the PO is open. FORGE_AGENT_API and FORGE_ONTOLOGY_URL configure the upstream HTTP services. FORGE_IMPACT_URL optionally selects an independent PostgreSQL database. The default stores projections in forge_impact.predictions.

The engine constructs two schedules from opening balances, product requirements and the order queue. The baseline receives the PO on its promised date. The second schedule uses the supplier's reported arrival. In due-date and ID order, cumulative component requirements determine the first feasible production day. The model assumes a single full receipt before assembly, 20 bikes per calendar day, whole orders, no skipping and completion as delivery. It checks the reconstructed history against observed daily output, blockages and completions. Unsupported inputs such as an expired ETA without a receipt return HTTP 409.

- A slipped order finishes later. A newly late order met its deadline in the baseline and misses it under the delay.
- Already overdue counts open orders past due at the start of the forecast. These can also be newly late compared with the baseline.
- Added late order-days subtract baseline lateness order by order. A blocked day can include partial production. Zero-output blocked days are counted separately.
- Financial exposure defaults to null because the ERP has no penalty contracts. For an illustrative USD 2.50 per extra late order-day, POST to the prediction URL with `?penalty_cents=250`. The default demo then yields 41,750 cents. This is a scenario cost, not measured revenue loss.

### Validation

Only the evaluator imports the simulator. It loads a saved prediction first, then generates independent reference files in a temporary directory using the supplied seed and actual delay. It compares order IDs, deadlines, both completion dates, slippage, new lateness, extra days, daily output, blocked dates and summary counts. A mismatch yields a nonzero exit code. The evaluator requires the correct seed and actual delay for the run.

Run `.\.venv\Scripts\python.exe -m tests.integration_impact` with PostgreSQL running to reproduce the HTTP integration tests. They create temporary runs, verify repeat requests and clean up their own database rows. The [validation report](../reports/impact_validation.json) records the following five cases. A separate test checks seed 0, where five orders miss their deadlines even without disruption.

| Seed | Days observed | Reported / actual delay | Exact remaining dates | Actual newly late | Actual extra order-days |
| --- | ---: | ---: | ---: | ---: | ---: |
| 42 | 3 | 5 / 5 | 38/38 | 38 | 167 |
| 7 | 0 | 1 / 1 | 50/50 | 6 | 6 |
| 17 | 0 | 2 / 2 | 50/50 | 39 | 60 |
| 93 | 0 | 8 / 8 | 50/50 | 38 | 262 |
| 42 | 0 | 3 / 5 | 12/50 | 38 | 167 |

The final case deliberately supplies a wrong ETA. The engine predicts 91 extra order-days and three blocked days. Actual outcomes are 167 and five. The matching cases demonstrate agreement under shared plant assumptions, without establishing real-world forecast accuracy.

## Phase 4 | Supplier email investigation

Start the Phase 2 ERP and Phase 3 ontology first. In a separate PowerShell window from Forge run

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m uvicorn backend.agent_api:app --host 127.0.0.1 --port 8044
```

Open [Agent API docs](http://127.0.0.1:8044/docs). For a fresh demo, run the following in another window. Use the matching seed and delay for both the email and ERP.

```powershell
.\.venv\Scripts\python.exe -m backend.simulate --seed 42 --delay 5
$erp = 'http://127.0.0.1:8042/runs'
$run = Invoke-RestMethod $erp -Method Post -ContentType application/json -Body '{"seed":42,"delay":5}'
Invoke-RestMethod "$erp/$($run.id)/advance" -Method Post -ContentType application/json -Body '{"expected_elapsed":0,"days":3}'
$agent = "http://127.0.0.1:8044/runs/$($run.id)"
$mail = Get-Content -Raw runs/seed-42-delay-5/customer/inbox.txt
$body = @{raw=$mail} | ConvertTo-Json
Invoke-RestMethod "$agent/investigate" -Method Post -ContentType application/json -Body $body | ConvertTo-Json -Depth 8
Invoke-RestMethod "$agent/incidents"
Invoke-RestMethod "$agent/investigations"
```

The agent accepts submitted plain text including From and Subject headers. It refreshes the ontology over HTTP, pins the returned elapsed day and fetches the PO dependency trace for that version. It cannot advance the run through its API. The simulator's revised ETA, future events and evaluation files are never queried. The date in the submitted email is a supplier claim.

The local model trains at startup from 50 synthetic English examples in mail_roles.json. A TF-IDF linear SVM labels dated sentences as arrival, original, dispatch or other. The margin is the gap between classifier scores, not a probability. Margins below 0.25 are treated as uncertain. Deterministic checks compare the PO, simulated sender, product name, quantity, open status and original date when present. Only a verified later arrival creates a supplier_delay incident. Other outcomes are review, on_time or early_delivery. For the default example the change is five calendar days and 38 orders share the part. Lateness of those orders has not been established.

Use the simulator format with one PO, one explicit quantity, the exact component name and ISO dates in separate sentences. This prototype has no mailbox polling, attachment processing or sender authentication. The sender comparison uses the mock vendor address convention. Ambiguity checks are conservative heuristics and can miss novel phrasing. No external AI service or API key is required.

PostgreSQL stores evidence quotes, sender, subject, normalized email hash, ERP facts and verdict in forge_agent.reports. Repeated normalized mail on the same run and day reuses a report. A new snapshot permits reassessment. Historical incidents group reports by run, PO and revised date and do not auto-close. The API is local and unauthenticated. Use synthetic messages only. FORGE_AGENT_URL optionally selects a separate PostgreSQL database and FORGE_ONTOLOGY_URL sets the graph service address.

Run the complete suite with PostgreSQL up using `.\.venv\Scripts\python.exe -m unittest -v tests.integration_agent tests.test_simulate tests.integration_erp tests.integration_graph`.

## Phase 3 | Forge integration and business ontology

Start PostgreSQL and the ERP using Phase 2 below. In a second PowerShell window from Forge run

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.forge_api:app --host 127.0.0.1 --port 8043
```

Open [Forge API docs](http://127.0.0.1:8043/docs). In another window select an existing run from the ERP and import it. This reads the ERP without advancing its clock.

```powershell
$runs = Invoke-RestMethod http://127.0.0.1:8042/runs
$runs | Format-Table
$id = $runs[0].id  # newest run, or substitute another UUID
$forge = "http://127.0.0.1:8043/runs/$id"
Invoke-RestMethod "$forge/sync" -Method Post
Invoke-RestMethod "$forge/purchases/PO-4821/dependencies"
Invoke-RestMethod "$forge/neighbors/supplier:1506?hops=1"
Invoke-RestMethod "$forge/graph"
Invoke-RestMethod "http://127.0.0.1:8043/snapshots?run_id=$id"
```

Sync again after advancing the ERP. Reads return the latest saved version by elapsed day. Append `?elapsed=3` to a graph, neighborhood or dependency URL to inspect a previously imported day. Skipped days cannot be reconstructed from a later import.

### How to read the graph

Entity keys are scoped to one run and snapshot. Each node has a source resource and ERP identifiers. The graph preserves edge direction. Neighborhood queries traverse both directions for one to four hops.

| From | Relationship | To |
| --- | --- | --- |
| Supplier | offers, with price and lead time | Component |
| Purchase order | placed_with | Supplier |
| Purchase order | replenishes | Component |
| Product | requires, with quantity per bike | Component |
| Sales order | requests | Product |
| Production day | blocked_by | Component |
| Stock movement | changes | Component |
| Non-opening movement | references | Sales or purchase order |
| Non-opening movement | posted_on | Production day |

For seed 42 with a five-day delay at elapsed day 3, the PO trace finds 38 open orders across five models. Multiply each open order's bike count by its component quantity and sum to get 135 pedal units. One is available, leaving 134 uncovered before receipts. The 200-unit PO is still open. The trace measures shared demand without allocating stock or predicting lateness. A catalog offer does not establish supplier availability.

### Integration boundary and tests

Forge requests seven ERP resources over HTTP and compares the run status before and after each read batch. It retries a moving run up to three total attempts. Invalid links, mismatched run IDs and inconsistent balances prevent publication. One transaction stores the full graph as PostgreSQL JSONB per run and elapsed day. Repeating the same import returns created=false. Different data at the same version returns 409. No simulator files or ERP tables are read by the connector.

The local default uses the same PostgreSQL database in a separate forge_graph schema. This is logical separation with shared credentials. Set FORGE_GRAPH_URL for independent storage and FORGE_ERP_URL for another ERP base URL. Keep both services local. Sync is explicit and snapshots are retained indefinitely. This full-snapshot approach is intended for the small mock plant.

Run all tests with PostgreSQL up using `.\.venv\Scripts\python.exe -m unittest -v tests.test_simulate tests.integration_erp tests.integration_graph`. The HTTP tests run the apps in-process with disposable runs.

## Phase 2 | Local PostgreSQL ERP

The ERP and CSV simulator share the same scenario generator and daily production step. The API loads opening records from AdventureWorks, then uses the current PostgreSQL balances, bills of materials and unfinished orders for each step. It never imports the evaluation files.

From Forge in PowerShell, install once (already done on this machine).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.adventureworks
```

To start or resume locally, run

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m backend.local_pg
& $py -m uvicorn backend.erp:app --host 127.0.0.1 --port 8042
```

Open [Swagger UI](http://127.0.0.1:8042/docs). Stop Uvicorn with Ctrl+C and stop the isolated database with `python -m backend.local_pg stop`. Data survives both stops.

The Windows helper uses PostgreSQL 18 binaries (override with PG_BIN), a separate cluster on loopback port 55432 and a generated password file under %LOCALAPPDATA%\Forge\postgres. Keep that directory private. Alternatively skip the helper and set FORGE_DATABASE_URL to a dedicated PostgreSQL development database with schema creation privileges. Startup creates tables in the forge schema. This unauthenticated mock is for local development only.

### Reproduce a stockout

In another PowerShell window run

```powershell
$base = 'http://127.0.0.1:8042/runs'
$run = Invoke-RestMethod $base -Method Post -ContentType application/json -Body '{"seed":42,"delay":5}'
$url = "$base/$($run.id)"
Invoke-RestMethod "$url/advance" -Method Post -ContentType application/json -Body '{"expected_elapsed":0,"days":3}'
Invoke-RestMethod "$url/purchase-orders"
Invoke-RestMethod "$url/production"
Invoke-RestMethod "$url/advance" -Method Post -ContentType application/json -Body '{"expected_elapsed":3,"days":420}'
Invoke-RestMethod "$url/movements"
```

On January 6 the PO is still open, part 935 blocks production and three orders are overdue. The remaining batch stops automatically at completion. The PO retains its promised date and records January 11 as the receipt date.

GET /runs lists saved runs. GET /runs/{id} reports elapsed days and the next date. Append inventory, orders, purchase-orders, suppliers, bom, movements or production for the corresponding records. An empty completed or received date means the record is open. Movements use positive opening and receipt quantities and negative consumption per sales order.

Each advance locks one run and commits its entire batch atomically. Use the latest elapsed value as expected_elapsed. HTTP 409 indicates a stale request or completed run. Read the current status before retrying. The single PO is simulator-controlled. There are no manual edits or approval endpoints yet. The supplier message stays in the CSV simulator's customer folder. Run `python -m backend.simulate --seed 42 --delay 5` for the matching inbox and offline evaluation.

Run all tests with PostgreSQL running using `.\.venv\Scripts\python.exe -m unittest -v tests.test_simulate tests.integration_erp`. Integration tests create and clean up their own runs.

## Phase 1 | Standalone CSV simulator

Python 3.11+ with the standard library. From this folder run

```powershell
python -m backend.adventureworks
python -m backend.simulate
python -m unittest -v
python -m backend.simulate --seed 42 --delay 2
```

The first command downloads the [Microsoft AdventureWorks OLTP ZIP](https://github.com/microsoft/sql-server-samples/releases/download/adventureworks/AdventureWorks-oltp-install-script.zip) if missing and checks its SHA-256. The simulator reads the tab-delimited tables inside the archive directly. No SQL Server installation required.

## Inspect a run

The default seed 42 and five-day delay produce 50 orders for 174 bikes. All finish on time in the baseline. In the delayed run, 38 finish late. On January 6 only one pedal unit remains, too few to start the next whole order. Assembly resumes January 11.

- Supplier message (`runs/seed-42-delay-5/customer/inbox.txt`) and ERP purchase order (`runs/seed-42-delay-5/customer/purchase_orders.csv`) disagree about the arrival date.
- Daily production (`runs/seed-42-delay-5/evaluation/incident_daily.csv`) shows receipts, stock, blocked days and outstanding orders.
- Order impact (`runs/seed-42-delay-5/evaluation/impact.csv`) distinguishes a later completion from crossing a deadline.
- Added late order-days sum the extra days past deadline across all orders, excluding lateness already present in the baseline.
- Summary (`runs/seed-42-delay-5/evaluation/summary.json`) counts both outcomes. Blocked days count any day the next order cannot start for lack of pedals, even after some production.

Each seed and delay gets a separate folder. Repeating a pair replaces its generated files. Only customer records should reach the investigation service. The evaluation directory contains future outcomes and must be kept out of its inputs. This separation is by convention, without access controls.

## Model assumptions

[AdventureWorks](https://github.com/microsoft/sql-server-samples/tree/master/samples/databases/adventure-works/oltp-install-script) supplies product names, direct assembly quantities with blank end dates, vendor relationships, prices and average lead times. Models 980–984 share part 935. Treat one unit as the assembly quantity listed by Microsoft. Subassemblies are stocked as complete units.

Orders, dates, inventory, email and plant capacity are synthetic. The simulation starts January 4, 2027. All orders are available immediately, with five due per calendar day for ten days. Each requests 2–5 bikes. One plant builds up to 20 bikes per day, including weekends. Receipts arrive before assembly. Orders run in due-date then ID order, without splitting or skipping. Completion counts as delivery.

Opening stock is 40 pedal units and 500 of each other part. A single receipt of 200 pedals is due January 6. The delay shifts that receipt by 0–365 days. No other replenishment, transit time, mitigation or machine downtime is modeled. The intentionally shared component makes this a stress test. Results are simulated, not measured factory performance.
