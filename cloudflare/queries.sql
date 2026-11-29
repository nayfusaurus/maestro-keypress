-- SPDX-License-Identifier: MPL-2.0
-- Active installations by version during the last 30 UTC days.
SELECT version, count(DISTINCT installation) AS active_installations
FROM daily WHERE day >= date('now','-29 days') GROUP BY version;

-- Playback attempts and sessions with input failures by version and layout.
SELECT version, g.key AS game_layout,
       sum(coalesce(json_extract(g.value,'$.attempt'),0)) AS attempts,
       sum(coalesce(json_extract(g.value,'$.input_failure'),0)) AS failures
FROM daily, json_each(groups_json) AS g GROUP BY version, g.key;

-- Seven-day activation and return rates for cohorts with complete observation.
WITH days AS (
  SELECT installation, day,
         max(EXISTS (SELECT 1 FROM json_each(groups_json) AS g
                     WHERE json_extract(g.value,'$.started') > 0)) AS played
  FROM daily GROUP BY installation, day
), cohorts AS (
  SELECT installation, min(day) AS first_seen,
         min(CASE WHEN played THEN day END) AS first_play
  FROM days GROUP BY installation
)
SELECT
  avg(CASE WHEN first_seen <= date('now','-7 days')
           THEN CASE WHEN first_play < date(first_seen,'+7 days') THEN 1.0 ELSE 0 END END)
    AS seven_day_activation,
  avg(CASE WHEN first_play <= date('now','-8 days')
           THEN EXISTS (SELECT 1 FROM days d WHERE d.installation=c.installation
                        AND played AND day > first_play AND day <= date(first_play,'+7 days')) END)
    AS seven_day_return
FROM cohorts AS c;


-- Games and key sets actually played in the last 30 UTC days.
-- One installation can play several layouts; count game reach independently.
WITH plays AS (
  SELECT installation, substr(g.key,1,instr(g.key,'/')-1) AS game, g.key AS layout,
         json_extract(g.value,'$.started') AS starts
  FROM daily, json_each(groups_json) AS g WHERE day >= date('now','-29 days')
)
SELECT 'game' AS scope, game AS name, count(DISTINCT installation) AS installations, sum(starts) AS starts
FROM plays WHERE starts > 0 GROUP BY game
UNION ALL
SELECT 'layout', layout, count(DISTINCT installation), sum(starts)
FROM plays WHERE starts > 0 GROUP BY layout ORDER BY scope, installations DESC, starts DESC;

-- Accepted play attempts by source; includes installations using multiple sources.
SELECT c.key AS source, sum(c.value) AS attempts, count(DISTINCT installation) AS installations
FROM daily, json_each(groups_json) g, json_each(g.value) c
WHERE day >= date('now','-29 days') AND c.key IN ('double_click','play_button','hotkey')
AND c.value > 0 GROUP BY c.key ORDER BY attempts DESC;

-- One most recent observed preference per reporting installation in the last 30 days.
-- On a same-day version tie, use the last inserted version row.
WITH recent AS (
  SELECT device, row_number() OVER (PARTITION BY installation ORDER BY day DESC, rowid DESC) AS rank
  FROM daily WHERE day >= date('now','-29 days') AND json_type(device,'$.preferences')='object'
)
SELECT p.key AS setting, p.value AS choice, count(*) AS installations
FROM recent, json_each(device,'$.preferences') p WHERE rank=1
GROUP BY p.key, p.value ORDER BY setting, installations DESC;

-- Button clicks, app sessions and diagnostic counts. Installations count once per metric.
SELECT a.key AS metric, sum(a.value) AS total, count(DISTINCT installation) AS installations
FROM daily, json_each(device,'$.activity') a
WHERE day >= date('now','-29 days') AND a.value > 0
GROUP BY a.key ORDER BY metric;

-- Errors per normally closed reporting session, including sessions with zero errors.
SELECT 1.0 * sum(coalesce(json_extract(device,'$.activity.closed_session_errors'),0)) /
  nullif(sum(coalesce(json_extract(device,'$.activity.sessions_zero'),0)
    + coalesce(json_extract(device,'$.activity.sessions_one'),0)
    + coalesce(json_extract(device,'$.activity.sessions_two_to_four'),0)
    + coalesce(json_extract(device,'$.activity.sessions_five_plus'),0)),0) AS errors_per_closed_session
FROM daily WHERE day >= date('now','-29 days');

-- Note preview at the time of an accepted play attempt.
SELECT c.key AS note_preview, sum(c.value) AS attempts, count(DISTINCT installation) AS installations
FROM daily, json_each(groups_json) g, json_each(g.value) c
WHERE day >= date('now','-29 days') AND c.key IN ('preview_on','preview_off') AND c.value > 0
GROUP BY c.key;
