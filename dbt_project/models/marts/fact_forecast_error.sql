-- Quão boa foi a previsão? Compara a previsão (cada instantâneo) com o que a estação mais próxima mediu.
-- Grain: igual ao de fact_forecast_daily, mas só para dias já completos nas observações.
-- Erro = previsto - observado (positivo: a previsão foi alta demais).
with observed_daily as (
    select
        station_id,
        cast(observed_at as date)  as observed_date,
        count(temperature_c)       as n_readings,
        max(temperature_c)         as t_max_observed,
        min(temperature_c)         as t_min_observed
    from {{ ref('fact_observation_hourly') }}
    group by 1, 2
    having count(temperature_c) >= {{ var('min_readings_per_day') }}
)

select
    f.location_id,
    b.station_id,
    b.distance_km,
    f.forecast_date,
    f.data_update,
    f.horizon_days,
    f.t_max                       as t_max_forecast,
    o.t_max_observed,
    f.t_max - o.t_max_observed    as t_max_error,
    f.t_min                       as t_min_forecast,
    o.t_min_observed,
    f.t_min - o.t_min_observed    as t_min_error,
    o.n_readings
from {{ ref('fact_forecast_daily') }} f
inner join {{ ref('bridge_location_station') }} b on b.location_id = f.location_id
inner join observed_daily o on o.station_id = b.station_id and o.observed_date = f.forecast_date
