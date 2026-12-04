/* SPDX-License-Identifier: GPL-2.0-or-later
 * Auto V9 ETH0 control-plane device. Original devnp-dwceqos and VDTVM2
 * supply the nonstandard 4K queue stride and relocated DMA registers.
 * Optional packet DMA uses the original VM2 channels and real QEMU netdev.
 * The no-netdev control-plane profile remains disconnected.
 */
#include "qemu/int128.h"

#define AUTO9_PTP_BASE 0x1000
#define AUTO9_PTP_REF_HZ 26000000u
#define AUTO9_PTP_TCR 0x00
#define AUTO9_PTP_SSINC 0x04
#define AUTO9_PTP_SEC 0x08
#define AUTO9_PTP_SUBSEC 0x0c
#define AUTO9_PTP_SETSEC 0x10
#define AUTO9_PTP_SETSUBSEC 0x14
#define AUTO9_PTP_ADDEND 0x18
#define AUTO9_PTP_PPS_CONTROL 0x70
#define AUTO9_PTP_PPS0_SEC 0x80
#define AUTO9_PTP_PRESENTATION 0x240
#define AUTO9_PTP_PRESENTATION_UPDATE 0x244
#define AUTO9_PTP_ENABLE BIT(0)
#define AUTO9_PTP_FINE BIT(1)
#define AUTO9_PTP_INIT BIT(2)
#define AUTO9_PTP_ADJUST BIT(3)
#define AUTO9_PTP_LOAD_ADDEND BIT(5)
#define AUTO9_PTP_DIGITAL BIT(9)
#define AUTO9_PTP_SUBTRACT BIT(31)
#define AUTO9_PTP_COMMANDS (AUTO9_PTP_INIT | AUTO9_PTP_ADJUST | AUTO9_PTP_LOAD_ADDEND)
#define TYPE_AUTO9_EQOS "exynos-auto9.eqos"
#define AUTO9_EQOS_BASE 0x17d80000
#define AUTO9_EQOS_CLK 0x17d60200
#define AUTO9_EQOS_FSYS2 0x17c20008
#define AUTO9_EQOS_FSYS2_MASK (BIT(0) | BIT(4))
#define AUTO9_EQOS_DMA_MODE 0x11000
#define AUTO9_EQOS_DMA_SYSBUS 0x11004
#define AUTO9_EQOS_RESET_NS 50000
#define AUTO9_EQOS_MDIO_NS 30000
#define AUTO9_EQOS_MDIO_ADDR 0x200
#define AUTO9_EQOS_MDIO_DATA 0x204
#define AUTO9_EQOS_MMC_RX_FIFO_OVERFLOW 0x7d4
#define AUTO9_EQOS_MTL_TXQ_START 0x8000
#define AUTO9_EQOS_MTL_TXQ_END 0x10000
#define AUTO9_EQOS_MTL_FTQ BIT(0)
#define AUTO9_EQOS_CH_START 0x18000
#define AUTO9_EQOS_CH_STRIDE 0x1000
/* Retain the receive IRQ watchdog interval at +0x38 (dwmac510_rx_watchdog). */
#define AUTO9_EQOS_CH_RIWT 0x38
#define AUTO9_EQOS_CH_RX_DROP 0x64
#define AUTO9_EQOS_CLIENT_FIRST_CH 5
#define AUTO9_EQOS_CH_COUNT 8 /* VM2 ch0..4, VM3 ch5..7; original vLM owns grants. */
#define AUTO9_EQOS_READ_WORDS ((AUTO9_EQOS_CH_START + AUTO9_EQOS_CH_COUNT * AUTO9_EQOS_CH_STRIDE) / 4)
#define AUTO9_EQOS_FEATURE1 ((7u << 6) | 7u) /* Declared 16 KiB TX/RX FIFOs. */
OBJECT_DECLARE_SIMPLE_TYPE(Auto9Eqos, AUTO9_EQOS)

typedef struct Auto9EqosRxWatchdog {
    Auto9Eqos *device;
    unsigned channel;
} Auto9EqosRxWatchdog;

struct Auto9Eqos {
    SysBusDevice parent_obj;
    MemoryRegion regs, clk, fsys2;
    QEMUTimer *reset, *mdio;
    QEMUTimer *rx_watchdog[AUTO9_EQOS_CH_COUNT];
    Auto9EqosRxWatchdog rx_watchdog_context[AUTO9_EQOS_CH_COUNT];
    uint32_t rx_watchdog_clock_hz;
    NICConf conf;
    NICState *nic;
    uint32_t descriptor_bytes, client_descriptor_bytes;
    uint32_t client_rx_buffer_bytes;
    qemu_irq rx_irq[8], tx_irq[8];
    unsigned tx_index[8], rx_index[8], tx_length[8];
    uint32_t tx_vlan[8];
    uint8_t tx_packet[8][16384];
    uint64_t tx_packets, rx_packets, tx_bytes, rx_bytes;
    uint64_t tx_descriptors, rx_descriptors, dma_errors, tx_errors;
    uint64_t rx_dropped, rx_filtered;
    uint32_t words[0x11008 / 4];
    uint32_t channels[AUTO9_EQOS_CH_COUNT][0x64 / 4];
    uint64_t mac;
    uint32_t clock, reads, writes, mac_reads, clock_reads, clock_writes;
    uint32_t fsys2_config, fsys2_reads, fsys2_writes;
    uint32_t reset_requests, reset_completions, rejected, last_rejected;
    uint64_t mmc_overflow_reads, ptp_control_reads, ptp_time_reads, dma_debug_reads;
    uint64_t mtl_txq_flushes;
    uint32_t mtl_txq_flush_mask;
    uint64_t read_by_word[AUTO9_EQOS_READ_WORDS];
    uint32_t channel_reads, channel_writes, channel_read_mask, channel_write_mask;
    uint32_t armed_tx, armed_rx;
    uint32_t rx_drop_reads, rx_drop_read_mask;
    uint32_t mdio_reads, mdio_writes, mdio_completions;
    uint32_t mdio_busy_writes, mdio_due_on_access;
    bool phy_88q2112;
    Auto9Q2112 phy;
    uint32_t ptp_control, ptp_inc, ptp_setsec, ptp_setsubsec;
    uint32_t ptp_addend, ptp_active_addend, ptp_commands, ptp_writes;
    uint32_t ptp_mcgr, ptp_mcgr_writes, ptp_pps0_sec, ptp_pps0_writes;
    uint32_t ptp_presentation_reads;
    uint32_t ptp_presentation_latch, ptp_presentation_bias;
    uint32_t ptp_presentation_writes, ptp_presentation_commits;
    bool ptp_presentation_pending;
    uint64_t ptp_epoch;
    int64_t ptp_anchor_ns;
};

#include "exynos-auto9-eqos-net.inc.c"

static bool auto9_eqos_config_word(hwaddr off)
{
    if (off >= 0x10 && off < 0x30) {
        return true; /* Original hash filter loop at 0x11f20 writes eight words. */
    }
    if (off >= 0x300 && off < 0x400) {
        return true; /* 32 station address pairs, original MAC init loop. */
    }
    if (off >= 0x70 && off <= 0x8c) {
        return true; /* Per-queue TX flow control. */
    }
    if (off >= AUTO9_EQOS_MTL_TXQ_START && off < AUTO9_EQOS_MTL_TXQ_END) {
        switch (off & 0xfff) {
        case 0: case 0x10: case 0x18: case 0x1c: case 0x20: case 0x24:
        case 0x2c: case 0x30:
            return true;
        }
    }
    switch (off) {
    case 0: /* Original Marvell speed/duplex RMW (0x133d8). */
    case 4: case 8: case 0xa4: case 0xa8: case 0xac:
        /* Original filter/RX queue steering at 0x11ba0..0x11bf0. */
    case 0x90: case 0x98: case 0x9c: case 0xa0: case 0xb4:
    case 0x700: case 0x70c: case 0x710: case 0x800:
    case 0x2000: case 0x2030: case 0x2034:
    case AUTO9_EQOS_DMA_MODE: case AUTO9_EQOS_DMA_SYSBUS:
        return true;
    }
    return false;
}

static uint32_t *auto9_eqos_channel_word(Auto9Eqos *s, hwaddr off)
{
    if (off < AUTO9_EQOS_CH_START) {
        return NULL;
    }
    unsigned index = (off - AUTO9_EQOS_CH_START) / AUTO9_EQOS_CH_STRIDE;
    if (index >= AUTO9_EQOS_CH_COUNT) {
        return NULL;
    }
    switch (off & 0xfff) {
    case 0: case 4: case 8:
    case 0x10: case 0x14: case 0x18: case 0x1c: case 0x20:
    case 0x28: case 0x2c: case 0x30: case 0x34: case AUTO9_EQOS_CH_RIWT: case 0x60:
        return &s->channels[index][(off & 0xfff) / 4];
    }
    return NULL;
}

static bool auto9_eqos_mmc_counter(hwaddr off)
{
    /* Original VM2 uses 16-byte LDP groups from 0x808 through 0x887.
     * All mapped packet/octet counters are zero with no RX backend. */
    if (!(off & 3) &&
        ((off >= 0x810 && off <= 0x844) ||
         (off >= 0x850 && off <= 0x884))) {
        return true;
    }
    switch (off) {
    case 0x71c: case 0x720: case 0x748: case 0x74c: case 0x750:
    case 0x754: case 0x758: case 0x75c: case 0x760: case 0x764:
    case 0x768: case 0x76c: case 0x788: case 0x78c: case 0x790:
    case 0x794: case 0x798: case 0x79c: /* RX runt error. */
    case 0x7dc: /* MMC RX watchdog errors. */
    case 0x7e0: /* MMC RX receive errors. */
    case 0x7a0: case 0x7a4: case 0x7a8:
    case 0x7c8: case 0x7cc: case AUTO9_EQOS_MMC_RX_FIFO_OVERFLOW:
        return true;
    default:
        return false;
    }
}

static bool auto9_eqos_mmc_snapshot_extra(hwaddr off)
{
    switch (off) {
    case 0x808:
    case 0x80c: case 0x848: case 0x84c:
        /* Read-only padding touched by the original 0x808/0x848 LDP. */
        return true;
    default:
        return false;
    }
}

static void auto9_eqos_mdio_done(void *opaque)
{
    Auto9Eqos *s = opaque;
    uint32_t *address = &s->words[AUTO9_EQOS_MDIO_ADDR / 4];
    uint32_t *data = &s->words[AUTO9_EQOS_MDIO_DATA / 4];
    s->phy.partner = auto9_eqos_link(s);
    bool write = (*address & 0xc) == 4;
    uint16_t result = 0xffff;
    if (s->phy_88q2112) {
        result = auto9_q2112_access(&s->phy, (*address >> 21) & 31,
                                    (*address >> 16) & 31, write, *data,
                                    qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    }
    if (!write) {
        *data = result;
    }
    *address &= ~1u;
    s->mdio_completions++;
}

/* MMIO and timer callbacks are BQL-serialized. The management transfer is
 * complete at its virtual deadline even if the timer callback was deferred. */
static bool auto9_eqos_mdio_busy(Auto9Eqos *s)
{
    if (timer_pending(s->mdio) &&
        timer_expired(s->mdio, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL))) {
        timer_del(s->mdio);
    for (unsigned q = 0; q < AUTO9_EQOS_CH_COUNT; q++) { timer_del(s->rx_watchdog[q]); }
        s->mdio_due_on_access++;
        auto9_eqos_mdio_done(s);
    }
    return s->words[AUTO9_EQOS_MDIO_ADDR / 4] & 1;
}

static void auto9_eqos_reset_regs(Auto9Eqos *s)
{
    for (unsigned q = 0; q < AUTO9_EQOS_CH_COUNT; q++) { timer_del(s->rx_watchdog[q]); }
    timer_del(s->mdio);
    for (unsigned q = 0; q < AUTO9_EQOS_CH_COUNT; q++) { timer_del(s->rx_watchdog[q]); }
    memset(s->words, 0, sizeof(s->words));
    memset(s->channels, 0, sizeof(s->channels));
    for (unsigned q = AUTO9_EQOS_CLIENT_FIRST_CH; q < AUTO9_EQOS_CH_COUNT; q++) {
        s->channels[q][2] = (s->client_rx_buffer_bytes & 0x3fff) << 1;
    }
    s->armed_tx = s->armed_rx = 0;
    memset(s->tx_index, 0, sizeof(s->tx_index));
    memset(s->rx_index, 0, sizeof(s->rx_index));
    memset(s->tx_length, 0, sizeof(s->tx_length));
    memset(s->tx_vlan, 0, sizeof(s->tx_vlan));
    for (unsigned q = 0; q < 8; q++) { auto9_eqos_irq_update(s, q); }
    s->ptp_control = s->ptp_inc = s->ptp_setsec = s->ptp_setsubsec = 0;
    s->ptp_addend = s->ptp_active_addend = s->ptp_mcgr = 0;
    s->ptp_pps0_sec = 0;
    s->ptp_presentation_latch = s->ptp_presentation_bias = 0;
    s->ptp_presentation_pending = false;
    s->ptp_epoch = 0;
    s->ptp_anchor_ns = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    s->words[0x300 / 4] = BIT(31) | ((s->mac >> 32) & 0xffff);
    s->words[0x304 / 4] = s->mac;
}

static void auto9_eqos_dma_reset_done(void *opaque)
{
    Auto9Eqos *s = opaque;
    auto9_eqos_reset_regs(s);
    s->reset_completions++;
}

static MemTxResult auto9_eqos_reject(Auto9Eqos *s, hwaddr off, bool write,
                                      uint64_t value)
{
    s->rejected++;
    s->last_rejected = off;
    qemu_log_mask(LOG_UNIMP,
                  "Auto9 EQoS unsupported %s at 0x%" HWADDR_PRIx " value=0x%" PRIx64 "\n",
                  write ? "write" : "read", AUTO9_EQOS_BASE + off, value);
    return MEMTX_DECODE_ERROR;
}

static uint32_t auto9_eqos_ptp_roll(uint32_t control)
{
    return control & AUTO9_PTP_DIGITAL ? NANOSECONDS_PER_SECOND : BIT(31);
}

static uint64_t auto9_eqos_ptp_now(Auto9Eqos *s, int64_t now)
{
    uint64_t ticks, lo, hi;
    uint64_t modulus = (uint64_t)auto9_eqos_ptp_roll(s->ptp_control) << 32;
    uint32_t inc256 = (s->ptp_inc >> 8) & 0xffff;
    if (!(s->ptp_control & AUTO9_PTP_ENABLE) || now <= s->ptp_anchor_ns) {
        return s->ptp_epoch;
    }
    ticks = muldiv64(now - s->ptp_anchor_ns, AUTO9_PTP_REF_HZ,
                     NANOSECONDS_PER_SECOND);
    if (s->ptp_control & AUTO9_PTP_FINE) {
        /* Fine update emits one increment per 32-bit accumulator overflow. */
        mulu64(&lo, &hi, ticks, s->ptp_active_addend);
        ticks = (hi << 32) | (lo >> 32);
    }
    mulu64(&lo, &hi, ticks, inc256);
    Int128 elapsed = int128_urshift(int128_make128(lo, hi), 8);
    return int128_getlo(int128_remu(int128_add(elapsed, int128_make64(s->ptp_epoch)),
                                   int128_make64(modulus)));
}

/* MAC presentation time wraps in 32-bit nanoseconds regardless of PTP mode. */
static uint32_t auto9_eqos_presentation_ns(uint64_t epoch, uint32_t roll)
{
    return (uint32_t)muldiv64(epoch, NANOSECONDS_PER_SECOND, roll);
}

static void auto9_eqos_record_read(Auto9Eqos *s, hwaddr off)
{
    /* MMIO read counters. */
    s->reads++;
    if (off / 4 < G_N_ELEMENTS(s->read_by_word)) {
        s->read_by_word[off / 4]++;
    }
}

static MemTxResult auto9_eqos_ptp_read(Auto9Eqos *s, hwaddr off, uint64_t *v)
{
    uint64_t t;
    uint32_t roll = auto9_eqos_ptp_roll(s->ptp_control);
    switch (off - AUTO9_PTP_BASE) {
    case AUTO9_PTP_TCR:
        s->ptp_control_reads++;
        *v = s->ptp_control;
        break;
    case AUTO9_PTP_SSINC: *v = s->ptp_inc; break;
    case AUTO9_PTP_SEC:
    case AUTO9_PTP_SUBSEC:
        s->ptp_time_reads++;
        t = auto9_eqos_ptp_now(s, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
        *v = off == AUTO9_PTP_BASE + AUTO9_PTP_SEC ? t / roll : t % roll;
        break;
    case AUTO9_PTP_SETSEC: *v = s->ptp_setsec; break;
    case AUTO9_PTP_SETSUBSEC: *v = s->ptp_setsubsec; break;
    case AUTO9_PTP_ADDEND: *v = s->ptp_addend; break;
    case AUTO9_PTP_PPS_CONTROL: *v = s->ptp_mcgr; break;
    case AUTO9_PTP_PPS0_SEC: *v = s->ptp_pps0_sec; break;
    default: return auto9_eqos_reject(s, off, false, 0);
    }
    auto9_eqos_record_read(s, off);
    return MEMTX_OK;
}

static MemTxResult auto9_eqos_ptp_write(Auto9Eqos *s, hwaddr off, uint32_t v)
{
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    uint64_t epoch = auto9_eqos_ptp_now(s, now);
    uint32_t oldroll = auto9_eqos_ptp_roll(s->ptp_control);
    switch (off - AUTO9_PTP_BASE) {
    case AUTO9_PTP_TCR: {
        uint32_t cmd = v & AUTO9_PTP_COMMANDS;
        uint32_t roll = auto9_eqos_ptp_roll(v);
        uint32_t frac = s->ptp_setsubsec & ~AUTO9_PTP_SUBTRACT;
        bool subtract = s->ptp_setsubsec & AUTO9_PTP_SUBTRACT;
        uint64_t modulus = (uint64_t)roll << 32;
        uint32_t presentation = auto9_eqos_presentation_ns(epoch, oldroll) +
                                s->ptp_presentation_bias;
        if ((cmd & (cmd - 1)) ||
            (cmd == AUTO9_PTP_INIT && (subtract || frac >= roll)) ||
            (cmd == AUTO9_PTP_ADJUST && (frac > roll || (!subtract && frac == roll)))) {
            return auto9_eqos_reject(s, off, true, v);
        }
        if (oldroll != roll) {
            epoch = muldiv64(epoch, roll, oldroll);
        }
        if (cmd == AUTO9_PTP_LOAD_ADDEND) {
            s->ptp_active_addend = s->ptp_addend;
        } else if (cmd == AUTO9_PTP_INIT) {
            epoch = (uint64_t)s->ptp_setsec * roll + frac;
        } else if (cmd == AUTO9_PTP_ADJUST) {
            uint64_t delta;
            if (subtract) {
                delta = ((uint64_t)(0u - s->ptp_setsec) * roll + (roll - frac) % roll) % modulus;
                epoch = (epoch + modulus - delta) % modulus;
            } else {
                delta = (uint64_t)s->ptp_setsec * roll + frac;
                epoch = (epoch + delta) % modulus;
            }
        }
        /* Original seqos_config_mcgr_dma stages an unsigned correction at
         * MAC+0x244, then uses TSUPDT and PTP ADDSUB. Consume the staged
         * correction once so later PTP updates do not replay it. */
        if ((cmd == AUTO9_PTP_INIT || cmd == AUTO9_PTP_ADJUST) &&
            s->ptp_presentation_pending) {
            uint32_t staged = s->ptp_presentation_latch;
            if (cmd == AUTO9_PTP_INIT) {
                presentation = staged;
            } else if (subtract) {
                presentation -= staged;
            } else {
                presentation += staged;
            }
            s->ptp_presentation_bias = presentation -
                                        auto9_eqos_presentation_ns(epoch, roll);
            s->ptp_presentation_pending = false;
            s->ptp_presentation_commits++;
        } else if (cmd == AUTO9_PTP_INIT) {
            s->ptp_presentation_bias = 0;
        }
        /* Commit clock state in this MMIO transaction. */
        s->ptp_control = v & ~AUTO9_PTP_COMMANDS;
        s->ptp_commands += !!cmd;
        s->ptp_epoch = epoch;
        s->ptp_anchor_ns = now;
        break;
    }
    case AUTO9_PTP_SSINC:
        s->ptp_inc = v & 0xffff00;
        s->ptp_epoch = epoch;
        s->ptp_anchor_ns = now;
        break;
    case AUTO9_PTP_SETSEC: s->ptp_setsec = v; break;
    case AUTO9_PTP_SETSUBSEC: s->ptp_setsubsec = v; break;
    case AUTO9_PTP_ADDEND: s->ptp_addend = v; break;
    case AUTO9_PTP_PPS0_SEC:
        s->ptp_pps0_sec = v;
        s->ptp_pps0_writes++;
        break;
    case AUTO9_PTP_PPS_CONTROL:
        /* Retain output-zero mode/config from seqos_config_mcgr. */
        if (v & ~0xffu) {
            return auto9_eqos_reject(s, off, true, v);
        }
        s->ptp_mcgr = v;
        s->ptp_mcgr_writes++;
        break;
    default: return auto9_eqos_reject(s, off, true, v);
    }
    s->ptp_writes++;
    s->writes++;
    return MEMTX_OK;
}

static MemTxResult auto9_eqos_read(void *opaque, hwaddr off, uint64_t *value,
                                    unsigned size, MemTxAttrs attrs)
{
    Auto9Eqos *s = opaque;
    uint32_t *channel = auto9_eqos_channel_word(s, off);
    if (off == AUTO9_PTP_PRESENTATION) {
        /* Presentation time wraps at 2^32 ns, independent of the PTP
         * subsecond register's digital versus binary representation. */
        uint64_t t = auto9_eqos_ptp_now(s, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
        uint32_t roll = auto9_eqos_ptp_roll(s->ptp_control);
        *value = auto9_eqos_presentation_ns(t, roll) +
                 s->ptp_presentation_bias;
        s->ptp_presentation_reads++;
        auto9_eqos_record_read(s, off);
        return MEMTX_OK;
    }
    /* Per-channel counter read by both OEM drivers; vLM owns aperture grants. */
    if (off >= AUTO9_EQOS_CH_START &&
        off < AUTO9_EQOS_CH_START + AUTO9_EQOS_CH_COUNT * AUTO9_EQOS_CH_STRIDE &&
        (off & 0xfff) == AUTO9_EQOS_CH_RX_DROP) {
        unsigned index = (off - AUTO9_EQOS_CH_START) / AUTO9_EQOS_CH_STRIDE;
        s->rx_drop_reads++;
        s->rx_drop_read_mask |= BIT(index);
        s->channel_reads++;
        s->channel_read_mask |= BIT(index);
        auto9_eqos_record_read(s, off);
        *value = 0;
        return MEMTX_OK;
    }
    if (off == AUTO9_PTP_PRESENTATION_UPDATE) {
        *value = s->ptp_presentation_latch;
        auto9_eqos_record_read(s, off);
        return MEMTX_OK;
    }
    if (off >= AUTO9_PTP_BASE && off < AUTO9_PTP_BASE + 0x100) {
        return auto9_eqos_ptp_read(s, off, value);
    }
    if (channel) {
        *value = *channel;
        s->channel_reads++;
        s->channel_read_mask |= BIT((off - AUTO9_EQOS_CH_START) / AUTO9_EQOS_CH_STRIDE);
    } else if (off == AUTO9_EQOS_MDIO_ADDR || off == AUTO9_EQOS_MDIO_DATA) {
        auto9_eqos_mdio_busy(s);
        *value = s->words[off / 4];
        s->mdio_reads++;
    } else if (off == 0x1100c || off == 0x11010 || off == 0x11014) {
        /* DMA debug states are STOPPED without a connected packet engine. */
        s->dma_debug_reads++;
        *value = 0;
    } else if (auto9_eqos_mmc_counter(off) ||
               auto9_eqos_mmc_snapshot_extra(off)) {
        if (off == AUTO9_EQOS_MMC_RX_FIFO_OVERFLOW) {
            s->mmc_overflow_reads++;
        }
        *value = 0;
    } else if (off == 0x11c || off == 0x120) {
        *value = off == 0x120 ? AUTO9_EQOS_FEATURE1 : 0;
    } else if (auto9_eqos_config_word(off)) {
        *value = s->words[off / 4];
    } else {
        return auto9_eqos_reject(s, off, false, 0);
    }
    auto9_eqos_record_read(s, off);
    if (off == 0x300 || off == 0x304) {
        s->mac_reads++;
    }
    return MEMTX_OK;
}

static MemTxResult auto9_eqos_write(void *opaque, hwaddr off, uint64_t value,
                                     unsigned size, MemTxAttrs attrs)
{
    Auto9Eqos *s = opaque;
    uint32_t *channel = auto9_eqos_channel_word(s, off);
    if (off == AUTO9_PTP_PRESENTATION_UPDATE) {
        s->ptp_presentation_latch = value;
        s->ptp_presentation_pending = true;
        s->ptp_presentation_writes++;
        s->writes++;
        return MEMTX_OK;
    }
    if (off >= AUTO9_PTP_BASE && off < AUTO9_PTP_BASE + 0x100) {
        return auto9_eqos_ptp_write(s, off, value);
    }
    if (channel) {
        hwaddr reg = off & 0xfff;
        unsigned q = (off - AUTO9_EQOS_CH_START) / AUTO9_EQOS_CH_STRIDE;
        if (reg == 0x60) {
            *channel &= ~(uint32_t)value;
        } else {
            *channel = reg == AUTO9_EQOS_CH_RIWT ? value & 0x300ff : value;
            if (reg == 4 || reg == 8) {
                unsigned index = (off - AUTO9_EQOS_CH_START) / AUTO9_EQOS_CH_STRIDE;
                uint32_t *armed = reg == 4 ? &s->armed_tx : &s->armed_rx;
                *armed = (*armed & ~BIT(index)) | ((value & 1) << index);

            }
        }
        if (reg == 0x14 || reg == 0x10) { s->tx_index[q] = 0; }
        if (reg == 0x18 || reg == 0x1c) { s->rx_index[q] = 0; }
        if ((reg == AUTO9_EQOS_CH_RIWT && !(value & 0xff)) ||
            (reg == 8 && !(value & 1))) { timer_del(s->rx_watchdog[q]); }
        auto9_eqos_irq_update(s, q);
        if (reg == 4 || reg == 0x20) { auto9_eqos_tx(s, q); }
        if (s->nic && (reg == 8 || reg == 0x28)) {
            qemu_flush_queued_packets(qemu_get_queue(s->nic));
        }
        s->channel_writes++;
        s->channel_write_mask |= BIT((off - AUTO9_EQOS_CH_START) / AUTO9_EQOS_CH_STRIDE);
        s->writes++;
        return MEMTX_OK;
    }
    if (off == AUTO9_EQOS_MDIO_ADDR || off == AUTO9_EQOS_MDIO_DATA) {
        if (auto9_eqos_mdio_busy(s)) {
            /* Ignore busy writes, preserving the in-flight command, data and deadline. */
            s->mdio_busy_writes++;
            return MEMTX_OK;
        }
        if (off == AUTO9_EQOS_MDIO_ADDR && (value & 1)) {
            if ((value & 2) || ((value & 0xc) != 0xc && (value & 0xc) != 4)) {
                return auto9_eqos_reject(s, off, true, value);
            }
            timer_mod(s->mdio, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) +
                                AUTO9_EQOS_MDIO_NS);
        }
        s->words[off / 4] = off == AUTO9_EQOS_MDIO_DATA ? value & 0xffff : value;
        s->mdio_writes++;
        s->writes++;
        return MEMTX_OK;
    }
    if (!auto9_eqos_config_word(off)) {
        return auto9_eqos_reject(s, off, true, value);
    }
    if (off >= AUTO9_EQOS_MTL_TXQ_START && off < AUTO9_EQOS_MTL_TXQ_END &&
        !(off & 0xfff) && (value & AUTO9_EQOS_MTL_FTQ)) {
        /* Empty-queue flush completes in this transaction; FTQ never latches. */
        s->mtl_txq_flushes++;
        s->mtl_txq_flush_mask |= BIT((off - AUTO9_EQOS_MTL_TXQ_START) / 0x1000);
        value &= ~AUTO9_EQOS_MTL_FTQ;
    }
    if (off == AUTO9_EQOS_DMA_MODE) {
        if (value & ~0x10001ull) {
            return auto9_eqos_reject(s, off, true, value);
        }
        if (value & 1) {
            if (timer_pending(s->reset)) {
                return auto9_eqos_reject(s, off, true, value);
            }
            timer_mod(s->reset, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) +
                                AUTO9_EQOS_RESET_NS);
            s->reset_requests++;
        } else if (timer_pending(s->reset)) {
            /* The guest cannot clear a reset that is still in progress. */
            value |= 1;
        }
    }
    s->words[off / 4] = value;
    if (off == 0 && s->nic) {
        for (unsigned q = 0; q < AUTO9_EQOS_CH_COUNT; q++) { auto9_eqos_tx(s, q); }
        qemu_flush_queued_packets(qemu_get_queue(s->nic));
    }
    s->writes++;
    return MEMTX_OK;
}

static uint64_t auto9_eqos_clock_read(void *opaque, hwaddr off, unsigned size)
{
    Auto9Eqos *s = opaque;
    s->clock_reads++;
    return s->clock;
}

static void auto9_eqos_clock_write(void *opaque, hwaddr off, uint64_t value,
                                  unsigned size)
{
    Auto9Eqos *s = opaque;
    s->clock_writes++;
    s->clock = value & BIT(1);
}

/* Original Linux EQoS ETH0 SYSREG (final 4-byte DT resource):
 * seqos_platform_probe read/OR 0x11/write at 0xffffffc0105f11d4..11f8.
 * Virtual reset is zero; only these two configuration bits latch.
 */
static uint64_t auto9_eqos_fsys2_read(void *opaque, hwaddr off, unsigned size)
{
    Auto9Eqos *s = opaque;
    s->fsys2_reads++;
    return s->fsys2_config;
}

static void auto9_eqos_fsys2_write(void *opaque, hwaddr off, uint64_t value,
                                  unsigned size)
{
    Auto9Eqos *s = opaque;
    s->fsys2_writes++;
    s->fsys2_config = value & AUTO9_EQOS_FSYS2_MASK;
}

static const MemoryRegionOps auto9_eqos_fsys2_ops = {
    .read = auto9_eqos_fsys2_read,
    .write = auto9_eqos_fsys2_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 4, .max_access_size = 4 },
    .impl = { .min_access_size = 4, .max_access_size = 4 },
};

static const MemoryRegionOps auto9_eqos_ops = {
    .read_with_attrs = auto9_eqos_read, .write_with_attrs = auto9_eqos_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 4, .max_access_size = 4 },
    .impl = { .min_access_size = 4, .max_access_size = 4 },
};

static const MemoryRegionOps auto9_eqos_clock_ops = {
    .read = auto9_eqos_clock_read, .write = auto9_eqos_clock_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 4, .max_access_size = 4 },
    .impl = { .min_access_size = 4, .max_access_size = 4 },
};

static void auto9_eqos_reset(DeviceState *dev)
{
    Auto9Eqos *s = AUTO9_EQOS(dev);
    timer_del(s->reset);
    auto9_eqos_reset_regs(s);
    auto9_q2112_reset(&s->phy);
    s->clock = s->reads = s->writes = s->mac_reads = 0;
    s->clock_reads = s->clock_writes = 0;
    s->fsys2_config = s->fsys2_reads = s->fsys2_writes = 0;
    s->channel_reads = s->channel_writes = 0;
    s->channel_read_mask = s->channel_write_mask = 0;
    s->ptp_commands = s->ptp_writes = s->ptp_mcgr_writes = 0;
    s->ptp_pps0_writes = s->ptp_presentation_reads = 0;
    s->mdio_reads = s->mdio_writes = s->mdio_completions = 0;
    s->mdio_busy_writes = s->mdio_due_on_access = 0;
    s->reset_requests = s->reset_completions = s->rejected = s->last_rejected = 0;
    s->mmc_overflow_reads = s->ptp_control_reads = s->ptp_time_reads = s->dma_debug_reads = 0;
    s->mtl_txq_flushes = s->mtl_txq_flush_mask = 0;
    memset(s->read_by_word, 0, sizeof(s->read_by_word));
}

static char *auto9_eqos_read_histogram(Object *obj, Error **errp)
{
    const Auto9Eqos *s = AUTO9_EQOS(obj);
    GString *out = g_string_new(NULL);
    for (unsigned i = 0; i < G_N_ELEMENTS(s->read_by_word); i++) {
        if (s->read_by_word[i]) {
            g_string_append_printf(out, "%x:%" PRIu64 "\n", i * 4, s->read_by_word[i]);
        }
    }
    return g_string_free(out, false);
}

static void auto9_eqos_init(Object *obj)
{
    Auto9Eqos *s = AUTO9_EQOS(obj);
    for (unsigned q = 0; q < 8; q++) {
        sysbus_init_irq(SYS_BUS_DEVICE(obj), &s->rx_irq[q]);
        sysbus_init_irq(SYS_BUS_DEVICE(obj), &s->tx_irq[q]);
    }
    for (unsigned q = 0; q < AUTO9_EQOS_CH_COUNT; q++) {
        s->rx_watchdog_context[q] = (Auto9EqosRxWatchdog){ s, q };
        s->rx_watchdog[q] = timer_new_ns(QEMU_CLOCK_VIRTUAL,
            auto9_eqos_rx_watchdog_expire, &s->rx_watchdog_context[q]);
    }
    s->reset = timer_new_ns(QEMU_CLOCK_VIRTUAL, auto9_eqos_dma_reset_done, s);
    s->mdio = timer_new_ns(QEMU_CLOCK_VIRTUAL, auto9_eqos_mdio_done, s);
    memory_region_init_io(&s->regs, obj, &auto9_eqos_ops, s,
                          "auto9-eqos0-control", 0x20000);
    memory_region_init_io(&s->clk, obj, &auto9_eqos_clock_ops, s,
                          "auto9-eqos0-clock-config", 4);
    sysbus_init_mmio(SYS_BUS_DEVICE(obj), &s->regs);
    sysbus_init_mmio(SYS_BUS_DEVICE(obj), &s->clk);
    memory_region_init_io(&s->fsys2, obj, &auto9_eqos_fsys2_ops, s,
                          "auto9-eqos0-fsys2-config", 4);
    sysbus_init_mmio(SYS_BUS_DEVICE(obj), &s->fsys2);
    object_property_add_uint32_ptr(obj, "ch0-tx-control", &s->channels[0][1], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch0-rx-control", &s->channels[0][2], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch0-tx-base", &s->channels[0][5], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch0-rx-base", &s->channels[0][7], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch0-tx-count", &s->channels[0][11], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch0-rx-count", &s->channels[0][12], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch0-interrupt-enable", &s->channels[0][13], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch0-dma-status", &s->channels[0][24], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-tx-control", &s->channels[1][1], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-rx-control", &s->channels[1][2], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-tx-base", &s->channels[1][5], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-rx-base", &s->channels[1][7], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-tx-count", &s->channels[1][11], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-rx-count", &s->channels[1][12], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-interrupt-enable", &s->channels[1][13], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch1-dma-status", &s->channels[1][24], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-tx-control", &s->channels[2][1], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-rx-control", &s->channels[2][2], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-tx-base", &s->channels[2][5], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-rx-base", &s->channels[2][7], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-tx-count", &s->channels[2][11], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-rx-count", &s->channels[2][12], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-interrupt-enable", &s->channels[2][13], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch2-dma-status", &s->channels[2][24], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-tx-control", &s->channels[3][1], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-rx-control", &s->channels[3][2], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-tx-base", &s->channels[3][5], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-rx-base", &s->channels[3][7], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-tx-count", &s->channels[3][11], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-rx-count", &s->channels[3][12], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-interrupt-enable", &s->channels[3][13], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch3-dma-status", &s->channels[3][24], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-tx-control", &s->channels[4][1], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-rx-control", &s->channels[4][2], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-tx-base", &s->channels[4][5], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-rx-base", &s->channels[4][7], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-tx-count", &s->channels[4][11], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-rx-count", &s->channels[4][12], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-interrupt-enable", &s->channels[4][13], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ch4-dma-status", &s->channels[4][24], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station0-hi", &s->words[192], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station0-lo", &s->words[193], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station1-hi", &s->words[194], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station1-lo", &s->words[195], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station2-hi", &s->words[196], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station2-lo", &s->words[197], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station3-hi", &s->words[198], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station3-lo", &s->words[199], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station4-hi", &s->words[200], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station4-lo", &s->words[201], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station5-hi", &s->words[202], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station5-lo", &s->words[203], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station6-hi", &s->words[204], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station6-lo", &s->words[205], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station7-hi", &s->words[206], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "station7-lo", &s->words[207], OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "tx-packets", &s->tx_packets, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "rx-packets", &s->rx_packets, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "tx-bytes", &s->tx_bytes, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "rx-bytes", &s->rx_bytes, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "tx-descriptors", &s->tx_descriptors, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "rx-descriptors", &s->rx_descriptors, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "dma-errors", &s->dma_errors, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "tx-errors", &s->tx_errors, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "rx-dropped", &s->rx_dropped, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "rx-filtered", &s->rx_filtered, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "fsys2-config", &s->fsys2_config, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "fsys2-reads", &s->fsys2_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "fsys2-writes", &s->fsys2_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "reads", &s->reads, OBJ_PROP_FLAG_READ);
    object_property_add_str(obj, "read-histogram", auto9_eqos_read_histogram, NULL);
    object_property_add_uint64_ptr(obj, "mtl-txq-flushes", &s->mtl_txq_flushes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mtl-txq-flush-mask", &s->mtl_txq_flush_mask, OBJ_PROP_FLAG_READ);
    /* Host-only counters: terminal QMP attribution without a log per read. */
    object_property_add_uint64_ptr(obj, "mmc-overflow-reads", &s->mmc_overflow_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "ptp-control-reads", &s->ptp_control_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "ptp-time-reads", &s->ptp_time_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint64_ptr(obj, "dma-debug-reads", &s->dma_debug_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "channel-reads", &s->channel_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-control", &s->ptp_control, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-writes", &s->ptp_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-commands", &s->ptp_commands, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-mcgr", &s->ptp_mcgr, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-mcgr-writes", &s->ptp_mcgr_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-pps0-writes", &s->ptp_pps0_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-presentation-reads", &s->ptp_presentation_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-presentation-update", &s->ptp_presentation_latch, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-presentation-writes", &s->ptp_presentation_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-presentation-commits", &s->ptp_presentation_commits, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-increment", &s->ptp_inc, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "ptp-active-addend", &s->ptp_active_addend, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "channel-writes", &s->channel_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "channel-read-mask", &s->channel_read_mask, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "channel-write-mask", &s->channel_write_mask, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "rx-drop-reads", &s->rx_drop_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "rx-drop-read-mask", &s->rx_drop_read_mask, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "armed-tx", &s->armed_tx, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "armed-rx", &s->armed_rx, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mdio-reads", &s->mdio_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mdio-writes", &s->mdio_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mdio-completions", &s->mdio_completions, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mdio-busy-writes", &s->mdio_busy_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mdio-due-on-access", &s->mdio_due_on_access, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "q2112-reads", &s->phy.reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "q2112-writes", &s->phy.writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "q2112-id-reads", &s->phy.id_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "q2112-link-reads", &s->phy.link_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "q2112-reset-requests", &s->phy.reset_requests, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "q2112-unsupported", &s->phy.unknown, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "writes", &s->writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mac-reads", &s->mac_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "hash-lo", &s->words[0x10 / 4], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "hash-2", &s->words[0x18 / 4], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "hash-7", &s->words[0x2c / 4], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "hash-hi", &s->words[0x14 / 4], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "mac-config", &s->words[0], OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "clock-config", &s->clock, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "clock-reads", &s->clock_reads, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "clock-writes", &s->clock_writes, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "reset-requests", &s->reset_requests, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "reset-completions", &s->reset_completions, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "rejected", &s->rejected, OBJ_PROP_FLAG_READ);
    object_property_add_uint32_ptr(obj, "last-rejected", &s->last_rejected, OBJ_PROP_FLAG_READ);
}

static void auto9_eqos_finalize(Object *obj)
{
    Auto9Eqos *s = AUTO9_EQOS(obj);
    timer_free(s->reset);
    timer_free(s->mdio);
    for (unsigned q = 0; q < AUTO9_EQOS_CH_COUNT; q++) { timer_free(s->rx_watchdog[q]); }
}

static void auto9_eqos_class(ObjectClass *klass, const void *data)
{
    static const Property properties[] = {
        DEFINE_PROP_BOOL("phy-88q2112", Auto9Eqos, phy_88q2112, false),
        DEFINE_NIC_PROPERTIES(Auto9Eqos, conf),
        DEFINE_PROP_UINT32("descriptor-bytes", Auto9Eqos, descriptor_bytes, 16),
        DEFINE_PROP_UINT32("client-descriptor-bytes", Auto9Eqos, client_descriptor_bytes, 16),
        DEFINE_PROP_UINT32("client-rx-buffer-bytes", Auto9Eqos, client_rx_buffer_bytes, 0),
        DEFINE_PROP_UINT32("rx-watchdog-clock-hz", Auto9Eqos, rx_watchdog_clock_hz, 125000000),
    };
    DeviceClass *dc = DEVICE_CLASS(klass);
    dc->realize = auto9_eqos_realize;
    device_class_set_legacy_reset(dc, auto9_eqos_reset);
    device_class_set_props(dc, properties);
}

static const TypeInfo auto9_eqos_type = {
    .name = TYPE_AUTO9_EQOS, .parent = TYPE_SYS_BUS_DEVICE,
    .instance_size = sizeof(Auto9Eqos), .instance_init = auto9_eqos_init,
    .instance_finalize = auto9_eqos_finalize, .class_init = auto9_eqos_class,
};

static void auto9_eqos_register(void) { type_register_static(&auto9_eqos_type); }
type_init(auto9_eqos_register)

static void auto9_eqos_create(VirtMachineState *vms)
{
    if (!vms->exynos_eqos_mac) {
        return;
    }
    DeviceState *dev = qdev_new(TYPE_AUTO9_EQOS);
    AUTO9_EQOS(dev)->mac = vms->exynos_eqos_mac;
    object_property_add_child(OBJECT(vms), "exynos-eqos0", OBJECT(dev));
    sysbus_realize_and_unref(SYS_BUS_DEVICE(dev), &error_fatal);
    sysbus_mmio_map(SYS_BUS_DEVICE(dev), 0, AUTO9_EQOS_BASE);
    sysbus_mmio_map(SYS_BUS_DEVICE(dev), 1, AUTO9_EQOS_CLK);
    sysbus_mmio_map(SYS_BUS_DEVICE(dev), 2, AUTO9_EQOS_FSYS2);
    for (unsigned q = 0; q < 8; q++) {
        sysbus_connect_irq(SYS_BUS_DEVICE(dev), q * 2, qdev_get_gpio_in(vms->gic, 312 + q));
        sysbus_connect_irq(SYS_BUS_DEVICE(dev), q * 2 + 1, qdev_get_gpio_in(vms->gic, 320 + q));
    }
}

