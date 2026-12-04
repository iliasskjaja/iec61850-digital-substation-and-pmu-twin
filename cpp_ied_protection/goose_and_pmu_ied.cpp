//=============================================================================
// goose_and_pmu_ied.cpp
//
// Implementation + self-contained demonstration scenario:
//   1. A busbar overcurrent event fires PTRC.Tr at t_event.
//   2. The GOOSE publisher bursts at T0/T1/T2 = 2/4/8 ms, then heartbeat.
//   3. The subscriber receives each frame and the transfer time is checked
//      against the IEC 61850-5 Class P1 limit of 3 ms.
//   4. A 4000 Hz SV stream is fed through the PMU estimator at 50 fps and
//      phasor/frequency/ROCOF frames are printed.
//   5. A goose_log.csv is written for python_pdc_analytics validation.
//
// Build:  g++ -std=c++17 -O2 -o ied_demo goose_and_pmu_ied.cpp
// Run:    ./ied_demo   (exit code 0 = all compliance checks passed)
//=============================================================================
#include "goose_and_pmu_ied.hpp"

#include <cassert>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>

namespace ied {

static constexpr double PI = 3.14159265358979323846;

// ---------------------------------------------------------------------------
// L2MulticastBus
// ---------------------------------------------------------------------------
void L2MulticastBus::subscribe(const std::array<uint8_t, 6>& group_mac, RxCallback cb) {
    subs_.push_back({group_mac, std::move(cb)});
}

uint64_t L2MulticastBus::transmit(const GooseFrame& f, uint64_t tx_ns) {
    const uint64_t rx_ns = tx_ns + kWireLatencyNs;
    for (auto& s : subs_)
        if (s.mac == f.dst_mac)
            s.cb(f, rx_ns);
    return tx_ns;
}

// ---------------------------------------------------------------------------
// GoosePublisher
// ---------------------------------------------------------------------------
GoosePublisher::GoosePublisher(L2MulticastBus& bus,
                               std::string gocb_ref, std::string dataset_ref,
                               std::string go_id, uint16_t appid,
                               GooseRetransmissionProfile prof)
    : bus_(bus), prof_(std::move(prof)) {
    frame_.dst_mac = {0x01, 0x0C, 0xCD, 0x01, 0x00, 0x01};  // IEC 61850 GOOSE range
    frame_.src_mac = {0x00, 0x30, 0x53, 0x22, 0x50, 0x16}; // IED factory MAC
    frame_.appid   = appid;
    frame_.gocb_ref    = std::move(gocb_ref);
    frame_.dataset_ref = std::move(dataset_ref);
    frame_.go_id       = std::move(go_id);
}

uint32_t GoosePublisher::nextRetransmitMs(uint32_t burst_index) const {
    // T0 -> T1 -> T2 -> doubling up to Tmax (IEC 61850-8-1 retransmission)
    if (burst_index == 0) return prof_.t0_ms;
    if (burst_index == 1) return prof_.t1_ms;
    if (burst_index == 2) return prof_.t2_ms;
    uint32_t t = prof_.t2_ms;
    for (uint32_t i = 3; i <= burst_index; ++i) {
        t *= 2;
        if (t >= prof_.t_max_ms) return prof_.t_max_ms;
    }
    return t;
}

uint64_t GoosePublisher::setTrip(bool value, uint64_t now_ns) {
    frame_.ptrc_tr_general = value;
    frame_.t_ns  = now_ns;
    frame_.st_num += 1;          // any data change bumps the state number
    frame_.sq_num  = 0;          // and restarts the sequence
    burst_index_   = 0;
    next_due_ns_   = now_ns;     // immediate first transmission
    return now_ns;
}

void GoosePublisher::publish(uint64_t now_ns) {
    bus_.transmit(frame_, now_ns);
    tx_log_.emplace_back(now_ns, frame_);
    frame_.sq_num += 1;
}

uint64_t GoosePublisher::service(uint64_t now_ns) {
    if (now_ns < next_due_ns_) return 0;
    publish(now_ns);
    next_due_ns_ = now_ns + uint64_t(nextRetransmitMs(burst_index_)) * 1'000'000ULL;
    if (burst_index_ < 32) burst_index_++;
    return now_ns;
}

uint64_t GoosePublisher::heartbeat(uint64_t now_ns) {
    publish(now_ns);
    return now_ns;
}

// ---------------------------------------------------------------------------
// GooseSubscriber
// ---------------------------------------------------------------------------
GooseSubscriber::GooseSubscriber(L2MulticastBus& bus,
                                 std::array<uint8_t, 6> group_mac,
                                 uint16_t appid_filter)
    : appid_filter_(appid_filter) {
    bus.subscribe(group_mac, [this](const GooseFrame& f, uint64_t rx_ns) {
        if (f.appid != appid_filter_) return;
        if (f.sq_num == 0) {  // first frame of a burst = the event itself
            trips_.push_back(TripReport{f.t_ns, rx_ns, rx_ns - f.t_ns,
                                        f.st_num, f.sq_num, f.ptrc_tr_general});
        }
    });
}

bool GooseSubscriber::classP1Compliant() const {
    constexpr uint64_t CLASS_P1_LIMIT_NS = 3'000'000;  // 3 ms (IEC 61850-5)
    for (const auto& t : trips_)
        if (t.transfer_ns >= CLASS_P1_LIMIT_NS) return false;
    return !trips_.empty();
}

// ---------------------------------------------------------------------------
// PmuEstimator - full-cycle DFT over an 80-sample window, 50 reports/s
// ---------------------------------------------------------------------------
PmuEstimator::PmuEstimator(double nominal_freq_hz, uint32_t samples_per_cycle,
                           uint32_t frames_per_second)
    : nominal_freq_(nominal_freq_hz), spc_(samples_per_cycle),
      fps_(frames_per_second) {
    window_.reserve(spc_);
}

const PmuEstimator::PhasorFrame* PmuEstimator::pushSample(double value, uint64_t ts_ns) {
    window_.push_back(value);
    if (window_.size() > spc_) window_.erase(window_.begin());
    sample_idx_++;

    const uint64_t report_period_ns = 1'000'000'000ULL / fps_;
    if (window_.size() < spc_ || (ts_ns - last_report_ns_) < report_period_ns)
        return nullptr;
    last_report_ns_ = ts_ns;

    // Full-cycle DFT at the nominal fundamental (IEEE C37.118.1 clause 5.2)
    double re = 0.0, im = 0.0;
    for (uint32_t k = 0; k < spc_; ++k) {
        const double theta = 2.0 * PI * double(k) / double(spc_);
        re += window_[k] * std::cos(theta);
        im -= window_[k] * std::sin(theta);
    }
    re *= std::sqrt(2.0) / double(spc_);
    im *= std::sqrt(2.0) / double(spc_);

    PhasorFrame f{};
    f.timestamp_ns = ts_ns;
    f.magnitude    = std::hypot(re, im);
    f.angle_deg    = std::atan2(im, re) * 180.0 / PI;
    f.sync_ok      = true;

    if (have_frame_) {
        // Frequency from phase rotation between consecutive reports
        double d_deg = f.angle_deg - last_frame_.angle_deg;
        if (d_deg >  180.0) d_deg -= 360.0;
        if (d_deg < -180.0) d_deg += 360.0;
        const double dt = 1.0 / double(fps_);
        f.freq_hz = nominal_freq_ + (d_deg / 360.0) / dt;
        f.rocof_hz_s = (f.freq_hz - last_frame_.freq_hz) / dt;
    } else {
        f.freq_hz    = nominal_freq_;
        f.rocof_hz_s = 0.0;
    }

    last_frame_ = f;
    have_frame_ = true;
    return &last_frame_;
}

} // namespace ied

// ===========================================================================
// Demonstration scenario (also serves as the firmware self-test)
// ===========================================================================
int main() {
    using namespace ied;

    std::cout << "=== Bay Protection IED - GOOSE + PMU demonstration ===\n\n";

    L2MulticastBus bus;
    GoosePublisher pub(bus,
        "IED_BAY1LD0/LLN0$GO$TripGCB",
        "IED_BAY1LD0/LLN0$TripDS",
        "BAY1_TRIP", 0x0001);
    GooseSubscriber sub(bus, {0x01,0x0C,0xCD,0x01,0x00,0x01}, 0x0001);

    // --- Fault scenario: PTRC.Tr asserts at t = 1.000000 s ------------------
    uint64_t t_ns = 1'000'000'000ULL;
    pub.setTrip(true, t_ns);
    std::cout << "[GOOSE] PTRC.Tr asserted at t=1.000000000 s (stNum="
              << pub.lastFrame().st_num << ")\n";
    std::cout << "[GOOSE] Burst retransmission schedule (ms offsets from event):\n";

    // Cyclic firmware task at 1 ms resolution over 40 ms (covers the burst)
    for (uint32_t step = 0; step <= 40; ++step) {
        uint64_t now = t_ns + uint64_t(step) * 1'000'000ULL;
        if (pub.service(now)) {
            const auto& f = pub.lastFrame();
            std::printf("        t=+%2u ms  stNum=%u sqNum=%u PTRC.Tr=%d\n",
                        step, f.st_num, f.sq_num, f.ptrc_tr_general ? 1 : 0);
        }
    }

    // --- Class P1 compliance ------------------------------------------------
    std::cout << "\n[GOOSE] Trip transfer times (event -> subscriber Rx):\n";
    for (const auto& r : sub.trips())
        std::printf("        stNum=%u  transfer = %.3f ms  (limit 3.000 ms)\n",
                    r.st_num, r.transfer_ns / 1.0e6);
    const bool p1_ok = sub.classP1Compliant();
    std::cout << "[GOOSE] IEC 61850-5 Class P1 (<3 ms): "
              << (p1_ok ? "COMPLIANT" : "NON-COMPLIANT") << "\n";

    // Export the log for the Python PDC validator
    {
        std::ofstream csv("goose_log.csv");
        csv << "st_num,sq_num,event_ns,rx_ns,transfer_ms,trip\n";
        for (const auto& r : sub.trips())
            csv << r.st_num << "," << r.sq_num << "," << r.event_ns << ","
                << r.rx_ns << "," << (r.transfer_ns / 1.0e6) << ","
                << (r.trip_value ? 1 : 0) << "\n";
    }

    // --- PMU: 100 ms of 4000 Hz SV data with a +0.5 Hz off-nominal tone -----
    std::cout << "\n[PMU] IEEE C37.118 estimation at 50 frames/s "
                 "(input: 49.5 Hz tone, 4000 Sa/s)\n";
    PmuEstimator pmu;
    const double fs = 4000.0, f_tone = 49.5;
    uint64_t ts = 2'000'000'000ULL;
    int frames = 0;
    for (int n = 0; n < 400; ++n) {   // 100 ms of samples
        // amplitude sqrt(2) -> RMS phasor magnitude reads 1.0 pu
        const double v = std::sqrt(2.0) * std::sin(2.0 * 3.14159265358979323846 * f_tone * n / fs);
        if (auto* f = pmu.pushSample(v, ts + uint64_t(n * 250'000))) {
            if (frames < 5)
                std::printf("        frame t=+%d ms |U|=%.4f pu  ang=%8.3f deg"
                            "  f=%.4f Hz  ROCOF=%+.3f Hz/s\n",
                            frames * 20, f->magnitude, f->angle_deg,
                            f->freq_hz, f->rocof_hz_s);
            ++frames;
        }
    }
    const auto& last = pmu.last();
    const bool pmu_ok = std::fabs(last.freq_hz - f_tone) < 0.05 &&
                        std::fabs(last.magnitude - 1.0) < 0.02;
    std::cout << "[PMU] " << frames << " frames; f=" << last.freq_hz
              << " Hz vs true " << f_tone << " Hz -> "
              << (pmu_ok ? "PASS (within 50 mHz)" : "FAIL") << "\n";

    std::cout << "\n=== RESULT: " << ((p1_ok && pmu_ok) ? "ALL CHECKS PASSED"
                                                         : "FAILURES PRESENT")
              << " ===\n";
    return (p1_ok && pmu_ok) ? 0 : 1;
}
