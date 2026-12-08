#include "terradelta/core.hpp"
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <algorithm>
#include <cstring>
#include <type_traits>

namespace py = pybind11;
using namespace td;
using py::arg;

static Shape shape(const py::array& a) {
    if (a.ndim()!=2 || !(a.flags() & py::array::c_style))
        throw py::value_error("expected nonempty contiguous 2-D array");
    Shape s{static_cast<std::size_t>(a.shape(0)),static_cast<std::size_t>(a.shape(1))};
    s.size();
    return s;
}
template<class T>
static std::vector<T> copy(const py::array& a,Shape s) {
    const auto actual=shape(a);
    if (actual.h!=s.h || actual.w!=s.w) throw py::value_error("array shapes must match");
    if constexpr (std::is_same_v<T,std::uint8_t>) {
        if (a.dtype().is(py::dtype::of<bool>())) {
            const auto p=static_cast<const bool*>(a.data());
            return std::vector<T>(p,p+s.size());
        }
    }
    if (!a.dtype().is(py::dtype::of<T>())) throw py::type_error("incorrect array dtype");
    // memcpy supports contiguous but unaligned NumPy views.
    std::vector<T> out(s.size());
    std::memcpy(out.data(),a.data(),out.size()*sizeof(T));
    return out;
}
template<class T>
static py::array_t<T> array(const std::vector<T>& v,Shape s) {
    py::array_t<T> out({static_cast<py::ssize_t>(s.h),static_cast<py::ssize_t>(s.w)});
    std::copy(v.begin(),v.end(),out.mutable_data());
    return out;
}
template<class F>
static auto compute(F&& f) {
    py::gil_scoped_release release;
    return f();
}
PYBIND11_MODULE(_native,m) {
    m.doc()="TerraDelta serial C++17 kernels; strict 2-D contiguous inputs.";
    m.attr("build_type")=TD_BUILD_TYPE;
#ifdef _MSC_VER
    m.attr("compiler")=std::string("MSVC ")+std::to_string(_MSC_VER);
#else
    m.attr("compiler")=__VERSION__;
#endif
    m.def("normalized_difference",[](py::array g,py::array x,py::array v,double eps) {
        const auto s=shape(g);
        auto a=copy<float>(g,s), b=copy<float>(x,s);
        auto valid=copy<std::uint8_t>(v,s);
        return array(compute([&]{return normalized_difference(a,b,valid,s,eps);}),s);
    },arg("g").noconvert(),arg("other").noconvert(),arg("valid").noconvert(),arg("epsilon")=1e-6);
    m.def("histogram",[](py::array x,py::array v,int bins) {
        const auto s=shape(x);
        auto a=copy<float>(x,s);
        auto valid=copy<std::uint8_t>(v,s);
        auto result=compute([&]{return histogram(a,valid,s,bins);});
        py::array_t<std::uint64_t> h(result.first.size());
        std::copy(result.first.begin(),result.first.end(),h.mutable_data());
        return py::make_tuple(h,result.second);
    },arg("index").noconvert(),arg("valid").noconvert(),arg("bins")=256);
    m.def("otsu_threshold",[](py::array h,double fallback) {
        if (!h.dtype().is(py::dtype::of<std::uint64_t>())) throw py::type_error("expected uint64 counts");
        if (h.ndim()!=1 || !(h.flags() & py::array::c_style) || h.size()<2 || h.size()>65536)
            throw py::value_error("expected contiguous histogram of length 2..65536");
        Counts counts(static_cast<std::size_t>(h.size()));
        std::memcpy(counts.data(),h.data(),counts.size()*sizeof(std::uint64_t));
        return compute([&]{return otsu_threshold(counts,fallback);});
    },arg("counts").noconvert(),arg("fallback")=0.);
    m.def("temporal_classify",[](py::array a,py::array b,py::array v,double t,double d) {
        const auto s=shape(a);
        auto x=copy<float>(a,s), y=copy<float>(b,s);
        auto valid=copy<std::uint8_t>(v,s);
        return array(compute([&]{return temporal_classify(x,y,valid,s,t,d);}),s);
    },arg("before").noconvert(),arg("after").noconvert(),arg("valid").noconvert(),
      arg("threshold"),arg("delta_min"));
    auto bind_morph=[&](const char* name,auto func) {
        m.def(name,[func](py::array a,py::array v) {
            const auto s=shape(a);
            auto mask=copy<std::uint8_t>(a,s), valid=copy<std::uint8_t>(v,s);
            return array(compute([&]{return func(mask,valid,s);}),s);
        },arg("mask").noconvert(),arg("valid").noconvert());
    };
    bind_morph("erode",td::erode);
    bind_morph("dilate",td::dilate);
    m.def("label_components",[](py::array a,int conn) {
        const auto s=shape(a);
        auto mask=copy<std::uint8_t>(a,s);
        auto regs=compute([&]{return label_components(mask,s,conn);});
        return py::make_tuple(array(regs.labels,s),regs.rows);
    },arg("mask").noconvert(),arg("connectivity")=8);
    m.def("filter_components",[](py::array a,int min,int conn) {
        const auto s=shape(a);
        auto mask=copy<std::uint8_t>(a,s);
        auto regs=compute([&]{return filter_components(mask,s,min,conn);});
        return py::make_tuple(array(regs.labels,s),regs.rows);
    },arg("mask").noconvert(),arg("min_pixels")=5,arg("connectivity")=8);
}
