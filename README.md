[![CI](https://github.com/iliasskjaja/iec61850-digital-substation-and-pmu-twin/actions/workflows/ci.yml/badge.svg)](https://github.com/iliasskjaja/iec61850-digital-substation-and-pmu-twin/actions/workflows/ci.yml)

# IEC 61850 Digital Substation & PMU Twin (225 kV / 22 kV)

![IEC 61850 digital substation architecture](assets/iec61850_digital_substation_architecture.png)
![GOOSE retransmission timing](assets/goose_retransmission_timing.png)
![PMU synchrophasor, frequency and ROCOF plot](assets/pmu_synchrophasor_rocof_plot.png)
![IEC 61850 logical node hierarchy](assets/iec61850_logical_node_hierarchy.png)
![Single-line diagram and 110 V DC trip wiring](assets/substation_single_line_and_trip_wiring.png)
![Web SCADA HMI during a busbar fault](assets/web_scada_hmi_screenshot.png)

A digital twin of a 225 kV / 22 kV substation bay. Each layer of the IEC 61850 stack is written in the language engineers actually use for it: Verilog for the merging unit, C++17 for the protection IED, IEC 61131-3 Structured Text for the bay controller, SCL XML for configuration, MATLAB/Octave for grid dynamics, Python for the phasor data concentrator, and TypeScript for the station SCADA HMI.

This is a simulation and teaching project. It is not certified protection firmware.

## 6-Language Substation Architecture Matrix

| Layer | Folder | Language | Role | IEC 61850 / IEEE part |
|---|---|---|---|---|
| Process bus | `fpga_merging_unit/` | Verilog (IEEE 1364-2005) | Merging Unit, 4000 Hz SV, PTP timestamps, hardware trip | 61850-9-2LE, IEEE 1588v2 |
| Bay (protection) | `cpp_ied_protection/` | C++17 | GOOSE pub/sub, PTRC.Tr, DFT PMU at 50 fps | 61850-8-1, 61850-5, C37.118 |
| Bay (control) | `plc_bay_controller/` | IEC 61131-3 ST | CILO interlocking, RBRF, ATCC | 61850-7-4 logical nodes |
| Engineering | `scl/` | SCL (XML) | IED capability description | 61850-6 |
| Station (model) | `matlab_grid_model/` | MATLAB / GNU Octave | Busbar fault, CT saturation, power swing, ROCOF | C37.118 |
| Station (analytics) | `python_pdc_analytics/` | Python 3 | PDC, islanding/ROCOF detection, GOOSE latency check, figures | C37.118, 61850-5 |
| Station (HMI) | `web_station_scada/` | TypeScript, HTML5, CSS | Dark-mode SCADA: XCBR states, GOOSE log, PMU vectors | 61850-8-1 |

## IEC 61850 standard breakdown

- **61850-5**: communication requirements. Class P1 trip transfer time is under 3 ms. The IED demo and PDC analyzer both check this.
- **61850-6**: SCL. `scl/Substation_225kV_IED.icd` defines LD0, LLN0, LPHD, XCBR, PTOC, PTRC, MMXU, datasets and a GSEControl block.
- **61850-8-1**: station bus mapping. GOOSE on Layer-2 multicast (EtherType 0x88B8) with `stNum`, `sqNum` and retransmission T0 = 2 ms, T1 = 4 ms, T2 = 8 ms, backing off to a 1000 ms heartbeat.
- **61850-9-2 (LE)**: sampled values. 4000 Hz, 80 samples per cycle at 50 Hz, `smpCnt` aligned to the PTP 1PPS.

## Build and run

### fpga_merging_unit (Verilog)
```bash
cd fpga_merging_unit
iverilog -g2005 -o tb_mu tb_sv_merging_unit_ptp.v sv_merging_unit_ptp.v
vvp tb_mu
```
The testbench checks 80 samples/cycle, 4000 ASDUs/s, 250 us strobe spacing, 1PPS lock, smpCnt alignment and the instantaneous trip. It simulates several seconds of 50 MHz time, so allow some run time.

### cpp_ied_protection (C++17)
```bash
cd cpp_ied_protection
g++ -std=c++17 -O2 -Wall -Wextra -o ied_demo goose_and_pmu_ied.cpp && ./ied_demo
# or: cmake -S . -B build && cmake --build build && ctest --test-dir build
```
Exit code 0 means the Class P1 check and the PMU accuracy check passed. It writes `goose_log.csv`.

### plc_bay_controller (Structured Text)
Import `FB_BayInterlocking_CILO.st` and `MAIN_SUBSTATION_BCU.st` into CODESYS, OpenPLC or TIA Portal (SCL). Run `MAIN_SUBSTATION_BCU` in a 10 ms cyclic task. The files have not been compiled against a PLC runtime here.

### scl
```bash
python3 -c "import xml.dom.minidom as m; m.parse('scl/Substation_225kV_IED.icd'); print('well-formed')"
```
Well-formedness is checked. Full schema validation needs the IEC SCL XSD files.

### matlab_grid_model
```bash
cd matlab_grid_model
octave substation_fault_and_pmu_sim.m     # or: matlab -batch substation_fault_and_pmu_sim
```

### python_pdc_analytics
```bash
cd python_pdc_analytics
python3 generate_assets.py          # writes the 5 matplotlib figures to ../assets (300 DPI)
python3 pdc_stability_analyzer.py   # run ied_demo first to produce goose_log.csv
```
Requires `numpy` and `matplotlib`.

### web_station_scada
```bash
cd web_station_scada
npx -p typescript tsc substation_hmi.ts --target ES2017 --module none --outFile substation_hmi.js
python3 -m http.server 8765
# open http://127.0.0.1:8765/index.html  (add ?fault=1 to auto-trigger the busbar fault)
```
The screenshot `assets/web_scada_hmi_screenshot.png` was captured with headless Chrome at 1440x900 using `?fault=1`.

## Verified results

- C++ IED: GOOSE trip transfer 0.250 ms (limit 3 ms), PMU frequency within 50 mHz of a 49.5 Hz test tone.
- PDC analyzer: built-in disturbance scenario runs and the GOOSE log passes the 3 ms check.
- TypeScript compiles, and the SCL file parses as XML.

## Layout

```
fpga_merging_unit/   cpp_ied_protection/   plc_bay_controller/   scl/
matlab_grid_model/   python_pdc_analytics/ web_station_scada/    assets/
```

Author: Iliass Kjaja
