/* Runs the real sensor driver (src/drivers/sensors.c) on a simulated I2C bus. */
#include "check.h"
#include "i2c_buses.h"
#include "sensors.h"

static uint8_t icm[256], ap[256], aht[7];
static int fail_bus, fail_sw, ignore_writes;

void bm_delay_ms(uint32_t ms) { (void)ms; }

int i2c2_mem_read(uint8_t a, uint8_t reg, uint8_t *b, uint16_t n)
{
    if (fail_bus) return I2C_ERR_BUS;
    memcpy(b, (a == 0x68 ? icm : ap) + reg, n);
    return I2C_OK;
}

int i2c2_write_reg(uint8_t a, uint8_t reg, uint8_t v)
{
    if (fail_bus) return I2C_ERR_NACK;
    if (!ignore_writes) (a == 0x68 ? icm : ap)[reg] = v;
    return I2C_OK;
}

int sw_i2c_read(uint8_t a, uint8_t *d, uint16_t n)
{
    (void)a;
    if (fail_sw) return I2C_ERR_NACK;
    memcpy(d, aht, n);
    return I2C_OK;
}

int sw_i2c_write(uint8_t a, const uint8_t *d, uint16_t n)
{
    (void)a; (void)d; (void)n;
    return fail_sw ? I2C_ERR_NACK : I2C_OK;
}

static void set_aht(uint32_t hraw, uint32_t traw)
{
    aht[0] = 0x18;
    aht[1] = (uint8_t)(hraw >> 12);
    aht[2] = (uint8_t)(hraw >> 4);
    aht[3] = (uint8_t)((hraw << 4) | (traw >> 16));
    aht[4] = (uint8_t)(traw >> 8);
    aht[5] = (uint8_t)traw;
    aht[6] = aht21_crc8(aht, 6);
    (void)aht21_trigger();
}

static void t_aht(void)
{
    float t = -1, h = -1;
    const uint8_t beef[2] = {0xBE, 0xEF};
    uint8_t st = 0;
    CHECK(aht21_crc8(beef, 2) == 0x92);                        /* published check value for this CRC-8 */
    set_aht(524288, 393216);                                   /* 50 %RH, 25 C */
    CHECK(aht21_fetch(&t, &h) == AHT_OK);
    NEAR(t, 25.0, 1e-3);
    NEAR(h, 50.0, 1e-3);
    t = h = -1;
    aht[4] ^= 1;
    (void)aht21_trigger();
    CHECK(aht21_fetch(&t, &h) == AHT_ERR_CRC && t == -1 && h == -1);   /* outputs untouched on error */
    set_aht(524288, 393216);
    aht[0] |= 0x80;
    CHECK(aht21_fetch(&t, &h) == AHT_ERR_BUSY);
    set_aht(524288, 0xFFFFF);                                  /* 150 C with a valid CRC */
    CHECK(aht21_fetch(&t, &h) == AHT_ERR_RANGE && t == -1);
    memset(aht, 0xFF, sizeof aht);                             /* floating bus */
    (void)aht21_trigger();
    CHECK(aht21_fetch(&t, &h) != AHT_OK);
    set_aht(524288, 393216);
    CHECK(aht21_init(&st) == AHT_OK && st == 0x18 && aht21_trigger() == AHT_OK);
    fail_sw = 1;
    CHECK(aht21_fetch(&t, &h) == AHT_ERR_NACK);
    CHECK(aht21_trigger() == AHT_ERR_NACK && aht21_init(&st) == AHT_ERR_NACK);
    fail_sw = 0;
    set_aht(524288, 393216);
    fail_sw = 1;
    CHECK(aht21_trigger() == AHT_ERR_NACK);
    fail_sw = 0;                                             /* old valid conversion still readable */
    t = h = -1;
    CHECK(aht21_fetch(&t, &h) == AHT_ERR_STATE && t == -1 && h == -1);
    CHECK(aht21_trigger() == AHT_OK && aht21_fetch(&t, &h) == AHT_OK);
    CHECK(aht21_fetch(&t, &h) == AHT_ERR_STATE);                /* cannot re-label the same sample */
    aht[0] &= (uint8_t)~0x08u;
    aht[6] = aht21_crc8(aht, 6);
    CHECK(aht21_init(&st) == AHT_ERR_STATE);                   /* calibration never enabled */
    CHECK(aht21_trigger() == AHT_OK && aht21_fetch(&t, &h) == AHT_ERR_STATE);
}

static void t_ap3216c(void)
{
    als_reading_t r;
    CHECK(ap3216c_init());
    ap[0x0C] = 0x34; ap[0x0D] = 0x12;                          /* ALS 0x1234 */
    ap[0x0E] = 0x0F; ap[0x0F] = 0x3F;                          /* PS 1023 */
    ap[0x0A] = 0x03; ap[0x0B] = 0xFF;
    CHECK(ap3216c_read(&r) && r.als == 0x1234 && r.ps == 1023 && r.ir == 1023 && r.ps_valid);
    NEAR(ap3216c_lux(1000), 350.0, 1e-3);
    ap[0x0E] |= 0x40;                                          /* IR overflow: proximity invalid */
    CHECK(ap3216c_read(&r) && !r.ps_valid);
    fail_bus = 1;
    CHECK(!ap3216c_read(&r) && !ap3216c_init());
    fail_bus = 0;
}

static void t_icm(void)
{
    static const uint8_t frame[14] = {0x10, 0x00, 0xF0, 0x00, 0, 1, 0, 0, 0x01, 0x48, 0xFE, 0xB8, 0, 2};
    imu_info_t i;
    bm_raw_imu_t r;
    icm[0x75] = 0xAF;
    CHECK(icm_init(&i) && i.present && i.config_verified);
    memcpy(icm + 0x3B, frame, sizeof frame);
    CHECK(icm_read(&r, NULL) == IMU_OK && r.ax == 4096 && r.ay == -4096 && r.az == 1);
    CHECK(r.gx == 328 && r.gy == -328 && r.gz == 2);
    memset(icm + 0x3B, 0, sizeof frame);
    CHECK(icm_read(&r, NULL) == IMU_ERR_STUCK);
    memset(icm + 0x3B, 0xFF, sizeof frame);
    CHECK(icm_read(&r, NULL) == IMU_ERR_STUCK);
    icm[0x75] = 0x12;
    CHECK(!icm_init(&i) && !i.present);                        /* wrong chip */
    icm[0x75] = 0xAF;
    memset(icm + 0x19, 0, 8);
    ignore_writes = 1;
    CHECK(!icm_init(&i) && i.present && !i.config_verified);   /* register read-back mismatch */
    ignore_writes = 0;
    fail_bus = 1;
    CHECK(!icm_init(&i) && icm_read(&r, NULL) == IMU_ERR_BUS);
    fail_bus = 0;
}

int main(void)
{
    RUN(t_aht);
    RUN(t_ap3216c);
    RUN(t_icm);
    return SUMMARY();
}
