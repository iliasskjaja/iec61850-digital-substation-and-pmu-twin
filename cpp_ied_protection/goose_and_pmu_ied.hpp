//=============================================================================
// goose_and_pmu_ied.hpp
//
// Bay Protection IED firmware - IEC 61850-8-1 GOOSE Layer-2 multicast
// publisher/subscriber + IEEE C37.118 DFT synchrophasor (PMU) estimator.
//
// Standards implemented:
//   IEC 61850-8-1  : GOOSE mapping on Layer-2 multicast (EtherType 0x88B8)
//   IEC 61850-5    : Class P1 trip performance requirement (< 3 ms)
//   IEEE C37.118.1 : P-class PMU, 50 frames/s, DFT phasor + frequency + ROCOF
//
// (c) Iliass Kjaja - 225 kV / 22 kV Digital Substation Twin
//=============================================================================
#pragma once

#include <array>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>
#include <chrono>

namespace ied {

// ---------------------------------------------------------------------------
// IEC 61850-8-1 GOOSE APDU (simplified field model of the encoded frame)
// ---------------------------------------------------------------------------
struct GooseFrame {
    std::array<uint8_t, 6> dst_mac{};   // Layer-2 multicast 01:0C:CD:01:xx:xx
    std::array<uint8_t, 6> src_mac{};
    uint16_t ethertype{0x88B8};         // GOOSE EtherType
    uint16_t appid{0x0001};
    std::string gocb_ref;               // e.g. "IED1LD0/LLN0$GO$TripGCB"
    std::string dataset_ref;            // e.g. "IED1LD0/LLN0$TripDS"
    std::string go_id;
    uint32_t st_num{0};                 // state number  (increments per event)
    uint32_t sq_num{0};                 // sequence number (increments per Tx)
    bool     test{false};
    uint32_t conf_rev{1};
    uint64_t t_ns{0};                   // event timestamp (UTC, PTP synced)
    // Dataset member 1: PTRC.Tr.general - the protection trip
    bool     ptrc_tr_general{false};
};

// Retransmission schedule (IEC 61850-8-1 Annex C):
//   T0 = 2 ms (immediate burst after event), then T1 = 4 ms, T2 = 8 ms,
//   then exponentially backed off up to the heartbeat Tmax = 1000 ms.
struct GooseRetransmissionProfile {
    uint32_t t0_ms{2};
    uint32_t t1_ms{4};
    uint32_t t2_ms{8};
    uint32_t t_max_ms{1000};            // steady-state heartbeat
};

// ---------------------------------------------------------------------------
// Virtual Layer-2 multicast bus (stands in for raw AF_PACKET sockets so the
// firmware logic is unit-testable on any host without root/CAP_NET_RAW).
// A deployed build swaps this for a raw-socket binding; the GOOSE state
// machine above it is identical.
// ---------------------------------------------------------------------------
class L2MulticastBus {
public:
    using RxCallback = std::function<void(const GooseFrame&, uint64_t rx_ns)>;

    void subscribe(const std::array<uint8_t, 6>& group_mac, RxCallback cb);
    // Returns the simulated transmission completion time [ns since epoch].
    uint64_t transmit(const GooseFrame& f, uint64_t tx_ns);
    // Fixed wire+switch latency model for the twin: 250 us worst case
    static constexpr uint64_t kWireLatencyNs = 250'000;

private:
    struct Sub { std::array<uint8_t, 6> mac; RxCallback cb; };
    std::vector<Sub> subs_;
};

// ---------------------------------------------------------------------------
// GOOSE Publisher - drives PTRC.Tr with stNum/sqNum and the T0/T1/T2 burst.
// ---------------------------------------------------------------------------
class GoosePublisher {
public:
    GoosePublisher(L2MulticastBus& bus,
                   std::string gocb_ref, std::string dataset_ref,
                   std::string go_id, uint16_t appid,
                   GooseRetransmissionProfile prof = {});

    // Protection event: assert/clear PTRC.Tr. Returns event timestamp [ns].
    uint64_t setTrip(bool value, uint64_t now_ns);
    // Publish the scheduled retransmission at its due instant (called by the
    // cyclic task); returns the Tx timestamp or 0 if nothing was due.
    uint64_t service(uint64_t now_ns);
    // Heartbeat retransmission in steady state.
    uint64_t heartbeat(uint64_t now_ns);

    const GooseFrame& lastFrame() const { return frame_; }
    const std::vector<std::pair<uint64_t, GooseFrame>>& txLog() const { return tx_log_; }
    uint32_t nextRetransmitMs(uint32_t burst_index) const;

private:
    void publish(uint64_t now_ns);
    L2MulticastBus& bus_;
    GooseFrame frame_;
    GooseRetransmissionProfile prof_;
    uint32_t burst_index_{0};
    uint64_t next_due_ns_{0};
    std::vector<std::pair<uint64_t, GooseFrame>> tx_log_;
};

// ---------------------------------------------------------------------------
// GOOSE Subscriber - filters on multicast MAC + appid, measures transfer time
// t_transfer = t_rx - t_event (must stay < 3 ms for Class P1 trips).
// ---------------------------------------------------------------------------
class GooseSubscriber {
public:
    struct TripReport {
        uint64_t event_ns;
        uint64_t rx_ns;
        uint64_t transfer_ns;
        uint32_t st_num;
        uint32_t sq_num;
        bool     trip_value;
    };
    GooseSubscriber(L2MulticastBus& bus, std::array<uint8_t, 6> group_mac,
                    uint16_t appid_filter);

    const std::vector<TripReport>& trips() const { return trips_; }
    bool classP1Compliant() const;  // every trip transfer < 3 ms

private:
    std::vector<TripReport> trips_;
    uint16_t appid_filter_;
};

// ---------------------------------------------------------------------------
// IEEE C37.118 P-class PMU: full-cycle DFT phasor estimation at 50 frames/s
// from a 4000 Hz sampled-value stream (80 samples/cycle at 50 Hz nominal),
// plus frequency (phase-angle derivative) and ROCOF tracking.
// ---------------------------------------------------------------------------
class PmuEstimator {
public:
    struct PhasorFrame {
        uint64_t timestamp_ns;
        double   magnitude;      // per-unit of nominal
        double   angle_deg;
        double   freq_hz;
        double   rocof_hz_s;     // df/dt
        bool     sync_ok;
    };

    explicit PmuEstimator(double nominal_freq_hz = 50.0,
                          uint32_t samples_per_cycle = 80,
                          uint32_t frames_per_second = 50);

    // Feed one sample (called at 4000 Hz from the SV stream).
    // Returns a completed PhasorFrame on every reporting instant (50 fps),
    // or nullptr between reporting instants.
    const PhasorFrame* pushSample(double value, uint64_t ts_ns);

    const PhasorFrame& last() const { return last_frame_; }

private:
    double nominal_freq_;
    uint32_t spc_;
    uint32_t fps_;
    uint32_t sample_idx_{0};
    uint64_t last_report_ns_{0};
    std::vector<double> window_;
    PhasorFrame last_frame_{};
    bool have_frame_{false};
};

} // namespace ied
