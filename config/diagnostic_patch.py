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
