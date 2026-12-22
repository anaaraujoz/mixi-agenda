# Mixi hosting costs and launch budget

**Planning snapshot · 22 December 2026 · Brazil · USD before tax**

Use **Neon Postgres and Neon Functions in AWS Ohio** for the first deployment. Keep AI Gateway behind the scan service. At 1,000 daily active users (DAU), budget **$31.62/month** if a zero-priced vision model passes review, or **$48.12/month** if every scan needs a paid model at the rates below. These are estimates before credits. No model has been approved for real planner photos.

The reported **$150 Launch credit** is likely to run out first. Under the example growth schedule, the first infrastructure payment falls in **month 8**. Confirm the actual balances, covered services and expiration dates in Neon Billing before relying on that date.

## Hosting options

| Option | When it makes sense | Main trade-off |
| --- | --- | --- |
| Neon Free in Ohio | Development and a small synthetic pilot | Lowest initial cost if the project fits the allowances. Scheduled work can exhaust database compute even with few users. |
| Neon Launch in Ohio with Functions and AI Gateway | Selected production target | Keeps the API and database together and uses the two Neon balances. Brazilian users still send requests to the US. |
| Neon Postgres and Google Cloud Run in São Paulo | Reconsider if testing shows that US latency hurts the experience | A shorter network path for Brazilian users, with separate Google billing for compute, jobs and outbound traffic. |

[Neon's region matrix](https://neon.com/docs/introduction/regions) lists Postgres, Functions and AI Gateway together in Ohio (`aws-us-east-2`). São Paulo supports Neon Postgres, while Functions and AI Gateway are unavailable there in this snapshot. A São Paulo API with an Ohio database could add an international round trip to each sequential query. Keep the API near its database and measure cold and warm response times from Brazilian phones before changing regions.

## Monthly costs from zero to 1,000 DAU

Each row represents a 30-day month at the stated traffic level. The first two columns of costs compare **hosting alone** with one scan request per user per day. The last two include AI. The São Paulo workbook starts on Neon Free and switches to Launch when an allowance is exceeded. Ohio assumes Launch from the first active month.

| DAU | São Paulo hosting | Ohio hosting | Ohio with 10% paid retries | Ohio with all scans paid once |
| ---: | ---: | ---: | ---: | ---: |
| 0 | $0.00 | $0.00 | $0.00 | $0.00 |
| 10 | $0.08 | $8.11 | $8.13 | $8.28 |
| 50 | $11.67 | $11.49 | $11.58 | $12.31 |
| 100 | $14.78 | $14.11 | $14.29 | $15.76 |
| 250 | $19.89 | $17.22 | $17.66 | $21.34 |
| 500 | $28.12 | $22.10 | $22.99 | $30.35 |
| 750 | $35.74 | $26.39 | $27.72 | $38.76 |
| 1,000 | $44.32 | $31.62 | $33.41 | $48.12 |

Zero assumes no billable storage, scheduled runs or traffic. Existing databases can still incur charges after users leave. At 1,000 DAU, Ohio saves about **$12.70/month** on hosting under these assumptions. At the illustrative exchange rate of R$5.70 per dollar, the Ohio scenarios cost roughly **R$180, R$190 and R$274/month**, respectively.

### What drives the bill at 1,000 DAU

| Monthly item | Calculation | Cost |
| --- | --- | ---: |
| Ohio Postgres compute | 24 hours/day × 30 days × 0.35 average CU × $0.106/CU-hour | $26.71 |
| Ohio Postgres storage | 5.1 GB × $0.35/GB-month | $1.79 |
| Ohio Functions | 632,880 invocations, 66.67 hours of requests and 0.8 hours of maintenance | $3.13 |
| São Paulo alternative | $28.50 Postgres + $7.48 Cloud Run API and jobs + $8.35 outbound traffic | $44.32 |

Totals use unrounded numbers. Postgres accounts for about **90% of Ohio hosting**. Start by measuring how long it stays awake. At 0.25 CU, a database that runs all month costs $19.08 in compute alone. A 15-minute sweep that wakes it for five minutes each time can consume about 60 CU-hours per month ($6.36 on Launch) even without user traffic. Overlapping activity reduces the incremental cost.

## Vision model costs and privacy

Test [Kimi K3.1 Pro Fast](https://neon.com/ai-gateway) at its listed zero token price against [GLM 5.3 Flash](https://neon.com/docs/ai-gateway/models/glm-5-3-flash) and [Gemma 3 12B](https://neon.com/docs/ai-gateway/models/gemma-3-12b). Use the same synthetic Brazilian Portuguese planner pages. Compare cost per valid page, handwriting accuracy, incorrect changes marked ready for confirmation and latency. Choose the least expensive open-weight model that passes the quality and privacy checks.

The paid example uses 2,000 input tokens including the image and 500 billed output tokens. At $0.15 and $0.50 per million tokens respectively, each paid call costs **$0.00055**, or **$0.55 per 1,000 calls**. Replace these token counts with measured usage.

| Scenario at 30,000 scans/month | Paid calls | AI charge | Extra Function time |
| --- | ---: | ---: | ---: |
| Zero-priced model, one attempt | 0 | $0.00 | $0.00 |
| Zero-priced first attempt, 10% paid retries | 3,000 | $1.65 | $0.13 |
| Paid model, one attempt | 30,000 | $16.50 | $0.00 |

**Paid fallback starts disabled.** The 10% case reproduces the Ohio workbook. A second attempt costs both tokens and Function time. Reuse scan request IDs to prevent duplicate billing, cap tokens and daily/monthly spend, and avoid automatic resends after timeouts. Keep transcription on the phone and parse quick notes without inference.

**Real-photo processing stays off pending review.** [Neon's retention notice](https://neon.com/docs/ai-gateway/data-retention) says Databricks may store inputs and outputs for up to 30 days for abuse prevention. Ohio hosting alone does not settle model processing location. Verify retention, no-training terms, international transfers, consent and upload handling against the [photo processing release conditions](.sddw/mix-agenda/design/design.md#photo-processing-and-release-conditions).

## How long the credits last

The [Ohio forecast](Mixi-Neon-Ohio.xlsx) models 10, 50, 100, 250, 500, 750 and 1,000 DAU in months 1–7, then holds at 1,000. It assumes both promotional balances remain eligible for 12 months, Launch covers Postgres and Functions, and Gateway credits cover inference only. The balances cannot be pooled.

| First-year outcome | Zero-priced model | 10% paid retries | All scans paid once |
| --- | ---: | ---: | ---: |
| Total usage before credits | $289.16 | $302.82 | $415.55 |
| Cash paid in months 1–7 | $0.00 | $0.00 | $0.00 |
| First payment in month 8 | $12.66 | $13.15 | $12.66 |
| Monthly payment in months 9–12 | $31.62 | $31.76 | $31.62 |
| **Total first-year cash** | **$139.16** | **$140.18** | **$139.16** |
| Gateway balance before assumed expiry | $250.00 | $237.36 | $123.61 |

The all-paid case uses substantially more Gateway credit. Its first-year cash cost matches the zero-priced case because the separate AI balance covers all modeled calls and both cases use a single attempt. Starting at 1,000 DAU immediately would exhaust the $150 Launch balance during month 5.

[Gateway billing terms](https://neon.com/docs/ai-gateway/prepaid-credits) specify a $2 minimum balance for new requests, a $5 minimum purchase and a 12-month lifetime for purchased credits. Verify promotional terms separately. Plan for a top-up after expiry even if the selected model is still zero-priced. Leave automatic reload off unless separately approved. Prepaid purchases can make cash payments differ from monthly usage.

## When the free allowances run out

- **Neon Free.** The [plan limits](https://neon.com/docs/introduction/plans) include 100 CU-hours, 1 GB of database storage and 5 GB of public transfer per project, plus separate Function allowances. The forecast uses 75 CU-hours at 10 DAU and 105 at 50 DAU. Compute crosses the limit between those examples. Launch bills metered usage from the start.
- **Cloud Run.** The quoted 240,000 vCPU-seconds and 450,000 GiB-seconds apply to instance-based billing and jobs at Tier 1 prices. Request-based services have 180,000 vCPU-seconds, 360,000 GiB-seconds and two million requests. [Google applies the free discount per billing account](https://cloud.google.com/run/pricing), with usage shared across projects.
- **São Paulo example.** One Cloud Run Job every 15 minutes means 2,880 runs × a 60-second minimum, or 172,800 vCPU-seconds at one vCPU. At the workbook's regional rates, jobs consume about $3.73 of the $4.32 CPU discount. At 240 API vCPU-seconds per DAU per month, CPU charges begin around **73 DAU**, or **536 DAU** for the API alone without those jobs. Outbound traffic can cost money earlier. Concurrency, job duration and other projects change these thresholds.

## Reproducing the forecast

- **Traffic.** Each daily user makes 20 ordinary calls at 0.2 seconds each and one four-second scan. A paid retry adds four seconds within the same invocation. The Ohio model assumes 20% active time and 80% waiting, plus one active second for each of 96 daily maintenance runs. [Launch rates](https://neon.com/docs/introduction/plans) are $0.10 per active capacity-hour, $0.025 per waiting capacity-hour and $0.60 per million invocations.
- **Ohio workbook.** In [Mixi-Neon-Ohio.xlsx](Mixi-Neon-Ohio.xlsx), set `Inputs!B21` to 0 for zero-priced calls, 0.10 for the workbook example or 1 for paid-only calls. Set `Inputs!B28` to 0 for paid-only calls and 4 for retries. Update credit eligibility in `B7:B8` and database activity in `Costs`.
- **São Paulo workbook.** [Mixi-hosting.xlsx](Mixi-hosting.xlsx) assumes one vCPU, 0.5 GiB, zero minimum API instances, no concurrency savings and 1.5 MiB outbound per user per day at a [network price](https://cloud.google.com/vpc/network-pricing) of $0.19/GiB. Its older $0.001-per-scan example is excluded from the comparison above.
- **Budget exclusions.** Ohio assumes public transfer stays within the included 500 GB/month. Add restore history, staging, excess transfers, builds, logging, other services, taxes and currency fees as applicable. Before launch, compare actual CU-hours, Function usage, token counts and Brazilian device latency with the [deployment checks](.sddw/mix-agenda/design/tasks/task-14-e2e-route-inventory-and-fault-isolation.md).
