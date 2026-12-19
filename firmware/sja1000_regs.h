/* SJA1000 register map and bits, BasicCAN mode (SJA1000 data sheet). */
#ifndef SJA1000_REGS_H
#define SJA1000_REGS_H

#define SJA_CR    0u    /* control */
#define SJA_CMR   1u    /* command (write only) */
#define SJA_SR    2u    /* status (read only) */
#define SJA_IR    3u    /* interrupt (read clears it) */
#define SJA_ACR   4u    /* acceptance code   (reset mode only) */
#define SJA_AMR   5u    /* acceptance mask   (reset mode only) */
#define SJA_BTR0  6u    /* bus timing 0      (reset mode only) */
#define SJA_BTR1  7u    /* bus timing 1      (reset mode only) */
#define SJA_OCR   8u    /* output control    (reset mode only) */
#define SJA_TXB   10u   /* transmit buffer: 10 = ID.10..3, 11 = ID.2..0 RTR DLC, 12..19 data */
#define SJA_RXB   20u   /* receive buffer, same layout, 20..29 */
#define SJA_CDR   31u   /* clock divider */

/* control register */
#define CR_RR   0x01u   /* reset request */
#define CR_RIE  0x02u   /* receive interrupt enable */
#define CR_TIE  0x04u   /* transmit interrupt enable */
#define CR_EIE  0x08u   /* error interrupt enable */
#define CR_OIE  0x10u   /* overrun interrupt enable */

/* command register */
#define CMR_TR  0x01u   /* transmission request */
#define CMR_AT  0x02u   /* abort transmission */
#define CMR_RRB 0x04u   /* release receive buffer */
#define CMR_CDO 0x08u   /* clear data overrun */

/* status register */
#define SR_RBS  0x01u   /* receive buffer status: a frame is waiting */
#define SR_DOS  0x02u   /* data overrun */
#define SR_TBS  0x04u   /* transmit buffer status: buffer free */
#define SR_TCS  0x08u   /* transmission complete */
#define SR_RS   0x10u   /* receiving */
#define SR_TS   0x20u   /* transmitting */
#define SR_ES   0x40u   /* error status */
#define SR_BS   0x80u   /* bus off */

/* clock divider register */
#define CDR_PELICAN 0x80u  /* 0 = BasicCAN */
#define CDR_CBP     0x40u  /* comparator bypass */
#define CDR_CLKOFF  0x08u

#endif
