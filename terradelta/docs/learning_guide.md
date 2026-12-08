# Learning guide

## Follow one pixel from source to report

1. Read `configs/demo.toml` beside `demo_data.scene_arrays`. Find the truth rectangle before reading the observation model. Calculate its dimensions. Explain why the extra dark roof has a dry label.
2. Start at `cli.main`, then follow `config.load_config`. Check how one-based Rasterio band indices, dates, local paths, physical calibration and mask conventions reach a Scene object.
3. In `geospatial.common_grid` draw a two-cell example with a shifted input origin. Trace the inward snap. In `read_scene` follow the support image beside the reflectance image through the bilinear warp.
4. In `engine.indices`, trace a valid land pixel, a cloud and a pixel with cancelling positive and negative inputs. Write down the four index values that must be finite before comparative evaluation.
5. Step through `reference.otsu_threshold` using a four-bin histogram. Calculate two candidate scores by hand and identify the lowest boundary that attains the maximum.
6. Follow `engine.detect` from a temporal crossing to a connected region. Find the line that stops closing from creating unsupported new water and the assignment that marks a removed speck ambiguous.
7. In `cpp/src/bindings.cpp`, locate the dtype check, shape check, owned buffer and GIL release. Then read the same kernel in `core.cpp`. Run the parity tests after any change.
8. In `pipeline.run`, find the determinant-based area calculation and distinguish total area, valid area and new-water area. Open the CSV, JSON, class raster and RGB together. Use `pipeline.evaluate` to inspect a false-positive overlay.

## Three independent assignments

1. **Rebuild Otsu.** From a blank file, implement the candidate scan using fractions for a tiny histogram. Add an example with a long empty gap and a tie. Compare with the production result. Keep your derivation and test output.
2. **Investigate connectivity.** Sketch two 3×3 masks with diagonal contact. Predict the component IDs under 4- and 8-connectivity, run both backends and explain which regions survive a minimum of two pixels. Then implement the 4-neighbor traversal independently in an experimental branch.
3. **Verify one area estimate.** Derive |ae−bd| from the two edge vectors. Inspect the exported demo affine and count candidate pixels independently. Compare both backends' TIFFs and explain any discrepancies before recording your result.

## Interview questions

| Question | Short answer outline |
|---|---|
| Why divide a band difference by its sum? | A common positive multiplicative gain cancels, and relative spectral contrast remains. Additive offsets and very small sums require care. |
| Why test the absolute denominator with ε? | Negative reflectances can cancel. Near zero, small changes can produce large index changes. Use an explicit invalid result. |
| Why analyze at 20 m? | SWIR1 and SCL are nominally 20 m. Fine output sampling would retain the same underlying information. |
| Why insist on projected metres? | The affine determinant gives area in squared coordinate units. Square degrees vary with position. |
| What makes Otsu linear time? | Count bins once and update class sizes and moments as the split moves across B bins. O(N+B). |
| Why pool both dates? | One threshold makes a crossing interpretable on a common threshold scale. Two independently moving thresholds can manufacture a change. |
| How does the component scan avoid recursion and duplicates? | A FIFO queue, marks on insertion and row-major seed discovery. Each active pixel is enqueued once. |
| Where can false positives enter? | Shadows, mixed surfaces, residual cloud or misregistration can imitate a water signature. Inspect false-positive overlays and quality masks. |
| What does a passing parity test prove? | The implementations agree on tested inputs. Analytic fixtures and independent labels can expose shared mistakes. |
| Why separate core and full-pipeline timings? | Warps, hashes, file writes and plots can dominate wall time. Warm up, repeat and compare actual medians using the same inputs. |

Record each independent contribution in [AI assistance](ai_assistance.md), including the evidence and any limitations you found.
