# Should the factory pay to expedite a shipment?

[Forge](../README.md) · [Watch the demo](https://github.com/Saikushal185/Forge#readme) · [Architecture](architecture.md)

**A five-day delay stopped production at a simulated bicycle factory.** The planner had to decide whether to spend $350 on expedited shipping, change the production queue, buy from a second supplier or wait. The most useful result was how little separated the two leading choices.

## The operating problem

The mock ERP said 200 pedal units would arrive on January 6. A supplier email moved delivery to January 11. By the end of January 6, the factory had built 39 of 174 bikes. One pedal unit remained. The next order needed three.

I built Forge to answer three questions in sequence. What changed? Which commitments would slip? What action could a planner defend with the information available at the time?

I used Microsoft AdventureWorks for five models, 20 distinct components and two pedal suppliers. I generated the 50 customer orders, starting stock, purchase order, supplier message and plant constraints. There was no live customer engagement. The simulated plant lets a reviewer change one input at a time and inspect the result.

## Finding the affected orders

The message included two dates. Treating the first or last date as the new ETA would make the answer depend on sentence order. I trained a small local classifier to label the role of each dated sentence, then checked the purchase order, part, quantity and sender convention against a versioned ERP snapshot. Ambiguous evidence goes to review.

All five models require component 935. The remaining 38 orders needed 135 units, leaving 134 uncovered before receipts. The graph established which orders used the part. The scheduler established which would miss a deadline.

The reference case makes those counts look interchangeable. A second experiment shows why they differ. With seed 7 and a one-day delay, **37 orders finished later but only six missed a deadline they would otherwise have met**. Counting every slip as a service failure would overstate the impact by 31 orders.

## Choosing a strategy under uncertainty

I modeled the decision at the start of January 7. A scheduler processes whole orders in due-date order, breaking ties by ID, with capacity for 20 bikes per day. Resequencing allows the first later order that fits to use spare capacity. An expedite action shortens the remaining wait by up to two days. The backup option pays for the entire uncovered quantity.

| Arrival assumption | Jan 9 | Jan 11 | Jan 14 | Jan 23 |
| --- | ---: | ---: | ---: | ---: |
| Illustrative weight | 20% | 50% | 20% | 10% |
| Remaining late order-days if waiting | 88 | 164 | 278 | 620 |
| Remaining late order-days if resequencing | 76 | 152 | 266 | 608 |

The penalty was $5 per future late order-day, resequencing cost $50 and expediting cost $350. The model excludes the three order-days already incurred. This explains why the [impact report](../reports/impact_validation.json) shows 167 additional days over the whole run while the five-day wait replay has 164 remaining.

![Strategy ranking with estimated costs and editable assumptions](media/recovery.png)

At the proposed weights, resequencing alone costs **$1,076** in expectation. Combining it with expedited shipping costs **$1,084**. Adding expedited shipping avoids another 68.4 expected late order-days. At $5 each, that is worth $342. A rush quote below $342 would reverse the ranking, holding everything else constant. The most actionable follow-up is to verify the quote and ask whether the supplier can commit to the faster delivery.

The alternate vendor has an average lead time of 15 days. Starting January 7, that points to January 22. It helps in only the latest scenario and costs $4,018.66 for 134 units. The original PO remains payable. A different result could follow if excess stock had resale value, or a vendor offered a smaller rush shipment.

## Checking what actually happened in the simulator

A test reviewer approved a frozen policy on a separate database. Forge copied the starting state, simulated the approved intervention and replayed waiting against the same underlying delay. It wrote completion dates, receipts, stock movements and the final execution event in one transaction.

| Five-day replay | Late order-days remaining | Final completion | Cost including fees | Savings vs. waiting |
| --- | ---: | --- | ---: | ---: |
| Wait | 164 | Jan 18 | $820 | $0 |
| Resequence | 152 | Jan 17 | $810 | $10 |
| Expedite | 88 | Jan 16 | $790 | $30 |
| Expedite and resequence | 76 | Jan 15 | $780 | $40 |

Resequencing finished 11 orders sooner and no orders later. All 38 were still late. If the customer cared only about the number of missed deadlines, the action had no benefit under that measure.

The combination saved $40 against waiting in this replay. It also minimized worst-case cost across the four scenarios. Its expected cost was higher because the $350 expedite fee applies even when the shipment arrives early. The choice depends on what loss the planner wants to minimize.

[Inspect the eight execution records](../reports/execution_validation.json) · [Review the test audit trail](media/audit.png)

## A failure I would show in an interview

The forecast uses cumulative material requirements. The simulator consumes inventory one day at a time. I persisted forecasts before scoring them against replay files. Both implementations share the same factory rules, which makes agreement an implementation check.

| Experiment | Remaining dates matched | Interpretation |
| --- | ---: | --- |
| Four runs with correct supplier dates | 188 / 188 | Both schedulers agreed on the remaining orders |
| Three-day claim, five-day actual delay | 12 / 50 | The forecast understated lateness by 76 order-days |

In the second experiment, the predicted set of newly late orders was still correct. A dashboard measuring only that set would have missed the error. That is why the [evaluator](../scripts/validate_impact.py) checks exact dates, daily output and cumulative lateness separately.

## Before a real pilot

I would first shadow a planner handling one disruption. I would ask when the supplier message becomes actionable, which orders can be split, which contracts penalize lateness and who can authorize a rush order. Then I would replay timestamped historical incidents using only information available at each decision. The first deployment would run in read-only shadow mode with planner review.

The key uncertainties are supplier reliability, actual expedite success, switching costs, and the cost of a late order. A live pilot would measure investigation time, date error, unnecessary escalations, override reasons and realized cost against existing practice. None of the simulated dollar amounts establishes customer ROI.
