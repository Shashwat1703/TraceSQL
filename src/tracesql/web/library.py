"""Problem statements and learning objectives for the synthetic examples."""

LIVE_STATIC = {
    "simple": (
        "Sales by territory",
        "A sales rollup uses a LEFT JOIN, then filters on customer status in WHERE.",
        "Find the predicate that can remove unmatched sales and follow it back to the SQL.",
    ),
    "parcel-scorecard": (
        "Parcel scorecard",
        "A two-statement scorecard uses a chain of CTEs and an unresolved policy input.",
        "Trace dependencies and identify which findings survive the coverage gap.",
    ),
}

STORED_STATIC = {
    "completed": "Identify the wildcard finding and what you would verify against the input schema.",
    "incomplete": "Find the NULL comparison and use Coverage to see which checks the template blocks.",
    "rejected": "Find the statement limit in Coverage and distinguish a rejected input from a completed check.",
}

DEBUGGER_LESSONS = {
    "native": (
        "A missing customer mapping and a duplicate mapping leave the JOIN row count unchanged.",
        "Use Business Keys and the comparator waterfall to trace the lost and repeated contributions.",
    ),
    "csv-native": (
        "A monthly sales rollup differs from its supplied reference after joining two CSV files.",
        "Check typed CSV ingestion and trace the reported total difference to individual transactions.",
    ),
    "generalized": (
        "A daily sales rollup joins a mapping that drops one transaction and repeats another.",
        "Follow the CTE checkpoints and assess uniqueness at the date, product and territory grain.",
    ),
    "enterprise": (
        "A synthetic ledger passes through six CTEs with product mappings, approvals and filters.",
        "Track row changes across INNER and LEFT JOINs and check the quarter, entity and product grain.",
    ),
}
