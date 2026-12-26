from pathlib import Path
import subprocess

def project(name):
    return Path(subprocess.check_output(["west","list",name,"-f","{abspath}"],text=True).strip())

def patch(path, replacements, include=False):
    s=path.read_text()
    if include:
        s='#include <zephyr/logging/log.h>\n'+s
        if 'LOG_MODULE_DECLARE(' not in s and 'LOG_MODULE_REGISTER(' not in s:
            s=s.replace('#include <zephyr/logging/log.h>','#include <zephyr/logging/log.h>\nLOG_MODULE_DECLARE(zmk, CONFIG_ZMK_LOG_LEVEL);',1)
    for old,new in replacements:
        if s.count(old)!=1:
            raise RuntimeError(f"{path}: expected one match: {old}")
        s=s.replace(old,new,1)
    path.write_text(s)

r=project("zmk-feature-runtime-combo")
patch(r/"src/studio/runtime_combo_handler.c",[
('    ret = zmk_runtime_combo_write(req->index, &combo, req->persist);','    LOG_INF("COMBO set %u persist=%u", req->index, req->persist);\n    ret = zmk_runtime_combo_write(req->index, &combo, req->persist);\n    LOG_INF("COMBO set ret=%d", ret);'),
('static int handle_save(cormoran_runtime_combo_Response *resp) {','static int handle_save(cormoran_runtime_combo_Response *resp) {\n    LOG_INF("COMBO save request");'),
('    set_status(resp, "Runtime combo settings saved", affected_count);','    LOG_INF("COMBO saved count=%u", affected_count);\n    set_status(resp, "Runtime combo settings saved", affected_count);'),
('        int ret = fill_combo_message(i, &result.combos[result.combos_count]);','        int ret = fill_combo_message(i, &result.combos[result.combos_count]);\n        LOG_INF("COMBO list %u ret=%d", i, ret);')
])
c=project("zmk-feature-custom-settings")
patch(c/"src/custom_settings_array.c",[
('    ret = settings_save_one(size_name, &array_size, sizeof(array_size));','    ret = settings_save_one(size_name, &array_size, sizeof(array_size));\n    LOG_INF("ARRAY %s size=%u ret=%d", array_descriptor->array_key, array_size, ret);'),
('        ret = settings_save_one(name, data, len);','        ret = settings_save_one(name, data, len);\n        LOG_INF("ARRAY %s i=%u ret=%d", array_descriptor->array_key, index, ret);'),
('    set_array_persistent_size_locked(array_element, array_size);','    LOG_INF("LOAD %s size=%u", array_element->array_key, array_size);\n    set_array_persistent_size_locked(array_element, array_size);')
],include=True)

# Diagnostic only: preserve existing validation and persistence behavior.
patch(c/"src/custom_settings.c",[
    ('    int ret = value_from_storage(setting, data, read);','    int ret = value_from_storage(setting, data, read);\n    LOG_INF("RESTORE %s ret=%d len=%d", name, ret, (int)read);'),
    ('    if (!behavior_dev_name) {','    if (!behavior_dev_name) {\n        LOG_WRN("BEHAVIOR validate missing id=%u", (unsigned)behavior->behavior_id);')
])
patch(r/"src/runtime_combo/runtime_combo.c",[
    ('    if (!behavior_name) {','    if (!behavior_name) {\n        LOG_WRN("COMBO missing behavior index=%u id=%u", index, (unsigned)behavior_id);')
])

# Retain boot restore outcomes independently of the devtool log backend.
patch(c/"src/custom_settings.c",[
    ('static int custom_settings_handle_set(const char *name, size_t len, settings_read_cb read_cb,', '''static struct {
    char name[64];
    int ret;
    unsigned len;
    unsigned first;
} boot_restore[64];
static unsigned boot_restore_count;
static bool boot_restore_done;

static void remember_restore(const char *name, int ret, unsigned len, unsigned first) {
    if (boot_restore_done || boot_restore_count >= 64) return;
    unsigned i = boot_restore_count++;
    snprintf(boot_restore[i].name, sizeof(boot_restore[i].name), "%s", name);
    boot_restore[i].ret = ret;
    boot_restore[i].len = len;
    boot_restore[i].first = first;
}

void diagnostic_dump_restore(void) {
    LOG_INF("BOOT records=%u done=%u", boot_restore_count, boot_restore_done);
    for (unsigned i = 0; i < boot_restore_count; i++) {
        LOG_INF("BOOT %u r=%d n=%u v=%u", i, boot_restore[i].ret,
                boot_restore[i].len, boot_restore[i].first);
        LOG_INF("BOOT %u %s", i, boot_restore[i].name);
    }
}

static int custom_settings_handle_set(const char *name, size_t len, settings_read_cb read_cb,'''),
    ('        int ret = array_size_from_storage(setting, &array_size, read);','        int ret = array_size_from_storage(setting, &array_size, read);\n        remember_restore(name, ret, read, array_size);'),
    ('    int ret = value_from_storage(setting, data, read);','    int ret = value_from_storage(setting, data, read);\n    remember_restore(name, ret, read, read >= 2 ? ((unsigned)data[0] | ((unsigned)data[1] << 8)) : 0);'),
    ('    custom_settings_initialized = true;','    custom_settings_initialized = true;\n    boot_restore_done = true;')
])
patch(r/"src/studio/runtime_combo_handler.c",[
    ('        int ret = fill_combo_message(i, &result.combos[result.combos_count]);','        if (i == 0) { extern void diagnostic_dump_restore(void); diagnostic_dump_restore(); }\n        int ret = fill_combo_message(i, &result.combos[result.combos_count]);')
])



# Bounded motion summaries, plus input queue and SPI failures.
import sys
if sys.argv[1:] == ["paw3222"]:
    p = project("zmk-driver-paw3222")
    patch(p/"src/paw3222.c", [
        ('#define DT_DRV_COMPAT pixart_paw3222', '''#define DT_DRV_COMPAT pixart_paw3222
BUILD_ASSERT(DT_NODE_HAS_COMPAT_STATUS(DT_NODELABEL(trackball_central), pixart_paw3222, okay),
             "PAW3222 diagnostic requires the PAW3222 trackball");'''),
        ('    LOG_DBG("x=%4d y=%4d", x, y);', '''    LOG_DBG("x=%4d y=%4d", x, y);
    static int64_t trace_last;
    static unsigned trace_count, trace_peak;
    unsigned mag = MAX(x < 0 ? -(int)x : (int)x, y < 0 ? -(int)y : (int)y);
    trace_peak = MAX(trace_peak, mag);
    trace_count++;
    int64_t trace_now = k_uptime_get();
    if (trace_now - trace_last >= 1000) {
        LOG_INF("BALL n=%u peak=%u x=%d y=%d", trace_count, trace_peak, x, y);
        trace_last = trace_now;
        trace_count = 0;
        trace_peak = 0;
    }'''),
        *[(f'    ret = {call};\n    if (ret < 0) {{\n        return;',
           f'    ret = {call};\n    if (ret < 0) {{\n        LOG_WRN("BALL read=%d", ret);\n        return;')
          for call in ('paw32xx_read_reg(dev, PAW32XX_MOTION, &val)', 'paw32xx_read_xy(dev, &x, &y)')],
        *[(f'    input_report_rel(data->dev, INPUT_REL_{axis}, {axis.lower()}, {sync}, K_FOREVER);',
           f'    ret = input_report_rel(data->dev, INPUT_REL_{axis}, {axis.lower()}, {sync}, K_FOREVER);\n    if (ret < 0) {{ LOG_WRN("BALL {axis} queue=%d", ret); }}')
          for axis, sync in [('X','false'),('Y','true')]]
    ])
elif not sys.argv[1:]:
    p=project("zmk-pmw3610-driver")
    patch(p/"src/pmw3610.c",[
        ('    // LOG_HEXDUMP_DBG(buf, PMW3610_BURST_SIZE, "buf");','    // LOG_HEXDUMP_DBG(buf, PMW3610_BURST_SIZE, "buf");'),
        ('    LOG_DBG("x/y: %d/%d", x, y);', '''    LOG_DBG("x/y: %d/%d", x, y);
        static int64_t trace_last;
        static unsigned trace_count, trace_peak;
        unsigned mag = MAX(x < 0 ? -(int)x : (int)x, y < 0 ? -(int)y : (int)y);
        trace_peak = MAX(trace_peak, mag);
        trace_count++;
        int64_t trace_now = k_uptime_get();
        if (trace_now - trace_last >= 1000) {
            LOG_INF("BALL n=%u peak=%u x=%d y=%d", trace_count, trace_peak, x, y);
            trace_last = trace_now;
            trace_count = 0;
            trace_peak = 0;
        }'''),
        ('            input_report(dev, config->evt_type, config->x_input_code, rx, !have_y, K_NO_WAIT);','            int rc = input_report(dev, config->evt_type, config->x_input_code, rx, !have_y, K_NO_WAIT);\n            if (rc < 0) { LOG_WRN("BALL X queue=%d", rc); }'),
        ('            input_report(dev, config->evt_type, config->y_input_code, ry, true, K_NO_WAIT);','            int rc = input_report(dev, config->evt_type, config->y_input_code, ry, true, K_NO_WAIT);\n            if (rc < 0) { LOG_WRN("BALL Y queue=%d", rc); }'),
        ('    pmw3610_report_data(dev);','    int rc = pmw3610_report_data(dev);\n    if (rc < 0) { LOG_WRN("BALL read=%d", rc); }')
    ])
else:
    raise ValueError("Unexpected sensor argument")

# Diagnostic target only. Timestamp the queue envelope, never the HID payload.
hog = project("zmk") / "app/src/hog.c"
diag = r"""
#include <zephyr/spinlock.h>
struct tx_probe_stats {
    uint32_t depth, wait, call, errors, full, offline;
    int last;
};
static struct tx_probe_stats tx_stats[2];
static struct k_spinlock tx_stats_lock;

static void tx_probe_flush(struct k_work *work) {
    for (int i = 0; i < 2; ++i) {
        k_spinlock_key_t key = k_spin_lock(&tx_stats_lock);
        struct tx_probe_stats s = tx_stats[i];
        tx_stats[i] = (struct tx_probe_stats){0};
        k_spin_unlock(&tx_stats_lock, key);
        if (s.depth || s.wait || s.call || s.errors || s.full || s.offline) {
            LOG_WRN("BTX %c q=%u wait=%u api=%u", i ? 'M' : 'K', s.depth, s.wait, s.call);
            if (s.errors || s.full || s.offline) {
                LOG_WRN("BTX %c err=%u rc=%d full=%u off=%u", i ? 'M' : 'K',
                        s.errors, s.last, s.full, s.offline);
            }
        }
    }
}
K_WORK_DELAYABLE_DEFINE(tx_probe_work, tx_probe_flush);

/* Aggregate abnormal samples only. No keycodes, button states or coordinates. */
static void tx_probe(int i, uint32_t depth, uint32_t wait, uint32_t call,
                     int err, bool full, bool offline) {
    if (depth < 5 && wait < 30 && call < 20 && !err && !full && !offline) {
        return;
    }
    k_spinlock_key_t key = k_spin_lock(&tx_stats_lock);
    struct tx_probe_stats *s = &tx_stats[i];
    s->depth = MAX(s->depth, depth);
    s->wait = MAX(s->wait, wait);
    s->call = MAX(s->call, call);
    if (err) {
        s->errors++;
        s->last = err;
    }
    s->full += full;
    s->offline += offline;
    k_spin_unlock(&tx_stats_lock, key);
    k_work_schedule(&tx_probe_work, K_MSEC(500));
}
"""
source = hog.read_text()
for i, kind in enumerate(("keyboard", "mouse")):
    q = f"zmk_hog_{kind}_msgq"
    body = f"struct zmk_hid_{kind}_report_body"
    item = f"struct timed_{kind}_report"
    start = source.index(f"K_MSGQ_DEFINE({q},")
    end = source.index(f"k_work_submit_to_queue(&hog_work_q, &hog_{kind}_work)", start)
    block = source[start:end]
    for old, new in [
        (f"sizeof({body})", f"sizeof({item})"),
        (f"{body} report;", f"{item} report;"),
        (f"{body} discarded_report;", f"{item} discarded_report;"),
        (".data = &report,", ".data = &report.body,"),
        (".len = sizeof(report),", ".len = sizeof(report.body),"),
        ("        struct bt_conn *conn = zmk_ble_active_profile_conn();",
         f"""        uint32_t age = k_uptime_get_32() - report.start;
        uint32_t depth = k_msgq_num_used_get(&{q}) + 1;
        struct bt_conn *conn = zmk_ble_active_profile_conn();"""),
        ("        if (conn == NULL) {", f"""        if (conn == NULL) {{
            tx_probe({i}, depth, age, 0, 0, false, true);"""),
        ("        int err = bt_gatt_notify_cb(conn, &notify_params);",
         f"""        uint32_t before = k_uptime_get_32();
        int err = bt_gatt_notify_cb(conn, &notify_params);
        tx_probe({i}, depth, age, k_uptime_get_32() - before, err, false, false);"""),
        (f"    int err = k_msgq_put(&{q}, report, K_MSEC(100));",
         f"""    {item} timed = {{.start = k_uptime_get_32(), .body = *report}};
    int err = k_msgq_put(&{q}, &timed, K_MSEC(100));
    if (err == -EAGAIN) {{
        tx_probe({i}, CONFIG_ZMK_BLE_{kind.upper()}_REPORT_QUEUE_SIZE,
                 k_uptime_get_32() - timed.start, 0, 0, true, false);
    }}"""),
    ]:
        if block.count(old) != 1:
            raise RuntimeError(f"Unexpected {kind} HOG code: {old}")
        block = block.replace(old, new)
    source = (source[:start] + (diag if not i else "") +
              f"{item} {{ uint32_t start; {body} body; }};\n" + block + source[end:])
hog.write_text(source)

# Diagnostic only: bound TX backpressure, including the protobuf body. Never
# reset a ring buffer while its consumer may have an outstanding claim.
studio = project("zmk") / "app/src/studio"
rpc = studio / "rpc.c"
s = rpc.read_text()
frame_wait = '''        if (i > 1000) {
            LOG_ERR("RPC TX buffer full");
            err = -ENOMEM;
            goto exit;
        }'''
if s.count(frame_wait) != 2 or s.count("for (int i = 0;; i++) {") != 2:
    raise RuntimeError("Unexpected Studio framing loops")
s = s.replace("for (int i = 0;; i++) {", "started = k_uptime_get_32();\n    for (;;) {")
s = s.replace(frame_wait, '''        if (k_uptime_get_32() - started >= RPC_STALL_MS) {
            LOG_WRN("RPC timeout frame=%u", (unsigned)framing_byte);
            err = -ETIMEDOUT;
            goto exit;
        }''')
rpc.write_text(s)
patch(rpc, [
    ("static bool rpc_tx_buffer_write(",
     """#define RPC_STALL_MS 500U
static bool rpc_tx_buffer_write("""),
    ("    size_t written = 0;", """    if (!count) {
        return true;
    }
    uint32_t last_progress = k_uptime_get_32();
    size_t written = 0;"""),
    ("        if (claim_len == 0) {", """        if (claim_len == 0) {
            if (k_uptime_get_32() - last_progress >= RPC_STALL_MS) {
                LOG_WRN("RPC timeout body");
                return false;
            }"""),
    ("        written += (write_idx - escapes_written);",
     """        last_progress = k_uptime_get_32();
        written += (write_idx - escapes_written);"""),
    ("""    k_mutex_lock(&rpc_transport_mutex, K_FOREVER);

    if (!selected_transport)""",
     """    uint32_t started;
    if (k_mutex_lock(&rpc_transport_mutex, K_MSEC(100)) != 0) {
        LOG_WRN("RPC timeout TX lock");
        return -ETIMEDOUT;
    }

    if (!selected_transport)"""),
    ("static void refresh_selected_transport(void) {",
     """static void refresh_selected_transport(void);
static void retry_rpc_transport(struct k_work *work) {
    refresh_selected_transport();
}
static K_WORK_DELAYABLE_DEFINE(rpc_transport_retry, retry_rpc_transport);

static void refresh_selected_transport(void) {"""),
    ("""    enum zmk_transport transport = zmk_endpoint_get_selected().transport;

    k_mutex_lock(&rpc_transport_mutex, K_FOREVER);""",
     """    if (k_mutex_lock(&rpc_transport_mutex, K_MSEC(50)) != 0) {
        /* Let the system queue run GATT work, then read the latest endpoint. */
        k_work_schedule(&rpc_transport_retry, K_MSEC(100));
        return;
    }
    enum zmk_transport transport = zmk_endpoint_get_selected().transport;"""),
])
# A full ring can no longer cross the normal batching threshold. Kick the
# consumer even when the producer could not add a byte. Balance conn refs
# when a previous indication is still awaiting acknowledgement.
patch(studio / "gatt_rpc_transport.c", [
    ("""        int ret = k_sem_take(&indicate_sem, K_NO_WAIT);
        if (ret < 0) {
            return;""",
     """        int ret = k_sem_take(&indicate_sem, K_NO_WAIT);
        if (ret < 0) {
            bt_conn_unref(conn);
            return;"""),
    ("    if (msg_done || state->pending_notify > ns) {",
     "    if (msg_done || added == 0 || state->pending_notify > ns) {"),
])

# Do not spin inside the Bluetooth RX callback or accept partial writes.
patch(studio / "gatt_rpc_transport.c", [
    ("    while (copied < len) {", """    if (ring_buf_space_get(rpc_buf) < len) {
        zmk_rpc_rx_notify();
        LOG_WRN("RPC RX full");
        return BT_GATT_ERR(BT_ATT_ERR_INSUFFICIENT_RESOURCES);
    }
    while (copied < len) {"""),
    ("        if (claim_len > 0) {", """        if (claim_len == 0) {
            zmk_rpc_rx_notify();
            return BT_GATT_ERR(BT_ATT_ERR_INSUFFICIENT_RESOURCES);
        }
        if (claim_len > 0) {"""),
])

# Diagnostic firmware only: keep warnings across Studio disconnects. The
# existing low-priority worker sends history before the live tail, without
# changing the RPC format or logging from inside the backend.
logs = project("zmk-module-devtool") / "src/studio/devtool_logs.c"
patch(logs, [
    ("static uint32_t log_stream_cursor;", """static uint32_t log_stream_cursor;

/* Protected by log_ring_lock. Freeze the replay boundary, not the producer:
 * warnings during a replay are part of the normal live tail. */
#define WARN_HISTORY_SIZE 128U
static cormoran_devtool_LogRecord warn_history[WARN_HISTORY_SIZE];
static uint32_t warn_next, warn_size, replay_next, replay_left;
#define MOUSE_HISTORY_SIZE 64U
static cormoran_devtool_LogRecord mouse_history[MOUSE_HISTORY_SIZE];
static uint32_t mouse_next, mouse_size, mouse_replay, mouse_left;
static uint32_t transport_last[4], transport_seen[4];

static void history_append(const cormoran_devtool_LogRecord *record) {
    if (record->level != cormoran_devtool_LogLevel_LOG_LEVEL_WRN &&
        record->level != cormoran_devtool_LogLevel_LOG_LEVEL_ERR) {
        return;
    }
    if (strncmp(record->message, "BTX ", 4) == 0 ||
        strncmp(record->message, "BLELINK ", 8) == 0 ||
        strcmp(record->source, "pmw3610") == 0 ||
        strcmp(record->source, "paw32xx") == 0) {
        mouse_history[mouse_next++ % MOUSE_HISTORY_SIZE] = *record;
        if (mouse_size < MOUSE_HISTORY_SIZE) ++mouse_size;
        return;
    }
    warn_history[warn_next++ % WARN_HISTORY_SIZE] = *record;
    if (warn_size < WARN_HISTORY_SIZE) {
        ++warn_size;
    }
}

static void history_begin(void) {
    log_stream_cursor = log_ring_total_written;
    replay_next = warn_next - warn_size;
    replay_left = warn_size;
    mouse_replay = mouse_next - mouse_size;
    mouse_left = mouse_size;
}

static uint32_t history_take(cormoran_devtool_LogRecord *out, uint32_t limit,
                             uint32_t *dropped) {
    if (mouse_left) {
        uint32_t age = mouse_next - mouse_replay;
        *dropped = age > MOUSE_HISTORY_SIZE ? MIN(age - MOUSE_HISTORY_SIZE, mouse_left) : 0;
        mouse_replay += *dropped;
        mouse_left -= *dropped;
        uint32_t n = MIN(mouse_left, MIN(limit, 2U));
        for (uint32_t i = 0; i < n; ++i)
            out[i] = mouse_history[mouse_replay++ % MOUSE_HISTORY_SIZE];
        mouse_left -= n;
        return n;
    }
    uint32_t age = warn_next - replay_next;
    *dropped = age > WARN_HISTORY_SIZE ? MIN(age - WARN_HISTORY_SIZE, replay_left) : 0;
    replay_next += *dropped;
    replay_left -= *dropped;
    uint32_t n = MIN(replay_left, MIN(limit, 2U));
    for (uint32_t i = 0; i < n; ++i) {
        out[i] = warn_history[replay_next++ % WARN_HISTORY_SIZE];
    }
    replay_left -= n;
    return n;
}"""),
    ("        log_ring_total_written++;", """        log_ring_total_written++;
#if IS_ENABLED(CONFIG_ZMK_DEVTOOL_LOG_CAPTURE_STREAMING)
        history_append(&pending_record);
#endif"""),
    ("    K_SPINLOCK(&log_ring_lock) { log_ring_total_written = 0; }",
     """    K_SPINLOCK(&log_ring_lock) {
        log_ring_total_written = 0;
#if IS_ENABLED(CONFIG_ZMK_DEVTOOL_LOG_CAPTURE_STREAMING)
        warn_next = warn_size = mouse_next = mouse_size = 0;
        memset(transport_seen, 0, sizeof(transport_seen));
        history_begin();
#endif
    }"""),
    ("    bool more_pending = false;", """    bool more_pending = false;
    bool replayed = false;"""),
    ("""            total_written = log_ring_total_written;
            devtool_ring_window(log_stream_cursor, total_written, LOG_RING_CAPACITY,
                                ARRAY_SIZE(batch.records), &start, &count, &dropped);
            for (uint32_t i = 0; i < count; i++) {
                batch.records[i] = log_ring[(start + i) % LOG_RING_CAPACITY];
            }
            log_stream_cursor = start + count;""",
     """            if (replay_left || mouse_left) {
                count = history_take(batch.records, ARRAY_SIZE(batch.records), &dropped);
                replayed = true;
            } else {
                total_written = log_ring_total_written;
                devtool_ring_window(log_stream_cursor, total_written, LOG_RING_CAPACITY,
                                    ARRAY_SIZE(batch.records), &start, &count, &dropped);
                for (uint32_t i = 0; i < count; i++) {
                    batch.records[i] = log_ring[(start + i) % LOG_RING_CAPACITY];
                }
                log_stream_cursor = start + count;
            }"""),
    ("        records_sent += count;", """        if (replayed) {
            break;
        }
        records_sent += count;"""),
    ("            more_pending ? K_NO_WAIT : K_MSEC(CONFIG_ZMK_DEVTOOL_LOG_CAPTURE_STREAM_INTERVAL_MS));",
     """            replayed ? K_MSEC(200) :
            (more_pending ? K_NO_WAIT : K_MSEC(CONFIG_ZMK_DEVTOOL_LOG_CAPTURE_STREAM_INTERVAL_MS)));"""),
    ("""        /* Start streaming from now (skip whatever was already buffered); use
         * get_logs to pull existing backlog. */
        K_SPINLOCK(&log_ring_lock) { log_stream_cursor = log_ring_total_written; }""",
     """        K_SPINLOCK(&log_ring_lock) { history_begin(); }"""),
    ("        k_work_reschedule_for_queue(zmk_workqueue_lowprio_work_q(), &log_stream_work, K_NO_WAIT);",
     """        /* Allow the subscription response to leave before replay. */
        k_work_reschedule_for_queue(zmk_workqueue_lowprio_work_q(), &log_stream_work, K_MSEC(350));"""),
])

# Increase diagnostic BLE TX pools without altering normal firmware.
# Apply through the diagnostic target's existing overlay before configuration.
# Bound GATT indication payload by negotiated ATT MTU, not just link data length.
patch(studio / "gatt_rpc_transport.c", [
    ("    uint16_t notify_size = MIN(get_notify_size_for_conn(conn), sizeof(indicate_buffer));",
     """    uint16_t notify_size = MIN(get_notify_size_for_conn(conn), sizeof(indicate_buffer));
    notify_size = MIN(notify_size, bt_gatt_get_mtu(conn) - 3U);"""),
])

# Drain adjacent compatible mouse motion in one report, without crossing
# button transitions or overflowing the signed 16-bit HID fields.
# Keep the original producer overflow policy for this first comparison.
patch(hog, [
    ("void send_mouse_report_callback(struct k_work *work) {", """static bool mouse_merge(struct timed_mouse_report *a,
                        const struct timed_mouse_report *b) {
    if (a->body.buttons != b->body.buttons) return false;
    /* Keep wheel events and direction reversals distinct. */
    if (a->body.d_scroll_x || a->body.d_scroll_y ||
        b->body.d_scroll_x || b->body.d_scroll_y) return false;
    if ((int32_t)a->body.d_x * b->body.d_x < 0 ||
        (int32_t)a->body.d_y * b->body.d_y < 0) return false;
    int32_t x = (int32_t)a->body.d_x + b->body.d_x;
    int32_t y = (int32_t)a->body.d_y + b->body.d_y;
    if (x < -32767 || x > 32767 || y < -32767 || y > 32767) return false;
    a->body.d_x = x;
    a->body.d_y = y;
    return true;
}

static atomic_t mouse_completed;
static void mouse_notify_done(struct bt_conn *conn, void *user_data) {
    atomic_inc(&mouse_completed);
}

void send_mouse_report_callback(struct k_work *work) {"""),
    ("""    struct timed_mouse_report report;
    while (k_msgq_get(&zmk_hog_mouse_msgq, &report, K_NO_WAIT) == 0) {""",
     """    struct timed_mouse_report report, pending;
    bool have_pending = false;
    while (have_pending || k_msgq_get(&zmk_hog_mouse_msgq, &report, K_NO_WAIT) == 0) {
        if (have_pending) {
            report = pending;
            have_pending = false;
        }
        unsigned merged = 0;
        while (merged < 7 && k_msgq_num_used_get(&zmk_hog_mouse_msgq) >= 3 &&
               k_msgq_get(&zmk_hog_mouse_msgq, &pending, K_NO_WAIT) == 0) {
            if (!mouse_merge(&report, &pending)) {
                have_pending = true;
                break;
            }
            merged++;
        }
        static uint32_t last_summary;
        static unsigned merged_total;
        merged_total += merged;
        uint32_t now = k_uptime_get_32();
        if (now - last_summary >= 1000U) {
            unsigned done = (unsigned)atomic_set(&mouse_completed, 0);
            if (merged_total) {
                LOG_WRN("BTX M merge=%u done=%u span=%u", merged_total, done,
                        now - last_summary);
            }
            merged_total = 0;
            last_summary = now;
        }"""),
    ("""            .attr = &hog_svc.attrs[13],
            .data = &report.body,""",
     """            .attr = &hog_svc.attrs[13],
            .func = mouse_notify_done,
            .data = &report.body,"""),
])
# Explicit atomic declaration dependency.
patch(hog, [("#include <zephyr/spinlock.h>",
             "#include <zephyr/spinlock.h>\n#include <zephyr/sys/atomic.h>")])

# Suppress repeated transport errors in the capture backend, before either
# history or live streaming. Preserve first occurrence and periodic samples.
patch(logs, [
    ("        log_ring[log_ring_total_written % LOG_RING_CAPACITY] = pending_record;",
     """#if IS_ENABLED(CONFIG_ZMK_DEVTOOL_LOG_CAPTURE_STREAMING)
        int group = -1;
        if (strstr(pending_record.message, "Device is not subscribed")) group = 0;
        else if (strstr(pending_record.message, "Failed to notify the response")) group = 1;
        else if (strstr(pending_record.message, "Unable to allocate buffer")) group = 2;
        else if (strstr(pending_record.message, "No buffer available to send indication")) group = 3;
        if (group >= 0) {
            uint32_t now = pending_record.timestamp_ms;
            if (transport_seen[group]++ && now - transport_last[group] < 1000U) {
                group = -2;
            } else {
                transport_last[group] = now;
            }
        }
        if (group != -2)\n#endif\n        {\n        log_ring[log_ring_total_written % LOG_RING_CAPACITY] = pending_record;"""),
    ("        history_append(&pending_record);\n#endif", "        history_append(&pending_record);\n#endif\n        }"),
])
# Record completion gaps only within a burst (idle gaps are not a stall).
patch(hog, [
    ("static atomic_t mouse_completed;", """static atomic_t mouse_completed;
static atomic_t mouse_gap_max;
static atomic_t mouse_gap_slow;
static uint32_t mouse_last_done;
static struct bt_conn *mouse_last_conn;"""),
    ("    atomic_inc(&mouse_completed);", """    uint32_t now = k_uptime_get_32();
    uint32_t gap = now - mouse_last_done;
    if (mouse_last_conn == conn && mouse_last_done && gap <= 250U) {
        atomic_val_t old = atomic_get(&mouse_gap_max);
        while (gap > (uint32_t)old && !atomic_cas(&mouse_gap_max, old, gap))
            old = atomic_get(&mouse_gap_max);
        if (gap >= 20U) atomic_inc(&mouse_gap_slow);
    }
    mouse_last_conn = conn;
    mouse_last_done = now;
    atomic_inc(&mouse_completed);"""),
    ("""            if (merged_total) {
                LOG_WRN("BTX M merge=%u done=%u span=%u", merged_total, done,
                        now - last_summary);
            }""", """            unsigned gap = (unsigned)atomic_set(&mouse_gap_max, 0);
            unsigned slow = (unsigned)atomic_set(&mouse_gap_slow, 0);
            if (merged_total || slow) {
                LOG_WRN("BTX M merge=%u done=%u span=%u gap=%u slow=%u",
                        merged_total, done, now - last_summary, gap, slow);
            }"""),
])
# Sample negotiated link parameters at mouse transmission, on change only.
patch(hog, [
    ("static atomic_t mouse_completed;", """static void mouse_link_probe(struct bt_conn *conn) {
    struct bt_conn_info info;
    static uint16_t interval, latency, length;
    static uint8_t phy;
    static struct bt_conn *previous;
    if (bt_conn_get_info(conn, &info) != 0) return;
    uint16_t len = 0;
    uint8_t p = 0;
#if defined(CONFIG_BT_USER_DATA_LEN_UPDATE)
    if (info.le.data_len) len = info.le.data_len->tx_max_len;
#endif
#if defined(CONFIG_BT_USER_PHY_UPDATE)
    if (info.le.phy) p = info.le.phy->tx_phy;
#endif
    if (previous != conn || interval != info.le.interval ||
        latency != info.le.latency || length != len || phy != p) {
        previous = conn;
        interval = info.le.interval;
        latency = info.le.latency;
        length = len;
        phy = p;
        LOG_WRN("BLELINK int=%u lat=%u len=%u phy=%u", interval, latency, length, phy);
    }
}
static atomic_t mouse_completed;"""),
    ("            .func = mouse_notify_done,", "            .func = mouse_notify_done,"),
])
source = hog.read_text()
anchor = source.index("void send_mouse_report_callback(struct k_work *work) {")
pos = source.index("        struct bt_gatt_notify_params", anchor)
source = source[:pos] + "        mouse_link_probe(conn);\n" + source[pos:]
hog.write_text(source)

# Correlate one slow mouse notify with its own ATT allocation. No pool,
# timeout, scheduling, HID report or persistent-setting changes.
att57 = project("zephyr") / "subsys/bluetooth/host/att.c"
anchor57 = "static struct net_buf *bt_att_chan_create_pdu(struct bt_att_chan *chan, uint8_t op, size_t len)"
patch(att57, [
    (anchor57, r"""#include <zephyr/sys/atomic.h>
static atomic_ptr_t diag57_owner;
static int diag57_alloc, diag57_free;
void diag57_begin(void);
int diag57_end(int *available);
void diag57_begin(void)
{
    diag57_alloc = -1;
    diag57_free = -1;
    atomic_ptr_set(&diag57_owner, k_current_get());
}
int diag57_end(int *available)
{
    atomic_ptr_set(&diag57_owner, NULL);
    *available = diag57_free;
    return diag57_alloc;
}

""" + anchor57),
    ("buf = bt_l2cap_create_pdu_timeout(&att_pool, 0, timeout);", r"""bool track57 = !k_is_in_isr() && atomic_ptr_get(&diag57_owner) == k_current_get();
    uint32_t t57 = 0;
    if (track57) {
#if defined(CONFIG_NET_BUF_POOL_USAGE)
        diag57_free = atomic_get(&att_pool.avail_count);
#endif
        t57 = k_uptime_get_32();
    }
    buf = bt_l2cap_create_pdu_timeout(&att_pool, 0, timeout);
    if (track57) {
        diag57_alloc = k_uptime_get_32() - t57;
    }"""),
])

patch(hog, [
    ("static atomic_t mouse_completed;", r"""extern void diag57_begin(void);
extern int diag57_end(int *available);
atomic_t diag57_rpc;
static atomic_t diag57_pending, diag57_gap;
static uint32_t diag57_prev;
static bool diag57_busy;
static atomic_t mouse_completed;"""),
    ("    mouse_last_conn = conn;", r"""    atomic_val_t left57 = atomic_dec(&diag57_pending) - 1;
    /* Only measure gaps when another submission was outstanding
     * at the preceding callback. Includes an in-progress notify. */
    if (mouse_last_conn == conn && diag57_busy) {
        atomic_val_t old57 = atomic_get(&diag57_gap);
        while (gap > (uint32_t)old57 && !atomic_cas(&diag57_gap, old57, gap))
            old57 = atomic_get(&diag57_gap);
    }
    diag57_busy = left57 > 0;
    mouse_last_conn = conn;"""),
    ("""        uint32_t before = k_uptime_get_32();
        int err = bt_gatt_notify_cb(conn, &notify_params);
        tx_probe(1, depth, age, k_uptime_get_32() - before, err, false, false);""",
     r"""        static unsigned peak57, age57, depth57, pending57;
        static int alloc57, free57, rc57;
        static bool seen57;
        unsigned prior57 = (unsigned)atomic_inc(&diag57_pending);
        diag57_begin();
        uint32_t before = k_uptime_get_32();
        int err = bt_gatt_notify_cb(conn, &notify_params);
        uint32_t elapsed57 = k_uptime_get_32() - before;
        int available57;
        int duration57 = diag57_end(&available57);
        if (err) atomic_dec(&diag57_pending);
        tx_probe(1, depth, age, elapsed57, err, false, false);
        if (!seen57 || elapsed57 > peak57) {
            seen57 = true;
            peak57 = elapsed57;
            age57 = age;
            depth57 = depth;
            alloc57 = duration57;
            free57 = available57;
            pending57 = prior57;
            rc57 = err;
        }
        uint32_t end57 = k_uptime_get_32();
        if (end57 - diag57_prev >= 1000U) {
            unsigned busy57 = (unsigned)atomic_set(&diag57_gap, 0);
            unsigned rpc57 = (unsigned)atomic_set(&diag57_rpc, 0);
            if (peak57 >= 20 || age57 >= 30 || busy57 >= 30 || rc57) {
                LOG_WRN("BTX M ms=%u alloc=%d free=%d pre=%u age=%u dep=%u rc=%d",
                        peak57, alloc57, free57, pending57, age57, depth57, rc57);
                LOG_WRN("BTX M busy=%u rpc=%u win=%u", busy57, rpc57, end57 - diag57_prev);
            }
            seen57 = false;
            diag57_prev = end57;
        }"""),
])
patch(studio / "gatt_rpc_transport.c", [
    ("#include <zephyr/kernel.h>", "#include <zephyr/kernel.h>\n#include <zephyr/sys/atomic.h>"),
    ("        int err = bt_gatt_indicate(conn, &rpc_indicate_params);",
     """        extern atomic_t diag57_rpc;
        int err = bt_gatt_indicate(conn, &rpc_indicate_params);
        if (!err) atomic_add(&diag57_rpc, rpc_indicate_params.len);"""),
])

# Window experiment: count accepted/in-progress mouse notifications only.
# One HOG worker drains the FIFO. Never wait on a semaphore on hog_work_q.
s = hog.read_text()
def span57(start, end, replacement):
    global s
    i = s.index(start)
    j = s.index(end, i + len(start))
    s = s[:i] + replacement + s[j:]

span57("K_MSGQ_DEFINE(zmk_hog_mouse_msgq,", "static bool mouse_merge(", r"""
#define MW_SIZE CONFIG_ZMK_BLE_MOUSE_REPORT_QUEUE_SIZE
#define MW_LIMIT 3U
BUILD_ASSERT(MW_SIZE >= 6);
static struct timed_mouse_report mw_fifo[MW_SIZE];
static struct k_spinlock mw_lock;
static unsigned mw_head, mw_count, mw_generation = 1, mw_merged, mw_dropped;
static struct bt_conn *mw_peer;
static void mw_kick(void);
static bool mw_sending;
static unsigned mw_retries;
static void mw_resume(struct k_work *work) { mw_kick(); }
K_WORK_DELAYABLE_DEFINE(mw_retry, mw_resume);

""")
span57("static void mouse_notify_done(", "    uint32_t now = k_uptime_get_32();", r"""
static void mw_reset_locked(struct bt_conn *peer) {
    mw_peer = peer;
    if (++mw_generation == 0) mw_generation = 1;
    mw_count = mw_head = mw_retries = 0;
    mw_sending = false;
    atomic_set(&diag57_pending, 0);
    diag57_busy = false;
    mouse_last_done = 0;
    mouse_last_conn = NULL;
}
static void mw_disconnected(struct bt_conn *conn, uint8_t reason) {
    k_spinlock_key_t k = k_spin_lock(&mw_lock);
    if (mw_peer == conn) mw_reset_locked(NULL);
    k_spin_unlock(&mw_lock, k);
}
BT_CONN_CB_DEFINE(mw_conn_callbacks) = { .disconnected = mw_disconnected };

static void mouse_notify_done(struct bt_conn *conn, void *user_data) {
    k_spinlock_key_t k = k_spin_lock(&mw_lock);
    if ((uintptr_t)user_data != mw_generation || conn != mw_peer ||
        atomic_get(&diag57_pending) <= 0) {
        k_spin_unlock(&mw_lock, k);
        return;
    }
""")
span57("    atomic_inc(&mouse_completed);", "        static uint32_t last_summary;", r"""    atomic_inc(&mouse_completed);
    bool more = mw_count != 0;
    k_spin_unlock(&mw_lock, k);
    if (more) mw_kick();
}

void send_mouse_report_callback(struct k_work *work) {
    for (unsigned budget = 0; budget < MW_LIMIT; ++budget) {
        struct bt_conn *conn = zmk_ble_active_profile_conn();
        k_spinlock_key_t k = k_spin_lock(&mw_lock);
        if (!conn || conn != mw_peer || !mw_count ||
            atomic_get(&diag57_pending) >= MW_LIMIT) {
            if (!conn || conn != mw_peer) mw_reset_locked(conn);
            k_spin_unlock(&mw_lock, k);
            if (conn) bt_conn_unref(conn);
            return;
        }
        unsigned generation = mw_generation;
        unsigned prior57 = (unsigned)atomic_inc(&diag57_pending);
        unsigned depth = mw_count;
        struct timed_mouse_report report = mw_fifo[mw_head];
        mw_sending = true;
        unsigned merged = mw_merged, dropped = mw_dropped;
        mw_merged = mw_dropped = 0;
        k_spin_unlock(&mw_lock, k);
        if (dropped) LOG_WRN("BTX M drop=%u", dropped);
""")
span57("        uint32_t depth = k_msgq_num_used_get(&zmk_hog_mouse_msgq)", "        mouse_link_probe(conn);", "")
s=s.replace("            .func = mouse_notify_done,", """            .func = mouse_notify_done,
            .user_data = (void *)(uintptr_t)generation,""",1)
s=s.replace("        unsigned prior57 = (unsigned)atomic_inc(&diag57_pending);\n        diag57_begin();", "        diag57_begin();",1)
s=s.replace("        if (err) atomic_dec(&diag57_pending);", """        bool retry = false;
        k = k_spin_lock(&mw_lock);
        if (generation == mw_generation) {
            mw_sending = false;
            if (err) atomic_dec(&diag57_pending);
            if ((err == -ENOMEM || err == -EAGAIN || err == -ENOBUFS) && mw_retries < 3) {
                ++mw_retries;
                retry = true;
            } else {
                mw_retries = 0;
                mw_head = (mw_head + 1) % MW_SIZE;
                --mw_count;
                if (err) ++mw_dropped;
            }
        }
        k_spin_unlock(&mw_lock, k);""",1)
s=s.replace("        tx_probe(1, depth, age, elapsed57, err, false, false);", """        tx_probe(1, depth, age, elapsed57, err, false, false);
        if (retry) {
            bt_conn_unref(conn);
            k_work_reschedule_for_queue(&hog_work_q, &mw_retry, K_MSEC(8));
            return;
        }""",1)
span57("K_WORK_DEFINE(hog_mouse_work,", "#endif // IS_ENABLED(CONFIG_ZMK_POINTING)", r"""K_WORK_DEFINE(hog_mouse_work, send_mouse_report_callback);
static void mw_kick(void) {
    k_work_submit_to_queue(&hog_work_q, &hog_mouse_work);
}

int zmk_hog_send_mouse_report(struct zmk_hid_mouse_report_body *report) {
    struct timed_mouse_report item = {.start = k_uptime_get_32(), .body = *report};
    struct bt_conn *conn = zmk_ble_active_profile_conn();
    if (!conn) return -ENOTCONN;
    k_spinlock_key_t k = k_spin_lock(&mw_lock);
    if (mw_peer != conn) mw_reset_locked(conn);
    unsigned tail = (mw_head + mw_count) % MW_SIZE;
    unsigned prev = (tail + MW_SIZE - 1) % MW_SIZE;
    bool transition = !mw_count || mw_fifo[prev].body.buttons != item.body.buttons;
    bool saturated = atomic_get(&diag57_pending) >= MW_LIMIT;
    int result = 0;
    if (mw_count > (unsigned)mw_sending && (saturated || mw_count >= 3) &&
        mouse_merge(&mw_fifo[prev], &item)) {
        ++mw_merged;
    } else if (mw_count < MW_SIZE - 4 || (transition && mw_count < MW_SIZE)) {
        mw_fifo[tail] = item;
        ++mw_count;
    } else {
        ++mw_dropped;
        result = -ENOBUFS;
    }
    k_spin_unlock(&mw_lock, k);
    bt_conn_unref(conn);
    if (!saturated) mw_kick();
    return result;
}
""")
# Requeue after exhausting the per-run budget if callbacks completed inline.
s=s.replace("    }\n};\n\nK_WORK_DEFINE(hog_mouse_work,", """    }
    mw_kick();
};

K_WORK_DEFINE(hog_mouse_work,""",1)
assert "zmk_hog_mouse_msgq" not in s
assert s.count("unsigned prior57 =") == 1
assert ".user_data = (void *)(uintptr_t)generation" in s
assert "    mw_kick();\n};" in s
hog.write_text(s)
