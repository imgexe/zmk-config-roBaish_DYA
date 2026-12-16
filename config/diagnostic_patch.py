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
