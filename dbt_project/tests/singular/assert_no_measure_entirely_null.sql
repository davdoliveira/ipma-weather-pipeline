-- Apanha mudanças silenciosas no formato da API: se um campo for renomeado, o `try_cast` converte tudo
-- em NULL sem dar erro. Uma medida que esteja NULL em TODAS as linhas é quase de certeza um erro nos dados.
select *
from (
    select
        count(*)             as linhas,
        count(t_min)         as t_min,
        count(t_max)         as t_max,
        count(precip_prob_pct) as precip_prob_pct,
        count(weather_type_id) as weather_type_id,
        count(wind_class)    as wind_class
    from {{ ref('fact_forecast_daily') }}
)
where linhas > 0
  and (t_min = 0 or t_max = 0 or precip_prob_pct = 0 or weather_type_id = 0 or wind_class = 0)
