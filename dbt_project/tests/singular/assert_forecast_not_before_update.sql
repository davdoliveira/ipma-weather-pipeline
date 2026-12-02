-- Uma previsão não pode ser para um dia anterior ao da própria atualização.
select * from {{ ref('fact_forecast_daily') }}
where horizon_days < 0
