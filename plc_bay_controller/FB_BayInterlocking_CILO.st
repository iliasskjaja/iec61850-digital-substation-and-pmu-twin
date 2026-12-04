//=============================================================================
// FB_BayInterlocking_CILO.st
//
// IEC 61131-3 Structured Text Function Block - Bay Control Unit (BCU)
// Interlocking / protection supervision layer of the 225 kV / 22 kV
// digital substation twin.
//
// IEC 61850 logical nodes implemented:
//   CILO - interlocking (isolator / earthing-switch switching authority)
//   XCBR - circuit-breaker supervision
//   XSWI - switch (isolator/earthing) supervision
//   RBRF - breaker-failure protection (50BF)
//   ATCC - automatic tap-changer & cooling control (transformer)
//
// Portable: Siemens TIA Portal (SCL), CODESYS, OpenPLC.
//
// (c) Iliass Kjaja - 225 kV / 22 kV Digital Substation Twin
//=============================================================================

FUNCTION_BLOCK FB_BayInterlocking_CILO
VAR_INPUT
    // ---- Process image: primary plant status (from XCBR / XSWI proxies) ----
    XCBR_Pos_Closed       : BOOL;   // circuit breaker closed (52a)
    XCBR_Pos_Open         : BOOL;   // circuit breaker open  (52b)
    XSWI_Q1_Closed        : BOOL;   // busbar-1 isolator closed (89a)
    XSWI_Q1_Open          : BOOL;   // busbar-1 isolator open   (89b)
    XSWI_Q2_Closed        : BOOL;   // line isolator closed
    XSWI_Q2_Open          : BOOL;   // line isolator open
    XSWI_QE_Closed        : BOOL;   // earthing switch closed
    XSWI_QE_Open          : BOOL;   // earthing switch open
    CT_LoadCurrent_A      : REAL;   // bay load current [A] (from MMXU)

    // ---- Operator commands -------------------------------------------------
    Cmd_XCBR_Close        : BOOL;
    Cmd_XCBR_Open         : BOOL;
    Cmd_Q1_Close          : BOOL;
    Cmd_Q1_Open           : BOOL;
    Cmd_QE_Close          : BOOL;
    Cmd_QE_Open           : BOOL;

    // ---- Breaker-failure (RBRF) supervision --------------------------------
    PTRC_Trip_Issued      : BOOL;   // protection trip sent to breaker
    RBRF_Timer_ms         : UDINT;  // breaker-failure time dial [ms]
    SysTick_ms            : UDINT;  // free-running PLC millisecond clock

    // ---- ATCC: transformer cooling + tap control ---------------------------
    OLTC_TapPos           : INT;    // current tap position (-10..+10)
    TTR_TopOilTemp_C      : REAL;   // top-oil temperature [deg C]
    TTR_LoadPct           : REAL;   // transformer load [% of rated]
    Voltage_kV            : REAL;   // regulated 22 kV bus voltage
    V_Setpoint_kV         : REAL;   // voltage setpoint
    V_Deadband_kV         : REAL;   // ATCC deadband
END_VAR

VAR_OUTPUT
    // ---- Switching releases (TRUE = operation permitted by CILO) -----------
    Release_Q1_Close      : BOOL;
    Release_Q1_Open       : BOOL;
    Release_QE_Close      : BOOL;
    Release_QE_Open       : BOOL;
    Release_XCBR_Close    : BOOL;

    // ---- Actuator commands --------------------------------------------------
    XCBR_Close_Coil       : BOOL;
    XCBR_Trip_Coil        : BOOL;
    Q1_Motor_Close        : BOOL;
    Q1_Motor_Open         : BOOL;
    QE_Motor_Close        : BOOL;
    QE_Motor_Open         : BOOL;

    // ---- RBRF breaker failure ----------------------------------------------
    RBRF_Fail             : BOOL;   // breaker failed to clear
    RBRF_BackupTrip       : BOOL;   // trip upstream / busbar zone

    // ---- ATCC outputs --------------------------------------------------------
    Cooling_Stage1        : BOOL;   // forced-air fans group 1
    Cooling_Stage2        : BOOL;   // forced-oil pumps group 2
    Tap_Raise             : BOOL;
    Tap_Lower             : BOOL;

    // ---- Diagnostics ---------------------------------------------------------
    CILO_BlockActive      : BOOL;   // any interlock currently blocking
    InterlockCause        : STRING[80];
END_VAR

VAR
    _tripStart_ms         : UDINT;
    _tripTiming           : BOOL;
    _tapTimer_ms          : UDINT;
    _tapCmdActive         : BOOL;
    _lastCmd              : INT;
END_VAR

//=============================================================================
// 1. CILO interlocking logic (IEC 61850 switching authority rules)
//
//   Isolator (Q1/Q2) may move ONLY when the breaker is open AND no load
//   current flows - an isolator must never break load current.
//   Earthing switch (QE) may close ONLY when both isolators are open
//   (dead circuit proved).
//   Isolators may not close while QE is closed.
//   Breaker may close only when the earthing switch is open.
//=============================================================================
Release_Q1_Open  := XCBR_Pos_Open AND (CT_LoadCurrent_A < 20.0);
Release_Q1_Close := XCBR_Pos_Open AND XSWI_QE_Open;
Release_QE_Close := XSWI_Q1_Open AND XSWI_Q2_Open;
Release_QE_Open  := XCBR_Pos_Open;
Release_XCBR_Close := XSWI_QE_Open;

CILO_BlockActive := FALSE;
InterlockCause   := '';

IF Cmd_Q1_Open AND NOT Release_Q1_Open THEN
    CILO_BlockActive := TRUE;
    InterlockCause   := 'CILO: Q1 isolator blocked - breaker closed or load current present';
END_IF;
IF Cmd_Q1_Close AND NOT Release_Q1_Close THEN
    CILO_BlockActive := TRUE;
    InterlockCause   := 'CILO: Q1 close blocked - earthing switch closed or breaker closed';
END_IF;
IF Cmd_QE_Close AND NOT Release_QE_Close THEN
    CILO_BlockActive := TRUE;
    InterlockCause   := 'CILO: Earthing switch blocked - isolators not open (live circuit)';
END_IF;
IF Cmd_XCBR_Close AND NOT Release_XCBR_Close THEN
    CILO_BlockActive := TRUE;
    InterlockCause   := 'CILO: Breaker close blocked - earthing switch closed';
END_IF;

//=============================================================================
// 2. Actuator command routing (command AND release)
//=============================================================================
XCBR_Close_Coil := Cmd_XCBR_Close AND Release_XCBR_Close AND NOT PTRC_Trip_Issued;
XCBR_Trip_Coil  := Cmd_XCBR_Open  OR  PTRC_Trip_Issued;
Q1_Motor_Close  := Cmd_Q1_Close AND Release_Q1_Close;
Q1_Motor_Open   := Cmd_Q1_Open  AND Release_Q1_Open;
QE_Motor_Close  := Cmd_QE_Close AND Release_QE_Close;
QE_Motor_Open   := Cmd_QE_Open  AND Release_QE_Open;

//=============================================================================
// 3. RBRF - breaker failure protection (ANSI 50BF)
//    Trip issued -> breaker must open and current must collapse within the
//    time dial (typ. 120-150 ms). Otherwise initiate backup (busbar) trip.
//=============================================================================
IF PTRC_Trip_Issued AND NOT _tripTiming THEN
    _tripTiming   := TRUE;
    _tripStart_ms := SysTick_ms;
END_IF;

IF _tripTiming THEN
    IF XCBR_Pos_Open AND (CT_LoadCurrent_A < 20.0) THEN
        // Breaker cleared in time -> reset supervision
        _tripTiming     := FALSE;
        RBRF_Fail       := FALSE;
        RBRF_BackupTrip := FALSE;
    ELSIF (SysTick_ms - _tripStart_ms) > RBRF_Timer_ms THEN
        // Breaker still closed and current persists past the time dial
        RBRF_Fail       := TRUE;
        RBRF_BackupTrip := TRUE;    // retrip busbar / adjacent breakers
        _tripTiming     := FALSE;
    END_IF;
END_IF;

IF NOT PTRC_Trip_Issued AND NOT RBRF_Fail THEN
    RBRF_BackupTrip := FALSE;
END_IF;

//=============================================================================
// 4. ATCC - automatic transformer cooling & on-load tap control
//=============================================================================

// Cooling stages by top-oil temperature / load (IEC 60076-7 guidance)
Cooling_Stage1 := (TTR_TopOilTemp_C >= 55.0) OR (TTR_LoadPct >= 70.0);
Cooling_Stage2 := (TTR_TopOilTemp_C >= 75.0) OR (TTR_LoadPct >= 95.0);

// Tap control with deadband + 5 s time delay to avoid hunting
IF NOT _tapCmdActive THEN
    IF Voltage_kV > (V_Setpoint_kV + V_Deadband_kV) AND (OLTC_TapPos > -10) THEN
        _lastCmd      := -1;             // need to lower voltage
        _tapCmdActive := TRUE;
        _tapTimer_ms  := SysTick_ms;
    ELSIF Voltage_kV < (V_Setpoint_kV - V_Deadband_kV) AND (OLTC_TapPos < 10) THEN
        _lastCmd      := 1;              // need to raise voltage
        _tapCmdActive := TRUE;
        _tapTimer_ms  := SysTick_ms;
    END_IF;
ELSE
    IF (SysTick_ms - _tapTimer_ms) > 5000 THEN
        Tap_Raise := (_lastCmd = 1);
        Tap_Lower := (_lastCmd = -1);
        _tapCmdActive := FALSE;
    END_IF;
END_IF;

END_FUNCTION_BLOCK
