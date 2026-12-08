# Local data

Run `python -m terradelta demo --out data/demo` from the repository root. The generator writes two five-band float32 reflectance stacks in B02, B03, B04, B08, B11 order, two uint8 SCL files, a 0/1/255 truth raster and a checksum manifest. The supplied config declares band order, physical scaling, dates and EPSG:32617. Both synthetic observations are on a 96×96 aligned 20 m grid. Seed 4107 and the generator version identify this fixture.

For real inputs follow [the Forlì case recipe](../docs/data_sources.md). Only a reproducible recipe is shipped. Keep extracted SAFE products, source licenses, vector packages, prepared GeoTIFFs and generated measurement manifests locally. The spatial test suite also constructs small mismatched grids and partial-coverage references in temporary folders.
