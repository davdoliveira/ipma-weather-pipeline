-- A probabilidade de precipitação é uma percentagem (valores em falta são NULL e não contam).
select * from {{ ref('fact_forecast_daily') }}
where precip_prob_pct is not null
  and precip_prob_pct not between 0 and 100
