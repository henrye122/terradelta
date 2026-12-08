#include "terradelta/core.hpp"
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
using namespace td;
#define CHECK(expr) do { if (!(expr)) { std::cerr << "Failed at line " << __LINE__ << ": " #expr << '\n'; return 1; } } while (false)

int main() {
    Shape s{1,4};
    Bytes valid{1,1,1,0};
    auto index=normalized_difference({3,1,1,7},{1,-1,-0.5f,1},valid,s,1e-6);
    CHECK(index[0]==0.5f && std::isnan(index[1]) && index[2]==3 && std::isnan(index[3]));
    auto h=histogram({-1,1,2,0}, valid,s,4);
    CHECK(h.first==Counts({1,0,0,1}) && h.second==1);
    CHECK(otsu_threshold(h.first,0).first==-0.5);
    CHECK(otsu_threshold({0,9,0},0.2)==std::make_pair(0.2,true));
    CHECK(otsu_threshold({0,0},0).second);
    CHECK(otsu_threshold({1,1,1},0).first==-1.0+2.0/3);
    CHECK(otsu_threshold({2147483648ULL,0,0,2147483648ULL},0).first==-0.5);
    CHECK(temporal_classify({0,0,1,0},{.125f,.0625f,0,0},valid,s,0,.125)==Bytes({2,4,3,255}));
    Shape square{3,3};
    Bytes all(9,1), center(9,0);
    center[4]=1;
    CHECK(erode(all,all,square)==center && dilate(center,all,square)==all);
    Bytes diagonal{1,0,0,0,1,0,0,0,1};
    CHECK(label_components(diagonal,square,4).rows.size()==3);
    auto filtered=filter_components(diagonal,square,3,8);
    CHECK(filtered.rows==std::vector<Row>({{1,3,0,0,2,2}}));
    CHECK(filter_components(diagonal,square,2,4).rows.empty());
    try { Shape{std::numeric_limits<std::size_t>::max(),2}.size(); return 1; }
    catch (const std::invalid_argument&) {}
    try { erode({255}, {1}, {1,1}); return 1; }
    catch (const std::invalid_argument&) {}
    return 0;
}
