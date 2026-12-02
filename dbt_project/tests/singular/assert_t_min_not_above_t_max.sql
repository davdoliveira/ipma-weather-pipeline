-- Uma previsão com mínima acima da máxima é um erro nos dados.
select * from {{ ref('fact_forecast_daily') }}
where t_min > t_max
