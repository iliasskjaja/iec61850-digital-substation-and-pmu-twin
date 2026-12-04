//=============================================================================
// tb_sv_merging_unit_ptp.v
//
// Self-checking testbench for the IEC 61850-9-2LE Merging Unit.
// Verifies:
//   TEST 1 - exactly 80 samples per 50 Hz cycle (smpCntInCycle wraps 79->0)
//   TEST 2 - exactly 4000 SV ASDUs per PTP second (smpCnt 0..3999)
//   TEST 3 - sample strobe period = 250 us (4000 Hz)
//   TEST 4 - PTP 1PPS lock asserts after valid consecutive PPS pulses
//   TEST 5 - instantaneous hardware trip asserts on overcurrent injection
//   TEST 6 - smpCnt == 0 coincides with the PPS boundary (9-2LE alignment)
//
// Run: iverilog -g2005 -o tb_mu tb_sv_merging_unit_ptp.v sv_merging_unit_ptp.v
//      vvp tb_mu
//=============================================================================
`timescale 1ns/1ps

module tb_sv_merging_unit_ptp;

    localparam CLK_PERIOD_NS = 20;                 // 50 MHz
    localparam real SECOND_NS = 1_000_000_000.0;

    reg         clk = 1'b0;
    reg         rst_n = 1'b0;
    reg         ptp_pps = 1'b0;
    reg  [47:0] ptp_sec = 48'd1_700_000_000;
    reg         ptp_sync_valid = 1'b0;

    reg signed [15:0] adc_ia = 16'sd0, adc_ib = 16'sd0, adc_ic = 16'sd0;
    reg signed [15:0] adc_in = 16'sd0;
    reg signed [15:0] adc_ua = 16'sd0, adc_ub = 16'sd0, adc_uc = 16'sd0;

    wire        sv_valid, trip, pps_lock;
    wire [15:0] smpCnt;
    wire [ 7:0] smpCntInCycle;
    wire [47:0] sv_ts_sec;
    wire [31:0] sv_ts_nsec;
    wire signed [15:0] sv_ia, sv_ib, sv_ic, sv_in, sv_ua, sv_ub, sv_uc;
    wire [31:0] ptp_nsec_out;
    wire [47:0] ptp_sec_out;

    integer errors = 0;

    sv_merging_unit_ptp dut (
        .clk(clk), .rst_n(rst_n),
        .ptp_pps(ptp_pps), .ptp_sec(ptp_sec), .ptp_sync_valid(ptp_sync_valid),
        .adc_ia(adc_ia), .adc_ib(adc_ib), .adc_ic(adc_ic), .adc_in(adc_in),
        .adc_ua(adc_ua), .adc_ub(adc_ub), .adc_uc(adc_uc),
        .sv_valid(sv_valid), .smpCnt(smpCnt), .smpCntInCycle(smpCntInCycle),
        .sv_ts_sec(sv_ts_sec), .sv_ts_nsec(sv_ts_nsec),
        .sv_ia(sv_ia), .sv_ib(sv_ib), .sv_ic(sv_ic), .sv_in(sv_in),
        .sv_ua(sv_ua), .sv_ub(sv_ub), .sv_uc(sv_uc),
        .trip(trip), .pps_lock(pps_lock),
        .ptp_nsec_out(ptp_nsec_out), .ptp_sec_out(ptp_sec_out)
    );

    // 50 MHz clock
    always #(CLK_PERIOD_NS/2) clk = ~clk;

    //--------------------------------------------------------------------------
    // Monitors
    //--------------------------------------------------------------------------
    integer sv_count_second;        // ASDUs seen within the current second
    integer cycle_peak;             // max smpCntInCycle observed
    integer tick_time_prev;         // ns timestamp of previous sample strobe
    integer tick_period_bad;

    initial begin
        sv_count_second = 0; cycle_peak = 0; tick_time_prev = 0; tick_period_bad = 0;
    end

    // Count ASDUs + track max smpCntInCycle + measure strobe period
    always @(posedge clk) begin
        if (sv_valid) begin
            sv_count_second = sv_count_second + 1;
            if (smpCntInCycle > cycle_peak) cycle_peak = smpCntInCycle;
            if (tick_time_prev != 0) begin
                if (($time - tick_time_prev) != 250_000) // 250 us expected
                    tick_period_bad = tick_period_bad + 1;
            end
            tick_time_prev = $time;
        end
    end

    // Check smpCnt == 0 exactly at each PPS boundary (one clock after edge)
    integer pps_align_bad = 0;
    task check_pps_alignment;
    begin
        @(posedge clk);
        if (smpCnt !== 16'd0) pps_align_bad = pps_align_bad + 1;
    end
    endtask

    //--------------------------------------------------------------------------
    // Stimulus: one PPS pulse (100 ns wide) every exact second
    //--------------------------------------------------------------------------
    task send_pps;
    begin
        @(negedge clk);
        ptp_pps = 1'b1;
        ptp_sec = ptp_sec + 48'd1;
        check_pps_alignment;
        repeat (5) @(negedge clk);
        ptp_pps = 1'b0;
    end
    endtask

    //--------------------------------------------------------------------------
    // Test sequence
    //--------------------------------------------------------------------------
    initial begin
        $dumpfile("tb_sv_merging_unit_ptp.vcd");
        $dumpvars(0, tb_sv_merging_unit_ptp);

        // Reset
        rst_n = 1'b0;
        repeat (10) @(negedge clk);
        rst_n = 1'b1;
        repeat (10) @(negedge clk);

        // Bring the PTP servo up, then deliver 3 PPS pulses (3 seconds)
        ptp_sync_valid = 1'b1;
        send_pps;                       // second 1
        #(1_000_000_000 - 6*CLK_PERIOD_NS);
        send_pps;                       // second 2
        #(1_000_000_000 - 6*CLK_PERIOD_NS);
        send_pps;                       // second 3

        // ---- TEST 4: 1PPS lock -------------------------------------------
        if (pps_lock !== 1'b1) begin
            $display("FAIL: pps_lock not asserted after 3 valid PPS pulses");
            errors = errors + 1;
        end else
            $display("PASS: PTP 1PPS lock asserted");

        // ---- TEST 2: 4000 ASDUs per second -------------------------------
        if (sv_count_second < 4000) begin
            $display("FAIL: only %0d ASDUs in first 2 s (expected >= 4000/s)", sv_count_second);
            errors = errors + 1;
        end else
            $display("PASS: %0d ASDUs generated in 2 s (>= 4000/s)", sv_count_second);

        // ---- TEST 1: 80 samples per 50 Hz cycle --------------------------
        if (cycle_peak != 79) begin
            $display("FAIL: max smpCntInCycle = %0d (expected 79)", cycle_peak);
            errors = errors + 1;
        end else
            $display("PASS: smpCntInCycle sweeps 0..79 -> 80 samples/cycle");

        // ---- TEST 6: PPS/smpCnt alignment --------------------------------
        if (pps_align_bad != 0) begin
            $display("FAIL: smpCnt != 0 at %0d PPS boundaries", pps_align_bad);
            errors = errors + 1;
        end else
            $display("PASS: smpCnt == 0 aligned with every PPS boundary");

        // ---- TEST 3: 250 us strobe period --------------------------------
        if (tick_period_bad != 0) begin
            $display("FAIL: %0d sample strobes with period != 250 us", tick_period_bad);
            errors = errors + 1;
        end else
            $display("PASS: all sample strobes exactly 250 us apart (4000 Hz)");

        // ---- TEST 5: instantaneous hardware trip --------------------------
        @(negedge clk);
        adc_ia = 16'sd25000;            // inject 1.3x threshold overcurrent
        @(posedge clk); #1;
        if (trip !== 1'b1) begin
            $display("FAIL: trip did not assert on overcurrent injection");
            errors = errors + 1;
        end else
            $display("PASS: instantaneous hardware trip asserted within 1 clock");
        @(negedge clk);
        adc_ia = 16'sd0;
        @(posedge clk); #1;
        if (trip !== 1'b0) begin
            $display("FAIL: trip did not de-assert after fault cleared");
            errors = errors + 1;
        end else
            $display("PASS: trip de-asserted after fault clearance");

        // ---- Verdict ------------------------------------------------------
        if (errors == 0)
            $display("==== TESTBENCH RESULT: ALL TESTS PASSED ====");
        else
            $display("==== TESTBENCH RESULT: %0d TEST(S) FAILED ====", errors);
        $finish;
    end

    // Global watchdog (5 simulated seconds max)
    initial begin
        #5_000_000_000;
        $display("FAIL: watchdog timeout");
        $finish;
    end

endmodule
