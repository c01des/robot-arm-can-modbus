/* Host tests for firmware/sja1000.c against the register mock. */
#include <stdio.h>
#include <string.h>

#include "sja1000.h"
#include "sja1000_mock.h"
#include "sja1000_regs.h"

static int checks, failures;
#define CHECK(cond) do { checks++; if (!(cond)) { failures++; \
    printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #cond); } } while (0)

/* 50 kbit/s at 16 MHz, sample point 87.5 % (from scripts/report_check.py) */
static const can_config_t cfg50k = { 0x40u /* CBP */, 0x00u, 0xFFu, 0x49u, 0x1Cu, 0x1Au, 0u };

static can_frame_t frame(uint16_t id, uint8_t dlc, uint8_t first)
{
    can_frame_t f;
    unsigned i;
    memset(&f, 0, sizeof f);
    f.id = id;
    f.dlc = dlc;
    for (i = 0; i < dlc; i++)
        f.data[i] = (uint8_t)(first + i);
    return f;
}

static void test_init_configures_in_reset_mode(void)
{
    can_config_t c = cfg50k;
    c.cdr |= CDR_PELICAN;                    /* driver must force BasicCAN */
    mock_power_up();
    mock.reset_mode = 0;                     /* already running: must enter reset first */
    CHECK(can_init(&c) == CAN_OK);
    CHECK(mock.host_irq_off_seen);
    CHECK(!mock.config_written_in_operating_mode);
    CHECK(mock.regs[SJA_BTR0] == 0x49u && mock.regs[SJA_BTR1] == 0x1Cu);
    CHECK(mock.regs[SJA_ACR] == 0x00u && mock.regs[SJA_AMR] == 0xFFu);
    CHECK(mock.regs[SJA_OCR] == 0x1Au);
    CHECK((mock.regs[SJA_CDR] & CDR_PELICAN) == 0u);
    CHECK(mock.reset_mode == 0);             /* operating mode at the end */
    CHECK(mock.host_irq == 0);               /* polling: host interrupt stays off */
}

static void test_init_with_interrupts(void)
{
    can_config_t c = cfg50k;
    c.cr_irq = CR_RIE | CR_TIE;
    mock_power_up();
    CHECK(can_init(&c) == CAN_OK);
    CHECK((mock.regs[SJA_CR] & (CR_RIE | CR_TIE)) == (CR_RIE | CR_TIE));
    CHECK(mock.host_irq == 1);
    CHECK(mock.reset_mode == 0);
}

static void test_init_waits_for_mode_change(void)
{
    mock_power_up();
    mock.mode_delay = 5;
    CHECK(can_init(&cfg50k) == CAN_OK);
    CHECK(!mock.config_written_in_operating_mode);
    CHECK(mock.regs[SJA_BTR0] == 0x49u);
}

static void test_init_times_out(void)
{
    mock_power_up();
    mock.reset_mode = 0;
    mock.mode_stuck = 1;
    CHECK(can_init(&cfg50k) == CAN_ETIMEOUT);
}

static void test_putd_data_frame(void)
{
    can_frame_t f = frame(0x123u, 8u, 0xA0u);
    mock_power_up();
    CHECK(can_init(&cfg50k) == CAN_OK);
    CHECK(can_putd(&f) == CAN_OK);
    CHECK(mock.tx_count == 1u);
    CHECK(mock.tx_log[0].id == 0x123u && mock.tx_log[0].dlc == 8u && mock.tx_log[0].rtr == 0u);
    CHECK(memcmp(mock.tx_log[0].data, f.data, 8) == 0);
    CHECK(mock.regs[SJA_IR] == 0u);          /* transmit flag cleared */
}

static void test_putd_remote_frame_writes_no_data(void)
{
    can_frame_t f = frame(0x7FFu, 4u, 0x11u);
    f.rtr = 1u;
    mock_power_up();
    CHECK(can_init(&cfg50k) == CAN_OK);
    CHECK(can_putd(&f) == CAN_OK);
    CHECK(mock.tx_log[0].rtr == 1u && mock.tx_log[0].dlc == 4u && mock.tx_log[0].id == 0x7FFu);
    CHECK(mock.regs[SJA_TXB + 2] == 0u);     /* data bytes untouched */
}

static void test_putd_busy_invalid_and_pending(void)
{
    can_frame_t f = frame(0x10u, 2u, 0u);
    can_frame_t bad_id = frame(0x800u, 1u, 0u);
    can_frame_t bad_dlc = frame(0x10u, 1u, 0u);
    bad_dlc.dlc = 9u;
    mock_power_up();
    CHECK(can_init(&cfg50k) == CAN_OK);
    CHECK(can_putd(&bad_id) == CAN_EINVAL);
    CHECK(can_putd(&bad_dlc) == CAN_EINVAL);
    mock.regs[SJA_SR] &= (uint8_t)~SR_TBS;
    CHECK(can_putd(&f) == CAN_BUSY);
    CHECK(mock.tx_count == 0u);
    mock.regs[SJA_SR] |= SR_TBS;
    mock.tx_never_completes = 1;
    CHECK(can_putd(&f) == CAN_TX_PENDING);
    mock.tx_never_completes = 0;
    mock.regs[SJA_SR] |= SR_TBS | SR_TCS;
    mock.tx_delay = 20;
    CHECK(can_putd(&f) == CAN_OK);           /* waits for TCS */
}

static void test_getd(void)
{
    can_frame_t a = frame(0x200u, 3u, 1u), b = frame(0x201u, 8u, 9u), r;
    mock_power_up();
    CHECK(can_init(&cfg50k) == CAN_OK);
    CHECK(can_getd(&r) == CAN_NO_FRAME);
    CHECK(mock_inject(&a) && mock_inject(&b));
    CHECK(can_getd(&r) == CAN_OK);
    CHECK(r.id == 0x200u && r.dlc == 3u && r.data[0] == 1u && r.data[2] == 3u && r.data[3] == 0u);
    CHECK(can_getd(&r) == CAN_OK);           /* buffer released, next frame loaded */
    CHECK(r.id == 0x201u && r.dlc == 8u && r.data[7] == 16u);
    CHECK(can_getd(&r) == CAN_NO_FRAME);
    CHECK(mock.regs[SJA_IR] == 0u);
}

static void test_acceptance_filter(void)
{
    can_config_t c = cfg50k;
    can_frame_t in = frame(0x120u, 1u, 0u), out = frame(0x320u, 1u, 0u), r;
    c.acr = 0x24u;                           /* accept ID.10..3 = 0x24, so IDs 0x120..0x127 */
    c.amr = 0x00u;
    mock_power_up();
    CHECK(can_init(&c) == CAN_OK);
    CHECK(mock_inject(&out) == 0);
    CHECK(mock_inject(&in) == 1);
    CHECK(can_getd(&r) == CAN_OK && r.id == 0x120u);
}

static void test_report_cycle_round_trip(void)
{
    /* The five frames of one cycle: set point (3 bytes), command (4), 3 x position (8).
       Identifiers are test values; the report does not give any. */
    can_frame_t sent[5], got;
    unsigned i;
    sent[0] = frame(0x100u, 3u, 0x10u);
    sent[1] = frame(0x101u, 4u, 0x20u);
    sent[2] = frame(0x181u, 8u, 0x30u);
    sent[3] = frame(0x182u, 8u, 0x40u);
    sent[4] = frame(0x183u, 8u, 0x50u);
    mock_power_up();
    CHECK(can_init(&cfg50k) == CAN_OK);
    for (i = 0; i < 5; i++) {
        CHECK(can_putd(&sent[i]) == CAN_OK);
        CHECK(mock_inject(&mock.tx_log[i]));  /* loop the bus back */
        CHECK(can_getd(&got) == CAN_OK);
        CHECK(got.id == sent[i].id && got.dlc == sent[i].dlc);
        CHECK(memcmp(got.data, sent[i].data, sent[i].dlc) == 0);
    }
}

int main(void)
{
    test_init_configures_in_reset_mode();
    test_init_with_interrupts();
    test_init_waits_for_mode_change();
    test_init_times_out();
    test_putd_data_frame();
    test_putd_remote_frame_writes_no_data();
    test_putd_busy_invalid_and_pending();
    test_getd();
    test_acceptance_filter();
    test_report_cycle_round_trip();
    printf("%d checks, %d failed\n", checks, failures);
    return failures != 0;
}
