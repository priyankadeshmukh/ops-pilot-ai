# Data loader low-level design

## Responsibilities

[`src/data_loader.py`](../src/data_loader.py) applies the [CSV requirements](requirements.md)
to the bundled file or an upload. It returns a complete, validated pandas
DataFrame for [analytics](analytics_design.md) or reports errors to the caller.

## Function-level summary

| Component | Input | Responsibility and output |
| --- | --- | --- |
| `load_incidents()` | Optional binary or text stream and snapshot date | Select the source, check the date and return validated records. |
| `_read_csv()` | Bytes or text | Check UTF-8, headers, all 12 required columns and record widths. Return a string-valued DataFrame. |
| `_validate()` | Working DataFrame and snapshot date | Validate fields and lifecycle rules, converting timestamps to UTC in place. |
| `report()` | Boolean mask, field and message | Append each matching record's error to the enclosing validation list. |
| `IncidentValidationError` | Error message | Identify a correctable input problem, including row and field where applicable. |

## End-to-end validation

```mermaid
flowchart TD
    A["load_incidents()"] --> B{"Uploaded file?"}
    B -->|No| C["Use default CSV and fixed snapshot"]
    B -->|Yes| D["Require explicit snapshot date"]
    C --> E["Read file contents"]
    D --> E
    E --> F["_read_csv()"]
    F --> G["Validate UTF-8 encoding"]
    G --> H["Validate headers and record widths"]
    H --> I["Create pandas DataFrame"]
    I --> J["_validate()"]
    J --> K["Validate mandatory fields"]
    K --> L["Validate IDs, severity and status"]
    L --> M["Parse UTC timestamps"]
    M --> N["Validate snapshot and lifecycle rules"]
    N --> O{"Field errors?"}
    O -->|Yes| P["Raise IncidentValidationError"]
    O -->|No| Q["Return validated DataFrame"]
    C -. Conflicting date .-> P
    D -. Invalid snapshot .-> P
    E -. Read failure .-> P
    G -. Invalid encoding .-> P
    H -. Invalid structure .-> P
```

## Key design decisions

- The default snapshot is December 13, 2026. Uploads require a calendar date.
  Creation and resolution must fall before the next UTC midnight.
- Structural errors stop parsing before pandas can pad rows or infer an index.
  Field errors are collected together. The header is logical record 1, even
  when later records contain quoted line breaks.
- Reading text first preserves leading zeros, literal `NA`, extra columns and
  row order. Invalid records reject the whole file.
- Resolved incidents require a cause, notes and a resolution after creation.
  Unresolved incidents may have a known cause but require blank resolution
  times and notes. Blank resolution times become pandas `NaT`.

## Accepted limitations

- The loader reads the whole file into memory and parses it twice.
- IDs, severity and status use exact comparisons. Timestamps require explicit
  UTC (`Z` or `+00:00`) and seconds, with up to nine fractional digits.
- Week 1 permits only synthetic or approved non-confidential data. Validation
  cannot determine confidentiality or verify the accuracy of incident text.
