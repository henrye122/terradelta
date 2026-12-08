# Where interpretation can fail

| Issue | Consequence and diagnostic |
|---|---|
| Cloud, cirrus, smoke, terrain shadow | Optical observations can be absent or spectrally dark. Inspect SCL, true color and common coverage. A warning appears below 70% valid coverage. |
| Scene classification | Classes 0,1,3,7,8,9,10,11 are excluded by default. Class 2 has been used for dark areas or topographic shadows depending on processing period and can be ambiguous. Add 2 to exclude_scl to test sensitivity. Classes 4,5,6 remain eligible. |
| Mixed pixels, turbid water, vegetation | Water under canopy or within a 20 m land-water mixture can fall below the threshold. A dry dark surface can cross it. |
| Time mismatch | Before water may be residual floodwater. Optical and radar delineation dates can differ by hours or days. Report acquisition timestamps and lag. |
| Grid and shoreline | Reprojection and residual misregistration can produce thin gain/loss pairs. Inspect stable high-contrast boundaries and georeferencing. Compare results at a defensible native resolution. |
| Spatial priors | Opening can remove narrow valid channels. Closing can change connectivity, and size filtering removes small genuine patches. Compare the raw and filtered outputs. |
| Reference meaning | Post-event water, event flood extent and a newly inundated temporal change describe different targets. Inspect legend, observed footprint and permanent-water treatment before scoring. Unknown pixels are excluded. |
| Area and coverage | Areas measure projected pixels. UTM is intended for a compact region; choose a suitable equal-area CRS for wide or multi-zone studies. The tool does not extrapolate into invalid cells. |
| Resources | The source raster reads are cropped but the full target grid must fit in memory. Full SAFE tiles and very large AOIs can exceed a small workstation's capacity. |

Both-threshold equality and the minimum-delta rule are defined in [algorithms](algorithms.md). The finite histogram range is for estimation. Classification retains finite outliers. Strong synthetic scores reflect the observation model used to create the fixture. Real accuracy, calibration and predictive or emergency response performance are unestablished. This project is for retrospective civilian environmental analysis.
