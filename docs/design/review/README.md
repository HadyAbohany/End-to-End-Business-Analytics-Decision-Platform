# Olist interface review

The petrol-green and lime mockups were the visual reference for this review. The browser screenshots came from a local Olist replay. For the Weekly Planning comparison, the replay clock was set to July 30, 2018. The selected week was July 23–29, the seller ID began with `6560211a`, and sellers were sorted by the largest forecast decrease. All three images show the same decision and data. [Design references](../)

[Original planning mockup](../petrol-lime/weekly-planning-petrol-lime.png) · [Before the review](planning-before.png) · [After the review](planning-after.png)

## Findings by screen

| Screen | Finding in the reviewed build | Change made during the review |
|---|---|---|
| Shared navigation | At a viewport width of 1440 px, the fixed sidebar occupied 216 px. The reference used a top bar. | The reviewed desktop layout used a 66 px top bar with approximately 40 px side margins. Smaller screens used a Menu button. |
| Overview | Department icons and titles occupied separate lines. The main card was taller than the reference. | Icons moved beside department names. The preview chart received its own sizing, and each card showed its department’s replay date. |
| Executive Dashboard | The destination map and table competed for space. After a failed request, the previous report could appear under new filters. | The table gained more space. State selection supported the keyboard. The URL retained the period, state and chart metric. A failed request offered a retry. |
| Shipping work queue | The order detail panel covered the desktop queue, making it difficult to relate the facts to an order’s rank. | At widths of 1100 px and above, order details appeared beside the selected row. Mobile used a dialog. Reopening the order during the same page visit restored its draft note. |
| Review capacity | A single column of 20 rows pushed the historical result away from the list. | Wide screens showed two consecutive rank tables. Phones stacked them vertically. Both layouts preserved rank order and daily capacity. |
| Shipping performance | The replay clock sat beside a separate historical period, making the report date ambiguous. | The report received a heading and an explicit delivery-date range. The table included every state with deliveries in the period, alongside counts and the weekly comparison. |
| Customer Service | Staff had to open Insights to see waiting times and the review distribution. | The queue screen showed model coverage, time spent waiting and first reviews above the queue. Insights provided a dedicated chart view. |
| Weekly Planning | The chart was 637 px wide, seller location was combined with seller identity, and the forecast difference was buried in the table. The first visit showed a single forecast point. | The chart widened to 826 px and the seller table from 1082 to 1310 px. Location and method appeared separately. The first week showed seven preceding weeks of actuals and the current forecast. Closing the week revealed its actual count. |
| Model Performance | The three metrics used different units and test populations. There was no dedicated reference mockup. | Each metric displayed its unit, test population and department link. The review covered card order and responsive layout. |

## Business analytics references

- **Power BI.** The Sales and Marketing sample pairs KPI cards with trend and comparison charts. Weekly Planning put the previous count, forecast, actual count and difference in context. The selected seller received 62 orders against a forecast of 42.74, about 19.3 above forecast. [Microsoft sample walkthrough](https://learn.microsoft.com/en-us/power-bi/create-reports/sample-sales-and-marketing)
- **Tableau.** Using a map as a dashboard filter connects geography to the other views. Selecting a state in Olist updated the KPIs, trend, categories and table. The map continued to show volume across Brazil and highlighted the selected state. [Tableau dashboard interactions](https://help.tableau.com/current/pro/desktop/en-us/dashboards_create.htm)
- **Sizing.** The desktop review used the mockup dimensions and an alignment grid. Phone and tablet layouts were measured separately. Dense tables allowed horizontal scrolling within the table on phones. [Tableau dashboard sizing](https://help.tableau.com/current/pro/desktop/en-us/dashboards_organize_floatingandtiled.htm)

## Acceptance checks from the review

- **Responsive layout.** Six screens were checked in Chrome at viewport widths of 320, 390, 768, 1024 and 1440 px. Document overflow was measured after data loaded. Chart axes adjusted their tick spacing to the card width.
- **Executive Dashboard.** The reference week returned 1,438 orders. Checks covered state and metric changes, keyboard selection, reopening a saved URL and retrying after a simulated HTTP 503 response.
- **Shipping and Customer Service.** Checks covered opening and closing order details, saving a follow-up, closing a shipping case, inspecting review distributions and changing daily review capacity from 20 to 10. At 20 reviews per day, risk ranking identified 142 late orders and oldest-first ranking identified 272 in the historical test.
- **Weekly Planning.** PostgreSQL checks covered the period before the first forecast, the latest open week and a closed week. The test population included 3,095 sellers. Filtering, sorting and pagination were checked with the existing model inputs.
- **Order details.** Capacity, Performance and Insights were checked at widths of 320, 390, 768, 1041, 1100 and 1440 px. Closing and reopening an order restored its draft note.
- **Coverage.** The visual and sizing checks used Chrome. Safari, Firefox and screen reader testing remained open at the end of this review. The product comparisons used the vendors’ documented examples.

## Follow-up priorities identified in the review

1. **Search the seller selector.** With 3,095 sellers, searching by city, state or ID prefix could speed up selection in Shipping, Weekly Planning and Customer Service.
2. **Open a queue from an executive KPI.** Carry the selected state and period into the queue and show which filters were applied. Distinguish the dashboard’s purchase dates from the department’s replay clock.
3. **Save a team view.** A named view could retain the week, seller, sort order and page size. The executive dashboard URL already preserved its filters at the time of review.

## Implementation references

| Area | Source |
|---|---|
| Navigation | [Workspace navigation](../../../app/web/workspace.js) |
| Chart axis sizing | [Shared charts](../../../app/web/charts.js) |
| Seller selection | [Planning interface](../../../app/web/planning.js) |
| Weekly history and actuals | [Planning board](../../../app/planning_board.py) |
| Order details | [Shipping interface](../../../app/web/shipping.js) |
| Department views | [Operations navigation](../../../app/web/operations.js) |
