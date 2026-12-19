#include <string.h>

#include "sja1000_mock.h"
#include "sja1000_regs.h"

sja_mock_t mock;

static void load_rx(void)
{
    const can_frame_t *f;
    unsigned i;
    if (mock.rx_head == mock.rx_tail) {
        mock.regs[SJA_SR] &= (uint8_t)~SR_RBS;
        return;
    }
    f = &mock.rx_queue[mock.rx_head++ % MOCK_LOG_MAX];
    mock.regs[SJA_RXB] = (uint8_t)(f->id >> 3);
    mock.regs[SJA_RXB + 1] = (uint8_t)(((f->id & 7u) << 5) | (f->rtr ? 0x10u : 0u) | f->dlc);
    for (i = 0; i < 8; i++)
        mock.regs[SJA_RXB + 2 + i] = f->data[i];
    mock.regs[SJA_SR] |= SR_RBS;
    mock.regs[SJA_IR] |= 0x01u;                 /* receive interrupt */
}

void mock_power_up(void)
{
    memset(&mock, 0, sizeof mock);
    mock.reset_mode = 1;
    mock.regs[SJA_CR] = CR_RR;
    mock.regs[SJA_SR] = SR_TBS | SR_TCS;
    mock.host_irq = 1;
}

int mock_inject(const can_frame_t *f)
{
    uint8_t id_high = (uint8_t)(f->id >> 3);
    if (((id_high ^ mock.regs[SJA_ACR]) & (uint8_t)~mock.regs[SJA_AMR]) != 0)
        return 0;                               /* acceptance filter */
    mock.rx_queue[mock.rx_tail++ % MOCK_LOG_MAX] = *f;
    if (!(mock.regs[SJA_SR] & SR_RBS))
        load_rx();
    return 1;
}

uint8_t sja_read(uint8_t reg)
{
    uint8_t v;
    if (reg == SJA_CR) {
        if (mock.mode_pending_reads && !mock.mode_stuck && --mock.mode_pending_reads == 0)
            mock.reset_mode = mock.regs[SJA_CR] & CR_RR;
        return (uint8_t)((mock.regs[SJA_CR] & (uint8_t)~CR_RR) | (mock.reset_mode ? CR_RR : 0u));
    }
    if (reg == SJA_SR && mock.tx_pending_reads && !mock.tx_never_completes) {
        if (--mock.tx_pending_reads == 0)
            mock.regs[SJA_SR] |= SR_TCS | SR_TBS;
    }
    if (reg == SJA_IR) {
        v = mock.regs[SJA_IR];
        mock.regs[SJA_IR] = 0;
        return v;
    }
    return mock.regs[reg & 31u];
}

static void transmit(void)
{
    can_frame_t f;
    unsigned i;
    memset(&f, 0, sizeof f);
    f.id = (uint16_t)((mock.regs[SJA_TXB] << 3) | (mock.regs[SJA_TXB + 1] >> 5));
    f.rtr = (uint8_t)((mock.regs[SJA_TXB + 1] >> 4) & 1u);
    f.dlc = (uint8_t)(mock.regs[SJA_TXB + 1] & 0x0Fu);
    for (i = 0; i < 8; i++)
        f.data[i] = mock.regs[SJA_TXB + 2 + i];
    if (mock.tx_count < MOCK_LOG_MAX)
        mock.tx_log[mock.tx_count] = f;
    mock.tx_count++;
    mock.regs[SJA_SR] &= (uint8_t)~(SR_TBS | SR_TCS);
    if (mock.tx_never_completes)
        return;
    if (mock.tx_delay) {
        mock.tx_pending_reads = mock.tx_delay;
        return;
    }
    mock.regs[SJA_SR] |= SR_TBS | SR_TCS;
    mock.regs[SJA_IR] |= 0x02u;                 /* transmit interrupt */
}

void sja_write(uint8_t reg, uint8_t value)
{
    reg &= 31u;
    switch (reg) {
    case SJA_CR:
        mock.regs[SJA_CR] = value;
        if (mock.mode_stuck)
            break;
        if (mock.mode_delay)
            mock.mode_pending_reads = mock.mode_delay;
        else
            mock.reset_mode = value & CR_RR;
        break;
    case SJA_CMR:
        if (mock.reset_mode)
            break;
        if ((value & CMR_TR) && (mock.regs[SJA_SR] & SR_TBS))
            transmit();
        if (value & CMR_RRB)
            load_rx();
        break;
    case SJA_SR:
    case SJA_IR:
        break;                                  /* read only */
    case SJA_ACR: case SJA_AMR: case SJA_BTR0: case SJA_BTR1: case SJA_OCR:
        if (mock.reset_mode)
            mock.regs[reg] = value;
        else
            mock.config_written_in_operating_mode = 1;
        break;
    default:
        if (reg >= SJA_TXB && reg < SJA_TXB + 10 && mock.reset_mode)
            break;                              /* TX buffer locked in reset mode */
        mock.regs[reg] = value;
    }
}

void host_can_irq_enable(int on)
{
    mock.host_irq = on;
    if (!on)
        mock.host_irq_off_seen = 1;
}
