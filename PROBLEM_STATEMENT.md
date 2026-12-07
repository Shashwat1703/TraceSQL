# TraceSQL problem statement

The project owner validates complex analytical SQL with joins, nested subqueries, aggregations, window functions, and business rules. When rows disappear, duplicate, or contribute to incorrect metrics, the owner often has to split the script, execute pieces independently, and compare intermediate results. Repeating those steps takes time and creates opportunities for errors.

The initial target users are SQL validation professionals and analysts who troubleshoot complex analytical queries. The owner's workflow is the starting point. The needs of other users still need investigation.

## Initial product vision

TraceSQL is envisioned as a SQL debugging workbench with two user-selectable modes.

| Proposed mode | Intended workflow |
| --- | --- |
| Static SQL X-Ray | Provide a SQL script without data. TraceSQL would flag possible SQL problems and explain what to investigate. |
| Data-Backed SQL Debugger | Provide a SQL script. TraceSQL would identify the required physical source tables, request corresponding data extracts, and investigate how supported operations affect the data. |

Databricks SQL is the owner's primary target. The product should clearly distinguish possible issues inferred from the script from findings supported by supplied data.

## Unverified objectives and open questions

- Which debugging cases cause enough rework to prioritize, and how should improvement be measured?
- Which Databricks SQL constructs would need support first? The constructs above describe the owner's work and do not define a supported feature list.
- Can TraceSQL reliably identify physical source tables in representative scripts? What extract formats and sizes would be feasible?
- What evidence should support a data-backed finding, and how should the workbench communicate uncertainty or unsupported cases?
- What security requirements should govern handling of SQL scripts and data extracts?

Requirements, feasibility, architecture, technology choices, and implementation priorities remain open for Understand and Plan.
