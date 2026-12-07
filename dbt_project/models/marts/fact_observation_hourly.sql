-- Grain: uma estação x uma hora.
select
    station_id,
    observed_at,
    temperature_c,
    humidity_pct,
    pressure_hpa,
    precip_mm,
    wind_speed_kmh,
    radiation
from {{ ref('stg_ipma__observations') }}
