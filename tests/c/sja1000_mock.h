/* Register-level mock of an SJA1000 in BasicCAN mode, for host tests. */
#ifndef SJA1000_MOCK_H
#define SJA1000_MOCK_H

#include "sja1000.h"

#define MOCK_LOG_MAX 16

typedef struct {
    uint8_t  regs[32];
    int      reset_mode;          /* 1 after power-up, as on the real chip */
    unsigned mode_delay;          /* CR reads before a mode change shows */
    unsigned mode_pending_reads;
    int      mode_stuck;          /* 1: the mode never changes */
    unsigned tx_delay;            /* SR reads before TCS is set (0 = at once) */
    unsigned tx_pending_reads;
    int      tx_never_completes;
    int      host_irq;            /* last value given to host_can_irq_enable */
    int      host_irq_off_seen;
    int      config_written_in_operating_mode;
    can_frame_t tx_log[MOCK_LOG_MAX];
    unsigned tx_count;
    can_frame_t rx_queue[MOCK_LOG_MAX];
    unsigned rx_head, rx_tail;
} sja_mock_t;

extern sja_mock_t mock;

void mock_power_up(void);
int  mock_inject(const can_frame_t *f);   /* returns 0 if the acceptance filter drops it */

#endif
