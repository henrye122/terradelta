#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <utility>
#include <vector>

namespace td {
using Bytes = std::vector<std::uint8_t>;
using Floats = std::vector<float>;
using Counts = std::vector<std::uint64_t>;
using Row = std::array<std::int32_t, 6>;  // id, count, top, left, bottom, right
struct Regions {
    std::vector<std::int32_t> labels;
    std::vector<Row> rows;
};
struct Shape {
    std::size_t h, w;
    std::size_t size() const;
};

Floats normalized_difference(const Floats&, const Floats&, const Bytes&, Shape, double);
std::pair<Counts, std::size_t> histogram(const Floats&, const Bytes&, Shape, int);
std::pair<double, bool> otsu_threshold(const Counts&, double);
Bytes temporal_classify(const Floats&, const Floats&, const Bytes&, Shape, double, double);
Bytes erode(const Bytes&, const Bytes&, Shape);
Bytes dilate(const Bytes&, const Bytes&, Shape);
Regions label_components(const Bytes&, Shape, int);
Regions filter_components(const Bytes&, Shape, int, int);
}  // namespace td
