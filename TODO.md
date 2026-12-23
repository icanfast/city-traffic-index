# Belgrade Traffic TODOs

- [ ] Review the snow-depth archive after a couple of weeks. Compare signed forecast errors during falling snow, lingering snow cover, and dry periods.
- [ ] Evaluate a decaying same-time baseline once there are enough weeks of observations.

- [x] 2027-01-21 - Forecast review completed early on 2026-12-23. All four horizons for cars and bus corridors now use 13-feature XGBoost models to predict the deviation from the five-week historical average. Adding that deviation to the baseline replaces the fixed blending weights.

## Weather probe archive

The hourly archive is at `weather/open-meteo/belgrade-probes/v1/YYYY-MM-DD/` in the `traffic-index-data` R2 bucket. It records the centre, Bežanijska Kosa, Borča, and Kumodraž. Each snapshot retains the request locations, returned grid locations, elevation, fetch time, units, and the provider's current and hourly values.

`snow_depth` is estimated ground cover in metres. `snowfall` is new snow in centimetres over the sampling interval. Hourly forecasts from successive snapshots overlap. For model evaluation, use only a snapshot available by the forecast issue time.
