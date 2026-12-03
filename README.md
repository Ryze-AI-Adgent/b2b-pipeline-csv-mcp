<!-- ryze-readme-header-v7 -->

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-b2b-pipeline-csv-mcp&amp;utm_content=readme_logo">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/ryze-wordmark-dark.png">
      <img alt="Ryze AI" src="assets/ryze-wordmark-light.png" width="270">
    </picture>
  </a>
</p>

<h1 align="center">Ryze AI - B2B Pipeline CSV MCP</h1>

<p align="center">See how many distinct CRM opportunities are linked to an earlier ad touch and how much pipeline they represent in USD. This local, read-only MCP server uses one CSV and reports totals across all campaigns as well as a breakdown by campaign.</p>

<p align="center"><a href="#workflow-preview">Workflow preview</a> · <a href="#quick-start">Quick start</a> · <a href="#related-ryze-repositories">Related repositories</a> · <a href="#license">License</a></p>

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-b2b-pipeline-csv-mcp&amp;utm_content=readme_badge"><img alt="Ryze AI" src="https://img.shields.io/badge/Ryze_AI-FF6B35"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-16a34a"></a>
</p>

## Workflow preview

<p align="center"><img src="assets/features/skill-and-ryze.gif" width="1280" height="640" alt="Ryze AI - B2B Pipeline CSV MCP workflow comparison"></p>

| Capability | Without [Ryze](https://www.get-ryze.ai/) | With [Ryze](https://www.get-ryze.ai/) |
| --- | :---: | :---: |
| Count distinct opportunities and total their pipeline and won value from a local CRM CSV | ✅ | ✅ |
| Count qualifying ad touches by campaign | ✅ | ✅ |
| Give a local assistant access to the same metrics through MCP stdio | ✅ | ✅ |
| Read current spend for the ad campaign linked to a CRM result | ❌ | ✅ |
| Compare conversion totals from a connected ad account with qualified opportunities in the CRM export | ❌ | ✅ |
| Compare delivery in connected channels with the local pipeline breakdown | ❌ | ✅ |

The MCP server reports pipeline totals and campaign breakdowns from a local CSV without Ryze. [Connect Ryze](https://help.get-ryze.ai/claude/connect) to save time pulling connected ad data alongside your pipeline analysis.

## Quick start

Use Python 3.11 or later. No additional libraries are required. Extract the ZIP, open a terminal in the extracted folder, and run the included client.

```sh
python -B client.py --csv examples/pipeline.csv
python -B client.py --csv examples/pipeline.csv --protocol 2025-11-25
```

The first command uses MCP revision `2026-07-28` and starts with `server/discover`. The second uses revision `2025-11-25` and starts with `initialize`. Both commands list and call two tools over stdin/stdout. The summary includes these totals.

```json
{"lookback_days": 30, "opportunities": 2, "pipeline_usd": 250, "won_usd": 100}
```

Both campaigns include the same two opportunities. The flag `additive_across_campaigns: false` means you cannot add those campaign totals together. The example also excludes a touch outside the date window. To see how the tool handles an invalid window, run `python -B client.py --csv examples/pipeline.csv --lookback-days 0`. It exits with code 2 and shows the accepted range. Run `python -B -m unittest discover -s tests -v` to check the protocol in a subprocess and confirm that changing the CSV row order leaves the results unchanged.

## Connect a stdio client

Use an MCP stdio client that supports one of the revisions above. Set its command to the absolute path of your Python interpreter and pass the following arguments.

```text
-B /absolute/path/to/server.py --csv /absolute/path/to/pipeline.csv
```

The included subprocess client is the one tested here. The server reads one CSV at startup and uses that snapshot until you restart it. The tools accept one argument, `lookback_days`, an integer from 1 to 365. They return totals, campaign IDs, and counts of qualifying links between ad touches and opportunities. Tool calls take no file paths or credentials. The server runs locally and uses no connectors or network access.

## CSV contract and window

Supply a UTF-8 CSV with these seven columns in this order.

```csv
record_type,record_id,company_id,date,campaign_id,stage,amount_usd
opportunity,opp-01,synthetic-co,2026-02-20,,won,100.00
touch,touch-01,synthetic-co,2026-02-15,campaign-a,,
```

- Write one `opportunity` row per CRM opportunity. Use its creation date and one of three stages: `open`, `won`, or `lost`. Supply a nonnegative USD amount with up to nine digits before the decimal point and two after it. Leave `campaign_id` blank.
- For a `touch` row, enter the date of the ad touch and its campaign. Leave `stage` and `amount_usd` blank. IDs start with an ASCII letter or digit, have at most 64 characters, and may contain only ASCII letters, digits, underscores, periods, and hyphens. Use `YYYY-MM-DD` and the same calendar for every date.
- The server matches rows with the same `company_id`. It includes touches on any date from `created minus lookback_days` through `created`, including both dates. A same-day match does not establish which event happened first. Pipeline totals include distinct open and won opportunities. The server also reports a separate total for won opportunities. `qualifying_touch_links` counts each qualifying touch and opportunity pair in a campaign. One touch can link to multiple opportunities.
- The server counts identical records with the same type and ID only once. If those records disagree, it stops at startup. The CSV limit is 2 MiB, 2,000 records, and 100 campaigns. Each protocol frame can be up to 64 KiB.

These matches show an association between ad touches and opportunities. Prepare the export and align company IDs before starting the server. Convert vendor exports to the CSV format above.

A local assistant can discover these metrics through MCP stdio. The terminal client runs the same calculations without a model or API access.

[MCP current discovery](https://modelcontextprotocol.io/specification/2026-07-28/server/discover) · [MCP 2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)

## Related [Ryze](https://www.get-ryze.ai/) repositories

- [Ryze AI - Paid Media Reporting Starter for Google, Meta, and LinkedIn Ads](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-paid-media-reporting-starter): Paid media reporting starter by [Ryze AI](https://www.get-ryze.ai/) for weekly Google Ads, Meta Ads, and LinkedIn Ads reports from CSV.
- [Ryze AI - Paid Media Agent Evals](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-paid-media-agent-evals): Offline CLI to grade paid-media agent responses against fixed evidence and decision rubrics.
- [Ryze AI - PPC MCP and Claude PPC Skills](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-ppc-mcp): Claude skills to compare PPC budgets and performance across Google Ads, Meta Ads and Microsoft Ads from exports.

## License

[MIT](LICENSE)

See [NOTICE](NOTICE) for attribution.

---

<p align="center"><a href="https://www.get-ryze.ai/">Ryze AI</a> · <a href="https://help.get-ryze.ai/">Help Center</a></p>
