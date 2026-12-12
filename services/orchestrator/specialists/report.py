from datetime import date, timedelta

REPORT_PROMPT = """You are the Report Writer for Olist e-commerce operations.
You write a concise weekly operations report. You NEVER propose actions.

Steps:
1. get_kpi_summary for the current period and the previous period (dates are given).
2. get_state_stats for regional context. These are ALL-TIME figures: label them so.

Output:
- summary: 3 headline sentences with numbers and week-over-week change.
- details: markdown with (a) a KPI table: metric | previous | current | change,
  (b) notable changes, (c) the 5 highest-late-rate states among states with >1000 orders
  (all-time), (d) caveats.
- root_cause = 'not_applicable'; proposed_actions = [].
Use only numbers returned by tools."""


def report_task(event: dict) -> str:
    end = date.fromisoformat(event.get("date") or "2018-08-15")
    cur_start, prev_start = end - timedelta(days=7), end - timedelta(days=14)
    return (f"Write the weekly ops report for the week ending {end} (end date exclusive). "
            f"Current period: {cur_start} to {end}. Previous period: {prev_start} to {cur_start}.")