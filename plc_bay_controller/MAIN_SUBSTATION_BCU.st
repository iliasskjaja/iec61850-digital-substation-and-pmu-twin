//=============================================================================
// MAIN_SUBSTATION_BCU.st
//
// Cyclic Bay Control Unit program (IEC 61131-3) for one 225 kV feeder bay of
// the digital substation twin. Maps the physical process image (%I / %Q) to
// IEC 61850 logical nodes and invokes the CILO/RBRF/ATCC function block.
//
// Logical-node mapping used in comments:
//   XCBR1 = circuit breaker QA1        XSWI_Q1 = busbar isolator
//   XSWI_Q2 = line isolator            XSWI_QE = earthing switch
//   MMXU1 = measurement unit           TTR1   = power transformer
//
// Scan: cyclic task, 10 ms (GOOSE-supervised bays) / 50 ms (ATCC loops).
//
// (c) Iliass Kjaja - 225 kV / 22 kV Digital Substation Twin
//=============================================================================

PROGRAM MAIN_SUBSTATION_BCU
VAR
    // ---- Physical inputs (%IX) from bay terminals / GOOSE subscriptions ----
    DI_XCBR_Closed      AT %IX0.0 : BOOL;   // XCBR1.Pos stVal = closed (52a)
    DI_XCBR_Open        AT %IX0.1 : BOOL;   // XCBR1.Pos stVal = open   (52b)
    DI_Q1_Closed        AT %IX0.2 : BOOL;   // XSWI_Q1.Pos stVal = closed
    DI_Q1_Open          AT %IX0.3 : BOOL;   // XSWI_Q1.Pos stVal = open
    DI_Q2_Closed        AT %IX0.4 : BOOL;   // XSWI_Q2.Pos stVal = closed
    DI_Q2_Open          AT %IX0.5 : BOOL;   // XSWI_Q2.Pos stVal = open
    DI_QE_Closed        AT %IX0.6 : BOOL;   // XSWI_QE.Pos stVal = closed
    DI_QE_Open          AT %IX0.7 : BOOL;   // XSWI_QE.Pos stVal = open
    DI_PTRC_Trip        AT %IX1.0 : BOOL;   // GOOSE: PTRC.Tr.general from IED

    // ---- Analog inputs (%IW) from Merging Unit / transducers ---------------
    AI_LoadCurrent      AT %IW0   : INT;    // MMXU1.A.phsA [0.1 A]
    AI_TopOilTemp       AT %IW1   : INT;    // TTR1.TmpSv  [0.1 deg C]
    AI_BusVoltage       AT %IW2   : INT;    // MMXU1.PhV   [0.01 kV]

    // ---- Physical outputs (%QX) to actuators / GOOSE publications ----------
    DO_XCBR_Close       AT %QX0.0 : BOOL;   // XCBR1.Pos ctlVal close
    DO_XCBR_Trip        AT %QX0.1 : BOOL;   // XCBR1.Pos ctlVal open (trip coil)
    DO_Q1_Close         AT %QX0.2 : BOOL;   // XSWI_Q1 motor close
    DO_Q1_Open          AT %QX0.3 : BOOL;   // XSWI_Q1 motor open
    DO_QE_Close         AT %QX0.4 : BOOL;   // XSWI_QE motor close
    DO_QE_Open          AT %QX0.5 : BOOL;   // XSWI_QE motor open
    DO_RBRF_Backup      AT %QX0.6 : BOOL;   // RBRF1.OpEx general (busbar trip)
    DO_Cooling_Stage1   AT %QX0.7 : BOOL;
    DO_Cooling_Stage2   AT %QX1.0 : BOOL;
    DO_Tap_Raise        AT %QX1.1 : BOOL;   // ATCC1.TapOpRaise
    DO_Tap_Lower        AT %QX1.2 : BOOL;   // ATCC1.TapOpLower

    // ---- Operator / SCADA commands (written by station HMI over MMS) -------
    Cmd_XCBR_Close      : BOOL;
    Cmd_XCBR_Open       : BOOL;
    Cmd_Q1_Open         : BOOL;
    Cmd_Q1_Close        : BOOL;
    Cmd_QE_Close        : BOOL;
    Cmd_QE_Open         : BOOL;

    // ---- Function block instance + support --------------------------------
    BayFB               : FB_BayInterlocking_CILO;
    SysTick_ms          : UDINT;
    InterlockCauseTxt   : STRING[80];
    Blocked             : BOOL;
END_VAR

//=============================================================================
// Millisecond time base (10 ms cyclic task)
//=============================================================================
SysTick_ms := SysTick_ms + 10;

//=============================================================================
// Bay FB invocation: physical image -> CILO / RBRF / ATCC
//=============================================================================
BayFB(
    XCBR_Pos_Closed  := DI_XCBR_Closed,
    XCBR_Pos_Open    := DI_XCBR_Open,
    XSWI_Q1_Closed   := DI_Q1_Closed,
    XSWI_Q1_Open     := DI_Q1_Open,
    XSWI_Q2_Closed   := DI_Q2_Closed,
    XSWI_Q2_Open     := DI_Q2_Open,
    XSWI_QE_Closed   := DI_QE_Closed,
    XSWI_QE_Open     := DI_QE_Open,
    CT_LoadCurrent_A := INT_TO_REAL(AI_LoadCurrent) / 10.0,

    Cmd_XCBR_Close   := Cmd_XCBR_Close,
    Cmd_XCBR_Open    := Cmd_XCBR_Open,
    Cmd_Q1_Close     := Cmd_Q1_Close,
    Cmd_Q1_Open      := Cmd_Q1_Open,
    Cmd_QE_Close     := Cmd_QE_Close,
    Cmd_QE_Open      := Cmd_QE_Open,

    PTRC_Trip_Issued := DI_PTRC_Trip,
    RBRF_Timer_ms    := 150,          // 50BF time dial
    SysTick_ms       := SysTick_ms,

    OLTC_TapPos      := 0,
    TTR_TopOilTemp_C := INT_TO_REAL(AI_TopOilTemp) / 10.0,
    TTR_LoadPct      := 62.5,
    Voltage_kV       := INT_TO_REAL(AI_BusVoltage) / 100.0,
    V_Setpoint_kV    := 22.0,
    V_Deadband_kV    := 0.4
);

//=============================================================================
// Outputs to the process image
//=============================================================================
DO_XCBR_Close     := BayFB.XCBR_Close_Coil;
DO_XCBR_Trip      := BayFB.XCBR_Trip_Coil;
DO_Q1_Close       := BayFB.Q1_Motor_Close;
DO_Q1_Open        := BayFB.Q1_Motor_Open;
DO_QE_Close       := BayFB.QE_Motor_Close;
DO_QE_Open        := BayFB.QE_Motor_Open;
DO_RBRF_Backup    := BayFB.RBRF_BackupTrip;
DO_Cooling_Stage1 := BayFB.Cooling_Stage1;
DO_Cooling_Stage2 := BayFB.Cooling_Stage2;
DO_Tap_Raise      := BayFB.Tap_Raise;
DO_Tap_Lower      := BayFB.Tap_Lower;

Blocked           := BayFB.CILO_BlockActive;
InterlockCauseTxt := BayFB.InterlockCause;

END_PROGRAM
