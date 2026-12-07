-- Observações horárias. Formato da API: {"<hora>": {"<id estação>": {medições}}}.
-- A hora vem em UTC (assunção a confirmar; ver README).
with src as (
    select fetched_at, payload
    from {{ source('raw', 'ipma_payloads') }}
    where source = 'observations'
),

by_time as (
    select fetched_at, unnest(map_entries(cast(payload as map(varchar, json)))) as t
    from src
),

by_station as (
    select fetched_at, t.key as observed_at_txt, unnest(map_entries(cast(t.value as map(varchar, json)))) as s
    from by_time
),

typed as (
    select
        try_cast(s.key as integer)                                                      as station_id,
        try_cast(observed_at_txt as timestamp)                                          as observed_at,
        {{ missing_to_null("json_extract_string(s.value, '$.temperatura')") }}          as temperature_c,
        {{ missing_to_null("json_extract_string(s.value, '$.humidade')") }}             as humidity_pct,
        {{ missing_to_null("json_extract_string(s.value, '$.pressao')") }}              as pressure_hpa,
        {{ missing_to_null("json_extract_string(s.value, '$.precAcumulada')") }}        as precip_mm,
        {{ missing_to_null("json_extract_string(s.value, '$.intensidadeVentoKM')") }}   as wind_speed_kmh,
        {{ missing_to_null("json_extract_string(s.value, '$.radiacao')") }}             as radiation,
        fetched_at
    from by_station
    -- estações sem dados chegam como null
    where cast(s.value as varchar) <> 'null'
)

select * from typed
-- as recolhas sobrepõem-se (janela de 24 h, 2x por dia): fica a mais recente para cada estação e hora
qualify row_number() over (partition by station_id, observed_at order by fetched_at desc) = 1
