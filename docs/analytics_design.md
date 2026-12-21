# Analytics low-level design

## Responsibilities

[`src/analytics.py`](../src/analytics.py) computes deterministic metrics from
[validated incidents](data_loader_design.md). Filter once and reuse the same
selection for local views. The aggregate summary helper is available
separately and is never forwarded to Week 2 chat. Calculations run without
UI state, network access or an LLM provider.

## Function-level summary

| Function | Responsibility and output |
| --- | --- |
| `filter_incidents()` | Apply UTC creation dates, severity, service, status and assigned team. Return an independent copy in input order. |
| `calculate_kpis()` | Count total, Open, In Progress, Resolved, unresolved and P1 incidents. Average resolved durations in hours. |
| `daily_trend()` | Count creations by UTC date in chronological order. |
| `count_by_severity()` | Return P1–P4 counts, including zeros. |
| `service_metrics()` | Return total and backlog counts by service. |
| `recurring_incidents()` | Return repeated service-title pairs with counts and sorted supporting IDs for local inspection. |
| `analytics_summary()` | Combine KPIs, trends, severity, service metrics and recurrence totals into a JSON-compatible dictionary. |

## Overall analytics architecture

```mermaid
flowchart TD
    A["data_loader.load_incidents()"] --> B["Validated pandas DataFrame"]
    B --> C["filter_incidents()"]
    F["Optional filters"] --> C
    C --> D["Independent filtered DataFrame"]
    D --> E["calculate_kpis()"]
    D --> G["daily_trend()"]
    D --> H["count_by_severity()"]
    D --> I["service_metrics()"]
    D --> J["recurring_incidents()"]
    D -.-> K["Optional local analytics_summary()"]
    E --> L["Dashboard KPIs"]
    G --> M["Dashboard fills missing dates with zeros"]
    H --> N["Severity chart"]
    I --> O["Service metrics"]
    J --> P["Local recurrence evidence and IDs"]
    K --> Q["JSON-compatible aggregates"]
    Q -.-> R["Future evidence approval and selection"]
    R -.-> S["Future GenAI service"]

    subgraph Local["Local analytics"]
        C
        D
        E
        G
        H
        I
        J
        K
    end

    subgraph Future["Deferred analytics integration"]
        R
        S
    end
```

## Internal filter execution

```mermaid
flowchart TD
    A["filter_incidents()"] --> B["Validate boundary types"]
    B --> C{"Valid date range?"}
    C -->|No| D["Raise ValueError"]
    C -->|Yes| E["Initialize Boolean mask to True"]
    E --> F{"Start date supplied?"}
    F -->|Yes| G["Apply inclusive UTC lower bound"]
    F -->|No| H{"End date supplied?"}
    G --> H
    H -->|Yes| I["Apply exclusive next UTC midnight"]
    H -->|No| J["Evaluate categorical filters"]
    I --> J
    J --> K["Severity"]
    K --> L["Service"]
    L --> M["Status"]
    M --> N["Assigned team"]
    N --> O["Combine supplied conditions with AND"]
    O --> P["Select matching rows"]
    P --> Q["Return independent DataFrame copy"]
```

## Analytics summary execution

```mermaid
flowchart TD
    A["analytics_summary()"] --> B["Selected DataFrame"]
    B --> C["calculate_kpis()"]
    B --> D["daily_trend()"]
    B --> E["count_by_severity()"]
    B --> F["service_metrics()"]
    B --> G["Group by service and title"]
    C --> H{"Resolved incidents exist?"}
    H -->|Yes| I["Compute mean resolution hours"]
    H -->|No| J["MTTR = None"]
    G --> K["Retain groups with at least two incidents"]
    K --> L["Count groups and affected incidents"]
    I --> M["Build summary dictionary"]
    J --> M
    D --> M
    E --> M
    F --> M
    L --> M
    M --> N["JSON-compatible analytics summary"]
    N --> O["KPIs"]
    N --> P["Daily trend"]
    N --> Q["Severity distribution"]
    N --> R["Service aggregates"]
    N --> S["Recurrence aggregates"]
```

## Key design decisions

- Both UTC date boundaries are inclusive. Match any selected value within
  a field and all supplied fields together. `None` leaves a field unrestricted.
  An empty collection matches no rows.
- Backlog counts Open and In Progress. P1 includes every status. Empty
  selections yield zero counts and empty groups. Without resolutions, MTTR
  is `None` in Python and `null` in JSON.
- Aggregate recurrence counts exclude IDs and titles. Descriptions, causes,
  resolution notes and extra upload columns stay out of the summary.

## Accepted limitations

- Creation filters select a cohort. They cannot reconstruct historical backlog.
  The daily trend helper omits dates with no selected incidents. The dashboard
  fills those dates with zeros when plotting a nonempty selection.
- Matching is exact and case-sensitive. A repeated symptom cannot establish
  a common cause.
- The caller supplies snapshot and filter context separately and must approve
  evidence before external use.

## Technical backlog

| ID | Priority | Follow-up |
| --- | --- | --- |
| M1 | Medium before analytics AI integration | Uploaded service names appear as summary keys. Allowlist metrics, approve or pseudonymize labels and bound outbound evidence. |
| M2 | Low | Handle pandas overflow for extreme timestamp spans or mixed precision during MTTR calculation. |
| M3 | Low | Share recurrence grouping columns and the minimum count across local and summary calculations while keeping IDs local. |
| M4 | Low | Replace the broad `dict[str, object]` summary annotation with a `TypedDict` or Pydantic model when the evidence schema stabilizes. |
