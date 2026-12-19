/*
 * SJA1000 driver, BasicCAN mode. Each function follows one flowchart of the
 * report; the comments name the flowchart boxes.
 */
#include "sja1000.h"
#include "sja1000_regs.h"

static int wait_reset_bit(uint8_t want)
{
    unsigned i;
    for (i = 0; i < CAN_MODE_RETRIES; i++) {
        if ((sja_read(SJA_CR) & CR_RR) == want)
            return CAN_OK;
    }
    return CAN_ETIMEOUT;
}

int can_init(const can_config_t *cfg)
{
    /* disable CAN interrupt source in the host controller */
    host_can_irq_enable(0);

    /* enter reset mode, loop until reset mode is present */
    sja_write(SJA_CR, CR_RR);
    if (wait_reset_bit(CR_RR) != CAN_OK)
        return CAN_ETIMEOUT;

    /* clock divider: BasicCAN or PeliCAN, comparator bypass, CLKOUT */
    sja_write(SJA_CDR, (uint8_t)(cfg->cdr & (uint8_t)~CDR_PELICAN));
    /* acceptance code and mask */
    sja_write(SJA_ACR, cfg->acr);
    sja_write(SJA_AMR, cfg->amr);
    /* bus timing */
    sja_write(SJA_BTR0, cfg->btr0);
    sja_write(SJA_BTR1, cfg->btr1);
    /* output control */
    sja_write(SJA_OCR, cfg->ocr);

    /* enter operating mode, loop until reset mode is absent */
    sja_write(SJA_CR, 0u);
    if (wait_reset_bit(0u) != CAN_OK)
        return CAN_ETIMEOUT;

    /* if used: enable CAN interrupts and the host interrupt source */
    if (cfg->cr_irq) {
        sja_write(SJA_CR, (uint8_t)(cfg->cr_irq & (CR_RIE | CR_TIE | CR_EIE | CR_OIE)));
        host_can_irq_enable(1);
    }
    return CAN_OK;
}

int can_putd(const can_frame_t *f)
{
    unsigned i;

    if (f->id > 0x7FFu || f->dlc > 8u)
        return CAN_EINVAL;

    /* test the transmit flag, bit 2 of the status register */
    if (!(sja_read(SJA_SR) & SR_TBS))
        return CAN_BUSY;

    /* store the identifier, RTR and DLC; data bytes only for a data frame */
    sja_write(SJA_TXB, (uint8_t)(f->id >> 3));
    sja_write(SJA_TXB + 1u, (uint8_t)(((f->id & 0x7u) << 5) | (f->rtr ? 0x10u : 0u) | f->dlc));
    if (!f->rtr) {
        for (i = 0; i < f->dlc; i++)
            sja_write((uint8_t)(SJA_TXB + 2u + i), f->data[i]);
    }

    /* start the transmission: bit 0 of the command register */
    sja_write(SJA_CMR, CMR_TR);

    /* test if the transmission is complete */
    for (i = 0; i < CAN_TX_POLLS; i++) {
        if (sja_read(SJA_SR) & SR_TCS) {
            /* clear the transmit interrupt flag (reading IR clears it) */
            (void)sja_read(SJA_IR);
            return CAN_OK;
        }
    }
    return CAN_TX_PENDING;
}

int can_getd(can_frame_t *f)
{
    unsigned i;
    uint8_t b0, b1;

    /* test the receive flag, bit 0 of the status register */
    if (!(sja_read(SJA_SR) & SR_RBS))
        return CAN_NO_FRAME;

    /* copy the frame out of the receive buffer */
    b0 = sja_read(SJA_RXB);
    b1 = sja_read(SJA_RXB + 1u);
    f->id  = (uint16_t)(((uint16_t)b0 << 3) | (b1 >> 5));
    f->rtr = (uint8_t)((b1 >> 4) & 1u);
    f->dlc = (uint8_t)(b1 & 0x0Fu);
    if (f->dlc > 8u)
        f->dlc = 8u;               /* DLC 9..15 still means 8 bytes */
    for (i = 0; i < 8u; i++)
        f->data[i] = (!f->rtr && i < f->dlc) ? sja_read((uint8_t)(SJA_RXB + 2u + i)) : 0u;

    /* release the receive buffer: bit 2 of the command register */
    sja_write(SJA_CMR, CMR_RRB);
    /* clear the interrupt flag */
    (void)sja_read(SJA_IR);
    return CAN_OK;
}
