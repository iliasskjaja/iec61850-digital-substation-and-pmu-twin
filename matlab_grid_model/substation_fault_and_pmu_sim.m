%==============================================================================
% substation_fault_and_pmu_sim.m
%
% 225 kV / 22 kV digital substation twin - power-system and synchrophasor
% dynamics simulation. 100% MATLAB and GNU Octave compatible (no toolboxes).
%
% Scenario:
%   1. Two-area equivalent grid, 225 kV tie bus (Area 1: slack-ish, Area 2: load)
%   2. Three-phase busbar fault at the 225 kV bus, t = 0.50 s .. 0.65 s
%      (150 ms clearing by the bay protection + GOOSE trip)
%   3. CT saturation transient on the fault-current measurement chain
%   4. Wide-area power swing: phase-angle separation (Delta delta), system
%      frequency and ROCOF (df/dt) as a P-class PMU would report them
%
% Run:  matlab -batch substation_fault_and_pmu_sim   (or:  octave substation_fault_and_pmu_sim.m)
%==============================================================================
clear; clc; close all;

fprintf('=== 225 kV busbar fault + wide-area synchrophasor simulation ===\n\n');

%--------------------------------------------------------------------------
% 1. Network and machine parameters (per-unit on 100 MVA, 225 kV base)
%--------------------------------------------------------------------------
Sbase   = 100e6;            % VA
Vbase   = 225e3;            % V (L-L rms)
f_nom   = 50;               % Hz
H1      = 6.0;              % inertia Area 1 [s]
H2      = 3.0;              % inertia Area 2 [s]
D1      = 1.0;              % damping [pu/pu]
D2      = 1.0;
Pmech1  = 1.20;             % pu generation Area 1
Pmech2  = 0.55;             % pu generation Area 2
Pload1  = 0.80;             % pu load Area 1
Pload2  = 0.95;             % pu load Area 2
X12     = 0.35;             % tie-line reactance [pu]
E1      = 1.05;             % internal emf magnitudes [pu]
E2      = 1.02;

% Fault: bolted 3-phase at the 225 kV bus -> tie power collapses
t_fault_on  = 0.50;         % s
t_fault_off = 0.65;         % s (150 ms protection clearing time)

%--------------------------------------------------------------------------
% 2. Time-domain integration (classical swing model, explicit Euler-ish RK2)
%--------------------------------------------------------------------------
dt   = 1e-4;                % 100 us integration step
tend = 3.0;                 % s
t    = 0:dt:tend;
N    = numel(t);

delta  = zeros(1,N);        % delta1 - delta2 [rad]
w1     = zeros(1,N);        % speed deviations [pu]
w2     = zeros(1,N);

% Pre-fault steady state: P12 = E1*E2/X12 * sin(delta0) = transfer power
P12_0  = Pmech1 - Pload1;                     % 0.40 pu exported 1 -> 2
Pmax   = E1*E2/X12;
delta(1) = asin(min(P12_0/Pmax, 0.999));

for k = 2:N
    in_fault = (t(k) >= t_fault_on) && (t(k) < t_fault_off);
    if in_fault
        P12 = 0.0;                            % busbar fault: transfer lost
    else
        P12 = Pmax * sin(delta(k-1));
    end
    Pe1 = Pload1 + P12;   Pe2 = Pload2 - P12;

    dw1 = (Pmech1 - Pe1 - D1*w1(k-1)) / (2*H1);
    dw2 = (Pmech2 - Pe2 - D2*w2(k-1)) / (2*H2);
    w1(k) = w1(k-1) + dw1*dt;
    w2(k) = w2(k-1) + dw2*dt;
    delta(k) = delta(k-1) + 2*pi*f_nom*(w1(k) - w2(k))*dt;
end

ddelta_deg = delta * 180/pi;                  % phase-angle separation
f1 = f_nom*(1 + w1);                          % Area-1 frequency [Hz]
f2 = f_nom*(1 + w2);
f_sys = (H1*f1 + H2*f2)/(H1 + H2);            % COI frequency

% ROCOF over a 5-cycle (100 ms) sliding window, like a C37.118 P-class PMU
rocof_win = round(0.1/dt);
rocof = zeros(1,N);
for k = (rocof_win+1):N
    rocof(k) = (f_sys(k) - f_sys(k-rocof_win)) / 0.1;
end

%--------------------------------------------------------------------------
% 3. CT saturation transient on the fault-current measurement
%    Primary fault current (225 kV, bolted 3ph): I_f = E1/(Xth) pu
%--------------------------------------------------------------------------
Xth  = 0.12;                                  % Thevenin reactance at bus
If_pu = E1 / Xth;                             % pu fault current
Ibase = Sbase/(sqrt(3)*Vbase);                % A
Ifault_rms = If_pu * Ibase;                   % A rms

CTR = 1200/1;                                 % CT ratio 1200:1
fs_ct = 4000;                                 % merging-unit sample rate [Hz]
t_ct  = 0:1/fs_ct:0.35;                       % 350 ms window around fault
omega = 2*pi*f_nom;
i_prim = sqrt(2)*Ifault_rms .* sin(omega*(t_ct - t_fault_on)) ...
         .* (t_ct >= t_fault_on & t_ct < t_fault_off);
i_sec_true = i_prim / CTR;

% Simple CT saturation model: core flux integrates v_sec; when |flux| exceeds
% the knee flux, the secondary current collapses (exponential remanence)
flux_knee = 1.8;                              % Wb-turn (normalized)
Rburden   = 1.0;                              % ohm
flux  = 0;
i_sec_meas = zeros(size(i_sec_true));
for k = 2:numel(t_ct)
    flux = flux + i_sec_true(k)*Rburden/fs_ct;
    if abs(flux) > flux_knee
        sat = exp(-abs(flux)/flux_knee*3);    % saturated: deep attenuation
    else
        sat = 1;
    end
    i_sec_meas(k) = i_sec_true(k) * sat;
end

%--------------------------------------------------------------------------
% 4. Numeric results
%--------------------------------------------------------------------------
[max_dd, k_max] = max(ddelta_deg);
fprintf('Fault: 3-phase 225 kV busbar fault, %.0f ms clearing time\n', ...
        1000*(t_fault_off - t_fault_on));
fprintf('Fault current (primary): %.1f kA rms (CT 1200:1)\n', Ifault_rms/1e3);
fprintf('Max phase-angle separation: %.1f deg at t=%.2f s\n', max_dd, t(k_max));
fprintf('Min COI frequency: %.3f Hz\n', min(f_sys));
fprintf('Max |ROCOF|: %.2f Hz/s\n', max(abs(rocof)));
stable = (ddelta_deg(end) < 180) && abs(f_sys(end) - f_nom) < 0.5;
fprintf('Transient stability verdict: %s\n\n', ...
        ternary(stable, 'STABLE - swing damped', 'UNSTABLE - out-of-step risk'));

%--------------------------------------------------------------------------
% 5. Figures (headless-safe: written to PNG, display optional)
%--------------------------------------------------------------------------
have_graphics = true;
try
    h = figure('visible','off','Position',[100 100 1200 800]);
catch
    have_graphics = false;
end

if have_graphics
    subplot(4,1,1);
    plot(t, ddelta_deg, 'LineWidth', 1.2); grid on;
    ylabel('\Delta\delta [deg]'); title('Wide-area power swing after 225 kV busbar fault');
    hold on; plot([t_fault_on t_fault_on], ylim, '--r');
    plot([t_fault_off t_fault_off], ylim, '--g'); hold off;

    subplot(4,1,2);
    plot(t, f_sys, 'LineWidth', 1.2); grid on; hold on;
    plot(t, f1, '--', t, f2, '--');
    ylabel('f [Hz]'); legend('COI','Area 1','Area 2');

    subplot(4,1,3);
    plot(t, rocof, 'LineWidth', 1.2); grid on;
    ylabel('ROCOF [Hz/s]');
    hold on; plot([t_fault_on t_fault_on], ylim, '--r');
    plot([t_fault_off t_fault_off], ylim, '--g'); hold off;

    subplot(4,1,4);
    plot(t_ct*1000, i_sec_true, t_ct*1000, i_sec_meas, 'LineWidth', 1.0);
    grid on; xlabel('t [ms]'); ylabel('CT secondary [A]');
    legend('true','measured (saturated)');
    title('CT saturation transient during fault');

    out = 'matlab_fault_and_pmu.png';
    print(h, out, '-dpng', '-r150');
    fprintf('Figure written to %s\n', out);
end

fprintf('=== simulation complete ===\n');

%--------------------------------------------------------------------------
function s = ternary(cond, a, b)
    if cond, s = a; else, s = b; end
end
