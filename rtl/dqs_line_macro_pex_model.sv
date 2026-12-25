// SPDX-License-Identifier: Apache-2.0
//
// Behavioral PEX-calibrated functional model for the IHP130 DQS delay-line
// macro (dqs_line_macro).  Simulation only; the synthesizable wrapper is
// rtl/dqs_line_macro_wrap.sv (macro instantiation path).
//
// Delay = code-0 output mux baseline + PEX tap-chain delay of SEL[6:0].
// Tables come from results/ihp130/dqs-line-macro-20261224/analysis/:
//   tap_results_clean.json (128 tap rise delays, TT/SS/FF)
//   out_results.json       (code-0 DQS_CAPTURE output delays)
// Output mux variation across codes is approximated by the code-0 baseline
// (within ~46 ps of the 8-code PEX output transients at the chain ends).
// Fall delays are not separately modeled (PEX fall range is ~0.11-0.28 ns
// shorter than rise); this is a functional/phase-planning model, not a
// timing signoff model.
`timescale 1ps/1ps
`default_nettype none
module dqs_line_macro_pex_model #(
    // 0 = TT (1.20 V, 25 C), 1 = SS (1.08 V, 125 C), 2 = FF (1.32 V, -40 C)
    parameter integer CORNER = 0
) (
    input  wire       CLK_IN,
    output wire       DQS_CAPTURE,
    input  wire [6:0] SEL,
    inout  wire       VPWR,
    inout  wire       VGND
);
    function automatic integer base_delay_ps(input integer corner);
        begin
            case (corner)
                0: base_delay_ps = 654; // tt code-0 output (mux baseline)
                1: base_delay_ps = 1062; // ss code-0 output (mux baseline)
                2: base_delay_ps = 441; // ff code-0 output (mux baseline)
                default: base_delay_ps = 654;
            endcase
        end
    endfunction

    // PEX tap-chain delay (rise), tap 0 = 0 ps.
    function automatic integer tap_delay_ps(input integer corner, input [6:0] code);
        integer d;
        begin
            d = 0;
            case (corner)
                0: begin // tt
                    case (code)
                        7'd0: d = 0;
                        7'd1: d = 58;
                        7'd2: d = 123;
                        7'd3: d = 188;
                        7'd4: d = 253;
                        7'd5: d = 320;
                        7'd6: d = 385;
                        7'd7: d = 454;
                        7'd8: d = 517;
                        7'd9: d = 582;
                        7'd10: d = 647;
                        7'd11: d = 713;
                        7'd12: d = 777;
                        7'd13: d = 841;
                        7'd14: d = 906;
                        7'd15: d = 970;
                        7'd16: d = 1034;
                        7'd17: d = 1100;
                        7'd18: d = 1166;
                        7'd19: d = 1232;
                        7'd20: d = 1297;
                        7'd21: d = 1364;
                        7'd22: d = 1428;
                        7'd23: d = 1491;
                        7'd24: d = 1555;
                        7'd25: d = 1619;
                        7'd26: d = 1682;
                        7'd27: d = 1746;
                        7'd28: d = 1811;
                        7'd29: d = 1877;
                        7'd30: d = 1941;
                        7'd31: d = 2005;
                        7'd32: d = 2070;
                        7'd33: d = 2134;
                        7'd34: d = 2196;
                        7'd35: d = 2260;
                        7'd36: d = 2324;
                        7'd37: d = 2395;
                        7'd38: d = 2477;
                        7'd39: d = 2560;
                        7'd40: d = 2635;
                        7'd41: d = 2703;
                        7'd42: d = 2768;
                        7'd43: d = 2834;
                        7'd44: d = 2900;
                        7'd45: d = 2968;
                        7'd46: d = 3036;
                        7'd47: d = 3105;
                        7'd48: d = 3170;
                        7'd49: d = 3236;
                        7'd50: d = 3302;
                        7'd51: d = 3368;
                        7'd52: d = 3437;
                        7'd53: d = 3504;
                        7'd54: d = 3570;
                        7'd55: d = 3635;
                        7'd56: d = 3699;
                        7'd57: d = 3765;
                        7'd58: d = 3831;
                        7'd59: d = 3897;
                        7'd60: d = 3961;
                        7'd61: d = 4028;
                        7'd62: d = 4095;
                        7'd63: d = 4161;
                        7'd64: d = 4226;
                        7'd65: d = 4291;
                        7'd66: d = 4359;
                        7'd67: d = 4426;
                        7'd68: d = 4492;
                        7'd69: d = 4558;
                        7'd70: d = 4624;
                        7'd71: d = 4691;
                        7'd72: d = 4757;
                        7'd73: d = 4822;
                        7'd74: d = 4886;
                        7'd75: d = 4951;
                        7'd76: d = 5016;
                        7'd77: d = 5081;
                        7'd78: d = 5145;
                        7'd79: d = 5210;
                        7'd80: d = 5274;
                        7'd81: d = 5343;
                        7'd82: d = 5409;
                        7'd83: d = 5473;
                        7'd84: d = 5536;
                        7'd85: d = 5600;
                        7'd86: d = 5663;
                        7'd87: d = 5727;
                        7'd88: d = 5791;
                        7'd89: d = 5857;
                        7'd90: d = 5922;
                        7'd91: d = 5985;
                        7'd92: d = 6050;
                        7'd93: d = 6116;
                        7'd94: d = 6181;
                        7'd95: d = 6247;
                        7'd96: d = 6313;
                        7'd97: d = 6379;
                        7'd98: d = 6443;
                        7'd99: d = 6507;
                        7'd100: d = 6570;
                        7'd101: d = 6634;
                        7'd102: d = 6696;
                        7'd103: d = 6760;
                        7'd104: d = 6823;
                        7'd105: d = 6889;
                        7'd106: d = 6958;
                        7'd107: d = 7025;
                        7'd108: d = 7091;
                        7'd109: d = 7157;
                        7'd110: d = 7220;
                        7'd111: d = 7284;
                        7'd112: d = 7348;
                        7'd113: d = 7415;
                        7'd114: d = 7483;
                        7'd115: d = 7551;
                        7'd116: d = 7616;
                        7'd117: d = 7683;
                        7'd118: d = 7746;
                        7'd119: d = 7810;
                        7'd120: d = 7876;
                        7'd121: d = 7946;
                        7'd122: d = 8010;
                        7'd123: d = 8075;
                        7'd124: d = 8142;
                        7'd125: d = 8209;
                        7'd126: d = 8276;
                        7'd127: d = 8339;
                        default: d = 0;
                    endcase
                end
                1: begin // ss
                    case (code)
                        7'd0: d = 0;
                        7'd1: d = 83;
                        7'd2: d = 183;
                        7'd3: d = 285;
                        7'd4: d = 385;
                        7'd5: d = 489;
                        7'd6: d = 590;
                        7'd7: d = 695;
                        7'd8: d = 794;
                        7'd9: d = 894;
                        7'd10: d = 995;
                        7'd11: d = 1097;
                        7'd12: d = 1196;
                        7'd13: d = 1295;
                        7'd14: d = 1395;
                        7'd15: d = 1495;
                        7'd16: d = 1593;
                        7'd17: d = 1696;
                        7'd18: d = 1797;
                        7'd19: d = 1900;
                        7'd20: d = 2000;
                        7'd21: d = 2104;
                        7'd22: d = 2202;
                        7'd23: d = 2301;
                        7'd24: d = 2399;
                        7'd25: d = 2498;
                        7'd26: d = 2595;
                        7'd27: d = 2695;
                        7'd28: d = 2795;
                        7'd29: d = 2897;
                        7'd30: d = 2997;
                        7'd31: d = 3095;
                        7'd32: d = 3195;
                        7'd33: d = 3294;
                        7'd34: d = 3391;
                        7'd35: d = 3489;
                        7'd36: d = 3588;
                        7'd37: d = 3698;
                        7'd38: d = 3826;
                        7'd39: d = 3955;
                        7'd40: d = 4072;
                        7'd41: d = 4178;
                        7'd42: d = 4279;
                        7'd43: d = 4380;
                        7'd44: d = 4482;
                        7'd45: d = 4587;
                        7'd46: d = 4693;
                        7'd47: d = 4799;
                        7'd48: d = 4902;
                        7'd49: d = 5004;
                        7'd50: d = 5105;
                        7'd51: d = 5207;
                        7'd52: d = 5314;
                        7'd53: d = 5419;
                        7'd54: d = 5521;
                        7'd55: d = 5621;
                        7'd56: d = 5719;
                        7'd57: d = 5822;
                        7'd58: d = 5924;
                        7'd59: d = 6026;
                        7'd60: d = 6125;
                        7'd61: d = 6228;
                        7'd62: d = 6332;
                        7'd63: d = 6435;
                        7'd64: d = 6535;
                        7'd65: d = 6636;
                        7'd66: d = 6742;
                        7'd67: d = 6846;
                        7'd68: d = 6947;
                        7'd69: d = 7049;
                        7'd70: d = 7151;
                        7'd71: d = 7256;
                        7'd72: d = 7357;
                        7'd73: d = 7458;
                        7'd74: d = 7557;
                        7'd75: d = 7657;
                        7'd76: d = 7758;
                        7'd77: d = 7858;
                        7'd78: d = 7958;
                        7'd79: d = 8058;
                        7'd80: d = 8157;
                        7'd81: d = 8264;
                        7'd82: d = 8366;
                        7'd83: d = 8466;
                        7'd84: d = 8563;
                        7'd85: d = 8662;
                        7'd86: d = 8759;
                        7'd87: d = 8857;
                        7'd88: d = 8957;
                        7'd89: d = 9058;
                        7'd90: d = 9159;
                        7'd91: d = 9257;
                        7'd92: d = 9358;
                        7'd93: d = 9460;
                        7'd94: d = 9560;
                        7'd95: d = 9663;
                        7'd96: d = 9763;
                        7'd97: d = 9866;
                        7'd98: d = 9966;
                        7'd99: d = 10064;
                        7'd100: d = 10162;
                        7'd101: d = 10260;
                        7'd102: d = 10357;
                        7'd103: d = 10455;
                        7'd104: d = 10552;
                        7'd105: d = 10655;
                        7'd106: d = 10762;
                        7'd107: d = 10865;
                        7'd108: d = 10968;
                        7'd109: d = 11069;
                        7'd110: d = 11167;
                        7'd111: d = 11265;
                        7'd112: d = 11365;
                        7'd113: d = 11468;
                        7'd114: d = 11573;
                        7'd115: d = 11679;
                        7'd116: d = 11779;
                        7'd117: d = 11884;
                        7'd118: d = 11980;
                        7'd119: d = 12079;
                        7'd120: d = 12182;
                        7'd121: d = 12290;
                        7'd122: d = 12389;
                        7'd123: d = 12490;
                        7'd124: d = 12594;
                        7'd125: d = 12698;
                        7'd126: d = 12800;
                        7'd127: d = 12900;
                        default: d = 0;
                    endcase
                end
                2: begin // ff
                    case (code)
                        7'd0: d = 0;
                        7'd1: d = 42;
                        7'd2: d = 86;
                        7'd3: d = 129;
                        7'd4: d = 174;
                        7'd5: d = 218;
                        7'd6: d = 263;
                        7'd7: d = 308;
                        7'd8: d = 352;
                        7'd9: d = 396;
                        7'd10: d = 439;
                        7'd11: d = 484;
                        7'd12: d = 527;
                        7'd13: d = 570;
                        7'd14: d = 614;
                        7'd15: d = 658;
                        7'd16: d = 701;
                        7'd17: d = 745;
                        7'd18: d = 789;
                        7'd19: d = 834;
                        7'd20: d = 878;
                        7'd21: d = 923;
                        7'd22: d = 966;
                        7'd23: d = 1009;
                        7'd24: d = 1052;
                        7'd25: d = 1095;
                        7'd26: d = 1138;
                        7'd27: d = 1181;
                        7'd28: d = 1225;
                        7'd29: d = 1270;
                        7'd30: d = 1313;
                        7'd31: d = 1356;
                        7'd32: d = 1400;
                        7'd33: d = 1443;
                        7'd34: d = 1485;
                        7'd35: d = 1528;
                        7'd36: d = 1571;
                        7'd37: d = 1619;
                        7'd38: d = 1675;
                        7'd39: d = 1729;
                        7'd40: d = 1779;
                        7'd41: d = 1824;
                        7'd42: d = 1869;
                        7'd43: d = 1913;
                        7'd44: d = 1957;
                        7'd45: d = 2003;
                        7'd46: d = 2049;
                        7'd47: d = 2095;
                        7'd48: d = 2140;
                        7'd49: d = 2184;
                        7'd50: d = 2228;
                        7'd51: d = 2273;
                        7'd52: d = 2319;
                        7'd53: d = 2365;
                        7'd54: d = 2409;
                        7'd55: d = 2453;
                        7'd56: d = 2496;
                        7'd57: d = 2541;
                        7'd58: d = 2585;
                        7'd59: d = 2629;
                        7'd60: d = 2673;
                        7'd61: d = 2718;
                        7'd62: d = 2763;
                        7'd63: d = 2808;
                        7'd64: d = 2851;
                        7'd65: d = 2896;
                        7'd66: d = 2941;
                        7'd67: d = 2986;
                        7'd68: d = 3030;
                        7'd69: d = 3075;
                        7'd70: d = 3119;
                        7'd71: d = 3165;
                        7'd72: d = 3209;
                        7'd73: d = 3253;
                        7'd74: d = 3296;
                        7'd75: d = 3340;
                        7'd76: d = 3384;
                        7'd77: d = 3427;
                        7'd78: d = 3471;
                        7'd79: d = 3515;
                        7'd80: d = 3558;
                        7'd81: d = 3605;
                        7'd82: d = 3649;
                        7'd83: d = 3692;
                        7'd84: d = 3735;
                        7'd85: d = 3778;
                        7'd86: d = 3820;
                        7'd87: d = 3863;
                        7'd88: d = 3907;
                        7'd89: d = 3951;
                        7'd90: d = 3995;
                        7'd91: d = 4038;
                        7'd92: d = 4082;
                        7'd93: d = 4127;
                        7'd94: d = 4170;
                        7'd95: d = 4215;
                        7'd96: d = 4259;
                        7'd97: d = 4303;
                        7'd98: d = 4347;
                        7'd99: d = 4390;
                        7'd100: d = 4433;
                        7'd101: d = 4476;
                        7'd102: d = 4518;
                        7'd103: d = 4561;
                        7'd104: d = 4604;
                        7'd105: d = 4649;
                        7'd106: d = 4695;
                        7'd107: d = 4740;
                        7'd108: d = 4785;
                        7'd109: d = 4829;
                        7'd110: d = 4872;
                        7'd111: d = 4915;
                        7'd112: d = 4958;
                        7'd113: d = 5004;
                        7'd114: d = 5049;
                        7'd115: d = 5095;
                        7'd116: d = 5139;
                        7'd117: d = 5184;
                        7'd118: d = 5226;
                        7'd119: d = 5269;
                        7'd120: d = 5315;
                        7'd121: d = 5361;
                        7'd122: d = 5405;
                        7'd123: d = 5448;
                        7'd124: d = 5494;
                        7'd125: d = 5539;
                        7'd126: d = 5583;
                        7'd127: d = 5626;
                        default: d = 0;
                    endcase
                end
                default: d = 0;
            endcase
            tap_delay_ps = d;
        end
    endfunction

    initial begin
        if (CORNER < 0 || CORNER > 2)
            $error("dqs_line_macro_pex_model: CORNER must be 0/TT, 1/SS or 2/FF");
    end

    function automatic integer out_delay_ps(input [6:0] code);
        begin
            out_delay_ps = base_delay_ps(CORNER) + tap_delay_ps(CORNER, code);
        end
    endfunction

    reg dqs_out = 1'b0;
    // Transport delay; SEL is expected to change only while the read path
    // is idle, matching the macro update contract.
    always @(CLK_IN or SEL) begin
        dqs_out <= #(out_delay_ps(SEL)) CLK_IN;
    end
    assign DQS_CAPTURE = dqs_out;
endmodule
`default_nettype wire
