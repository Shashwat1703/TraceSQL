"""Synthetic SQL and hand-labelled populations for the planner experiment."""

from decimal import Decimal as D

from tracesql.native_report import Column
from tracesql.native_snapshot import Snapshot, TypedRelation


def relation(name, fields, rows):
    return TypedRelation(name, tuple(Column(col, kind) for col, kind in fields), tuple(rows))


TEXT = "VARCHAR"
MONEY = "DECIMAL(12,2)"
TOTAL = "DECIMAL(38,2)"
CHAIN_DATA = Snapshot("chain", "Synthetic sales and customer rows", (
    relation("customers", (("customer_id", TEXT), ("territory", TEXT), ("status", TEXT)), (
        ("C1", "North", "Active"), ("C1", "North", "Active"), ("C2", "South", "Inactive"),
        ("C3", "South", "Active"), (None, "North", "Active"),
    )),
    relation("sales", (("transaction_id", TEXT), ("customer_id", TEXT), ("amount", MONEY)), (
        ("T1", "C1", D("10.00")), ("T2", "C2", D("20.00")), ("T3", "C3", D("5.00")),
        ("T4", None, D("7.00")), ("T5", "C9", D("9.00")),
    )),
), "complete")
CHAIN = """
WITH active AS (
    SELECT customer_id, territory FROM customers WHERE status = 'Active'
), mapped AS (
    SELECT s.transaction_id, c.territory, s.amount
    FROM sales s INNER JOIN active c ON s.customer_id = c.customer_id
), totals AS (
    SELECT territory, SUM(amount) AS total FROM mapped GROUP BY territory
)
SELECT territory, total FROM totals
"""
CHAIN_OUTPUTS = {
    "active": (("C1", "North"), ("C1", "North"), ("C3", "South"), (None, "North")),
    "mapped": (("T1", "North", D("10.00")), ("T1", "North", D("10.00")), ("T3", "South", D("5.00"))),
    "totals": (("North", D("20.00")), ("South", D("5.00"))),
}
CHAIN_REF = """
SELECT c.territory, SUM(s.amount) AS total
FROM customers c, sales s
WHERE c.status = 'Active' AND c.customer_id = s.customer_id
GROUP BY c.territory
"""
BRANCH = """
WITH shared(cid, label) AS (
    SELECT customer_id, territory FROM customers WHERE status = 'Active'
), northern AS (SELECT cid FROM shared WHERE label = 'North'),
southern AS (SELECT cid FROM shared WHERE label = 'South'),
unused AS (SELECT transaction_id FROM sales),
paired AS (
    SELECT n.cid, s.cid AS other FROM northern n LEFT JOIN southern s ON n.cid = s.cid
)
SELECT cid, other FROM paired
"""
BRANCH_OUTPUTS = {
    "shared": CHAIN_OUTPUTS["active"],
    "northern": (("C1",), ("C1",), (None,)),
    "southern": (("C3",),),
    "paired": (("C1", None), ("C1", None), (None, None)),
}
BRANCH_REF = """
SELECT n.customer_id AS cid,
       (SELECT s.customer_id FROM customers s WHERE s.territory = 'South'
        AND s.status = 'Active' AND s.customer_id = n.customer_id) AS other
FROM customers n WHERE n.territory = 'North' AND n.status = 'Active'
"""

JOIN_DATA = Snapshot("joins", "Synthetic deliveries, tags and permits", (
    relation("deliveries", (("delivery", TEXT), ("tag", TEXT), ("zone", TEXT), ("amount", MONEY)), (
        ("A", "t1", "z1", D("10.00")), ("B", "t2", "z2", D("20.00")),
        ("C", "t3", "z1", D("5.00")), ("D", None, "z1", D("7.00")),
        (None, "t1", "z1", D("2.00")), ("E", "t4", None, D("3.00")),
        ("F", "t3", "z1", D("1.00")), ("F", "t3", "z1", D("1.00")),
    )),
    relation("tags", (("tag", TEXT), ("flag", TEXT)), (
        ("t1", "Y"), ("t1", "N"), ("t2", "Y"), ("t3", "Y"), (None, "Y"),
    )),
    relation("permits", (("zone", TEXT),), (("z1",), (None,))),
), "complete")
JOIN = """
SELECT d.zone, SUM(d.amount) AS total
FROM deliveries d LEFT JOIN tags t ON d.tag = t.tag
INNER JOIN permits p ON d.zone = p.zone
WHERE t.flag = 'Y'
GROUP BY d.zone
"""
JOIN_REF = """
SELECT zone, SUM(amount) AS total FROM deliveries
WHERE EXISTS (SELECT 1 FROM permits p WHERE p.zone = deliveries.zone)
AND EXISTS (SELECT 1 FROM tags t WHERE t.tag = deliveries.tag AND t.flag = 'Y')
GROUP BY zone
"""
# Per source occurrence. Real partner rows for A and NULL add one each at join 1.
# B and E drop at join 2, returning to the input row count. D has UNKNOWN at WHERE.
JOIN_KEYS = (
    {"A": 1, "B": 1, "C": 1, "D": 1, None: 1, "E": 1, "F": 2},
    {"A": 2, "B": 1, "C": 1, "D": 1, None: 2, "E": 1, "F": 2},
    {"A": 2, "C": 1, "D": 1, None: 2, "F": 2},
    {"A": 1, "C": 1, None: 1, "F": 2},
)

GRAIN_DATA = Snapshot("grain", "Synthetic quarter, entity and product transactions", (
    relation("ledger", (("quarter", TEXT), ("entity_id", TEXT), ("product_id", TEXT),
                        ("channel", TEXT), ("cohort", TEXT), ("amount", MONEY)), (
        ("Q1", "E1", "P1", "Web", "Main", D("4.00")),
        ("Q1", "E1", "P1", "Desk", "Main", D("6.00")),
        ("Q1", "E1", "P2", "Desk", "Main", D("5.00")),
        ("Q1", "E2", None, "Desk", "Other", D("7.00")),
        ("Q1", "E2", None, "Web", "Other", D("3.00")),
    )),
), "partial")
GRAIN = ("quarter", "entity_id", "product_id")

ENTERPRISE_DATA = Snapshot("enterprise", "Synthetic posted ledger, product flags and approvals", (
    relation("ledger", (("id", TEXT), ("quarter", TEXT), ("entity", TEXT), ("product", TEXT),
                        ("amount", MONEY), ("state", TEXT)), (
        ("L1", "Q1", "E1", "P1", D("10.00"), "posted"), ("L2", "Q1", "E2", "P2", D("20.00"), "posted"),
        ("L3", "Q1", "E1", "P3", D("5.00"), "posted"), ("L4", "Q1", "E1", "P4", D("7.00"), "posted"),
        ("L5", "Q1", "E1", "P1", D("100.00"), "draft"), ("L6", "Q1", "E1", "P5", None, "posted"),
        ("L7", "Q1", "E1", None, D("3.00"), "posted"),
    )),
    relation("product_map", (("sku", TEXT), ("flag", TEXT)), (
        ("P1", "Y"), ("P1", "N"), ("P2", "Y"), ("P3", "Y"), ("P5", "Y"), (None, "Y"),
    )),
    relation("approvals", (("entity", TEXT), ("decision", TEXT)), (("E1", "yes"), ("E2", "no"))),
), "complete")
ENTERPRISE = """
WITH posted AS (
    SELECT id, quarter, entity, product, amount FROM ledger WHERE state = 'posted'
), catalog AS (
    SELECT sku, flag FROM product_map
), mapped AS (
    SELECT s.id, s.quarter, s.entity, s.product, s.amount, c.flag
    FROM posted s LEFT JOIN catalog c ON s.product = c.sku
), eligible AS (
    SELECT entity FROM approvals WHERE decision = 'yes'
), permitted AS (
    SELECT m.id, m.quarter, m.entity, m.product, m.amount, m.flag
    FROM mapped m INNER JOIN eligible e ON m.entity = e.entity
), filtered AS (
    SELECT id, quarter, entity, product, amount FROM permitted WHERE flag = 'Y'
)
SELECT quarter, entity, product, SUM(amount) AS total
FROM filtered GROUP BY quarter, entity, product
"""
ENTERPRISE_OUTPUTS = {
    "posted": (
        ("L1", "Q1", "E1", "P1", D("10.00")), ("L2", "Q1", "E2", "P2", D("20.00")),
        ("L3", "Q1", "E1", "P3", D("5.00")), ("L4", "Q1", "E1", "P4", D("7.00")),
        ("L6", "Q1", "E1", "P5", None), ("L7", "Q1", "E1", None, D("3.00")),
    ),
    "catalog": (("P1", "Y"), ("P1", "N"), ("P2", "Y"), ("P3", "Y"), ("P5", "Y"), (None, "Y")),
    "mapped": (
        ("L1", "Q1", "E1", "P1", D("10.00"), "Y"), ("L1", "Q1", "E1", "P1", D("10.00"), "N"),
        ("L2", "Q1", "E2", "P2", D("20.00"), "Y"), ("L3", "Q1", "E1", "P3", D("5.00"), "Y"),
        ("L4", "Q1", "E1", "P4", D("7.00"), None), ("L6", "Q1", "E1", "P5", None, "Y"),
        ("L7", "Q1", "E1", None, D("3.00"), None),
    ),
    "eligible": (("E1",),),
    "permitted": (
        ("L1", "Q1", "E1", "P1", D("10.00"), "Y"), ("L1", "Q1", "E1", "P1", D("10.00"), "N"),
        ("L3", "Q1", "E1", "P3", D("5.00"), "Y"), ("L4", "Q1", "E1", "P4", D("7.00"), None),
        ("L6", "Q1", "E1", "P5", None, "Y"), ("L7", "Q1", "E1", None, D("3.00"), None),
    ),
    "filtered": (
        ("L1", "Q1", "E1", "P1", D("10.00")), ("L3", "Q1", "E1", "P3", D("5.00")),
        ("L6", "Q1", "E1", "P5", None),
    ),
    "output": (("Q1", "E1", "P1", D("10.00")), ("Q1", "E1", "P3", D("5.00")), ("Q1", "E1", "P5", None)),
}
ENTERPRISE_REF = """
SELECT l.quarter, l.entity, l.product, SUM(l.amount) AS total
FROM ledger l, product_map p
WHERE l.product = p.sku AND p.flag = 'Y' AND l.state = 'posted'
AND EXISTS (SELECT 1 FROM approvals a WHERE a.entity = l.entity AND a.decision = 'yes')
GROUP BY l.quarter, l.entity, l.product
"""
