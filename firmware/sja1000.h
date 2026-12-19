/*
 * SJA1000 driver, BasicCAN mode, CAN 2.0A (11-bit identifiers).
 *
 * Rebuilt from the three flowcharts of the report (can_init, can_putd,
 * can_getd). The original C code is not in the report.
 *
 * The driver reaches the controller only through sja_read() and sja_write(),
 * which the board code (or the test mock) provides.
 */
#ifndef SJA1000_H
#define SJA1000_H

#include <stdint.h>

typedef struct {
    uint16_t id;        /* 11-bit identifier, 0..0x7FF */
    uint8_t  rtr;       /* 1 = remote (request) frame, 0 = data frame */
    uint8_t  dlc;       /* 0..8 data bytes */
    uint8_t  data[8];
} can_frame_t;

typedef struct {
    uint8_t cdr;        /* clock divider: BasicCAN, comparator bypass, CLKOUT */
    uint8_t acr, amr;   /* acceptance code and mask (mask bit 1 = don't care) */
    uint8_t btr0, btr1; /* bus timing */
    uint8_t ocr;        /* output control */
    uint8_t cr_irq;     /* interrupt enable bits to set at the end (0 = polling) */
} can_config_t;

enum {
    CAN_OK          = 0,
    CAN_BUSY        = 1,   /* putd: transmit buffer not free */
    CAN_TX_PENDING  = 2,   /* putd: frame queued, not yet confirmed sent */
    CAN_NO_FRAME    = 3,   /* getd: nothing received */
    CAN_ETIMEOUT    = -1,  /* init: controller did not change mode */
    CAN_EINVAL      = -2   /* bad identifier or DLC */
};

#ifndef CAN_MODE_RETRIES
#define CAN_MODE_RETRIES 1000u
#endif
#ifndef CAN_TX_POLLS
#define CAN_TX_POLLS 1000u
#endif

/* Provided by the board code (or the test mock). */
uint8_t sja_read(uint8_t reg);
void    sja_write(uint8_t reg, uint8_t value);
void    host_can_irq_enable(int on);

int can_init(const can_config_t *cfg);
int can_putd(const can_frame_t *frame);
int can_getd(can_frame_t *frame);

#endif
