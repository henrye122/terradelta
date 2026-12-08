#include "terradelta/core.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace td {
namespace {
void require(bool ok, const char* why) {
    if (!ok) throw std::invalid_argument(why);
}
void check_mask(const Bytes& mask, Shape s) {
    require(mask.size() == s.size(), "mask shape mismatch");
    require(std::all_of(mask.begin(), mask.end(), [](auto v){ return v <= 1; }),
            "binary mask must contain only 0 and 1");
}
void check_inputs(const Floats& a, const Floats& b, const Bytes& valid, Shape s) {
    check_mask(valid, s);
    require(a.size() == valid.size() && b.size() == a.size(), "array shapes must match");
}

// Compare rational Otsu scores exactly, including symmetric ties. With <=2^32
// samples and <=2^16 bins, each cross-product fits in 224 bits. Little-endian
// 32-bit limbs keep this portable on MSVC without non-standard integer types.
using Wide = std::array<std::uint32_t, 8>;
Wide wide(std::uint64_t v) {
    return {static_cast<std::uint32_t>(v), static_cast<std::uint32_t>(v >> 32)};
}
Wide multiply(const Wide& a, const Wide& b) {
    Wide result{};
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (!a[i]) continue;
        std::uint64_t carry = 0;
        for (std::size_t j = 0; j < b.size()-i; ++j) {
            const auto value = std::uint64_t(a[i])*b[j] + result[i+j] + carry;
            result[i+j] = static_cast<std::uint32_t>(value);
            carry = value >> 32;
        }
    }
    return result;
}
bool greater(const Wide& a, const Wide& b) {
    return std::lexicographical_compare(b.rbegin(), b.rend(), a.rbegin(), a.rend());
}
Wide subtract(const Wide& a, const Wide& b) {
    Wide result{};
    std::uint64_t borrow = 0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        const auto sub = std::uint64_t(b[i])+borrow;
        result[i] = static_cast<std::uint32_t>(std::uint64_t(a[i])-sub);
        borrow = a[i] < sub;
    }
    return result;
}
}  // namespace

std::size_t Shape::size() const {
    require(h && w, "empty or invalid 2-D array");
    require(h <= static_cast<std::size_t>(std::numeric_limits<std::int32_t>::max()) / w,
            "grid exceeds int32 label capacity");
    return h*w;
}

// O(N). Promote before summing; invalid or unrepresentable output is NaN.
Floats normalized_difference(const Floats& a, const Floats& b, const Bytes& v, Shape s, double eps) {
    check_inputs(a,b,v,s);
    require(std::isfinite(eps) && eps > 0, "epsilon must be finite and positive");
    Floats out(a.size(), std::numeric_limits<float>::quiet_NaN());
    for (std::size_t i=0; i<a.size(); ++i) {
        const double x=a[i], y=b[i], sum=x+y;
        if (v[i] && std::isfinite(x) && std::isfinite(y) && std::abs(sum)>=eps) {
            const double value=(x-y)/sum;
            if (std::abs(value)<=std::numeric_limits<float>::max()) out[i]=static_cast<float>(value);
        }
    }
    return out;
}

// O(N+B); +1 belongs to the final bin. Count finite outliers separately.
std::pair<Counts,std::size_t> histogram(const Floats& x, const Bytes& v, Shape s, int bins) {
    check_mask(v,s);
    require(x.size()==v.size(), "array shapes must match");
    require(bins>=2 && bins<=65536, "bins must be in [2,65536]");
    Counts h(static_cast<std::size_t>(bins),0);
    std::size_t outside=0;
    for (std::size_t i=0; i<x.size(); ++i) {
        if (!v[i] || !std::isfinite(x[i])) continue;
        if (x[i]<-1 || x[i]>1) { ++outside; continue; }
        const auto j=static_cast<int>((double(x[i])+1)*(bins/2.0));
        ++h[static_cast<std::size_t>(std::min(j,bins-1))];
    }
    return {std::move(h),outside};
}

// O(B) scan, constant-sized integer arithmetic. Ratios share a common scale.
std::pair<double,bool> otsu_threshold(const Counts& h, double fallback) {
    require(h.size()>=2 && h.size()<=65536 && std::isfinite(fallback), "invalid Otsu parameters");
    constexpr std::uint64_t limit=std::uint64_t{1}<<32;
    std::uint64_t n=0, moment=0;
    for (std::size_t i=0; i<h.size(); ++i) {
        require(h[i]<=limit-n, "pooled histogram exceeds 2^32 samples");
        n+=h[i];
        moment+=i*h[i];
    }
    std::size_t split=0;
    std::uint64_t left=0, partial=0;
    Wide best_num{}, best_den=wide(1);
    for (std::size_t i=0; i+1<h.size(); ++i) {
        left+=h[i];
        partial+=i*h[i];
        if (!h[i] || left==n) continue;
        const auto diff=subtract(multiply(wide(moment),wide(left)), multiply(wide(partial),wide(n)));
        const auto num=multiply(diff,diff);
        const auto den=wide(left*(n-left));
        if (!split || greater(multiply(num,best_den),multiply(best_num,den))) {
            best_num=num; best_den=den; split=i+1;
        }
    }
    return split ? std::make_pair(-1.0+2.0*split/h.size(),false) : std::make_pair(fallback,true);
}

// O(N); threshold is strict on the wet side and inclusive on the minimum change.
Bytes temporal_classify(const Floats& a,const Floats& b,const Bytes& v,Shape s,double t,double d) {
    check_inputs(a,b,v,s);
    require(std::isfinite(t) && std::isfinite(d) && d>=0, "invalid threshold or minimum delta");
    Bytes out(a.size(),255);
    for (std::size_t i=0; i<a.size(); ++i) {
        if (!v[i] || !std::isfinite(a[i]) || !std::isfinite(b[i])) continue;
        if (a[i]>t) out[i]=b[i]>t ? 1 : 3;
        else if (b[i]<=t) out[i]=0;
        else out[i]=double(b[i])-a[i]>=d ? 2 : 4;
    }
    return out;
}

// O(9N); outside and invalid cells are zero for both operators.
static Bytes morph(const Bytes& mask,const Bytes& v,Shape s,bool erosion) {
    check_mask(mask,s);
    check_mask(v,s);
    Bytes out(mask.size(),0);
    for (std::size_t i=0; i<out.size(); ++i) {
        if (!v[i]) continue;
        const auto r=static_cast<std::int64_t>(i/s.w), c=static_cast<std::int64_t>(i%s.w);
        bool value=erosion;
        for (auto y=r-1; y<=r+1; ++y) for (auto x=c-1; x<=c+1; ++x) {
            const bool inside=y>=0 && x>=0 && y<static_cast<std::int64_t>(s.h)
                                && x<static_cast<std::int64_t>(s.w);
            bool on=false;
            if (inside) {
                const auto j=static_cast<std::size_t>(y)*s.w+static_cast<std::size_t>(x);
                on=v[j] && mask[j];
            }
            value=erosion ? value && on : value || on;
        }
        out[i]=value;
    }
    return out;
}
Bytes erode(const Bytes& mask,const Bytes& v,Shape s) { return morph(mask,v,s,true); }
Bytes dilate(const Bytes& mask,const Bytes& v,Shape s) { return morph(mask,v,s,false); }

// Row-major iterative BFS. Mark on insertion so each cell enters the queue once.
Regions label_components(const Bytes& mask,Shape s,int conn) {
    check_mask(mask,s);
    require(conn==4 || conn==8, "connectivity must be 4 or 8");
    Regions regs{std::vector<std::int32_t>(mask.size(),0),{}};
    std::vector<std::size_t> queue;
    for (std::size_t i=0; i<mask.size(); ++i) {
        if (!mask[i] || regs.labels[i]) continue;
        const auto id=static_cast<std::int32_t>(regs.rows.size()+1);
        const auto r=static_cast<std::int32_t>(i/s.w), c=static_cast<std::int32_t>(i%s.w);
        Row row{id,0,r,c,r,c};
        queue.clear();
        queue.push_back(i);
        regs.labels[i]=id;
        for (std::size_t head=0; head<queue.size(); ++head) {
            const auto j=queue[head];
            const auto y=static_cast<std::int32_t>(j/s.w), x=static_cast<std::int32_t>(j%s.w);
            ++row[1];
            row[2]=std::min(row[2],y); row[3]=std::min(row[3],x);
            row[4]=std::max(row[4],y); row[5]=std::max(row[5],x);
            for (int dy=-1; dy<=1; ++dy) for (int dx=-1; dx<=1; ++dx) {
                if ((!dx && !dy) || (conn==4 && dx && dy)) continue;
                const auto yy=y+dy, xx=x+dx;
                if (yy<0 || xx<0 || static_cast<std::size_t>(yy)>=s.h
                                 || static_cast<std::size_t>(xx)>=s.w) continue;
                const auto k=static_cast<std::size_t>(yy)*s.w+static_cast<std::size_t>(xx);
                if (mask[k] && !regs.labels[k]) {
                    regs.labels[k]=id;
                    queue.push_back(k);
                }
            }
        }
        regs.rows.push_back(row);
    }
    return regs;
}

// O(N) compact remapping. Bounds are zero-based and inclusive.
Regions filter_components(const Bytes& mask,Shape s,int minimum,int conn) {
    require(minimum>=1, "min_pixels must be positive");
    auto regs=label_components(mask,s,conn);
    std::vector<std::int32_t> lut(regs.rows.size()+1,0);
    std::vector<Row> kept;
    for (auto row:regs.rows) {
        if (row[1]<minimum) continue;
        const auto id=static_cast<std::int32_t>(kept.size()+1);
        lut[row[0]]=id;
        row[0]=id;
        kept.push_back(row);
    }
    for (auto& id:regs.labels) id=lut[id];
    regs.rows=std::move(kept);
    return regs;
}
}  // namespace td
