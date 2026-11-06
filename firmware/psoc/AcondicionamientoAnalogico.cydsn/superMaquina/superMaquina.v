
//`#start header` -- edit after this line, do not edit this line
// ========================================
//
// Copyright YOUR COMPANY, THE YEAR
// All Rights Reserved
// UNPUBLISHED, LICENSED SOFTWARE.
//
// CONFIDENTIAL AND PROPRIETARY INFORMATION
// WHICH IS THE PROPERTY OF your company.
//
// ========================================
`include "cypress.v"
//`#end` -- edit above this line, do not edit this line
// Generated on 10/26/2026 at 18:11
// Component: superMaquina
module superMaquina (
	output  drq_adc_ram,
	output  drq_adc_to_filter,
	output  drq_filter_ram,
	output [7:0] error,
	output  irq,
	output  reset_cnt,
	output  SOC_adc,
	output [7:0] state,
	output [7:0] status,
	output [7:0] timer_event,
	input  [7:0] cfg,
	input   clk,
	input  [7:0] ctrl,
	input   dma_req_filter,
	input   eoc_adc,
	input   nrq_dma_adc,
	input   nrq_dma_filter,
	input   reset,
	input   sync_det,
	input   tc_0,
	input   tc_1,
	input   tc_2,
	input   tc_3
);

//`#start body` -- edit after this line, do not edit this line

parameter ST_IDLE     = 3'd0;
parameter ST_ARMED    = 3'd1;
parameter ST_SAMPLING = 3'd2;
parameter ST_DONE     = 3'd3;
parameter ST_ERROR    = 3'd4;

parameter SRC_RAW      = 2'b00;
parameter SRC_FILTER   = 2'b01;
parameter SRC_COMBINED = 2'b10;
parameter SRC_DEBUG    = 2'b11;

wire ctrl_arm          = ctrl[0];
wire ctrl_start_now    = ctrl[1];
wire ctrl_stop         = ctrl[2];
wire ctrl_clear_flags  = ctrl[3];
wire ctrl_use_sync     = ctrl[4];
wire ctrl_load_batch_lo = ctrl[5];
wire ctrl_engine_en    = ctrl[6];
wire ctrl_load_batch_hi = ctrl[7];

wire [1:0] sample_source = cfg[1:0];
wire cfg_irq_batch_en    = cfg[2];
wire cfg_irq_sync_en     = cfg[3];
wire cfg_irq_error_en    = cfg[4];
/* cfg[5..7] libres. El asentamiento FIR usa el contador fixed a 1 kHz. */

wire source_raw      = (sample_source == SRC_RAW) || (sample_source == SRC_DEBUG);
wire source_filter   = (sample_source == SRC_FILTER);
wire source_combined = (sample_source == SRC_COMBINED);

wire capture_raw_dma      = source_raw || source_combined;
wire capture_filter_path  = source_filter || source_combined;

wire bypass_raw_dma       = (!ctrl_engine_en) && (source_raw || source_combined);
wire bypass_filter_path   = (!ctrl_engine_en) && (source_filter || source_combined);
reg [2:0] state_reg;
reg error_state_reg;
reg ctrl_arm_d;
reg ctrl_start_now_d;
reg ctrl_stop_d;
reg ctrl_clear_flags_d;
reg ctrl_load_batch_lo_d;
reg ctrl_load_batch_hi_d;
reg event_ack_d;
reg nrq_dma_adc_d;
reg nrq_dma_filter_d;
reg sample_done_reg;
reg [3:0] timer_event_meta_reg;
reg [3:0] timer_event_sync_reg;
reg [3:0] timer_event_live_d;
reg [3:0] timer_event_pending_reg;
reg sample_event_pending_reg;
reg warmup_started_reg;
reg irq_reg;
reg [4:0] sample_count_reg;
reg [8:0] batch_count_reg;

wire arm_pulse         = ctrl_arm & ~ctrl_arm_d & !ctrl_clear_flags;
wire start_now_pulse   = ctrl_start_now & ~ctrl_start_now_d & !ctrl_clear_flags;
wire stop_pulse        = ctrl_stop & ~ctrl_stop_d & !ctrl_clear_flags;
/* CLEAR_FLAGS+STOP reserva un opcode de ACK selectivo. ARM/START/LOAD_LO
 * codifican el indice 0..3 y las acciones normales quedan inhibidas. */
wire event_ack_level = ctrl_clear_flags && ctrl_stop;
wire event_ack_pulse = event_ack_level && !event_ack_d;
wire [3:0] event_ack_mask = {ctrl_load_batch_lo, 1'b0,
                             ctrl_start_now, ctrl_arm};
wire clear_flags_pulse = ctrl_clear_flags && !ctrl_clear_flags_d &&
                         !ctrl_stop;
wire load_batch_lo_pulse = ctrl_load_batch_lo && !ctrl_load_batch_lo_d &&
                           !ctrl_clear_flags;
wire load_batch_hi_pulse = ctrl_load_batch_hi & ~ctrl_load_batch_hi_d & !ctrl_clear_flags;
wire sampling_active = ctrl_engine_en && (state_reg == ST_SAMPLING);
wire nrq_dma_adc_rise = nrq_dma_adc & ~nrq_dma_adc_d;
wire nrq_dma_filter_rise = nrq_dma_filter & ~nrq_dma_filter_d;
/* Un registro corta el camino DMA -> seleccion -> contadores/FSM/IRQ.
 * Latencia adicional: un BUS_CLK (41.7 ns), frente a 500 us entre muestras. */
wire sample_done_rise = sample_done_reg;
wire sample_irq_event = sample_done_rise &&
                        (sampling_active || bypass_raw_dma || bypass_filter_path);
/* tc_2 pertenece al Counter de precalentamiento, no a gestion de timers. */
wire [3:0] timer_event_live = {tc_3, tc_2, tc_1, tc_0};
/* Los TC vienen de timers fixed con otro reloj. Dos etapas evitan usar una
 * entrada asincrona directamente en el latch/IRQ; el pulso TC dura muchos
 * ciclos de clk y no se acorta con esta sincronizacion. */
wire [3:0] timer_event_rise = timer_event_sync_reg & ~timer_event_live_d & 4'b1011;
wire sample_will_close_batch = (sample_count_reg == 5'd0);
/* Se carga objetivo-1 y se descuenta al cerrar cada lote: conserva el cierre
 * hardware sin un segundo registro de limite ni un comparador de 9 bits. */
wire batch_will_finish_capture = (batch_count_reg == 9'd0);

/* En ST_ARMED se alimenta el FIR durante la espera, sin guardar muestras. */
wire filter_feed_active = ctrl_engine_en && capture_filter_path &&
                          ((state_reg == ST_SAMPLING) || (state_reg == ST_ARMED));

/* El SOC externo pasa directo en bypass. Con el motor habilitado la puerta se
 * abre en ARMED (mantiene caliente el FIR sin guardar) y en SAMPLING. Es una
 * puerta combinacional: firmware debe cambiar ENGINE_EN/estado con sync_det en
 * bajo (el orden actual para ADC y ARM lo cumple) para no recortar un pulso. */
wire soc_gate_open = !ctrl_engine_en ||
                     (state_reg == ST_ARMED) || (state_reg == ST_SAMPLING);
wire sync_start_ready = ctrl_use_sync &&
    ((source_raw && sync_det) ||
     (capture_filter_path && warmup_started_reg && timer_event_sync_reg[2]));
wire sync_irq_event = ctrl_engine_en && (state_reg == ST_ARMED) &&
                      sync_start_ready && cfg_irq_sync_en;
wire stop_irq_event = stop_pulse && ctrl_engine_en && (state_reg != ST_IDLE);
wire invalid_state = (state_reg > ST_ERROR);

/* Reset sostenido: el fixed lo muestrea con su reloj de 1 kHz. Se libera
 * despues del primer EOC real y de observar TC bajo (descarta TC anterior).
 * Un nivel SOC sin conversion no inicia el tiempo de asentamiento. */
assign reset_cnt         = reset || !warmup_started_reg;

assign drq_adc_ram       = ctrl_engine_en ? (sampling_active && capture_raw_dma && eoc_adc) :
                                            (bypass_raw_dma && eoc_adc);
assign drq_adc_to_filter = ctrl_engine_en ? (filter_feed_active && eoc_adc) :
                                            (bypass_filter_path && eoc_adc);
assign drq_filter_ram    = ctrl_engine_en ? (filter_feed_active && dma_req_filter) :
                                            (bypass_filter_path && dma_req_filter);
assign SOC_adc           = sync_det && soc_gate_open;

assign irq               = irq_reg;
assign error             = {3'b000, error_state_reg, 4'b0000};
/* bit4 distingue IRQ de muestra de gestion de timers. Los cinco bits quedan
 * sticky hasta EVENT_ACK; el ACK es set-dominant si coincide con evento nuevo. */
assign timer_event       = {3'b000, sample_event_pending_reg,
                           timer_event_pending_reg};
/* Nota: exponer batch_count_reg en state[7:3] NO entra en los 24 UDB de este
 * diseno (el fitter falla con E2071); si se necesita progreso de lotes en el
 * ARM hay que liberar PLD antes. */
assign state             = {5'b00000, state_reg};
assign status            = {
    1'b0,
    1'b0,
    1'b0,
    (state_reg == ST_ERROR),
    (state_reg == ST_DONE),
    (state_reg == ST_SAMPLING),
    (state_reg == ST_ARMED),
    (state_reg == ST_IDLE)
};

/* Contadores separados de la FSM para no replicar su multiplexor de estados
 * por cada bit de acarreo. La FSM conserva el cierre exacto de la captura. */
always @(posedge clk or posedge reset)
begin
    if (reset)
        sample_count_reg <= 5'd29;
    else if (!sampling_active || clear_flags_pulse || stop_pulse)
        sample_count_reg <= 5'd29;
    else if (sample_done_rise)
    begin
        if (sample_will_close_batch)
            sample_count_reg <= 5'd29;
        else
            sample_count_reg <= sample_count_reg - 5'd1;
    end
end

always @(posedge clk or posedge reset)
begin
    if (reset)
        batch_count_reg <= 9'd0;
    else if (load_batch_lo_pulse)
        batch_count_reg[7:0] <= cfg;
    else if (load_batch_hi_pulse)
        batch_count_reg[8] <= cfg[0];
    else if (sampling_active && sample_done_rise && sample_will_close_batch)
        batch_count_reg <= batch_count_reg - 9'd1;
end

always @(posedge clk or posedge reset)
begin
    if (reset)
    begin
        state_reg             <= ST_IDLE;
        error_state_reg       <= 1'b0;
        ctrl_arm_d            <= 1'b0;
        ctrl_start_now_d      <= 1'b0;
        ctrl_stop_d           <= 1'b0;
        ctrl_clear_flags_d    <= 1'b0;
        ctrl_load_batch_lo_d  <= 1'b0;
        ctrl_load_batch_hi_d  <= 1'b0;
        event_ack_d           <= 1'b0;
        nrq_dma_adc_d         <= 1'b0;
        nrq_dma_filter_d      <= 1'b0;
        sample_done_reg       <= 1'b0;
        timer_event_meta_reg  <= 4'b0000;
        timer_event_sync_reg  <= 4'b0000;
        timer_event_live_d    <= 4'b0000;
        timer_event_pending_reg <= 4'b0000;
        sample_event_pending_reg <= 1'b0;
        warmup_started_reg    <= 1'b0;
        irq_reg               <= 1'b0;
    end
    else
    begin
        ctrl_arm_d           <= ctrl_arm;
        ctrl_start_now_d     <= ctrl_start_now;
        ctrl_stop_d          <= ctrl_stop;
        ctrl_clear_flags_d   <= ctrl_clear_flags;
        ctrl_load_batch_lo_d <= ctrl_load_batch_lo;
        ctrl_load_batch_hi_d <= ctrl_load_batch_hi;
        event_ack_d          <= event_ack_level;
        nrq_dma_adc_d        <= nrq_dma_adc;
        nrq_dma_filter_d     <= nrq_dma_filter;
        sample_done_reg <= (source_filter || source_combined) ?
                            nrq_dma_filter_rise : nrq_dma_adc_rise;
        timer_event_meta_reg <= timer_event_live;
        timer_event_sync_reg <= timer_event_meta_reg;
        timer_event_live_d   <= timer_event_sync_reg;

        if (!ctrl_engine_en || state_reg != ST_ARMED || arm_pulse)
            warmup_started_reg <= 1'b0;
        else if (eoc_adc && !timer_event_sync_reg[2])
            warmup_started_reg <= 1'b1;

        /* IRQ por pulso, nunca por nivel sticky: no hay tormenta mientras el
         * ARM atiende. Los pending sobreviven hasta el ACK separado. */
        /* OR plano de causas: el cierre de lote/DONE ya lleva SAMPLE.
         * Evita una cadena de prioridades de la FSM sobre cada IRQ. */
        irq_reg <= sample_irq_event || (|timer_event_rise) || sync_irq_event ||
                   stop_irq_event || (invalid_state && cfg_irq_error_en);

        /* El Status Register es transparente: conservar SAMPLE hasta que
         * la ISR lo lea y lo reconozca. Un nuevo evento domina al ACK. */
        sample_event_pending_reg <= sample_irq_event |
            (sample_event_pending_reg & !(event_ack_pulse && ctrl_load_batch_hi));
        timer_event_pending_reg <= timer_event_pending_reg | timer_event_rise;
        if (event_ack_pulse)
            timer_event_pending_reg <= (timer_event_pending_reg &
                                        ~event_ack_mask) | timer_event_rise;

        if (!ctrl_engine_en)
        begin
            state_reg        <= ST_IDLE;

            if (clear_flags_pulse)
            begin
                error_state_reg <= 1'b0;
            end
        end
        else if (clear_flags_pulse)
        begin
            error_state_reg       <= 1'b0;

            if ((state_reg == ST_DONE) || (state_reg == ST_ERROR))
            begin
                state_reg <= ST_IDLE;
            end
        end
        else if (stop_pulse)
        begin
            if (state_reg != ST_IDLE)
            begin
                state_reg <= ST_DONE;
            end
        end
        else
        begin
            case (state_reg)
                ST_IDLE:
                begin
                    if (arm_pulse)
                    begin
                        state_reg <= ST_ARMED;
                    end
                    else if (start_now_pulse)
                    begin
                        state_reg <= ST_SAMPLING;
                    end
                end

                ST_ARMED:
                begin
                    if (start_now_pulse || sync_start_ready)
                    begin
                        state_reg <= ST_SAMPLING;
                    end
                end

                ST_SAMPLING:
                begin
                    if (sample_done_rise)
                    begin
                        if (sample_will_close_batch)
                        begin
                            if (batch_will_finish_capture)
                            begin
                                state_reg <= ST_DONE;
                            end
                        end
                    end
                end

                ST_DONE:
                begin
                    if (arm_pulse)
                    begin
                        state_reg <= ST_ARMED;
                    end
                    else if (start_now_pulse)
                    begin
                        state_reg <= ST_SAMPLING;
                    end
                end

                ST_ERROR:
                begin
                end

                default:
                begin
                    state_reg <= ST_ERROR;
                    error_state_reg <= 1'b1;
                end
            endcase
        end
    end
end

//`#end` -- edit above this line, do not edit this line
endmodule
//`#start footer` -- edit after this line, do not edit this line
//`#end` -- edit above this line, do not edit this line
