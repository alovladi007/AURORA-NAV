# One-way acoustic travel through a climate column

**How much does a constant sound speed change an inferred depth?** In the annual 1991–2020 World Ocean Atlas 2023 field at 18.5° N, 74.5° W, the model gives 661.811 ms from 0 to 1,000 m. Interpreting that time with 1,500 m/s places the endpoint at 992.72 m. Using 1,542 m/s, the rounded surface estimate, places it at 1,020.51 m. Only the interpretation changed.

These are calculations through a gridded climate normal. The 1° cell covers a wide range of water depths. A deep standard level in this cell provides no evidence of a corresponding local seabed or water clearance. The experiment has no live environmental inputs.

## Reproduce the experiment

In **GeoAntilles → Hydrography**, select Western Haiti, 1991–2020 and Annual. Under **One-way travel time** choose an experiment depth or select the graph. The experiment depth is independent of the map layer. Drag the uniform speed slider or choose the rounded surface preset. **Method and layer values** lists the inputs and individual interval times. **Calculation JSON** opens the API response through the selected level.

With the local backend running, the same calculation is available directly.

```sh
curl --fail --silent --show-error \
  'http://localhost:8000/api/v1/hydrography/travel?lat=18.5&lon=-74.5&period=1991-2020&month=0&depth_m=1000&reference_m_s=1500'
```

| Depth in the annual column | One-way time | Uniform time at 1,500 m/s | Bias at 1,500 m/s | Bias at 1,542 m/s |
| ---: | ---: | ---: | ---: | ---: |
| 100 m | 64.851 ms | 66.667 ms | −2.72 m | 0.00 m |
| 650 m | 427.264 ms | 433.333 ms | −9.10 m | +8.84 m |
| 1,000 m | 661.811 ms | 666.667 ms | −7.28 m | +20.51 m |
| 1,900 m | 1,264.818 ms | 1,266.667 ms | −2.77 m | +50.35 m |

The largest absolute shift at 1,500 m/s among the 65 standard levels in this column occurs at 650 m. The cumulative effect can shrink with depth because different layers contribute biases with opposite signs. The 100 m result in the last column rounds to zero. Display precision indicates numerical rounding only.

## Calculation

Depth `z` increases downward from the surface. Each source level needs paired analyzed temperature and practical salinity. The experiment reuses the [hydrography profile](hydrography.md) speed values, rounded to 0.001 m/s by the shared Mackenzie (1981) implementation. The supported domain is 2–30 °C, salinity 25–40 and 0–8,000 m depth. Practical salinity is a numerical approximation to the equation's salinity input. An unavailable local observation count remains distinct from an unavailable analyzed value.

For each consecutive pair of **standard** levels, interpolate slowness $s_i = 1/c_i$ linearly in depth. This makes trapezoidal integration exact for the chosen interpolant even when level spacing changes. Interval and cumulative times in seconds are

$$
\Delta t_i = (z_i-z_{i-1})\frac{s_{i-1}+s_i}{2},
\qquad t_j = \sum_{i=1}^{j} \Delta t_i.
$$

For reference speed $c_r$, the uniform model gives $t_r=z_j/c_r$. The effective speed for a complete nonzero path is $z_j/t_j$. Using the same integrated time to infer depth in a uniform medium gives

$$
\hat{z}_j=c_r t_j,\qquad b_j=\hat{z}_j-z_j=c_r(t_j-t_r).
$$

Positive bias places the endpoint deeper. Negative bias places it shallower. At 0 m the time and bias are zero and the effective speed is undefined. The browser recomputes the uniform comparison from the returned times when the reference changes. Plot lines connect discrete results at standard levels.

This assumes a static, horizontally uniform medium and a vertical one-way path. The model omits currents, lateral gradients, nonvertical paths, reflections, attenuation and scattering. The empirical speed of the mean temperature and salinity need not equal the mean speed in the evolving ocean. Differences from a homogeneous reference quantify model sensitivity, with no independent timing measurements or accuracy claim.

## Missing levels and conditional bounds

The standard depth axis comes from the selected WOA23 field. The calculation never joins two nonadjacent levels across an absent pair. If either endpoint lacks an analyzed pair or falls outside the speed model, the **whole intervening interval** is unresolved. A missing interior level usually affects both adjacent intervals. Each affected interval contributes its thickness once.

Let $D$ be cumulative unresolved thickness in metres and $T$ the sum of the resolved interval times in seconds. The lab tests the explicit assumption that all unresolved portions have speed between 1,300 and 1,800 m/s. Conditional on that assumption,

$$
T + D/1800 \le t_j \le T + D/1300.
$$

Multiplying the endpoints by $c_r$ and subtracting $z_j$ gives the depth-bias bounds. The interface rounds displayed limits outward. Once a gap occurs, later complete intervals add to both bounds but cannot restore a cumulative point estimate.

The bracket is deliberately broad. For context, independently bounding the nine polynomial terms over the supported temperature and salinity ranges and 0–5,500 m gives a loose envelope of 1,382–1,698 m/s after rounding outward. Outside the model domain the assumed bracket has **no empirical guarantee**. It gives a sensitivity interval with no statistical confidence level. It does not include errors in the resolved levels, spatial sampling, interpolation or the sound-speed model.

For a real example, request [February at 7.5° N, 83.5° W](http://localhost:8000/api/v1/hydrography/travel?lat=7.5&lon=-83.5&month=2&depth_m=1000). At 0 m and 5 m the temperatures exceed the speed equation's range. The 10 m speed is valid, leaving 10 m unresolved above it. Through 1,000 m the conditional time interval is approximately 667.628–669.765 ms. The point estimate stays null.

## API contract

`GET /api/v1/hydrography/travel` accepts the same `lat`, `lon`, `period` and `month` as `/hydrography/profile`. By default it uses the annual 1991–2020 field. Optional `depth_m` selects an exact positive standard depth. Omitting it returns results through the deepest paired level. Optional `reference_m_s` accepts finite values from 1,300 to 1,800, default 1,500.

| Field | Interpretation |
| --- | --- |
| `requested_lat`, `requested_lon`, `lat`, `lon`, `distance_km` | Requested coordinates and nearest wet cell, subject to the parent atlas coverage and 120 km limit. The cell can be across land. |
| `source_url`, `sha256`, `period`, `month` | NOAA source and local field identity. Match the checksum to `/api/v1/hydrography/provenance` for original archive URLs and checksums. |
| `levels` | Ordered calculation rows including the surface. The final row gives the requested endpoint. |
| `paired`, `sound_speed_m_s` | Whether the standard level has both analyzed values and the speed if within model range. |
| `interval`, `interval_ms` | The layer directly above each row. Status is `surface`, `resolved`, `missing_pair` or `outside_model`. A gap has null interval time. |
| `unresolved_m`, `min_time_ms`, `max_time_ms` | Cumulative unresolved thickness and conditional limits. For a complete path both limits equal the modeled time. |
| `one_way_ms`, `effective_speed_m_s`, `inferred_depth_m`, `bias_m` | Cumulative point values. All are null below any unresolved interval. |
| `uniform_time_ms`, `min_bias_m`, `max_bias_m` | Reference time and conditional bias limits for the same endpoint. |

Unsupported locations, periods, levels, surface-only columns and attempts below local coverage return HTTP 404. Invalid input ranges return 422. A missing or corrupt release returns 503. No request downloads or writes archive records.

## Data and verification

The source is Reagan et al. (2023), [NOAA World Ocean Atlas 2023](https://doi.org/10.25921/va26-hv25), [NCEI Accession 0270533](https://www.ncei.noaa.gov/archive/accession/0270533). See the [regional subset, processing and provenance](hydrography.md) and the [National Physical Laboratory's sound-speed equations](https://resource.npl.co.uk/acoustics/techguides/soundseawater/underlying-phys.html). The travel-time calculations are derived locally by AURORA-NAV.

From `backend/`, run `OPENBLAS_NUM_THREADS=1 python -m pytest -o addopts= -q tests/test_travel.py`. Tests include exact analytical integrals, irregular spacing, missing adjacent pairs, comparison with an independent weighted sum of the western Haiti profile and real tropical temperatures outside the supported range.
