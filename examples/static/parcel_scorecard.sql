-- Synthetic parcel-network quality report.
-- Amounts are invented units. Effective intervals are half-open.
WITH parcel_events AS (
    SELECT
        p.parcel_id,
        p.service_code,
        p.route_id,
        p.created_at,
        CAST(date_trunc('DAY', p.created_at) AS DATE) AS event_day,
        dateadd(DAY, 1, p.promise_at) AS grace_end,
        p.destination_zone,
        try_cast(p.declared_units AS DECIMAL(12, 2)) AS declared_units
    FROM logistics.parcels AS p
    WHERE p.created_at >= :period_start
),
scan_candidates AS (
    SELECT
        s.parcel_id,
        s.scan_id,
        s.scanned_at,
        s.state,
        s.site_id,
        row_number() OVER (
            PARTITION BY s.parcel_id
            ORDER BY s.scanned_at DESC, s.scan_id DESC
        ) AS scan_rank
    FROM logistics.scan_events AS s
    JOIN parcel_events AS p
        ON p.parcel_id = s.parcel_id
    WHERE s.scanned_at >= p.created_at
),
latest_scan AS (
    SELECT
        sc.parcel_id,
        sc.scanned_at,
        sc.state,
        sc.site_id
    FROM scan_candidates AS sc
    WHERE sc.scan_rank = 1
),
service_rules AS (
    SELECT
        r.service_code,
        r.destination_zone,
        r.effective_from,
        r.effective_until,
        r.service_band,
        r.unit_factor
    FROM reference.service_history AS r
    WHERE r.rule_status = 'approved'
),
parcel_outcomes AS (
    SELECT
        p.parcel_id,
        p.route_id,
        p.event_day,
        p.destination_zone,
        ls.site_id,
        COALESCE(sr.service_band, 'unclassified') AS service_band,
        CASE
            WHEN ls.parcel_id IS NULL THEN 'missing scan'
            WHEN ls.state = 'delivered' AND ls.scanned_at <= p.grace_end THEN 'on time'
            WHEN ls.state = 'delivered' THEN 'late'
            ELSE 'open'
        END AS outcome,
        p.declared_units
    FROM parcel_events AS p
    LEFT JOIN latest_scan AS ls
        ON ls.parcel_id = p.parcel_id
    LEFT JOIN service_rules AS sr
        ON sr.service_code = p.service_code
       AND sr.destination_zone = p.destination_zone
       AND p.created_at >= sr.effective_from
       AND (p.created_at < sr.effective_until OR sr.effective_until IS NULL)
),
eligible_outcomes AS (
    SELECT
        o.parcel_id,
        o.route_id,
        o.event_day,
        o.destination_zone,
        o.service_band,
        o.outcome,
        o.declared_units
    FROM parcel_outcomes AS o
    WHERE EXISTS (
        SELECT 1
        FROM compliance.eligibility AS e
        WHERE e.parcel_id = o.parcel_id
          AND e.eligible_from <= o.event_day
    )
),
inspected AS (
    SELECT
        o.parcel_id,
        o.event_day,
        sc.check_code
    FROM parcel_outcomes AS o
    LEFT JOIN compliance.site_checks AS sc
        ON sc.site_id = o.site_id
       AND sc.check_day = o.event_day
    WHERE sc.result = 'pass'
),
daily_routes AS (
    SELECT
        o.route_id,
        o.event_day,
        o.service_band,
        COUNT(o.parcel_id) AS parcel_count,
        SUM(o.declared_units) AS measured_units,
        SUM(CASE WHEN o.outcome = 'late' THEN 1 ELSE 0 END) AS late_count
    FROM eligible_outcomes AS o
    GROUP BY
        o.route_id,
        o.event_day,
        o.service_band
),
allocation_labels AS (
    SELECT
        a.route_id,
        a.allocation_team,
        a.effective_day,
        a.retired_day
    FROM reference.route_allocations AS a
    WHERE a.active_flag = TRUE
),
labelled_route_units AS (
    SELECT
        d.event_day,
        d.service_band,
        SUM(d.measured_units) AS allocated_units
    FROM daily_routes AS d
    INNER JOIN allocation_labels AS a
        ON a.route_id = d.route_id
    GROUP BY
        d.event_day,
        d.service_band
),
audit_inputs AS (
    SELECT
        i.parcel_id,
        i.event_day,
        'inspection' AS audit_type
    FROM inspected AS i

    UNION ALL

    SELECT
        h.parcel_id,
        h.event_day,
        'manual hold' AS audit_type
    FROM compliance.manual_holds AS h
    WHERE h.approved_flag = TRUE
),
audit_summary AS (
    SELECT
        a.event_day,
        COUNT(DISTINCT a.parcel_id) AS audited_parcels,
        count_if(a.audit_type = 'manual hold') AS manual_holds
    FROM audit_inputs AS a
    GROUP BY a.event_day
),
daily_cards AS (
    SELECT
        r.event_day,
        r.service_band,
        r.allocated_units,
        a.audited_parcels,
        a.manual_holds,
        DENSE_RANK() OVER (
            PARTITION BY r.event_day
            ORDER BY r.allocated_units DESC
        ) AS band_rank
    FROM labelled_route_units AS r
    LEFT JOIN audit_summary AS a
        ON a.event_day = r.event_day
),
policy_baseline AS (
    SELECT
        t.day_key AS event_day,
        t.behavior_code AS service_band,
        t.unit_goal
    FROM policy_{paramregion}.${paramdbname}.{{policy_targets}} AS t
),
report_cutoff AS (
    SELECT
        c.event_day,
        c.service_band,
        c.target_group
    FROM reference.reporting_calendar AS c
    WHERE c.is_closed = TRUE
)
SELECT
    cards.event_day,
    cards.service_band,
    cut.target_group,
    cards.allocated_units,
    p.unit_goal,
    cards.audited_parcels,
    cards.manual_holds,
    CASE
        WHEN p.unit_goal IS NULL THEN 'missing target'
        WHEN cards.allocated_units >= p.unit_goal THEN 'goal reached'
        ELSE 'below goal'
    END AS goal_result
FROM (
    SELECT
        c.event_day,
        c.service_band,
        c.allocated_units,
        c.audited_parcels,
        c.manual_holds
    FROM daily_cards AS c
    WHERE c.band_rank <= 3
) AS cards
INNER JOIN report_cutoff AS cut
    ON cut.event_day = cards.event_day
   AND cut.service_band = cards.service_band
LEFT JOIN policy_baseline AS p
    ON p.event_day = cards.event_day
   AND p.service_band = cards.service_band;

-- A separate scorecard has no dependency on the missing policy relation.
SELECT
    sites.*,
    'yard; inventory' AS report_label,
    sites.processed_units / sites.open_days AS units_per_open_day,
    sites.processed_units / NULLIF(sites.open_days, 0) AS guarded_rate,
    sites.closed_day = NULL AS legacy_missing_day,
    sites.zone NOT IN ('retired', NULL) AS legacy_zone_check
FROM reference.yard_directory AS sites
WHERE sites.enabled = TRUE;
