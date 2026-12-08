# Algorithms and numerical contract

## Observation domain

Let G, N and S be bottom-of-atmosphere reflectance in the green, near-infrared and shortwave-infrared bands. For each band the manifest specifies physical reflectance as DN × scale + offset. Nodata is identified in the original digital numbers. A valid per-date pixel has usable optical bands and a permitted scene class. Both dates and both indices must be usable to enter a comparison.

For either comparison band X, the normalized difference is (G − X)/(G + X). Subtracting emphasizes spectral contrast. Dividing by their sum removes a common positive multiplicative gain wherever the denominator remains usable. An additive calibration offset generally changes the result. With G = 0.12, N = 0.04 and S = 0.02, NDWI = 0.5 and MNDWI ≈ 0.7143. Optical water can have lower near-IR and SWIR reflectance than green. Shadows and other dark surfaces can behave similarly.

The engine uses double intermediates before storing float32. Values with |G + X| < ε, nonfinite inputs or unusable output become NaN. Equality at ε is accepted. For G = 1 and X = −0.5 the index is 3. This value remains available for classification. Float32 delta overflow removes the pixel from the shared domain. Index work takes O(N) time and O(N) output memory.

## A shared threshold

Bin finite, valid values on [−1,1]. The bin number is floor((x+1)B/2), with +1 mapped to B−1. Count excluded finite outliers. Add histograms from both dates so a given value has the same wet/dry interpretation on either date. Fixed mode uses the configured T directly.

For a cut after bin i, let the two populations have counts L and R, class means μ₀ and μ₁, and total n. Otsu maximizes (L/n)(R/n)(μ₀−μ₁)². Bin centers differ from integer bin indices only by a common scale and offset. Let M be the sum of bin indices weighted by counts and P the partial sum on the left. Then μ₁−μ₀ in index units is (M L − n P)/(L R). Maximizing the objective is equivalent to maximizing (M L − n P)²/(L R). Compare rational scores by cross multiplication. Integer comparisons guarantee the first maximum even for exact ties. Python uses arbitrary precision. C++ uses eight 32-bit limbs for these bounded products. Pooled counts are capped at 2³² and B at 65,536. The largest comparison fits in 224 bits.

Scan one prefix per bin, ignoring empty classes. For counts [3,0,0,3], all three splits separate the same two groups. Choose the lowest boundary, −0.5. An empty or single-occupied-bin histogram uses the configured fixed threshold and records the fallback. Histogram bin membership is left-inclusive. After estimating T, water always requires index > T, including when an observation lands exactly on a bin boundary. Time O(N+B), auxiliary histogram storage O(B).

## Change classes

Write u and v for before and after MNDWI. Delta = v−u. The decision compares double representations of the stored float32 indices to the configured double T and D. The displayed delta raster is float32.

| Condition on a jointly valid pixel | Class |
|---|---|
| u ≤ T and v ≤ T | 0 stable non-water |
| u > T and v > T | 1 persistent water |
| u ≤ T, v > T and v−u ≥ D | 2 candidate new water |
| u > T and v ≤ T | 3 receded water |
| u ≤ T, v > T and v−u < D | 4 ambiguous crossing |
| Outside shared validity | 255 invalid |

With T=0 and D=0.125, 0→0.125 qualifies. A change from 0→0.0625 is ambiguous. Recession has no minimum delta in this definition. The NDWI baseline uses T=0, D=0 and the same observation domain. Temporal work takes O(N).

## Shape and region size

For a binary image, a 3×3 erosion requires all nine positions to be foreground. A dilation requires at least one. Invalid neighbors and the exterior count as background, and invalid centers always remain background. Opening applies erosion then dilation. Closing reverses that order. Both cost O(9N). The result is intersected with the original temporal candidates. A closed hole receives a new-water class only if the original temporal data also support it. Edge features can shrink.

Scan from the top left. At each unvisited foreground pixel, start a breadth-first queue. Mark neighbors when enqueued. Each pixel enters once. Four-connectivity uses edge neighbors. Eight-connectivity adds diagonals. For the two-row mask [[1,0],[0,1]], four-connectivity yields two regions and eight-connectivity yields one. Record inclusive row/column bounds during traversal, then compact surviving labels using one lookup table. Removed temporal candidates become ambiguous. Traversal and remapping are O(N) time, O(N) worst-case working storage.

## Area and uncertainty

For the affine linear part [[a,b],[d,e]], pixel edge vectors are (a,d) and (b,e). The parallelogram area is |ae−bd|. Rotation preserves area but changes the coefficients. A grid with a=10, b=3, d=2, e=−30 has area 306 m², compared with 300 m² for a north-up 10×30 m pixel. Projected metre units are required. Convert a requested area cutoff to pixels with ceil(Amin/Apixel). At 20 m, 1,601 m² requires five pixels.

Multiply retained new-water count by pixel area. Divide by 10⁶ for km². The denominator for the flooded percentage is valid area, while invalid area is reported separately. This describes the projection plane. Temporal uncertainty, subpixel mixtures and positional errors can exceed numerical rounding.

## Implementation boundary

The reference implements the histogram bin mapping, Otsu objective, temporal rules, morphology and BFS directly. NumPy supplies arithmetic, counting and storage. The C++ kernels implement the same operations with standard containers. Rasterio/GDAL handles interpolation and coordinate transformation. Matplotlib renders displays. Display stretches never feed the indices. Tests compare float outputs with rtol 10⁻⁵, atol 10⁻⁶ and equal NaNs. Masks, codes, IDs, component rows and threshold decisions must agree exactly.
