# Forge demo transcript

[Watch the three-minute demo](https://github.com/Saikushal185/Forge#readme) · [Download MP4](media/forge.mp4) · [English captions](media/forge.srt)

The walkthrough uses screen captures from an isolated Chrome test, edited with animated annotations and a synthetic English voiceover. All approvals shown belong to a disposable test database. No production data or live reviewer credentials appear in the video.

### 0:00 · Decision

A supplier reports a five-day delay. Should a factory pay for faster shipping, or change the production schedule?

### 0:07 · The factory

Forge is a manufacturing simulation. On day three, Apex Cycles has built 39 bikes. Then the production line stops.

### 0:15 · The constraint

The production log shows why. Just one pedal unit remains. The next order needs three, and orders ship whole.

### 0:23 · Supplier evidence

The supplier expects 200 units on January 11th. The purchase order still promises January 6th.

### 0:30 · Verification

A local classifier separates the revised arrival from the original date. Rules check the sender, part and quantity against the ERP.

### 0:38 · Trace the order

Follow the purchase order into the dependency graph. One link identifies the vendor. The other leads to component 935.

### 0:46 · Shared materials

Five bicycle models use this same pedal. Together, open orders need 135 units. That leaves a shortfall of 134.

### 0:56 · Open demand

From a product, follow each request back to a customer order. That gives us exposure. Which deadlines will actually slip?

### 1:04 · Data boundary

The forecast reads a frozen ERP snapshot and the supplier claim. Only the evaluator sees what the simulator actually delivered.

### 1:12 · Two schedules

The dashed line shows production with an on-time delivery. The purple line shows the delayed schedule, with five blocked days.

### 1:20 · Forecast

The engine respects the daily limit of 20 bikes. It projects 38 newly late orders and 167 additional late order-days.

### 1:28 · Order detail

Take order 1013. It needs three bikes. Its completion moves from January 6th to January 11th, five days late.

### 1:37 · Validation

With accurate arrival dates, all 188 remaining completion dates matched across four runs. A two-day supplier error changed 38 predictions.

### 1:46 · Uncertainty

That sensitivity matters. Forge compares eight recovery strategies across four possible delivery dates. The scenario weights are assumptions.

### 1:55 · Expected cost

Waiting costs 1,086 dollars on average. Resequencing costs ten dollars less, by fitting smaller jobs into unused capacity.

### 2:04 · Downside risk

Change the objective to minimize worst-case cost. Now the planner recommends expediting and resequencing together.

### 2:11 · Human review

For this test, we'll choose resequencing alone. The request locks the policy and its fifty-dollar fee for review.

### 2:18 · Approval

A reviewer can reject the request or approve it with a note. A stale plan cannot run after the factory advances.

### 2:25 · Execution

Here, an automated test supplies the approval. Execution runs on a copy, preserving the original factory for comparison.

### 2:33 · Measured outcome

Both schedules face the same simulated delivery. Resequencing finishes eleven orders earlier, and delays none of the others.

### 2:40 · Measured outcome

From the decision point, late order-days fall from 164 to 152. After the fee, the simulated saving is ten dollars.

### 2:50 · Takeaway

With hindsight, adding expedited shipping saved forty dollars. Before delivery, resequencing had the lowest expected cost. Forge records both sides of that decision.
