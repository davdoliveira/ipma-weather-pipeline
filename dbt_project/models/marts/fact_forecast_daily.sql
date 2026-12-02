-- Grain: um local x um dia previsto x um instantâneo (data_update) da previsão.
-- Guardar todos os instantâneos permite estudar como a previsão muda à medida que o dia se aproxima.
select
    location_id,
    forecast_date,
    data_update,
    cast(strftime(forecast_date, '%Y%m%d') as integer)                    as date_key,
    weather_type_id,
    t_min,
    t_max,
    t_max - t_min                                                         as t_range,
    precip_prob_pct,
    wind_class,
    date_diff('day', cast(data_update as date), forecast_date)            as horizon_days
from {{ ref('stg_ipma__forecast_daily') }}
